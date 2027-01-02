"""헤도닉 적합 결과를 API 페이로드로 조립한다.

hedonic.py 는 통계만 하고, 이 모듈이 화면이 필요로 하는 모양으로 바꾼다:
지도 마커와 합성 데이터의 참값 곡선 오버레이.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import pickle
from collections import OrderedDict
from datetime import date
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select

from .. import planned, pricing
from ...core.config import BASE_DIR
from ..models import Complex, ComplexDong, ComplexStation, Station, Trade
from . import fit_worker, hedonic

TRUTH_PATH = BASE_DIR / "data" / "seed_truth.json"

# 적합 결과 캐시. **여러 칸이 필요하다** — 탭마다 요청하는 기간이 다르기 때문이다
# (시장 분석 12개월, 매물 분석 24개월). 한 칸만 두면 탭을 오갈 때마다 캐시가 어긋나
# 13초짜리 재적합이 매번 돈다. 간단한 LRU 로 둔다.
log = logging.getLogger(__name__)

CACHE_SIZE = 4
_cache: "OrderedDict[tuple, dict]" = OrderedDict()


def _cache_key(db, months: int, spec: str, today: date | None = None) -> tuple:
    """적합 캐시의 키. 표본을 정하는 것이 바뀌면 키도 바뀌어야 한다 — **입력과 날짜.**

    - 입력: `hedonic.input_stamp` — `load_rows` 가 읽는 거래·단지·역·입지·동 도보의 요약.
      예전에는 거래(max id·건수)만 봐서, 새 단지에 도보경로·입지를 채워도 그 단지가 빠진
      옛 적합이 나갔다(자세한 것은 `input_stamp` 주석).
    - 날짜: 표본은 `date.today() - 31*months` 로 자른다. 날짜가 키에 없어서 새 거래가 없는
      날에는 **옛 창의 적합**이 나갔다. 실거래 적재가 멈춘 2026-10-16 ~ 11-08 동안 그랬고,
      코드 이동 PR(#70)의 내보내기 대조에서 34개 파일이 달라 드러났다.

    날짜를 넣으면 하루의 첫 요청은 새로 적합한다(수십 초). 매일 06:30 동기화가 그 몫을 낸다.
    """
    return (months, spec, hedonic.input_stamp(db), (today or date.today()).isoformat())


def load_truth() -> dict | None:
    if not TRUTH_PATH.exists():
        return None
    try:
        return json.loads(TRUTH_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _truth_curve(truth: dict, xs: list[float], x_ref: float) -> list[float]:
    """참 도보 곡선을 모델 곡선과 같은 '기준점 대비 %' 로 변환."""
    lam = truth["walk_semi_elast"]
    knee = truth["walk_flatten_after"]
    ratio = truth["walk_flatten_ratio"]
    cap = pricing.WALK_CAP_MIN

    def eff(w: float) -> float:
        w = min(w, cap)
        return lam * w if w <= knee else lam * knee + lam * ratio * (w - knee)

    base = eff(x_ref)
    return [round((math.exp(eff(x) - base) - 1) * 100, 3) for x in xs]


# 적합 결과를 디스크에도 둔다.
#
# 메모리 캐시는 프로세스가 죽으면 같이 죽는다. `--reload` 는 파일을 저장할 때마다
# 서버를 다시 띄우므로, 개발 중에는 거리 모델 탭을 열 때마다 처음부터 다시 적합했다.
# 배포에서도 재시작·스케일아웃마다 첫 방문자가 그 값을 치른다.
#
# 적합은 **데이터와 코드만의 함수**다. 같은 거래에 같은 코드면 결과가 같으므로,
# 그 둘을 키에 넣으면 디스크에 두고 재사용해도 안전하다.
#
#   - 데이터: 이미 메모리 캐시 키가 쓰는 (최대 거래 id, 거래 수)
#   - 코드: 모델을 만드는 모듈들의 소스 해시. 버전 상수를 손으로 올리는 방식은
#     언젠가 올리는 것을 잊는다. 소스가 바뀌면 자동으로 키가 달라지게 한다.
FIT_CACHE_DIR = BASE_DIR / "data" / "fitcache"
FIT_CACHE_KEEP = 8
# 디스크 캐시를 끄는 탈출구. 모델을 고치며 결과를 계속 비교할 때 쓴다.
FIT_CACHE_OFF = os.environ.get("FIT_CACHE", "1").strip() in {"0", "false", "no"}


@lru_cache(maxsize=1)
def _code_fingerprint() -> str:
    """적합 결과를 좌우하는 모듈들의 소스 해시."""
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for rel in ("hedonic.py", "model_view.py", "../pricing.py", "../planned.py"):
        try:
            h.update((here / rel).resolve().read_bytes())
        except OSError:
            return "nofingerprint"
    return h.hexdigest()[:16]


def _disk_path(key: tuple) -> Path:
    name = hashlib.sha256(
        (repr(key) + "|" + _code_fingerprint()).encode()
    ).hexdigest()[:32]
    return FIT_CACHE_DIR / f"{name}.pkl"


def _disk_load(key: tuple) -> dict | None:
    if FIT_CACHE_OFF:
        return None
    p = _disk_path(key)
    try:
        if not p.exists():
            return None
        with p.open("rb") as f:
            fit = pickle.load(f)
    except Exception:
        # 깨진 파일·다른 파이썬으로 만든 파일 등. 캐시 때문에 서비스가 죽으면 안 된다.
        log.warning("적합 디스크 캐시를 읽지 못했습니다: %s", p.name, exc_info=True)
        try:
            p.unlink()
        except OSError:
            pass
        return None
    return fit if isinstance(fit, dict) and "alpha" in fit else None


def _disk_store(key: tuple, fit: dict) -> None:
    if FIT_CACHE_OFF:
        return
    try:
        FIT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        # 파생 조회표(`_index`)는 저장하지 않는다 — 읽은 쪽에서 다시 만들면 된다.
        payload = {k: v for k, v in fit.items() if k != "_index"}
        tmp = _disk_path(key).with_suffix(".tmp")
        with tmp.open("wb") as f:
            pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(_disk_path(key))
        # 오래된 것부터 정리. 거래가 늘거나 코드가 바뀌면 키가 달라져 쌓이기만 한다.
        files = sorted(FIT_CACHE_DIR.glob("*.pkl"), key=lambda p: p.stat().st_mtime)
        for old in files[:-FIT_CACHE_KEEP]:
            old.unlink(missing_ok=True)
    except Exception:
        log.warning("적합 디스크 캐시를 쓰지 못했습니다", exc_info=True)


def get_fit(db, months: int = 24, spec: str = hedonic.DEFAULT_SPEC) -> dict:
    """적합 결과(캐시). alpha DataFrame 을 포함하므로 API 직렬화 전에 걸러야 한다."""
    key = _cache_key(db, months, spec)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]

    # 프로세스가 다시 떠도 같은 적합을 두 번 계산하지 않는다.
    cached = _disk_load(key)
    if cached is not None:
        _cache[key] = cached
        _cache.move_to_end(key)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
        return cached

    # 적합은 별도 프로세스에서 돈다. 14초 동안 GIL 을 쥐고 있어서, 인프로세스로
    # 돌리면 그 사이 다른 요청이 전부 멈춘다(`fit_worker` 모듈 주석 참조).
    fit = fit_worker.run(months, spec, key)

    # 참값 오버레이는 **실제로 합성 데이터일 때만** 의미가 있다. seed_truth.json 은
    # 시드를 한 번이라도 돌렸으면 남아 있으므로, 파일 존재가 아니라 거래의 출처로
    # 판단한다. 실거래가에 시드 참값 곡선을 겹쳐 그리면 거짓말이 된다.
    seed_n = db.scalar(
        select(func.count()).select_from(Trade).where(Trade.source == "seed")
    ) or 0
    molit_n = db.scalar(
        select(func.count()).select_from(Trade).where(Trade.source == "molit")
    ) or 0
    truth = load_truth() if (seed_n > 0 and molit_n == 0) else None
    if truth:
        curve = fit["curves"]["walk_minutes"]
        curve["truth_pct"] = _truth_curve(truth, curve["x"], curve["reference_x"])
        fit["synthetic"] = True
        fit["truth"] = {
            "walk_semi_elast": truth["walk_semi_elast"],
            "gangnam_semi_elast": truth["gangnam_semi_elast"],
            "log_area_elast": truth["log_area_elast"],
            "monthly_drift_pct": truth["monthly_drift"] * 100,
            "note": "합성 데이터입니다. 점선은 시드가 심어둔 참값이며, "
                    "모델이 이를 되찾아오는지 비교할 수 있습니다.",
        }
    else:
        fit["synthetic"] = False

    # 어느 기간으로 적합했는지 결과에 박아 둔다. `peek_fit` 으로 집어 간 쪽이
    # '이 값은 최근 N개월 적합에서 나왔다' 고 화면에 밝힐 수 있어야 한다.
    fit["months"] = months
    _disk_store(key, fit)
    _cache[key] = fit
    _cache.move_to_end(key)
    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)  # 가장 오래 안 쓴 것부터 버린다
    return fit


# alpha 는 DataFrame, dong_effects 는 (단지,동) 튜플 키 dict 라 그대로는 직렬화되지 않는다.
_NON_JSON = ("alpha", "residuals", "dong_effects")


def peek_fit(
    db, months: int | None = None, spec: str = hedonic.DEFAULT_SPEC
) -> dict | None:
    """**이미 계산된** 적합만 돌려준다. 없으면 None — 새로 돌리지 않는다.

    가벼운 엔드포인트가 십수 초짜리 적합을 기다리게 만들면 안 되므로, 캐시에 있는
    것만 쓰고 없으면 그 정보를 빼고 응답한다.

    ## months 를 주면 그것부터 찾는다

    예전에는 인자 없이 **캐시의 가장 최근 것**을 그냥 돌려줬다. 동 프리미엄처럼
    '있으면 좋은' 보조 정보에만 쓸 때는 기간이 좀 달라도 상관없었다.

    그런데 지금은 여기서 나온 적합이 **요인 기준 적정가 전체**를 만든다. 그래서
    같은 매물을 같은 조건으로 조회해도 캐시에 마지막으로 들어간 것이 무엇이냐에 따라
    답이 달라졌다 — 실측으로 요인 적정가가 7.03억 ↔ 7.17억(2%)로 갈렸다. 시장 분석
    탭에서 기간을 바꾸고 순위표로 돌아오면 숫자가 변하는 셈이다.

    요청한 기간의 적합이 캐시에 있으면 그것을 쓴다. 없으면 종전처럼 가장 최근 것을
    주되, 호출한 쪽이 **무엇을 썼는지 화면에 밝힐 수 있도록** `fit["months"]` 를
    함께 읽어 가도록 한다. 기다리지 않는다는 성질은 그대로다.
    """
    if not _cache:
        return None
    if months is not None:
        for key, fit in _cache.items():
            if key[0] == months and key[1] == spec:
                return fit
    return next(reversed(_cache.values()), None)


def fit_status(db, months: int = 24, spec: str = hedonic.DEFAULT_SPEC) -> dict:
    """적합이 **이미 있는지**만 본다. 계산하지 않는다.

    화면이 "모델을 적합하는 중" 이라고 말할지 "불러오는 중" 이라고 말할지는 이 답에
    달렸다. 둘은 걸리는 시간이 한 자릿수 다르고(수십 초 vs 2초 안팎) 사용자가 할
    일도 다르다 — 앞은 기다려야 하고 뒤는 곧 끝난다.

    경과 시간으로 짐작할 수도 있지만 그건 이미 기다린 뒤에야 아는 것이다. 12ms 면
    물어볼 수 있는 것을 짐작할 이유가 없다.
    """
    key = _cache_key(db, months, spec)
    if key in _cache:
        source = "memory"
    elif not FIT_CACHE_OFF and _disk_path(key).exists():
        source = "disk"
    else:
        source = None
    return {"months": months, "spec": spec, "cached": source is not None,
            "source": source}


def fit_payload(fit: dict) -> dict:
    """API 응답 — DataFrame 과 내부 객체를 제외한 순수 JSON.

    ## 이름 목록만으로는 못 막는다

    적합 dict 는 캐시에 오래 살아 있고, 계산하는 쪽이 파생값을 여기에 붙인다.
    `fit_index` 가 붙이는 `_index` 가 그랬다. 이름 목록(`_NON_JSON`)에 없으니
    그대로 응답에 실렸고, 그 안의 `log_households`·`dong_walk_mean` 은 세대수나 동
    좌표가 없는 단지에서 NaN 이라 JSON 인코딩이 터졌다(500).

    고약한 점은 **두 번째 요청부터** 터진다는 것이다. 거리 모델을 처음 열 때는
    `_index` 가 아직 없어서 멀쩡하고, 단지 요인이나 순위가 같은 적합을 한 번 집어
    가면 그때 붙는다. 그래서 '두 번째로 불러올 때 500' 이라는 모양이 된다.

    이름을 하나 더 적는 것으로 끝낼 수도 있지만 다음에 또 붙으면 같은 일이 난다.
    그래서 **규칙**으로 바꾼다 — `_` 로 시작하는 키는 내부용이라 내보내지 않는다.
    """
    return {
        k: v for k, v in fit.items()
        if k not in _NON_JSON and not k.startswith("_")
    }


def _curve_at(curve: dict, w: float) -> float:
    """곡선을 도보 w분에서 선형보간 — 기준점 대비 %."""
    xs, ys = curve["x"], curve["fit_pct"]
    if w <= xs[0]:
        return ys[0]
    if w >= xs[-1]:
        return ys[-1]
    for i in range(1, len(xs)):
        if w <= xs[i]:
            t = (w - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]


def map_payload(db, fit: dict) -> dict:
    """지도 전용 경량 페이로드. /api/complexes 보다 가볍게 — 팬 할 때마다 불린다."""
    alpha = fit["alpha"]
    resid = {r["complex_id"]: r for r in fit["residuals"]}
    curve = fit["curves"]["walk_minutes"]

    stations = {s.id: s for s in db.execute(select(Station)).scalars().all()}
    complexes = {c.id: c for c in db.execute(select(Complex)).scalars().all()}

    # 한 단지에 여러 쌍이 있으면 tmap 이 하나라도 있으면 tmap 으로 본다.
    walk_sources: dict[int, str] = {}
    for cs in db.execute(select(ComplexStation)).scalars().all():
        if walk_sources.get(cs.complex_id) != "tmap":
            walk_sources[cs.complex_id] = cs.walk_source

    items = []
    lats, lngs = [], []
    for _, row in alpha.iterrows():
        cid = int(row["complex_id"])
        cx = complexes.get(cid)
        if cx is None or cx.lat is None:
            continue
        r = resid.get(cid, {})
        near = stations.get(cx.nearest_station_id)
        best = stations.get(cx.best_access_station_id)
        n = int(row["trade_count"])

        items.append(
            {
                "id": cid,
                "name": row["complex_name"],
                "lat": cx.lat,
                "lng": cx.lng,
                "umd_nm": cx.umd_nm,
                "sgg_cd": cx.sgg_cd,
                "sgg_name": cx.sgg_name,
                "build_year": cx.build_year,
                "trade_count": n,
                "market_count": (
                    int(row["market_count"]) if "market_count" in row else None
                ),
                "ppp": round(float(row["ppp_median"]), 1),
                "normalized_ppp": round(math.exp(float(row["alpha"])), 1),
                "predicted_ppp": (
                    round(math.exp(r["predicted_alpha"]), 1) if "predicted_alpha" in r else None
                ),
                "walk_min": round(float(row["walk_min"]), 1),
                "walk_distance_m": cx.walk_distance_m,
                "walk_source": walk_sources.get(cid),
                "station_id": cx.nearest_station_id,
                "station_name": near.name if near else cx.station_name,
                "station_line": near.line if near else cx.station_line,
                "best_station_id": cx.best_access_station_id,
                "best_station_name": best.name if best else None,
                "total_access_min": cx.total_access_min,
                "residual_pct": r.get("residual_pct"),
                "residual_shrunk_pct": r.get("residual_shrunk_pct"),
                "residual_z": r.get("residual_z"),
                # 부분잔차 — 도보거리 효과만 남기고 나머지(면적·층·연식·강남·구)를
                # 걷어낸 값. 이것이 있어야 산점도의 점과 적합 곡선을 같은 축에서
                # 비교할 수 있다. 원자료를 그냥 흩뿌리면 다른 요인들 때문에
                # 곡선과 전혀 맞지 않아 보인다.
                "partial_pct": (
                    round(
                        (
                            math.exp(
                                r["residual"]
                                + math.log1p(_curve_at(curve, float(row["walk_min"])) / 100.0)
                            )
                            - 1
                        )
                        * 100,
                        2,
                    )
                    if "residual" in r
                    else None
                ),
                # 기존 매물 진단 탭과 같은 신뢰도 어휘를 쓴다.
                "confidence": "높음" if n >= 10 else "보통" if n >= 5 else "낮음",
            }
        )
        lats.append(cx.lat)
        lngs.append(cx.lng)

    def span(vals: list[float], key: str) -> dict:
        xs = sorted(v for v in vals if v is not None)
        if not xs:
            return {}
        return {
            "min": round(xs[0], 1),
            "p50": round(xs[len(xs) // 2], 1),
            "max": round(xs[-1], 1),
            "key": key,
        }

    return {
        "count": len(items),
        "bounds": (
            {"sw": [min(lats), min(lngs)], "ne": [max(lats), max(lngs)]} if lats else None
        ),
        "metrics": {
            "normalized_ppp": {
                "label": "보정 평당가",
                "unit": "만원/평",
                "scale": "sequential",
                "note": "전용 84㎡ · 중층 · 최신월 기준으로 환산한 값",
                **span([i["normalized_ppp"] for i in items], "normalized_ppp"),
            },
            "ppp": {
                "label": "중앙 평당가",
                "unit": "만원/평",
                "scale": "sequential",
                "note": "보정하지 않은 실제 거래 중앙값",
                **span([i["ppp"] for i in items], "ppp"),
            },
            "residual_shrunk_pct": {
                "label": "모델 잔차",
                "unit": "%",
                "scale": "diverging",
                "center": 0,
                # 통제한 요인을 이름으로 늘어놓지 않는다 — 요인을 더할 때마다 문구가
                # 틀려진다. 실제로 브랜드·노선을 넣은 뒤에도 '브랜드가 여기 섞여 있다'
                # 고 말하고 있었다.
                "note": "모델에 든 요인으로 설명되지 않는 부분. 조망·재건축 기대처럼 "
                        "재지 않은 것이 여기 섞여 있다.",
                **span([i["residual_shrunk_pct"] for i in items], "residual_shrunk_pct"),
            },
        },
        "items": items,
    }


# 요인별 보정계수를 읽을 기준점. 전형적인 수원 아파트 한 채를 상정한다.
# 모든 %는 "이 기준 대비 얼마나 비싼가"로 읽힌다.
FACTOR_REF = {
    "area_m2": 84.0,
    "walk_min": 10.0,
    "gangnam_min": 55.0,
    "age": 15.0,
    "households": 800.0,
    # 단지 최고층. 15층이 기준인 이유: 중위가 18층인데, 15층은 '구축 중층 단지' 의
    # 전형이라 '거기서 몇 층 더 높으면 얼마' 로 읽기 쉽다.
    "top_floor": 15.0,
    # 밀도. 용적률 200% 는 3종 주거지역 아파트의 흔한 값이고, 세대당 대지 50㎡ 는 열다섯 평쯤이다.
    # 둘 다 중위 근처다.
    "far": 200.0,
    "land_hh": 50.0,
    # 예정 역(km). 이만큼 떨어지면 몫이 거의 0 이라 '예정 역이 없는 곳' 과 같다.
    "planned": planned.FAR_KM,
    # 주변 입지. 기준은 전부 **중위 근처의 읽기 쉬운 값**으로 잡았다.
    # (실측 중위: 초등 314m · 중등 506m · 학원 44개 · 유흥주점 0개)
    "elem_dist": 300.0,
    "mid_dist": 500.0,
    "academy": 50.0,
    # 유흥주점은 2,469곳 중 1,409곳이 0개다. 기준을 중위(0)로 두면 '없는 상태'가
    # 기준이 되어 '한 곳 생기면 몇 %' 로 읽힌다.
    "adult": 0.0,
}
_AREA_POINTS = [(39, "39㎡"), (49, "49㎡"), (59, "59㎡"), (74, "74㎡"),
                (84, "84㎡"), (101, "101㎡"), (114, "114㎡"), (135, "135㎡")]
_WALK_POINTS = [(2, "도보 2분"), (5, "도보 5분"), (10, "도보 10분"),
                (15, "도보 15분"), (20, "도보 20분"), (30, "도보 30분")]
_GANGNAM_POINTS = [(30, "30분"), (35, "35분"), (45, "45분"),
                   (55, "55분"), (60, "60분"), (65, "65분")]
_AGE_POINTS = [(1, "1년"), (5, "5년"), (10, "10년"), (15, "15년"),
               (20, "20년"), (30, "30년"), (40, "40년")]
_HH_POINTS = [(150, "150세대"), (300, "300세대"), (600, "600세대"),
              (800, "800세대"), (1200, "1200세대"), (2000, "2000세대"), (3000, "3000세대")]
# 브랜드 더미 이름 그대로 쓰면 '기타브랜드' 가 붙어 나온다. 화면에서는 띄운다.
_BRAND_LABEL = {"기타브랜드": "기타 브랜드"}

_TOPFLOOR_POINTS = [(5, "5층"), (10, "10층"), (15, "15층"), (20, "20층"),
                    (25, "25층"), (30, "30층"), (40, "40층")]
_FAR_POINTS = [(100, "100%"), (150, "150%"), (200, "200%"), (250, "250%"),
               (300, "300%"), (400, "400%"), (600, "600%")]
_LAND_POINTS = [(20, "20㎡"), (30, "30㎡"), (40, "40㎡"), (50, "50㎡"),
                (65, "65㎡"), (80, "80㎡"), (100, "100㎡")]
_PLANNED_POINTS = [(0.3, "300m"), (0.5, "500m"), (1, "1km"), (1.5, "1.5km"),
                   (2, "2km"), (3, "3km"), (5, "5km")]
_ELEM_POINTS = [(80, "80m"), (150, "150m"), (300, "300m"), (500, "500m"),
                (800, "800m"), (1200, "1200m"), (1500, "1500m+")]
_MID_POINTS = [(150, "150m"), (300, "300m"), (500, "500m"), (800, "800m"),
               (1200, "1200m"), (1500, "1500m+")]
_ACADEMY_POINTS = [(5, "5개"), (15, "15개"), (30, "30개"), (50, "50개"),
                   (80, "80개"), (150, "150개"), (300, "300개")]
# 비어 있을 수 있는 단지 요인 — (모델 열, FACTOR_REF 키, 이름, 결측 표시자).
_BLANKABLE = (
    ("log_households", "households", "세대수", "households_missing"),
    ("top_floor", "top_floor", "최고층", "top_floor_missing"),
    ("log_far", "far", "용적률", "log_far_missing"),
    ("log_land_hh", "land_hh", "세대당 대지", "log_land_hh_missing"),
    ("planned_near", "planned", "예정 역 거리", "planned_near_missing"),
    ("elem_dist", "elem_dist", "초등학교", "elem_dist_missing"),
    ("mid_dist", "mid_dist", "중학교", "mid_dist_missing"),
    ("academy", "academy", "학원", "academy_missing"),
    ("adult", "adult", "유흥주점", "adult_missing"),
)
# 로그로 넣은 요인. '1세대당'·'1%당' 은 뜻이 없어 2배당으로 읽는다.
_LOG_NAMES = {"households": "세대수", "far": "용적률", "land_hh": "세대당 대지"}
_ADULT_POINTS = [(0, "없음"), (2, "2곳"), (5, "5곳"), (10, "10곳"),
                 (25, "25곳"), (60, "60곳")]

# 연속 요인은 대표 지점(막대)뿐 아니라 **조밀한 곡선**으로도 보낸다.
# 막대만 보면 log·2차항·스플라인의 굽은 모양이 보이지 않는다.
#
# 아래는 **데이터가 없을 때의 대비책**이다. 실제 범위는 적합이 돌려준 관측 분포
# (`fit["var_range"]`, p1~p99)에서 가져온다. 범위를 코드에 박아 두면 대상 지역을
# 넓혔을 때 곡선이 어긋난다 — 수원만 볼 때 강남 소요시간은 30~65분이었지만 경기
# 남부로 넓히면 23~78분이라, 박아 둔 (28, 68)은 양쪽 끝을 잘라 먹는다.
_CURVE_RANGE = {
    "area": (30.0, 140.0),
    "walk": (1.0, 30.0),
    "gangnam": (28.0, 68.0),
    "age": (0.0, 45.0),
    "households": (100.0, 3500.0),
    "top_floor": (5.0, 40.0),
    "far": (100.0, 700.0),
    "land_hh": (15.0, 110.0),
    # 관측 범위로 덮지 않는다. 먼 단지는 수십 km 라 곡선이 거의 다 0 인 선이 된다.
    "planned": (0.2, 5.0),
    "elem_dist": (60.0, 1500.0),
    "mid_dist": (100.0, 1500.0),
    "academy": (0.0, 300.0),
    "adult": (0.0, 60.0),
}
# 요인 키 → 적합이 쓰는 분포 이름
_RANGE_VAR = {
    "area": "area_m2", "walk": "walk_min", "gangnam": "gangnam_min",
    "age": "age", "households": "households",
    "top_floor": "top_floor", "far": "far", "land_hh": "land_hh",
    "elem_dist": "elem_dist", "mid_dist": "mid_dist",
    "academy": "academy", "adult": "adult",
}
_CURVE_N = 120


def _ranges_from(fit: dict) -> dict[str, tuple[float, float]]:
    """관측 분포로 곡선 범위를 정한다. 없으면 기존 상수를 쓴다."""
    vr = fit.get("var_range") or {}
    out = dict(_CURVE_RANGE)
    for key, var in _RANGE_VAR.items():
        d = vr.get(var)
        if not d:
            continue
        lo, hi = float(d["lo"]), float(d["hi"])
        if hi > lo:
            out[key] = (lo, hi)
    return out


def _points_in(points, lo: float, hi: float, unit: str, vr: dict | None):
    """막대로 찍을 대표 지점. 관측 범위 밖은 빼고, 모자라면 분위수로 채운다.

    대표 지점을 코드에 박아 두면 두 방향으로 틀린다. 관측이 없는 지점(도보 2분짜리
    단지가 없는 지역)에 막대가 서고, 관측이 있는 구간(도보 40분)은 통째로 빠진다.
    """
    kept = [(x, lbl) for x, lbl in points if lo <= x <= hi]
    if vr:
        # 사분위와 양 끝을 더해 실제 분포를 덮는다.
        for q in ("lo", "q1", "median", "q3", "hi"):
            x = float(vr[q])
            if any(abs(x - px) < max(1.0, abs(x) * 0.04) for px, _ in kept):
                continue
            lbl = f"{x:,.0f}{unit}" if abs(x) >= 10 else f"{x:,.1f}{unit}"
            kept.append((round(x, 1), lbl))
    return sorted(kept, key=lambda p: p[0])


def _curve(key: str, fn) -> dict:
    """[lo, hi] 를 촘촘히 훑어 기준 대비 %를 만든다."""
    lo, hi = _CURVE_RANGE[key]
    step = (hi - lo) / (_CURVE_N - 1)
    xs = [lo + step * i for i in range(_CURVE_N)]
    return {
        "x": [round(x, 2) for x in xs],
        "pct": [_pct(fn(x)) for x in xs],
    }


def _pct(delta_log: float) -> float:
    return round((math.exp(delta_log) - 1) * 100, 2)


def _per_unit(label: str, delta_log: float, se_log: float | None = None) -> dict:
    """'단위 하나 움직이면 몇 %' 를 **이미 환산해서** 보낸다.

    계수를 날것으로 보내면 프론트가 단위를 알아야 한다. log(면적) 계수는
    탄력도라 exp(coef)-1 이 아무 의미가 없는데, 화면에서 그렇게 계산해
    '-33%' 라는 틀린 숫자가 나왔다. 단위를 아는 쪽에서 환산해 보내는 게 맞다.
    """
    out = {"label": label, "pct": round((math.exp(delta_log) - 1) * 100, 2)}
    if se_log is not None:
        out["se_pct"] = round(se_log * 100, 2)
    return out


def _eval_spline(coefs: list[float], knots, x: float) -> float:
    """적합된 스플라인을 한 점에서 평가한다. 매듭이 없으면 단순 선형."""
    if not knots:
        return coefs[0] * x
    basis = pricing.rcs_basis(x, knots)
    return sum(c * b for c, b in zip(coefs, basis))


def _factor(
    key: str, label: str, unit: str, x_label: str, ref_x: float,
    to_model_x, coefs, knots, lin: dict | None, points, note: str,
    per_unit: dict | None = None, span: tuple[float, float] | None = None,
) -> dict:
    """연속 요인 하나를 곡선·점·선형비교선·판정으로 조립한다.

    `to_model_x` 는 화면 x(㎡, 분, 세대수)를 모델이 쓰는 값(log 면적 등)으로
    바꾸는 함수다. 화면은 사람이 읽는 단위로, 평가는 모델 단위로 해야 한다.
    """
    ref_m = to_model_x(ref_x)
    base = _eval_spline(coefs, knots, ref_m)

    def at(x: float) -> float:
        return _eval_spline(coefs, knots, to_model_x(x)) - base

    # 범위는 호출자가 적합의 관측 분포에서 뽑아 넘긴다. 상수는 대비책일 뿐이다.
    lo, hi = span or _CURVE_RANGE[key]
    step = (hi - lo) / (_CURVE_N - 1)
    xs = [lo + step * i for i in range(_CURVE_N)]

    out = {
        "key": key, "label": label, "unit": unit,
        "x_label": x_label, "ref_x": ref_x,
        "reference": f"{ref_x:,.0f}{unit}".replace(".0", ""),
        "note": note,
        "levels": [{"band": lbl, "x": x, "premium_pct": _pct(at(x))} for x, lbl in points],
        "curve": {"x": [round(x, 2) for x in xs], "pct": [_pct(at(x)) for x in xs]},
    }
    if per_unit:
        out["per_unit"] = per_unit

    if lin:
        out["linearity"] = {
            "testable": lin.get("testable", False),
            "nonlinear": lin.get("nonlinear"),
            "verdict": lin.get("verdict"),
            "p": lin.get("p"),
            "note": lin.get("note"),
            # 요인 **전체**가 0 인지. 비선형 여부와 다른 축이고, 화면은 이쪽을
            # 먼저 읽어야 한다 — 효과가 없는 요인에 '선형' 배지를 달면
            # '직선으로 움직인다' 로 읽힌다.
            "joint_p": lin.get("joint_p"),
            "significant": lin.get("significant"),
            "joint_note": lin.get("joint_note"),
        }
        # 비선형항을 뺀 제약 모델의 직선. 곡선과 겹쳐 그려 굽은 정도를 보여 준다. 매듭이 없는
        # 요인은 처음부터 직선이라 같은 선을 두 번 그릴 뿐이다.
        lc = lin.get("linear_coef")
        if lc is not None and knots:
            lb = lc * ref_m
            out["linear_curve"] = {
                "x": out["curve"]["x"],
                "pct": [_pct(lc * to_model_x(x) - lb) for x in xs],
            }
    return out


# 단지 내 동 순위를 몇 개 구간으로 나눌지. 층 구간과 같은 눈금 수로 맞춘다.
_DONG_RANK_BANDS = (
    ("최고가 동", 1.00),
    ("상위 동", 0.75),
    ("중간 동", 0.50),
    ("하위 동", 0.25),
    ("최저가 동", 0.0),
)


def _dong_rank_levels(fit: dict) -> list[dict]:
    """동 프리미엄을 **단지 내 순위 구간**으로 묶는다.

    동 하나하나의 계수는 그 단지 안에서만 뜻이 있어서, 3,001개를 한 화면에 낼 수도
    없고 내 봐야 읽히지도 않는다. 대신 "같은 단지에서 상위 동이냐 하위 동이냐"로
    묶으면 층 구간과 같은 방식으로 읽힌다.

    동이 3개 미만인 단지는 뺀다 — 순위가 의미를 갖지 못한다.
    """
    effects = fit.get("dong_effects") or {}
    if not effects:
        return []

    by_complex: dict[int, list[dict]] = {}
    for (cid, _), v in effects.items():
        by_complex.setdefault(int(cid), []).append(v)

    buckets: dict[str, list[float]] = {name: [] for name, _ in _DONG_RANK_BANDS}
    n_complexes = 0
    for items in by_complex.values():
        if len(items) < 3:
            continue
        n_complexes += 1
        ranked = sorted(items, key=lambda v: v["coef"])
        last = len(ranked) - 1
        for i, v in enumerate(ranked):
            q = i / last if last else 0.5
            if i == last:
                name = "최고가 동"
            elif i == 0:
                name = "최저가 동"
            elif q >= 0.66:
                name = "상위 동"
            elif q >= 0.33:
                name = "중간 동"
            else:
                name = "하위 동"
            buckets[name].append(v["coef"])

    if n_complexes < 5:
        return []

    levels = []
    for name, _ in _DONG_RANK_BANDS:
        vals = buckets[name]
        if not vals:
            continue
        mean = sum(vals) / len(vals)
        levels.append({
            "band": name,
            "premium_pct": _pct(mean),
            "n": len(vals),
        })
    return levels


def factor_payload(fit: dict) -> dict:
    """모델 계수를 '기준 대비 %'로 환산한 요인별 보정계수.

    함수 형태를 되도록 미리 정하지 않는다. 연속 요인은 제한 3차 스플라인으로
    유연하게 적합한 뒤 **비선형항이 유의한지 검정**해서, 선형인지 아닌지를
    데이터가 답하게 한다(`hedonic.LINEAR_VARS` 와 매듭이 겹치는 요인만 직선이다). 실제로 수원 데이터에서는 미리 정했던 형태가
    절반쯤 틀렸다 — 도보거리는 직선이었고 강남 접근성은 직선이 아니었다.
    """
    terms = {t["name"]: t for t in fit["terms"]}
    spans = _ranges_from(fit)
    vranges = fit.get("var_range") or {}
    knots = fit.get("knots") or {}
    sterms = fit.get("spline_terms") or {}
    lin = fit.get("linearity") or {}
    out: list[dict] = []

    def coefs_of(var: str) -> list[float] | None:
        names = sterms.get(var)
        if not names:
            return None
        got = [terms[n]["coef"] for n in names if n in terms]
        return got if len(got) == len(names) else None

    # 1) 층 — 범주형
    floors = [
        {"band": f["band"], "premium_pct": f["premium_pct"], "ci_pct": f.get("ci_pct")}
        for f in fit["stage1"]["floor_terms"]
    ]
    if floors:
        out.append({
            "key": "floor", "label": "층", "unit": "", "reference": "중층",
            "note": "단지·평형·시점 효과를 제거한 순수 층 효과.",
            "levels": floors,
        })

    # 1-2) 거래 유형 — Stage 1 범주형. 층 바로 다음에 둔다(둘 다 거래 속성이다).
    #
    # 이 카드는 '어떤 집을 사느냐' 가 아니라 **'어떤 숫자를 믿을 수 있느냐'** 를
    # 말한다. 직거래는 증여성 거래가 섞여 시세보다 싸게 신고되므로, 그 거래 하나를
    # 보고 '이 단지가 싸졌다' 고 읽으면 안 된다.
    dt = fit["stage1"].get("deal_type")
    if dt:
        out.append({
            "key": "deal_type", "label": "거래 유형", "unit": "",
            "reference": "중개거래",
            "note": (
                f"전체 거래의 {dt['share_pct']}%({dt['n_direct']:,}건)가 직거래입니다. "
                "같은 단지·같은 평형 안에서도 싸게 신고되는데, 증여성 거래나 친족 간 "
                "이전이 섞여 있기 때문입니다. 모델은 이 할인을 걷어낸 뒤 단지 시세를 "
                "세우므로, 직거래가 많은 단지가 그 때문에 저평가로 보이지 않습니다. "
                "거래를 버리지는 않습니다 — 층·면적·시점 정보는 그대로 씁니다."
            ),
            "levels": [
                {"band": "중개거래 (기준)", "premium_pct": 0.0},
                {"band": "직거래", "premium_pct": dt["pct"],
                 "ci_pct": dt["ci_pct"], "p": dt["p"]},
            ],
        })

    # 2) 전용면적 — Stage 1. 매듭이 log 공간에 있으므로 x 를 log 로 바꿔 평가한다.
    al = fit["stage1"].get("area_linearity")
    if al and al.get("coefs"):
        ref = FACTOR_REF["area_m2"]
        lo, hi = spans["area"]
        out.append(_factor(
            "area", "전용면적", "㎡", "전용면적(㎡)", ref,
            lambda a: math.log(a / ref), al["coefs"], al.get("knots"), al,
            _points_in(_AREA_POINTS, lo, hi, "㎡", vranges.get("area_m2")),
            "평당가 기준이므로 '면적이 클수록 비싸다'가 아니라 "
            "'작을수록 평당 단가가 높다'로 읽어야 한다.",
            span=(lo, hi),
        ))

    # 3~6) Stage 2 연속 요인
    plan = [
        ("walk", "walk_min", "역까지 도보거리", "분", "역까지 도보(분)",
         FACTOR_REF["walk_min"], _WALK_POINTS,
         "구간으로 자르지 않고 연속 추정한 값.", lambda x: x),
        ("gangnam", "gangnam_min", "강남까지 전철", "분", "강남까지 전철(분)",
         FACTOR_REF["gangnam_min"], _GANGNAM_POINTS,
         "최적 접근역 기준. 노선 FE 를 함께 넣었으므로 '노선으로 설명되지 않는 "
         "이동시간 효과'로 읽어야 한다.", lambda x: x),
        ("age", "age", "연식", "년", "연식(년)",
         FACTOR_REF["age"], _AGE_POINTS,
         "노후 단지의 재건축 기대가 섞여 단순 감소가 아닐 수 있다.", lambda x: x),
        ("households", "log_households", "단지 규모(세대수)", "세대", "세대수",
         FACTOR_REF["households"], _HH_POINTS,
         "커뮤니티 시설·관리비 규모의 경제·거래 유동성이 함께 들어온다.",
         lambda n: math.log(n)),
        ("top_floor", "top_floor", "단지 최고층", "층", "단지 최고층",
         FACTOR_REF["top_floor"], _TOPFLOOR_POINTS,
         "그 집이 몇 층인지가 아니라 단지가 몇 층짜리인지다. 위 '층' 카드와는 "
         "다른 것으로, 조망·시공 시기가 함께 들어온다. 세대수와도 겹치지 "
         "않는다 — 1,000세대가 10동 10층일 수도 2동 30층일 수도 있다.",
         lambda x: x),
        ("far", "log_far", "용적률", "%", "용적률(%)",
         FACTOR_REF["far"], _FAR_POINTS,
         "대지면적 대비 지상 연면적의 비율로, 건축물대장에서 읽는다. 높을수록 같은 땅에 많이 "
         "지은 것이다. 낮은 밀도의 쾌적함과 넓은 대지 지분, 고밀 주상복합이라는 유형이 함께 "
         "들어오고 어느 쪽인지는 가르지 못한다. 로그를 직선으로 넣어 모양은 정해 둔 것이다. "
         "대장이 없거나 대지면적 칸이 빈 단지는 결측 표시자가 받는다.", lambda x: math.log(x)),
        ("land_hh", "log_land_hh", "세대당 대지", "㎡", "세대당 대지면적(㎡)",
         FACTOR_REF["land_hh"], _LAND_POINTS,
         "단지의 대지면적을 세대수로 나눈 값이다. 집마다의 등기 대지지분이 아니라 단지 평균이다. "
         "같은 용적률이면 큰 평형이 많은 단지일수록 넓다. 상가·업무 동과 한 대지를 쓰는 단지는 그 "
         "땅까지 세어 넓게 나온다. 로그를 직선으로 넣어 모양은 정해 둔 것이다.", lambda x: math.log(x)),
        ("planned", "planned_near", "예정 역까지", "km", "가장 가까운 예정 역까지(km)",
         FACTOR_REF["planned"], _PLANNED_POINTS,
         f"공사 중이거나 승인된 새 역({'·'.join(dict.fromkeys(p[0] for p in planned.PLANNED))}의 {len(planned.PLANNED)}곳)"
         "까지의 직선거리다. 이미 있는 역에 노선만 더 들어오는 곳은 세지 않는다. "
         "멀수록 일정한 비율로 줄어드는 모양은 정해 둔 것이다. 개통 기대가 미리 얹힌 몫인지, 큰길과 상권이 "
         "모인 자리라 원래 비싼 것인지는 가르지 못한다. 개통하면 오른다는 뜻으로 읽으면 안 된다.",
         planned.nearness),
        ("elem_dist", "elem_dist", "초등학교까지", "m", "가장 가까운 초등학교(m)",
         FACTOR_REF["elem_dist"], _ELEM_POINTS,
         "직선거리다. 길을 건너는지는 보지 않는다 — '초품아' 라고 부르는 것의 핵심은 "
         "큰길을 안 건너는 것인데, 그건 도로 데이터가 있어야 잰다. 반경 1.5km 안에 "
         "없으면 1500m 로 본다.", lambda x: x),
        ("mid_dist", "mid_dist", "중학교까지", "m", "가장 가까운 중학교(m)",
         FACTOR_REF["mid_dist"], _MID_POINTS,
         "중학교는 배정 단위가 넓어 거리보다 학군이 중요하지만, 통학구역 자료 없이 "
         "잴 수 있는 것은 거리까지다.", lambda x: x),
        ("academy", "academy", "학원 수", "개", "학원·교습소(500m)",
         FACTOR_REF["academy"], _ACADEMY_POINTS,
         "소상공인 상가정보의 '교육' 업종이다. 학원가가 가까우면 비싸다는 것인데, "
         "학원이 비싼 동네를 따라가는 면도 있어 인과로 읽으면 안 된다. 법정동 "
         "고정효과를 넣어도 남는 값이다.", lambda x: x),
        ("adult", "adult", "유흥주점", "곳", "유흥주점·무도유흥(500m)",
         FACTOR_REF["adult"], _ADULT_POINTS,
         "식품위생법상 '일반유흥주점·무도유흥주점' 이다. 요리주점·생맥주 같은 "
         "일반 술집은 여기 안 들어간다. 섞으면 생활 상권과 유흥가를 못 가른다. "
         "0곳인 단지가 많아 분위 매듭이 겹치므로 직선으로만 들어간다.", lambda x: x),
    ]
    for key, var, label, unit, xlab, ref, points, note, fx in plan:
        cs = coefs_of(var)
        if cs is None:
            continue
        pu = None
        t = lin.get(var, {})
        # 매듭이 없어 **직선으로만** 들어간 요인은 비선형 검정 자체가 없다(검정할
        # 비선형항이 없으니). 그러면 `linear_coef` 도 없어서 '1곳당 몇 %' 가
        # 사라진다 — 유흥주점이 그랬다(2,469곳 중 1,409곳이 0곳이라 분위 매듭이
        # 전부 0 에 겹쳐 없어진다). 그 경우 **계수가 곧 선형계수**이므로 그대로 쓴다.
        if t.get("linear_coef") is None and len(cs) == 1:
            head = terms.get(sterms[var][0])
            if head:
                t = {**t, "linear_coef": head["coef"], "linear_se": head.get("se")}
        if key == "planned":  # '1km 당' 은 가까운 곳과 먼 곳에서 다르다
            pu = _per_unit(planned.CONTRAST_LABEL, cs[0] * planned.CONTRAST,
                           (t.get("linear_se") or 0) * planned.CONTRAST or None)
        elif t.get("linear_coef") is not None:
            # '1m 당 -0.014%' 는 읽을 수 없다. 거리는 100m, 로그로 넣은 요인은 2배로 읽는다.
            mult, label_ = (
                (math.log(2), f"{_LOG_NAMES[key]} 2배당") if key in _LOG_NAMES
                else (100.0, "100m당") if unit == "m"
                else (1.0, f"1{unit}당")
            )
            pu = _per_unit(
                label_,
                t["linear_coef"] * mult,
                (t.get("linear_se") or 0) * mult or None,
            )
        lo, hi = spans[key]
        out.append(_factor(
            key, label, unit, xlab, ref, fx, cs, knots.get(var), t,
            _points_in(points, lo, hi, unit, vranges.get(_RANGE_VAR.get(key))),
            note, pu, span=(lo, hi),
        ))

    # 동 위치 카드는 **뺐다.**
    #
    # 이 표본에서는 검출되지 않는다(τ=0.0%, 검출 한계 약 1.2%). 단지 안에서만 비교하면
    # 2.5% 가 나오지만 그건 평형 교란이었다 — 40㎡가 두 동에만 있는 단지에서는 면적
    # 곡선의 오차가 그 동들의 '동 효과' 로 둔갑한다. 평형을 통제하면 사라진다.
    #
    # 그래서 카드가 늘 "검출되지 않았습니다" 만 적고 있었다. 한 번 읽으면 그만인 말이
    # 요인 격자에서 자리를 계속 차지한다. 동이 가격에 미치는 영향 중 이 표본에서 잡히는
    # 경로는 **역까지 도보거리**뿐이고, 그건 그 카드에 이미 있다.
    #
    # 쟀던 값은 `fit["dong_premium"]` 에 그대로 남아 있다 — 지역이나 기간이 바뀌어
    # 검출되기 시작하면 다시 꺼내 쓸 수 있다. 지우는 것은 화면이지 측정이 아니다.

    # 8) 브랜드 — 범주형
    #
    # 기준이 '브랜드 없음' 이라 계수가 '브랜드가 붙으면 몇 %' 로 바로 읽힌다.
    brand_terms = [(n, t) for n, t in terms.items() if n.startswith("brand_")]
    if brand_terms:
        levels = [{"band": "브랜드 없음 (기준)", "premium_pct": 0.0}]
        levels += [
            {"band": _BRAND_LABEL.get(n[6:], n[6:]), "premium_pct": _pct(t["coef"]),
             "p": t["p"]}
            for n, t in sorted(brand_terms, key=lambda kv: kv[1]["coef"])
        ]
        out.append({
            "key": "brand", "label": "브랜드", "unit": "", "reference": "브랜드 없음",
            "note": "다른 요인을 모두 통제한 뒤 남는 "
                    "브랜드 프리미엄입니다. 시공 품질만이 아니라 '그 브랜드를 "
                    "올릴 만한 입지' 가 섞여 있을 수 있어, 순수한 브랜드값보다는 "
                    "위쪽으로 치우친 값으로 읽어야 합니다. "
                    f"표본이 {hedonic._BRAND_MIN}곳 미만인 브랜드는 '기타 브랜드' 로 "
                    "묶었습니다.",
            "levels": levels,
        })

    # 9) 노선 — 범주형
    line_terms = [(n, t) for n, t in terms.items() if n.startswith("line_")]
    if line_terms:
        present = {n[5:] for n, _ in line_terms}
        base_line = next(
            (ln for ln in ("1호선", "수인분당선", "신분당선") if ln not in present), "기준 노선"
        )
        levels = [{"band": f"{base_line} (기준)", "premium_pct": 0.0}]
        levels += [
            {"band": n[5:], "premium_pct": _pct(t["coef"]), "p": t["p"]}
            for n, t in sorted(line_terms, key=lambda kv: kv[1]["coef"])
        ]
        out.append({
            "key": "line", "label": "지하철 노선", "unit": "", "reference": base_line,
            "note": "강남 소요시간을 이미 통제한 뒤 남는 노선 프리미엄입니다. "
                    "이동시간만으로 설명되지 않는 부분 — 노선이 지나는 지역의 "
                    "개발 수준·상권이 여기 섞여 있습니다.",
            "levels": levels,
        })

    return {
        "spec": fit["spec"],
        "spec_label": fit["spec_label"],
        "n_obs": fit["n_obs"],
        "n_complexes": fit["n_complexes"],
        "reference": (
            f"전용 {FACTOR_REF['area_m2']:.0f}㎡ · 중층 · 최신월 · "
            f"도보 {FACTOR_REF['walk_min']:.0f}분 · 강남 {FACTOR_REF['gangnam_min']:.0f}분 · "
            f"연식 {FACTOR_REF['age']:.0f}년 · {FACTOR_REF['households']:.0f}세대 · "
            f"최고 {FACTOR_REF['top_floor']:.0f}층 · "
            f"용적률 {FACTOR_REF['far']:.0f}% · 세대당 대지 {FACTOR_REF['land_hh']:.0f}㎡ · 브랜드 없음 · "
            f"예정 역 {FACTOR_REF['planned']:.0f}km · "
            f"초등 {FACTOR_REF['elem_dist']:.0f}m · 중등 {FACTOR_REF['mid_dist']:.0f}m · "
            f"학원 {FACTOR_REF['academy']:.0f}개 · 유흥주점 없음"
        ),
        "note": (
            "각 요인을 기준값에서 움직였을 때 전용 평당가가 몇 % 달라지는지입니다. "
            "다른 요인은 모두 고정한 순효과입니다. '선형'·'비선형' 이 붙은 요인은 형태를 미리 "
            "정하지 않고 스플라인으로 적합한 뒤 직선인지 아닌지를 검정했습니다."
        ),
        "factors": out,
    }


def fit_index(fit: dict) -> dict:
    """적합에서 **매번 다시 만들던 조회표**를 한 번만 만들어 들고 있는다.

    ## 왜

    `model_price` 는 매물 하나를 평가할 때마다 단지 전체를 훑어 조회표를 만들었다.

        rows = {int(r["complex_id"]): r for _, r in fit["alpha"].iterrows()}

    단지 하나를 꺼내려고 2,018곳을 도는 셈인데, `iterrows()` 는 행마다 Series 를
    새로 만들기까지 한다. 매물 56건을 평가하면 113,008번이 돌고, 프로파일에서
    순위 계산 16.7초 중 **12.8초**가 여기였다. 수원만 볼 때(497곳)는 4분의 1
    규모라 눈에 띄지 않았는데, 대상을 넓히자 드러났다.

    조회표는 적합이 바뀌지 않는 한 그대로다. 그래서 적합 dict 에 매달아 둔다 —
    적합 캐시(`_cache`)가 살아 있는 동안 같이 산다.

    `to_dict("records")` 로 만든 평범한 dict 를 돌려준다. 읽는 쪽은 `row["alpha"]`,
    `"dong_walk_mean" in row`, NaN 자기비교를 쓰는데 전부 dict 에서도 같게 동작한다.
    """
    idx = fit.get("_index")
    if idx is None:
        alpha = fit["alpha"]
        idx = {
            "alpha_rows": {
                int(r["complex_id"]): r for r in alpha.to_dict("records")
            },
            "resid": {r["complex_id"]: r for r in fit["residuals"]},
            "terms": {t["name"]: t for t in fit["terms"]},
            "floors": {
                f["band"]: f["coef"] for f in fit["stage1"]["floor_terms"]
            },
        }
        fit["_index"] = idx
    return idx


def model_price(db, fit: dict, side: dict) -> dict | None:
    """매물 하나의 **모델 기준 적정가**. 실거래 비교와는 다른 질문에 답한다.

    실거래 기준(`analysis.estimate_fair_price`)은 "그 단지 같은 평형이 얼마에 팔리나"를
    묻는다. 표본이 그 단지 안에 있으므로 학군·브랜드·재건축 기대가 전부 값에 포함된
    상태다. 재건축 기대가 잔뜩 낀 단지라도 "시세대로면 적정" 이 나온다.

    여기서는 **측정 가능한 요인만으로** 값을 다시 세운다.

    - **요인 기준**: Stage 2 가 단지 요인으로 예측한 단지 수준(predicted α̂)에서 출발.
      그 단지의 관측되지 않은 프리미엄은 빼고, 펀더멘털만으로 얼마여야 하는지를 낸다.
    - **시장 기준**: 실제 관측된 단지 수준(α̂_c)에서 출발. 단지 프리미엄을 인정한다.

    둘 다 α 는 `전용 84㎡ · 중층 · 최신월` 기준이므로, 여기에 이 매물의 면적·층·
    동 도보편차를 더해 해당 유닛으로 옮긴다.

    두 값의 차이가 곧 **단지 프리미엄**이다. 갈리는 것 자체가 정보다 — 요인 대비
    비싸지만 시세 대비 적정이면, 그 단지에 값이 붙어 있다는 뜻이다.
    """
    idx = fit_index(fit)
    cid = int(side["complex_id"])
    row = idx["alpha_rows"].get(cid)
    if row is None:
        return None

    resid = idx["resid"]
    terms = idx["terms"]
    knots = fit.get("knots") or {}
    sterms = fit.get("spline_terms") or {}
    floors = idx["floors"]
    area_lin = fit["stage1"].get("area_linearity") or {}

    cx = db.get(Complex, cid)
    area = float(side["exclusive_area"])
    floor = side.get("floor")
    band = pricing.floor_band(floor, cx.max_floor if cx else None)

    # α 기준점(전용 84㎡·중층)에서 이 유닛까지의 조정
    adj = 0.0
    parts = []
    if area_lin.get("coefs"):
        a = _eval_spline(
            area_lin["coefs"], area_lin.get("knots"),
            math.log(area / FACTOR_REF["area_m2"]),
        )
        adj += a
        parts.append({"key": "area", "label": f"전용 {area:g}㎡", "pct": _pct(a)})
    fb = floors.get(band, 0.0)
    adj += fb
    parts.append({"key": "floor", "label": f"{band}", "pct": _pct(fb)})

    dong, dong_walk = _dong_walk(db, cid, side.get("dong"))
    within = (fit.get("stage1") or {}).get("within_walk") or {}
    w_coef = float(within.get("coef") or 0.0)
    dmean = (
        float(row["dong_walk_mean"])
        if "dong_walk_mean" in row and row["dong_walk_mean"] == row["dong_walk_mean"]
        else None
    )
    if dong_walk is not None and dmean is not None and w_coef:
        dv = w_coef * (dong_walk - dmean)
        adj += dv
        parts.append({
            "key": "dong_walk",
            "label": f"{dong}동 도보 {dong_walk:.1f}분 (단지 평균 {dmean:.1f}분)",
            "pct": _pct(dv),
        })

    pred = resid.get(cid, {}).get("predicted_alpha")
    if pred is None:
        return None
    pyeong = pricing.to_pyeong(area)
    factor_ppp = math.exp(float(pred) + adj)
    market_ppp = math.exp(float(row["alpha"]) + adj)

    # 단지 수준을 만든 요인들 — 기준 단지 대비 기여. 시장 분석 탭과 같은 축이다.
    def spline_val(var: str, x: float) -> float:
        names = sterms.get(var)
        if not names:
            return 0.0
        cs = [terms[n]["coef"] for n in names if n in terms]
        if len(cs) != len(names):
            return 0.0
        return _eval_spline(cs, knots.get(var), x)

    complex_parts = []
    for key, var, label, unit, fmt_ in (
        ("walk", "walk_min", "역까지 도보", "분", "{:.1f}"),
        ("gangnam", "gangnam_min", "강남까지 전철", "분", "{:.0f}"),
        ("age", "age", "연식", "년", "{:.0f}"),
    ):
        v = float(row[var])
        d = spline_val(var, v) - spline_val(var, FACTOR_REF[var if var != "walk_min" else "walk_min"])
        complex_parts.append({
            "key": key, "label": label,
            "value": fmt_.format(v) + unit,
            "pct": _pct(d),
        })
    lh = row["log_households"]
    if lh == lh:
        d = spline_val("log_households", float(lh)) - spline_val(
            "log_households", math.log(FACTOR_REF["households"])
        )
        complex_parts.append({
            "key": "households", "label": "세대수",
            "value": f"{cx.household_count:,}세대" if cx and cx.household_count else "—",
            "pct": _pct(d),
        })
    tf = row["top_floor"] if "top_floor" in row else float("nan")
    if tf == tf:
        d = spline_val("top_floor", float(tf)) - spline_val(
            "top_floor", FACTOR_REF["top_floor"]
        )
        complex_parts.append({
            "key": "top_floor", "label": "단지 최고층",
            "value": f"{float(tf):.0f}층", "pct": _pct(d),
        })
    # 밀도. 대장이 없는 단지는 아래 '자료 없음' 줄이 받는다.
    for key, var, label, fmt_ in (
        ("far", "log_far", "용적률", "{:.0f}%"),
        ("land_hh", "log_land_hh", "세대당 대지", "{:.0f}㎡"),
    ):
        v = row.get(var)
        if v is None or v != v:
            continue
        d = spline_val(var, float(v)) - spline_val(var, math.log(FACTOR_REF[key]))
        complex_parts.append({
            "key": key, "label": label,
            "value": fmt_.format(math.exp(float(v))), "pct": _pct(d),
        })
    near = row.get("planned_near")
    if near is not None and near == near and "planned_near" in sterms:
        d = spline_val("planned_near", float(near)) - spline_val("planned_near", planned.nearness(FACTOR_REF["planned"]))
        km = planned.km_of(float(near))
        complex_parts.append({
            "key": "planned", "label": "예정 역까지",
            "value": f"{km:.1f}km" if km < 10 else "10km 넘음", "pct": _pct(d),
        })
    for key, label, fmt_ in (
        ("elem_dist", "초등학교까지", "{:.0f}m"),
        ("mid_dist", "중학교까지", "{:.0f}m"),
        ("academy", "학원 수(500m)", "{:.0f}개"),
        ("adult", "유흥주점(500m)", "{:.0f}곳"),
    ):
        if key not in row:
            continue
        v = row[key]
        if v != v:  # NaN — 입지를 아직 안 받은 단지
            continue
        d = spline_val(key, float(v)) - spline_val(key, FACTOR_REF[key])
        complex_parts.append({
            "key": key, "label": label,
            "value": fmt_.format(float(v)), "pct": _pct(d),
        })

    # 자료가 없는 요인. 적합에는 '중앙값 + 결측 표시자' 로 들어가 요인 기준 시세를 움직인다. 줄이
    # 없으면 그 몫(대장이 없는 단지에서 몇 %)이 까닭 없이 섞이고, 줄을 다 더해도 값이 안 맞는다.
    blank, d = [], 0.0
    for var, key, label, flag in _BLANKABLE:
        if var not in sterms or var not in row or row[var] == row[var]:
            continue
        ref = FACTOR_REF[key]
        mid = float(fit["alpha"][var].astype(float).median())
        at_ref = (math.log(ref) if var.startswith("log_") else planned.nearness(ref) if key == "planned" else ref)
        d += spline_val(var, mid) - spline_val(var, at_ref)
        d += (terms.get(flag) or {}).get("coef", 0.0)
        blank.append(label)
    if blank:
        complex_parts.append({
            "key": "blank", "label": "자료 없음", "value": "·".join(blank), "pct": _pct(d),
        })

    bname, bcoef = _brand_term(terms, row["complex_name"])
    if bcoef:
        complex_parts.append({
            "key": "brand", "label": "브랜드",
            "value": bname, "pct": _pct(bcoef),
        })
    lt = terms.get(f"line_{row['line']}")
    if lt:
        complex_parts.append({
            "key": "line", "label": "지하철 노선",
            "value": str(row["line"]), "pct": _pct(lt["coef"]),
        })

    return {
        "spec": fit["spec"],
        "factor_ppp": round(factor_ppp, 1),
        "factor_price": round(factor_ppp * pyeong),
        "market_ppp": round(market_ppp, 1),
        "market_price": round(market_ppp * pyeong),
        # 요인으로 설명되지 않고 그 단지에 붙어 있는 값. 축소(shrinkage)한 잔차다.
        "complex_premium_pct": resid.get(cid, {}).get("residual_shrunk_pct"),
        # 이 단지의 시세가 **몇 건의 중개거래에 얹혀 있는지**. 직거래는 Stage 1 에서
        # 할인을 걷어내지만 단지 수준을 관측해 주지는 않으므로, 둘을 갈라서 보인다.
        "trade_count": int(row["trade_count"]) if "trade_count" in row else None,
        "market_count": (
            int(row["market_count"]) if "market_count" in row else None
        ),
        "unit_parts": parts,
        "complex_parts": complex_parts,
        "reference": fit["stage1"].get("reference"),
        "note": (
            "요인 기준은 모델에 든 요인만으로 세운 값입니다. "
            "재건축 기대처럼 측정하지 않은 것은 빠져 있습니다. "
            "시장 기준은 그 단지가 실제로 거래되는 수준에서 출발합니다. "
            "둘의 차이가 그 단지에 붙어 있는 프리미엄입니다."
        ),
    }


def _brand_term(terms: dict, name: str | None) -> tuple[str, float]:
    """단지명에서 브랜드를 뽑고 **실제로 모델에 들어간 더미**의 계수를 돌려준다.

    표본이 얇은 브랜드는 적합 쪽에서 '기타브랜드' 로 묶인다(`_BRAND_MIN`). 그래서
    `brand_칸타빌` 을 찾아 없으면 0 을 돌려주면 안 된다 — 그 단지는 브랜드가 없는
    것이 아니라 묶인 것이고, 0 으로 두면 그 몫이 비교 탭에서 '설명되지 않는 격차'
    로 조용히 넘어간다. 없을 때는 '기타브랜드' 를 한 번 더 찾는다.
    """
    b = hedonic.brand_of(name)
    if not b:
        return "없음", 0.0
    t = terms.get(f"brand_{b}")
    if t:
        return b, t["coef"]
    t = terms.get("brand_기타브랜드")
    if t:
        return f"{b} (기타 브랜드)", t["coef"]
    return b, 0.0


def _dong_walk(db, complex_id: int, dong: str | None) -> tuple[str | None, float | None]:
    """그 동의 도보시간(분). 동을 모르거나 좌표를 못 잡았으면 (None, None).

    `129동` 처럼 접미사가 붙어 와도 받는다. 테이블에는 `129` 로 들어 있다.
    """
    if not dong:
        return None, None
    key = str(dong).strip().removesuffix("동").strip()
    if not key:
        return None, None
    row = db.execute(
        select(ComplexDong).where(
            ComplexDong.complex_id == complex_id, ComplexDong.dong == key
        )
    ).scalar_one_or_none()
    if row is None or row.walk_seconds is None:
        return key, None
    return key, pricing.walk_minutes_from_seconds(row.walk_seconds)


GROUP_BY = {
    "sgg": "자치구",
    "umd": "법정동",
    "line": "지하철 노선",
    "station": "역 생활권",
    "line_umd": "생활권 (법정동 × 노선)",
}


def group_payload(db, fit: dict, by: str = "line") -> dict:
    """그룹별 보정 평당가와 모델 잔차.

    비교에 쓰는 값은 원자료 평당가가 아니라 **α̂_c**(전용 84㎡·중층·최신월 환산)다.
    면적·층·시점 구성이 이미 제거돼 있어 그룹 간 비교가 성립한다. 원자료 중앙값으로
    비교하면 '그 그룹에 큰 평형이 많아서' 비싼 것과 '실제로 비싼' 것이 뒤섞인다.

    잔차 중앙값이 핵심이다. 도보거리·연식·면적·층·구를 전부 통제한 뒤에도 그 그룹이
    평균보다 높다면, 그건 모델에 없는 무언가(노선 가치, 신도시 계획, 학군)가 있다는 뜻이다.

    ## 왜 line_umd 가 필요한가
    같은 법정동에 서로 다른 노선이 걸치는 경우가 있다. 수원 원천동이 그렇다 —
    신분당선 쪽 단지와 수인분당선 쪽 단지의 보정 평당가가 2배 차이난다.
    구 FE 는 물론 법정동 FE 로도 이 차이를 구분할 수 없어서, 노선을 함께 묶는다.
    """
    alpha = fit["alpha"]
    resid = {r["complex_id"]: r for r in fit["residuals"]}
    stations = {s.id: s for s in db.execute(select(Station)).scalars().all()}
    complexes = {c.id: c for c in db.execute(select(Complex)).scalars().all()}

    def key_of(cx, st):
        if by == "sgg":
            return cx.sgg_name or "?"
        if by == "umd":
            return f"{cx.sgg_name} {cx.umd_nm}".strip()
        if by == "line":
            return st.line if st else "정보없음"
        if by == "station":
            return f"{st.name}({st.line})" if st else "정보없음"
        return f"{cx.umd_nm} · {st.line}" if st else f"{cx.umd_nm} · 정보없음"

    groups: dict[str, list] = {}
    for _, row in alpha.iterrows():
        cid = int(row["complex_id"])
        cx = complexes.get(cid)
        if cx is None:
            continue
        st = stations.get(cx.nearest_station_id)
        groups.setdefault(key_of(cx, st), []).append((row, cx, st, resid.get(cid, {})))

    def med(vals):
        xs = sorted(v for v in vals if v is not None)
        return xs[len(xs) // 2] if xs else None

    def q(vals, p):
        xs = sorted(v for v in vals if v is not None)
        return xs[int(p * (len(xs) - 1))] if xs else None

    items = []
    for name, members in groups.items():
        ppps = [math.exp(float(r["alpha"])) for r, _, _, _ in members]
        items.append(
            {
                "group": name,
                "complex_count": len(members),
                "trade_count": int(sum(int(r["trade_count"]) for r, _, _, _ in members)),
                "normalized_ppp": round(med(ppps) or 0, 1),
                "p25": round(q(ppps, 0.25) or 0, 1),
                "p75": round(q(ppps, 0.75) or 0, 1),
                "walk_min": round(med([float(r["walk_min"]) for r, _, _, _ in members]) or 0, 1),
                "age": round(med([float(r["age"]) for r, _, _, _ in members]) or 0, 1),
                "gangnam_min": med(
                    [st.minutes_to_gangnam for _, _, st, _ in members if st]
                ),
                "residual_pct": round(
                    med([d.get("residual_shrunk_pct") for _, _, _, d in members]) or 0, 2
                ),
            }
        )

    items.sort(key=lambda d: -d["normalized_ppp"])
    return {
        "by": by,
        "label": GROUP_BY.get(by, by),
        "options": [{"key": k, "label": v} for k, v in GROUP_BY.items()],
        "count": len(items),
        "note": (
            "보정 평당가는 전용 84㎡·중층·최신월 기준으로 환산한 값입니다. "
            "잔차는 모델에 든 요인을 모두 통제한 뒤에도 남는 차이입니다."
        ),
        "items": items,
    }


def station_payload(db) -> dict:
    per_station: dict[int, int] = {}
    for cx in db.execute(select(Complex)).scalars().all():
        if cx.nearest_station_id:
            per_station[cx.nearest_station_id] = per_station.get(cx.nearest_station_id, 0) + 1

    items = []
    for s in db.execute(select(Station)).scalars().all():
        items.append(
            {
                "id": s.id,
                "name": s.name,
                "line": s.line,
                "lat": s.lat,
                "lng": s.lng,
                "minutes_to_gangnam": s.minutes_to_gangnam,
                "transfers": s.transfers_to_gangnam,
                "complex_count": per_station.get(s.id, 0),
            }
        )
    items.sort(key=lambda d: (-d["complex_count"], d["name"]))
    return {"count": len(items), "items": items}


def walk_path(db, complex_id: int, station_id: int | None = None) -> dict | None:
    cx = db.get(Complex, complex_id)
    if cx is None:
        return None
    target = station_id or cx.nearest_station_id
    if target is None:
        return None
    cs = db.execute(
        select(ComplexStation).where(
            ComplexStation.complex_id == complex_id,
            ComplexStation.station_id == target,
        )
    ).scalar_one_or_none()
    if cs is None:
        return None

    st = db.get(Station, target)
    return {
        "complex_id": complex_id,
        "complex_name": cx.name,
        "complex_lat": cx.lat,
        "complex_lng": cx.lng,
        "station_id": target,
        "station_name": st.name if st else None,
        "station_lat": st.lat if st else None,
        "station_lng": st.lng if st else None,
        "walk_distance_m": cs.walk_distance_m,
        "walk_seconds": cs.walk_seconds,
        "straight_distance_m": cs.straight_distance_m,
        "source": cs.walk_source,
        # estimate 모드에는 경로 지오메트리가 없다 — 프론트가 점선 직선으로 폴백한다.
        "path": json.loads(cs.path_geojson) if cs.path_geojson else None,
    }
