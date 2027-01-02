"""단지 요인(Stage 2)이 **적합부터 화면까지 빠짐없이** 이어지는지, 비어 있어도 적합이 서는지.

사용법:
    python -m scripts.verify_stage2_factors

## 왜 있나

요인 하나를 더하면 여러 곳을 고쳐야 한다 — 매듭, 설계행렬, 요인 카드, 매물 하나의 분해, 계수표의
단위, 식의 짧은 이름. 하나를 빠뜨려도 **오류가 나지 않는다.** 매듭을 빠뜨린 최고층은 조용히
직선이 됐고, 단위를 빠뜨린 계수표에는 '1분당 1.40%' 가 찍혔고, 분해에서 빠지면 그 요인의 몫이
이유 없이 요인 기준 시세에만 들어 있다.

비어 있는 자료도 본다. 입지 행이 없는 단지는 네 요인이, 대장이 없는 단지는 용적률과 세대당 대지가
**함께** 빈다. 표시자를 요인마다 넣던 때는 같은 열이 여럿이라 적합이 통째로 '식별 불가' 였다.

## 무엇을 보나

합성 거래로 적합을 한 번 돌린다(DB 없이). 심은 참값이 돌아오는지, 연속 요인마다 카드와 분해 줄이
하나씩 있는지, 결측이 겹쳐도 서는지, 자료가 아예 없는 요인은 빠지고 나머지는 남는지, 화면 쪽
목록이 요인을 다 덮는지.
"""

from __future__ import annotations

NEEDS_DB = False  # 합성 거래와 메모리 SQLite 만 쓴다

import math
import re
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.realestate import planned, pricing  # noqa: E402
from app.realestate.models import Base, Complex  # noqa: E402
from app.realestate.services import hedonic, model_view  # noqa: E402

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "realestate" / "components"
N = 320
# 모델 값 1 에 대한 참값(밀도는 로그). 실제로 잰 것과 같은 부호·비슷한 크기.
TRUE = {"log_far": -0.12, "log_land_hh": 0.18, "planned_near": 0.30}


def rows(blank_amenity: int = 0, blank_density: int = 0, blank_land: int = 0, blank_planned: int = 0, density: bool = True,
         twin: bool = False, blank_sgg: str = "", blank_dong: str = "") -> list[dict]:
    """단지 `N` 곳 x 거래 6건. 앞 `blank_*` 곳은 그 자료가 없다. `twin` 이면 두 밀도가 거의 같은 값이다.
    `blank_sgg`·`blank_dong` 은 그 구·법정동의 입지와 대장이 통째로 없다."""
    import numpy as np

    rng = np.random.default_rng(7)
    out = []
    for i in range(N):
        far = math.exp(rng.normal(math.log(210), 0.35))
        land = math.exp(math.log(50) - 0.7 * math.log(far / 210) + rng.normal(0, 0.02 if twin else 0.25))
        # 드물게 큰 단지가 섞여야 매듭을 거칠게 자른 오차가 드러난다(실제로는 4,250세대에서 가장 컸다).
        hh, top, year = 4200 if i % 40 == 39 else int(math.exp(rng.normal(6, 0.8))) + 20, int(rng.integers(5, 36)), int(rng.integers(1988, 2024))
        walk, gang = float(rng.uniform(2, 28)), float(rng.integers(25, 75))
        amen = {"elem_dist": float(rng.uniform(80, 1200)), "mid_dist": float(rng.uniform(100, 1400)),
                "academy": float(rng.integers(0, 200)), "adult": float(rng.integers(0, 40))}
        km = float(rng.uniform(0.1, 6))
        level = (7.8 - 0.012 * walk - 0.008 * gang - 0.012 * (2026 - year) + 0.06 * math.log(hh / 400) + 0.006 * top
                 + TRUE["log_far"] * math.log(far / 210) + TRUE["log_land_hh"] * math.log(land / 50)
                 + TRUE["planned_near"] * planned.nearness(km) + rng.normal(0, 0.05))
        dong = i % 2 * 100 + int(rng.integers(0, 6))  # 법정동은 구 하나에 속하고, 노선과는 따로 논다
        none = ("41117", "41461")[i % 2] == blank_sgg or f"동{dong}" == blank_dong
        if i < blank_amenity or none:
            amen = dict.fromkeys(amen)
        for k in range(6):
            # 면적·층·달을 서로 다르게 섞는다. 단지마다 짝수 달이 늘 60㎡ 이면 둘을 못 가른다.
            area = float(rng.choice([49.9, 59.9, 74.9, 84.9, 114.9]))
            ppp = math.exp(level - 0.15 * math.log(area / 84) + rng.normal(0, 0.03))
            out.append({
                "complex_id": i + 1, "umd_nm": f"동{dong}", "complex_name": f"단지{i}", "sgg_cd": ("41117", "41461")[i % 2],
                "sgg_name": "구", "line": ("1호선", "신분당선")[(i // 2) % 2],
                "deal_ym": f"2026-{int(rng.integers(1, 7)):02d}", "exclusive_area": area,
                "floor": int(rng.integers(1, top + 1)), "max_floor": top,
                "deal_amount": ppp * pricing.to_pyeong(area), "build_year": year, "walk_min": walk,
                "gangnam_min": gang, "household_count": hh, "deal_type": "중개거래", "lat": 37.2, "lng": 127.0,
                "far_pct": far if density and not none and i >= blank_density else None,
                "land_hh_m2": land if density and not none and i >= max(blank_density, blank_land) else None,
                "planned_km": km if density and i >= blank_planned else None, **amen})
    return out


def fit(spec: str = "M2", **kw) -> dict | None:
    try:
        return hedonic.fit(rows(**kw), spec=spec, ref_year=2026)
    except hedonic.UnderIdentified as exc:
        print(f"      식별 불가: {exc}")
        return None


def cards(f: dict) -> list[dict]:
    """연속 요인의 카드. 면적은 Stage 1 것이라 뺀다."""
    return [c for c in model_view.factor_payload(f)["factors"] if c.get("curve") and c["key"] != "area"]


def parts(f: dict, cid: int) -> list[dict]:
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with Session(eng) as db:
        db.add(Complex(id=cid, name="단지", name_key="단지", sgg_cd="41117", max_floor=20, household_count=500))
        db.commit()
        got = model_view.model_price(db, f, {"complex_id": cid, "exclusive_area": 84.9, "floor": 5, "dong": None})
    return got["complex_parts"]


def adds_up(f: dict, a: int, b: int) -> bool:
    """같은 구의 두 단지에서 분해 줄을 다 곱한 것의 차이가 요인 기준 수준(예측 α)의 차이와 같은가."""
    pred = {r["complex_id"]: r["predicted_alpha"] for r in f["residuals"]}
    total = [sum(math.log1p(p["pct"] / 100) for p in parts(f, c)) for c in (a, b)]
    return abs((total[0] - total[1]) - (pred[a] - pred[b])) < 0.003  # 줄마다 소수 둘째 자리에서 반올림한다


def js_keys(name: str, const: str) -> set[str]:
    """프론트 상수 객체의 키. 못 찾으면 빈 집합 — 이름을 바꾸면 아래 검사가 실패한다."""
    m = re.search(rf"const {const} = \{{(.*?)\}}", (FRONT / name).read_text(encoding="utf-8"), re.S)
    body = re.sub(r"//[^\n]*", "", m.group(1)) if m else ""
    return set(re.findall(r"(\w+):\s*'", body))


def main() -> int:
    if not hedonic.available():
        print("모델 의존성이 없습니다. pip install -r requirements.txt")
        return 1
    warnings.filterwarnings("ignore")
    out: dict[str, bool] = {}

    f = fit()
    every = set(hedonic.CONTINUOUS_VARS)
    terms = {t["name"]: t for t in f["terms"]} if f else {}
    out["연속 요인이 다 적합에 든다"] = bool(f) and set(f["spline_terms"]) == every
    out["스플라인 요인에는 매듭이 있고 직선 요인에는 없다"] = bool(f) and (
        {v for v, k in f["knots"].items() if k} == set(hedonic.SPLINE_VARS))
    out["심은 용적률·세대당 대지·예정 역 효과가 돌아온다"] = bool(f) and all(
        abs(terms[v]["coef"] - b) < 4 * terms[v]["se"] and abs(terms[v]["coef"]) > 4 * terms[v]["se"]
        for v, b in TRUE.items())
    out["요인마다 카드가 하나씩 있다"] = bool(f) and len(cards(f)) == len(every)
    out["카드마다 '단위당 몇 %' 가 있다"] = bool(f) and all(c.get("per_unit") for c in cards(f))
    # '1세대당'·'1%당' 은 뜻이 없다. 로그로 넣은 요인은 2배로 읽는다.
    out["카드가 로그 요인만 '2배당' 으로 읽는다"] = bool(f) and (
        sum("2배당" in (c.get("per_unit") or {}).get("label", "") for c in cards(f)) == sum(v.startswith("log_") for v in every))
    # 기저가 여럿인 요인의 첫 계수를 '1분당 몇 %' 로 읽으면 틀린 값이 계수표에 나간다(강남 소요가 그랬다).
    out["기저가 여럿인 요인은 첫 계수만으로 읽지 않는다"] = bool(f) and not any(
        "%" in terms[v].get("interpretation", "") for v, names in f["spline_terms"].items() if len(names) > 1)
    out["매물 하나의 분해에도 요인마다 한 줄씩 있다"] = bool(f) and (
        len([p for p in parts(f, 5) if p["key"] not in ("brand", "line")]) == len(every))
    out["분해 줄을 다 더하면 요인 기준 시세의 차이가 된다"] = bool(f) and all(adds_up(f, 5, c) for c in (7, 201, 319))
    # 드물게 큰 단지(4,200세대). 매듭을 소수 둘째 자리로 자르면 여기서만 어긋난다.
    out["세대수가 아주 많은 단지도 분해 줄이 맞는다"] = bool(f) and all(adds_up(f, a, b) for a, b in ((6, 120), (6, 200), (8, 40)))
    # 스플라인 첫 기저를 기울기로 나누면 '도보 1분 ≈ 전철 0.3분' 이 된다. 심은 참값은 1.2% ÷ 0.8% 다.
    out["도보 1분과 전철 1분의 비가 참값 근처다"] = bool(f) and abs(f["walk_vs_ride_ratio"]["value"] - 1.5) < 0.3
    # 참값 근처라는 것만으로는 못 잡는다 — 합성 자료를 바꾸자 틀린 계산이 1.29 가 나와 지나갔다. 같은 화면의 두
    # 카드('1분당 몇 %')를 나눈 값과 같아야 한다.
    unit = {c["key"]: math.log1p(c["per_unit"]["pct"] / 100) for c in cards(f) if c["key"] in ("walk", "gangnam")} if f else {}
    out["그 비가 두 카드의 '1분당' 을 나눈 값과 같다"] = bool(f) and abs(
        f["walk_vs_ride_ratio"]["value"] - unit["walk"] / unit["gangnam"]) < 0.04
    # 카드의 곡선과 분해의 줄은 같은 계수에서 나온다. 한쪽만 로그를 안 씌우면 여기서 갈린다.
    if f:
        row = f["alpha"].set_index("complex_id").loc[5]
        got = {p["key"]: p["pct"] for p in parts(f, 5)}
        want = {k: (math.exp(terms[v]["coef"] * (row[v] - math.log(model_view.FACTOR_REF[k]))) - 1) * 100
                for k, v in (("far", "log_far"), ("land_hh", "log_land_hh"))}
        want["planned"] = (math.exp(terms["planned_near"]["coef"] * (
            row["planned_near"] - planned.nearness(model_view.FACTOR_REF["planned"]))) - 1) * 100
        out["분해의 밀도·예정 역 줄이 계수에서 나온 값과 같다"] = all(k in got and abs(got[k] - want[k]) < 0.02 for k in want)

    # 60곳과 64곳이라 두 밀도 표시자가 거의 겹친다. 실제 자료도 그렇다 — 그것까지 경고하면 늘 뜬다.
    g = fit(blank_amenity=12, blank_density=60, blank_land=64)
    flags = {t["name"] for t in g["terms"] if t["name"].endswith("_missing")} if g else set()
    out["입지·대장이 함께 비어도 적합이 선다"] = g is not None and fit("M3", blank_amenity=12, blank_density=60) is not None
    out["같은 단지에서 비는 요인은 표시자가 하나, 따로 비면 둘이다"] = flags == {
        "elem_dist_missing", "log_far_missing", "log_land_hh_missing"}
    keys = {p["key"]: p for p in parts(g, 5)} if g else {}
    out["대장이 없는 단지의 분해에는 밀도 대신 '자료 없음' 줄이 있다"] = bool(g) and not (
        keys.keys() & {"far", "land_hh"}) and "용적률·세대당 대지" in keys["blank"]["value"]
    # 5번은 입지도 대장도 없고 201번은 다 있다. 표시자의 몫을 빠뜨리면 여기서 어긋난다.
    out["자료가 없는 단지도 분해 줄을 다 더하면 맞는다"] = bool(g) and adds_up(g, 5, 201)

    # 좌표에서 세는 요인이라 실제로는 안 비지만, 비었을 때 조용히 틀리면 안 된다.
    p = fit(blank_planned=12)
    out["예정 역 거리가 비어도 분해 줄을 다 더하면 맞는다"] = p is not None and adds_up(p, 5, 201) and (
        "예정 역 거리" in next(x for x in parts(p, 5) if x["key"] == "blank")["value"])

    # 카드의 '500m 단지가 5km 단지보다' 와 곡선의 두 점, 계수표의 글이 같은 값이어야 한다.
    if f:
        card = next(c for c in cards(f) if c["key"] == "planned")
        at = {lv["x"]: lv["premium_pct"] for lv in card["levels"]}
        out["예정 역 카드의 한 줄이 곡선·계수표와 같다"] = (
            abs(at[planned.NEAR_KM] - card["per_unit"]["pct"]) < 0.02 and at[planned.FAR_KM] == 0
            and f"{card['per_unit']['pct']:+.2f}%" in terms["planned_near"]["interpretation"])

    # 빈 단지가 두엇이면 표시자가 그 단지의 잔차를 먹는다(예측이 관측과 같아져 '프리미엄 0' 이 된다).
    few = fit(blank_amenity=1)
    out["한 곳만 비면 표시자를 안 세운다"] = few is not None and not any(
        t["name"].endswith("_missing") for t in few["terms"]) and abs(
        next(r for r in few["residuals"] if r["complex_id"] == 1)["residual_z"]) > 0

    # 새 구를 입지·대장보다 먼저 적재한 상태다. 표시자가 구·동 더미와 같은 열이 된다.
    out["한 구가 통째로 비어도 적합이 선다"] = all(fit(m, blank_sgg="41461") is not None for m in ("M2", "M3"))
    out["한 법정동이 통째로 비어도 적합이 선다"] = all(fit(m, blank_dong="동3") is not None for m in ("M2", "M3"))

    # 겹친 요인은 알려야 한다. 보여 줄 열두 줄만 보고 고르면 스플라인 동반항에 밀려 안 나온다.
    said = lambda x: [w for w in x["diagnostics"]["warnings"] if "VIF" in w]  # noqa: E731
    tw = fit(twin=True)
    out["거의 겹친 두 요인은 경고한다"] = tw is not None and any("용적률" in w for w in said(tw))
    out["안 겹치면 경고하지 않는다"] = bool(f and g) and not said(f) and not said(g)

    h = fit(density=False)
    out["대장도 예정 역도 하나도 없으면 그것만 빠지고 나머지는 남는다"] = h is not None and (
        set(h["spline_terms"]) == set(hedonic.SPLINE_VARS) and len(cards(h)) == len(hedonic.SPLINE_VARS))

    # 화면 쪽 목록. 모르는 요인은 오류 없이 '1단위당'·긴 라벨로 그려진다.
    unit, logs = js_keys("CoefTable.jsx", "UNIT"), js_keys("CoefTable.jsx", "LOG_NAME")
    told = {v for v in every if "단독 해석 불가" not in terms.get(v, {}).get("interpretation", "단독 해석 불가")}
    lost = every - unit - logs - told  # 백엔드가 읽는 글을 보내는 요인은 단위가 없어도 된다
    out["계수표가 요인마다 단위나 읽는 글을 안다"] = not lost
    out["계수표가 로그 요인을 '2배당' 으로 읽는다"] = {v for v in every if v.startswith("log_")} == logs
    out["식이 요인마다 짧은 이름을 안다"] = every <= js_keys("ModelFormula.jsx", "SHORT")

    for what, ok in out.items():
        print(f"  {'[ok]' if ok else '[X] '} {what}")
    bad = sum(not ok for ok in out.values())
    print("전부 통과" if not bad else f"실패 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
