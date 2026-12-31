"""이웃 단지의 잔차를 Stage 2 예측에 더하면 표본 밖 오차가 주는가 — **cv_model 과 같은 자로** 잰다.

사용법 (backend/ 에서, DB 사본에 `DATABASE_URL` 을 걸고):
    python -m scripts.cv_spatial                          # 12·24·36개월 x M2·M3
    python -m scripts.cv_spatial --months 12 --spec M2 --folds 10
    python -m scripts.cv_spatial --placebo                # 좌표를 섞으면 효과가 사라지는지
    python -m scripts.cv_spatial --groups zones.csv       # 단지를 묶는 표(통학구역 등)를 더해 잰다

## 왜 필요한가

요인(도보·연식·학교 거리 …)으로 설명되지 않고 단지에 남는 값이 **가까운 단지끼리 닮는다.**
스냅샷으로 먼저 재 봤을 때 500m 안에서 뚜렷했다. 그런데 그 측정은 전체 단지로 맞춘
Stage 2 의 잔차를 썼고(시험 단지가 β̂ 을 이미 봤다) 가중도 없었다. 요인을 넣을지 정하는
자(`scripts/cv_model.py`)와 달라서 다른 요인의 기여와 나란히 놓을 수 없었다.

## cv_model 과 같은 것

α̂_c 는 전체로 한 번, τ² 공통, 매듭 공통, 설계행렬은 `cv_model._design` 그대로, 첫 회의
겹은 `cv_model.SEED` 의 그 겹이다. 그래서 **이웃 없는 쪽의 겹별 RMSE 가 cv_model 의 출력과
같아야 한다** — 다르면 자가 달라진 것이다.

## 새지 않게 한 것

- 시험 단지의 이웃은 **훈련 단지뿐**이고, 이웃의 잔차는 훈련 단지로만 맞춘 WLS 의 잔차다.
  시험 단지의 α̂ 는 β̂ 에도, 이웃 평균에도, 기울기 b 에도 들어가지 않는다.
- 이웃 평균에서 자기 자신은 뺀다(거리 행렬의 대각을 무한대로 둔다).
- 변형끼리 **같은 겹, 같은 WLS** 를 쓴다. 겹마다 적합을 한 번 해 두고 변형은 그 잔차만 읽는다.

## 기울기 b 를 두 가지로 맞춘다 — 차이를 보려고

훈련 단지의 잔차는 **표본 안** 잔차라 과적합만큼 작다. 시험 단지의 오차는 표본 밖이라 더
크다. 표본 안 잔차끼리 맞춘 b 를 시험 단지에 쓰면 크기가 어긋날 수 있다.

- 표본 안: 훈련 단지의 표본 안 잔차 ~ 그 이웃(훈련)의 표본 안 잔차 평균
- 중첩: 훈련 겹을 한 번 더 나눠, 빼 둔 단지의 **표본 밖** 잔차 ~ 나머지 단지의 표본 안 잔차
  평균. 시험 단지가 놓이는 상황과 같은 모양이다. 다만 안쪽 훈련은 바깥 훈련보다 단지가
  적어(5겹이면 80% 의 80%) 이웃이 조금 성기다.

절편은 두지 않는다 — 예측은 X·β̂ + b·(이웃 잔차 평균)이고, 이웃이 없는 단지는 X·β̂ 그대로다.
그래서 RMSE 는 **모든 시험 단지**로 재고 '잡힌 단지' 비율을 따로 적는다.

## '같은 개발' 은 정의가 없어서 여럿으로 잰다

효과의 얼마가 '한 사업을 쪼개 적은 단지'(국토부가 시공사마다 따로 적은 신나무실 —
docs/data/listings.md)에서 오고 얼마가 동네에서 오는지 가르려면 같은 개발을 빼 봐야 한다.
그런데 DB 에 사업 단위가 없다. 거리·연식으로 어림한 것 셋과 이름으로 어림한 것을 나란히
재서 **정의에 따라 답이 얼마나 움직이는지**를 같이 찍는다.

## 묶음 표(`--groups`) — 왜 닮는지를 가르려고

이웃 잔차는 '닮는다' 만 말하고 '왜' 는 말하지 않는다. 같은 학교에 배정돼서인지, 그냥
가까워서인지를 가르려면 **거리는 같은데 묶음만 다른 이웃**을 견줘야 한다. 그래서 묶음 표를
받으면 같은 거리대의 이웃을 '같은 묶음' 과 '다른 묶음' 으로 갈라 나란히 잰다. 표는
`complex_id` 와 묶음 열(기본 `zone`)이 있는 CSV 다. 묶음이 빈 단지는 어느 쪽에도 들지 않는다.
`--edge-min` 을 주면 `edge_m`(경계까지 거리)가 그보다 작은 단지를 묶음 없는 것으로 본다.

## 읽는 법

변화가 음수면 이웃을 더한 쪽이 낫다. 평균만 보지 말고 '나아진 겹' 과 겹별 수치를 같이 본다.
M2 와 M3 는 τ² 가 달라 가중이 다르다 — 두 스펙의 RMSE 를 서로 견주지 말고 각자의 기준과 견준다.
"""

from __future__ import annotations

import argparse
import math
import sys
import unicodedata
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.db import SessionLocal  # noqa: E402
from app.realestate.services import hedonic  # noqa: E402
from scripts import cv_model  # noqa: E402

MAX_KM = 3.0
# 거리 가중의 바닥. 좌표가 같은 점에 찍힌 단지가 있어 0 으로 나뉜다. 스냅샷 측정과 같은 값.
MIN_KM = 0.1
# 중개거래가 이보다 적은 단지를 '얇은 단지' 로 따로 본다. 적합의 최소 기준이 3건이라 3·4건이다.
THIN = 5


def _pad(s: str, width: int) -> str:
    """한글은 두 칸이다. `str.ljust` 로는 표가 밀린다."""
    w = sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)
    return s + " " * max(0, width - w)


def _geometry(alpha, np, shuffle=None):
    """단지 사이 거리(km). 자기 자신과 좌표 없는 단지는 무한대 — 누구의 이웃도 아니다."""
    lat = alpha["lat"].astype(float).to_numpy()
    lng = alpha["lng"].astype(float).to_numpy()
    if shuffle is not None:
        p = shuffle.permutation(len(lat))
        lat, lng = lat[p], lng[p]
    # 위도 37도에서는 평면 근사로 충분하다(pipeline.md '조용히 틀리지 않게 하는 것들').
    lat0 = float(np.nanmean(lat))
    x = lng * 111.32 * math.cos(math.radians(lat0))
    yk = lat * 110.57
    D = np.hypot(x[:, None] - x[None, :], yk[:, None] - yk[None, :])
    D[np.isnan(D)] = np.inf
    np.fill_diagonal(D, np.inf)
    return D


def _same_dev_defs(alpha, D, np):
    """'같은 개발' 의 정의들 — {이름: n x n 불리언}."""
    age = alpha["age"].astype(float).to_numpy()
    dage = np.abs(age[:, None] - age[None, :])
    dage[np.isnan(dage)] = np.inf

    # 이름: 1km 안에서 이름 앞 세 글자가 같다. '신나무실신성·신나무실쌍용', '주공1·주공2' 가
    # 걸린다. 두 글자는 '삼성'·'현대' 같은 시공사 이름이 걸려서 안 쓴다. 브랜드로 시작하는
    # 이름('힐스테이트…')은 남남이어도 걸린다 — 그래서 어림이고, 다른 정의와 나란히 본다.
    names = ["".join(str(s or "").split()) for s in alpha["complex_name"]]
    name = np.zeros(D.shape, dtype=bool)
    ii, jj = np.where(np.triu(D <= 1.0, 1))
    for a, b in zip(ii.tolist(), jj.tolist()):
        if len(names[a]) >= 3 and names[a][:3] == names[b][:3]:
            name[a, b] = name[b, a] = True

    near = (D <= 0.4) & (dage <= 2)
    return {
        "0.4km·연식 2년": near,
        "0.3km·연식 1년": (D <= 0.3) & (dage <= 1),
        "0.6km·연식 3년": (D <= 0.6) & (dage <= 3),
        "이름 앞 세 글자": name,
        "0.4km·2년 또는 이름": near | name,
    }


class _Radius:
    """거리대 안의 훈련 단지 전부. 가까울수록 무겁게(1/거리)."""

    def __init__(self, np, D, lo: float, hi: float, drop=None, keep=None):
        # 하한은 도넛에만 건다. 처음에는 스냅샷 측정을 따라 `lo < D` 로 썼는데, 반경 변형
        # (lo=0)에서 **좌표가 같은 점에 찍힌 단지**(D=0)가 빠졌다. 자기 자신은 대각이 무한대라
        # 이미 빠져 있으니 걸러지는 것은 가장 가까운 이웃뿐이고, 그것이 하필 한 지번을
        # 시공사마다 나눠 적은 단지들(신나무실·벽적골)이다 — '같은 개발만' 에서는 가장 확실한
        # 짝이 빠지고 '같은 개발 제외' 에서는 뺄 것이 이미 없어 같은 개발 몫이 작게 나온다.
        mask = D <= hi
        if lo > 0:
            mask &= D > lo
        if drop is not None:
            mask &= ~drop
        if keep is not None:
            mask &= keep
        self.W = np.where(mask, 1.0 / np.maximum(D, MIN_KM), 0.0)

    def __call__(self, np, S, r):
        Ws = self.W[:, S]
        den = Ws.sum(axis=1)
        has = den > 0
        return np.where(has, (Ws @ r[S]) / np.where(has, den, 1.0), 0.0), has


class _Nearest:
    """가장 가까운 훈련 단지 k 곳(3km 안). 어느 단지가 훈련인지에 따라 달라져 겹마다 다시 고른다."""

    def __init__(self, np, D, k: int):
        self.k = k
        width = int((D <= MAX_KM).sum(axis=1).max())
        self.order = np.argsort(D, axis=1)[:, :max(width, 1)]
        Ds = np.take_along_axis(D, self.order, axis=1)
        self.ok = Ds <= MAX_KM
        self.inv = np.where(self.ok, 1.0 / np.maximum(Ds, MIN_KM), 0.0)

    def __call__(self, np, S, r):
        cand = S[self.order] & self.ok
        pick = cand & (np.cumsum(cand, axis=1) <= self.k)
        wts = np.where(pick, self.inv, 0.0)
        den = wts.sum(axis=1)
        has = den > 0
        num = (wts * np.where(pick, r[self.order], 0.0)).sum(axis=1)
        return np.where(has, num / np.where(has, den, 1.0), 0.0), has


class _Group:
    """같은 법정동의 훈련 단지 평균. 법정동 FE(M3)가 먹는 몫과 견주는 기준이다."""

    def __init__(self, np, keys):
        codes = {k: i for i, k in enumerate(dict.fromkeys(keys))}
        g = np.array([codes[k] for k in keys])
        self.W = (g[:, None] == g[None, :]).astype(float)
        np.fill_diagonal(self.W, 0.0)

    __call__ = _Radius.__call__


def _slope(np, m, e, w, use) -> float:
    """절편 없는 가중 기울기.

    **표본 안 b 는 고정효과 아래에서 기계적으로 음수 쪽으로 끌린다.** 법정동 FE(M3)는 법정동마다
    훈련 잔차의 가중합을 0 으로 만든다. 그러면 자기를 뺀 법정동 평균은 -r/(n-1) 꼴이 되어
    b 가 -(n-1) 근처로 나온다 — 동네 신호가 아니라 산술이다. 좁은 반경의 M3, 구 FE 의 M2 도
    같은 쪽으로 약하게 깎인다. 중첩 b 는 빼 둔 단지의 표본 밖 잔차를 써서 이 항등식이 없다.
    그래서 판단은 중첩 쪽으로 하고, 표본 안 쪽은 둘의 차이를 보려고만 찍는다.
    """
    den = float(np.sum(w[use] * m[use] ** 2))
    return float(np.sum(w[use] * m[use] * e[use]) / den) if den > 1e-12 else 0.0


def _wrmse(np, e, w) -> float:
    return float(np.sqrt(np.average(e**2, weights=w)))


def _prepare(np, sm, X, y, w, folds: int, reps: int, inner: int):
    """겹마다 WLS 를 한 번씩만 한다. 변형은 여기서 나온 잔차만 읽는다."""
    n = len(y)
    plans = []
    for rep in range(reps):
        # 첫 회는 cv_model 과 **같은 겹**이다. 기준 RMSE 가 그 출력과 같은지로 자를 대조한다.
        fold = np.random.default_rng(cv_model.SEED + rep).permutation(n) % folds
        inner_fold = np.random.default_rng(cv_model.SEED + 10_000 + rep).permutation(n) % inner
        for f in range(folds):
            tr, te = fold != f, fold == f
            beta = sm.WLS(y[tr], X[tr], weights=w[tr]).fit().params
            resid = y - X @ beta
            r_in = np.where(tr, resid, 0.0)  # 시험 단지의 잔차는 이웃 평균에 들어가지 못한다
            nested = []
            for k in range(inner):
                S = tr & (inner_fold != k)
                held = tr & (inner_fold == k)
                bk = sm.WLS(y[S], X[S], weights=w[S]).fit().params
                rk = y - X @ bk
                nested.append((S, np.where(S, rk, 0.0), held, rk))
            plans.append({"rep": rep, "fold": f, "tr": tr, "te": te,
                          "r_in": r_in, "e_te": resid[te], "nested": nested})
    return plans


def _measure(np, feat, plans, w, thin):
    """한 변형을 모든 겹에서 잰다."""
    out = {"base": [], "ins": [], "nest": [], "b_ins": [], "b_nest": [], "cover": [],
           "pool": []}
    for p in plans:
        tr, te = p["tr"], p["te"]
        m, has = feat(np, tr, p["r_in"])
        b_ins = _slope(np, m, p["r_in"], w, tr & has)

        num = den = 0.0
        for S, rk_in, held, rk in p["nested"]:
            mk, hk = feat(np, S, rk_in)
            use = held & hk
            num += float(np.sum(w[use] * mk[use] * rk[use]))
            den += float(np.sum(w[use] * mk[use] ** 2))
        b_nest = num / den if den > 1e-12 else 0.0

        e0 = p["e_te"]
        e_ins = e0 - b_ins * m[te]
        e_nest = e0 - b_nest * m[te]
        out["base"].append(_wrmse(np, e0, w[te]))
        out["ins"].append(_wrmse(np, e_ins, w[te]))
        out["nest"].append(_wrmse(np, e_nest, w[te]))
        out["b_ins"].append(b_ins)
        out["b_nest"].append(b_nest)
        out["cover"].append(float(has[te].mean()))
        out["pool"].append((p["rep"], e0, e_nest, w[te], thin[te]))
    return out


def _pooled(np, pool, which: str) -> tuple[float, float]:
    """겹이 아니라 **회**로 묶은 RMSE. 얇은 단지는 한 겹에 몇 곳뿐이라 겹별로는 못 잰다."""
    base, adj = [], []
    for rep in sorted({q[0] for q in pool}):
        e0 = np.concatenate([q[1] for q in pool if q[0] == rep])
        e1 = np.concatenate([q[2] for q in pool if q[0] == rep])
        ww = np.concatenate([q[3] for q in pool if q[0] == rep])
        th = np.concatenate([q[4] for q in pool if q[0] == rep])
        if which == "thin":
            if not th.any():
                return float("nan"), float("nan")
            base.append(_wrmse(np, e0[th], ww[th]))
            adj.append(_wrmse(np, e1[th], ww[th]))
        else:  # 가중 없는 RMSE
            base.append(float(np.sqrt(np.mean(e0**2))))
            adj.append(float(np.sqrt(np.mean(e1**2))))
    return float(np.mean(base)), float(np.mean(adj))


def _pct(a: float, b: float) -> str:
    return f"{(a / b - 1) * 100:+.1f}%" if b and not math.isnan(a) else "   —"


def _load_groups(path: str, col: str, edge_min: float) -> dict[int, str]:
    import csv

    out: dict[int, str] = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            g = (r.get(col) or "").strip()
            if not g:
                continue
            if edge_min > 0:
                e = (r.get("edge_m") or "").strip()
                if not e or float(e) < edge_min:
                    continue
            out[int(r["complex_id"])] = g
    if not out:  # 빈 표는 조용히 '효과 없음' 으로 읽힌다
        raise SystemExit(f"묶음 표에서 읽은 단지가 없습니다: {path} (열 {col})")
    return out


def run_one(rows, months: int, key: str, folds: int, reps: int, inner: int, placebo: bool,
            groups: dict[int, str] | None = None) -> None:
    import numpy as np
    import statsmodels.api as sm

    spec = hedonic.SPECS[key]
    fit = hedonic.fit(rows, spec=key)
    alpha = fit["alpha"].reset_index(drop=True)
    tau2 = float(fit["tau"]) ** 2

    # 매듭은 전체로 한 번 — cv_model 과 같은 방식.
    nk = hedonic.knots_for(len(alpha))
    knots = {}
    for var in cv_model.ABLATABLE:
        if var in alpha.columns and alpha[var].notna().any():
            k = hedonic._knots(alpha[var].dropna().astype(float).to_numpy(), nk)
            if k:
                knots[var] = k

    X = cv_model._design(hedonic, alpha, spec, knots).to_numpy()
    y = alpha["alpha"].astype(float).to_numpy()
    se = alpha["se_alpha"].astype(float).to_numpy()
    w = 1.0 / (se**2 + tau2)
    thin = alpha["market_count"].astype(int).to_numpy() < THIN
    n = len(alpha)

    D = _geometry(alpha, np, np.random.default_rng(cv_model.SEED) if placebo else None)
    defs = _same_dev_defs(alpha, D, np)
    first = next(iter(defs))

    variants = [(f"반경 {r}km", _Radius(np, D, 0, r)) for r in (0.3, 0.5, 1.0, 1.5)]
    variants += [(f"가장 가까운 {k}곳", _Nearest(np, D, k)) for k in (3, 5, 8)]
    variants += [("도넛 0.3~1.0km", _Radius(np, D, 0.3, 1.0)),
                 ("도넛 0.5~1.5km", _Radius(np, D, 0.5, 1.5))]
    if not placebo:  # 법정동은 좌표를 섞어도 그대로라 위약에 넣으면 헷갈린다
        variants.append(("법정동 평균", _Group(np, list(zip(alpha["sgg_cd"], alpha["umd_nm"])))))
    variants += [(f"1.0km, 같은 개발만 ({first})", _Radius(np, D, 0, 1.0, keep=defs[first]))]
    variants += [(f"1.0km, 같은 개발 제외 ({name})", _Radius(np, D, 0, 1.0, drop=mask))
                 for name, mask in defs.items()]
    variants.append((f"0.5km, 같은 개발 제외 ({first})", _Radius(np, D, 0, 0.5, drop=defs[first])))

    if groups is not None:
        g = [groups.get(int(c)) for c in alpha["complex_id"]]
        has_g = np.array([v is not None for v in g])
        codes = {v: i for i, v in enumerate(dict.fromkeys(v for v in g if v is not None))}
        gi = np.array([codes[v] if v is not None else -1 for v in g])
        same = (gi[:, None] == gi[None, :]) & has_g[:, None] & has_g[None, :]
        np.fill_diagonal(same, False)
        # '다른 묶음' 은 둘 다 묶음이 **있는데** 다른 것이다. 묶음 없는 단지를 여기에 넣으면
        # 경계 근처 단지(실제로는 같은 학교일 수 있다)가 다른 묶음 쪽에 섞인다.
        diff = ~same & has_g[:, None] & has_g[None, :]
        dev = defs[first]
        sizes = np.bincount(gi[gi >= 0])
        print(f"   묶음 표: 묶음 있는 단지 {int(has_g.sum()):,}곳 · 묶음 {len(codes):,}개"
              f" · 묶음당 단지 중앙값 {int(np.median(sizes))}곳 · 혼자인 묶음 {int((sizes == 1).sum())}개")
        variants += [
            ("같은 묶음 전부", _Radius(np, D, 0, np.inf, keep=same)),
            ("같은 묶음, 같은 개발 제외", _Radius(np, D, 0, np.inf, keep=same, drop=dev)),
            ("1.0km·같은 개발 제외 — 같은 묶음만", _Radius(np, D, 0, 1.0, keep=same, drop=dev)),
            ("1.0km·같은 개발 제외 — 다른 묶음만", _Radius(np, D, 0, 1.0, keep=diff, drop=dev)),
            ("도넛 0.3~1.0km — 같은 묶음만", _Radius(np, D, 0.3, 1.0, keep=same)),
            ("도넛 0.3~1.0km — 다른 묶음만", _Radius(np, D, 0.3, 1.0, keep=diff)),
            ("도넛 0.3~0.6km — 같은 묶음만", _Radius(np, D, 0.3, 0.6, keep=same)),
            ("도넛 0.3~0.6km — 다른 묶음만", _Radius(np, D, 0.3, 0.6, keep=diff)),
            # 같은 개발을 넓게(0.6km·연식 3년) 빼고도 갈리는지. 택지지구처럼 400m 를 넘는
            # 한 사업은 좁은 정의로는 안 빠지고, 통학구역은 그런 사업을 따라 그어진다.
            ("도넛 0.3~1.0km·넓게 제외 — 같은 묶음만",
             _Radius(np, D, 0.3, 1.0, keep=same, drop=defs["0.6km·연식 3년"])),
            ("도넛 0.3~1.0km·넓게 제외 — 다른 묶음만",
             _Radius(np, D, 0.3, 1.0, keep=diff, drop=defs["0.6km·연식 3년"])),
        ]

    plans = _prepare(np, sm, X, y, w, folds, reps, inner)
    base = [_wrmse(np, p["e_te"], w[p["te"]]) for p in plans]

    tag = " · 위약(좌표를 단지끼리 섞음)" if placebo else ""
    print(f"== 최근 {months}개월 · {key}{tag}")
    print(f"   단지 {n:,}곳(얇은 단지 {int(thin.sum()):,}곳) · 열 {X.shape[1]} · τ {fit['tau']:.5f}")
    print(f"   기준 가중 RMSE {np.mean(base):.5f} ({folds}겹 x {reps}회 평균)")
    print(f"   첫 회 겹별 " + " ".join(f"{e:.4f}" for e in base[:folds])
          + f"   ← cv_model --months {months} --spec {key} --folds {folds} 과 같아야 한다")

    print(f"   좌표가 같은 점에 찍힌 짝 {int(np.triu(D == 0, 1).sum()):,}")
    print("   같은 개발의 정의 — 그런 이웃이 하나라도 있는 단지")
    for name, mask in defs.items():
        print(f"     {_pad(name, 22)}{int(mask.any(axis=1).sum()):>6,}곳 ({mask.any(axis=1).mean():.0%})"
              f" · 짝 {int(mask.sum()) // 2:,}")

    total = folds * reps
    print(f"\n   {_pad('이웃을 잡는 법', 44)}{'잡힌':>5}{'b안':>7}{'변화(안)':>9}{'b중첩':>7}"
          f"{'변화(중첩)':>10}{'나아진 겹':>9}{'가중 없이':>9}{'얇은 단지':>9}")
    detail = []
    for name, feat in variants:
        r = _measure(np, feat, plans, w, thin)
        b0 = float(np.mean(r["base"]))
        better = sum(1 for a, b in zip(r["nest"], r["base"]) if a < b)
        u0, u1 = _pooled(np, r["pool"], "plain")
        t0, t1 = _pooled(np, r["pool"], "thin")
        print(f"   {_pad(name, 44)}{np.mean(r['cover']):>5.0%}{np.mean(r['b_ins']):>7.2f}"
              f"{_pct(float(np.mean(r['ins'])), b0):>9}{np.mean(r['b_nest']):>7.2f}"
              f"{_pct(float(np.mean(r['nest'])), b0):>10}{better:>6}/{total:<3}"
              f"{_pct(u1, u0):>8}{_pct(t1, t0):>9}")
        detail.append((name, r["nest"][:folds]))

    print(f"\n   첫 회의 겹별 가중 RMSE(중첩 b) — 한 겹이 끌어올린 것인지 본다")
    print(f"   {_pad('기준', 44)}" + " ".join(f"{e:.4f}" for e in base[:folds]))
    for name, errs in detail:
        print(f"   {_pad(name, 44)}" + " ".join(f"{e:.4f}" for e in errs))
    print()


def main() -> int:
    ap = argparse.ArgumentParser(description="이웃 잔차를 더한 Stage 2 교차검증")
    ap.add_argument("--months", type=int, nargs="+", default=[12, 24, 36])
    ap.add_argument("--spec", nargs="+", default=["M2", "M3"])
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--reps", type=int, default=5, help="겹을 다시 섞어 되풀이하는 횟수")
    ap.add_argument("--inner", type=int, default=5, help="중첩 b 를 맞출 때 훈련 겹을 나누는 수")
    ap.add_argument("--placebo", action="store_true",
                    help="좌표를 단지끼리 섞는다 — 효과가 사라져야 한다")
    ap.add_argument("--groups", help="단지를 묶는 CSV(complex_id, 묶음 열). 같은 묶음·다른 묶음 이웃을 가른다")
    ap.add_argument("--group-col", default="zone")
    ap.add_argument("--edge-min", type=float, default=0.0,
                    help="edge_m 이 이보다 작은 단지는 묶음 없는 것으로 본다(경계 근처 미확정)")
    args = ap.parse_args()

    if not hedonic.available():
        print("모델 의존성이 없습니다. pip install -r requirements.txt")
        return 1
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

    warnings.filterwarnings("ignore")
    print(f"{args.folds}겹 x {args.reps}회 · 안쪽 {args.inner}겹 · 시드 {cv_model.SEED}\n")
    groups = _load_groups(args.groups, args.group_col, args.edge_min) if args.groups else None
    for months in args.months:
        with SessionLocal() as db:
            rows = hedonic.load_rows(db, months=months)
        print(f"-- 최근 {months}개월: 거래 {len(rows):,}건")
        for key in args.spec:
            run_one(rows, months, key, args.folds, args.reps, args.inner, args.placebo, groups)
    return 0


if __name__ == "__main__":
    sys.exit(main())
