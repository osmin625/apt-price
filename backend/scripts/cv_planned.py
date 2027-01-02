"""예정 역 둘레의 모델 잔차 — 지금 모델이 못 설명하는 값이 거기에 얼마나 몰려 있고, 역 탓이라 볼 만한가.

사용법 (backend/ 에서, DB 사본에 `DATABASE_URL` 을 걸고):
    python -m scripts.cv_planned                       # M2, 최근 12개월
    python -m scripts.cv_planned --spec M3 --placebo 200
    python -m scripts.cv_planned --without 안양시\\ 동안구

`cv_catalyst` 는 '후보 열을 넣으면 표본 밖 오차가 주는가' 를 잰다. 여기서는 그 앞의 질문을 잰다 — 지도에서 잔차가
크게 벌어진 곳이 정말 호재 둘레인가, 역마다 같은 쪽인가, **아무 데나 찍은 역**에서도 이만큼은 나오는가.
자(α̂·가중·매듭·겹)는 `cv_model` 과 같다. 잔차는 그 단지를 빼고 맞춘 모델의 것(5회 평균)이라, 단지 하나가 자기
예측을 끌어당기지 않는다. 같은 표로 `cv_catalyst` 가 내는 변화율·계수와 같아야 한다.

## 가짜 역 — 왜 둘인가

가까운 단지끼리는 잔차가 닮아서(docs/model/neighbors.md) 아무 데나 원을 그려도 계수가 0 이 아니다. 단지를 따로따로
센 95% 범위는 그것을 모른다.

- **흩은 것** — 단지 자리에서 서로 1km 넘게 떨어진 스무 곳을 뽑는다.
- **노선째 옮긴 것** — 실제 노선의 모양과 역 간격을 지킨 채 돌리고 옮긴다. 실제 역들은 한 줄로 이어져 있어 같은 동네를
  여럿이 나눠 갖는다. 이쪽이 더 엄하다. 실제 노선과 절반 넘게 겹치는 것은 뺀다.

가짜 역은 '노선이 지나는 동네가 원래 비싼가' 는 못 거른다. 노선은 아무 데나 긋지 않는다.

## 좌표는 어림이다

가칭 역명의 사거리·구청·행정복지센터를 카카오로 찾은 점이다. **고시와 대조하지 않았다.** '북수원' 은 국세청삼거리를,
'능동' 은 은행사거리를 돌려받은 그대로다. 이미 있는 역과 겹치는 예정 역(인덕원·영통·동탄 등)은 지금의 역 요인과
못 갈라 뺐다. 그래서 '몇 m 안' 은 믿지 않고 거리대로만 읽는다.
"""

from __future__ import annotations

import argparse
import sys
import warnings
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal  # noqa: E402
from app.realestate.models import Complex  # noqa: E402
from app.realestate.services import hedonic  # noqa: E402
from scripts import cv_model  # noqa: E402

# (노선, 역, 위도, 경도) — 2026-12-30 에 카카오로 찾은 어림 좌표
PLANNED = (
    ("인동선", "안양농수산물시장", 37.381850, 126.970096),
    ("인동선", "호계사거리", 37.370479, 126.957917),
    ("인동선", "오전", 37.358660, 126.965554),
    ("인동선", "의왕시청", 37.344760, 126.968274),
    ("인동선", "북수원", 37.310636, 126.991449),
    ("인동선", "장안구청", 37.303922, 127.010273),
    ("인동선", "수원월드컵경기장", 37.286498, 127.036921),
    ("인동선", "아주대삼거리", 37.274674, 127.044099),
    ("인동선", "원천", 37.273462, 127.053213),
    ("인동선", "흥덕", 37.271019, 127.066353),
    ("인동선", "서천", 37.237979, 127.068385),
    ("인동선", "반월", 37.233072, 127.060593),
    ("인동선", "능동", 37.209214, 127.061252),
    ("인동선", "반송", 37.204942, 127.068877),
    ("신분당연장", "수성중사거리", 37.293228, 127.010917),
    ("신분당연장", "구운", 37.284319, 126.969224),
    ("신분당연장", "호매실", 37.266419, 126.957858),
    ("월판선", "만안", 37.386704, 126.932510),
    ("월판선", "안양운동장", 37.405329, 126.946514),
    ("월판선", "청계", 37.388576, 126.995975),
)
FOLDS, REPS = 5, 5
KM_LAT, KM_LNG = 110.57, 88.55  # 위도 37.3도에서 1도의 길이(km)
RINGS = ((0, 1), (1, 2))
FINE = ((0, 0.5), (0.5, 1), (1, 1.5), (1.5, 2), (2, 3))


class Field:
    """단지마다의 α̂·가중·좌표와, 겹마다 한 번 풀어 둔 기준 모델. 후보 열은 나중에 얹는다."""

    def __init__(self, months: int, spec: str, without: list[str]):
        import numpy as np

        self.np = np
        with SessionLocal() as db:
            fit = hedonic.fit(hedonic.load_rows(db, months=months), spec=spec)
            home = {r[0]: r[1:] for r in db.execute(
                select(Complex.id, Complex.sgg_name, Complex.umd_nm, Complex.lat, Complex.lng))}
        a = fit["alpha"].reset_index(drop=True)
        x = cv_model._design(hedonic, a, hedonic.SPECS[spec], hedonic.stage2_knots(a)).to_numpy()
        ids = [int(i) for i in a["complex_id"]]
        keep = np.array([home[i][0] not in without for i in ids])
        if not keep.any() or any(w not in {home[i][0] for i in ids} for w in without):
            raise SystemExit(f"--without 에 없는 구가 있습니다: {without}")
        self.x = x[keep]
        self.y = a["alpha"].astype(float).to_numpy()[keep]
        self.w = 1 / (a["se_alpha"].astype(float).to_numpy()[keep] ** 2 + float(fit["tau"]) ** 2)
        self.sgg = np.array([home[i][0] for i in ids])[keep]
        self.dong = np.array([f"{home[i][0]} {home[i][1]}" for i in ids])[keep]
        self.lat = np.array([home[i][2] for i in ids], float)[keep]
        self.lng = np.array([home[i][3] for i in ids], float)[keep]
        self.folds = []
        for rep in range(REPS):
            fold = np.random.default_rng(cv_model.SEED + rep).permutation(len(self.y)) % FOLDS
            for k in range(FOLDS):
                tr, te = fold != k, fold == k
                s = np.sqrt(self.w[tr])
                xs = self.x[tr] * s[:, None]
                inv = np.linalg.pinv(xs)
                beta = inv @ (self.y[tr] * s)
                self.folds.append((tr, te, s, xs, inv, self.y[tr] * s - xs @ beta, self.y[te] - self.x[te] @ beta))
        self.err = self.out_of_sample(None)

    def km(self, lat, lng):
        np = self.np
        return np.hypot((self.lng[:, None] - np.asarray(lng)[None]) * KM_LNG,
                        (self.lat[:, None] - np.asarray(lat)[None]) * KM_LAT)

    def rings(self, lat, lng, bands=RINGS):
        d = self.km(lat, lng).min(1)
        return self.np.column_stack([(d <= hi) & ((d > lo) | (lo == 0)) for lo, hi in bands]).astype(float)

    def _plus(self, f):
        """겹마다 후보 열을 얹은 쪽의 시험 오차. 기준에 직교인 몫만 새로 푼다 — 처음부터 푼 것과 같은 답이다."""
        np = self.np
        for tr, te, s, xs, inv, r, e in self.folds:
            if f is None:
                yield te, e, e
                continue
            c = inv @ (f[tr] * s[:, None])
            g = np.linalg.lstsq(f[tr] * s[:, None] - xs @ c, r, rcond=None)[0]
            yield te, e, e - (f[te] - self.x[te] @ c) @ g

    def out_of_sample(self, f):
        out = self.np.zeros(len(self.y))
        for te, _, e in self._plus(f):
            out[te] += e / REPS
        return out

    def gain(self, f) -> float:
        """후보를 얹었을 때 표본 밖 가중 RMSE 의 변화(%)."""
        np = self.np
        a, b = zip(*((np.average(e**2, weights=self.w[te]) ** .5, np.average(p**2, weights=self.w[te]) ** .5)
                     for te, e, p in self._plus(f)))
        return 100 * (np.mean(b) / np.mean(a) - 1)

    def coef(self, f):
        """(계수 %, 아래, 위) — 범위는 법정동으로 묶은 95% 다."""
        np = self.np
        s = np.sqrt(self.w)[:, None]
        xs, fs, ys = self.x * s, f * s, self.y * s[:, 0]
        inv = np.linalg.pinv(xs)
        r, yr = fs - xs @ (inv @ fs), ys - xs @ (inv @ ys)
        bread = np.linalg.inv(r.T @ r)
        b = bread @ (r.T @ yr)
        score = defaultdict(lambda: np.zeros(f.shape[1]))
        for d, row in zip(self.dong, r * (yr - r @ b)[:, None]):
            score[d] += row
        m = np.array(list(score.values()))
        se = np.sqrt(np.diag(bread @ (m.T @ m) @ bread) * len(m) / (len(m) - 1))
        return [tuple(100 * (np.exp(v) - 1) for v in (c, c - 1.96 * e, c + 1.96 * e)) for c, e in zip(b, se)]

    def mean(self, m, err=None):
        return 100 * self.np.average((self.err if err is None else err)[m], weights=self.w[m])

    def rmse(self, m, err=None):
        return 100 * self.np.average((self.err if err is None else err)[m] ** 2, weights=self.w[m]) ** .5


def scores(fd: Field, f) -> dict[str, float]:
    near, ring = f[:, 0] == 1, f.sum(1) > 0
    c = fd.coef(f)
    return {"오차 변화(%)": fd.gain(f), "1km 안 계수(%)": c[0][0], "1~2km 계수(%)": c[1][0],
            "1km 안 평균 잔차(%)": fd.mean(near), "1km 안 오차 ÷ 2km 밖": fd.rmse(near) / fd.rmse(~ring)}


def scattered(fd: Field, rng, n: int):
    picked: list[int] = []
    for i in rng.permutation(len(fd.y)):
        if all(((fd.lng[i] - fd.lng[j]) * KM_LNG) ** 2 + ((fd.lat[i] - fd.lat[j]) * KM_LAT) ** 2 > 1 for j in picked):
            picked.append(int(i))
            if len(picked) == n:
                break
    return fd.rings(fd.lat[picked], fd.lng[picked])


def moved(fd: Field, rng, lat, lng, real):
    """노선째 돌리고 옮긴 것. 1km 안 단지가 실제의 0.6~1.5배인 자리만 쓴다 — 들판에 놓인 것은 견줄 것이 없다."""
    np, want = fd.np, real[:, 0].sum()
    east, north = (lng - lng.mean()) * KM_LNG, (lat - lat.mean()) * KM_LAT
    for _ in range(20_000):
        t, i, k = rng.uniform(0, 2 * np.pi), rng.integers(len(fd.y)), rng.integers(len(lat))
        u, v = east * np.cos(t) - north * np.sin(t), east * np.sin(t) + north * np.cos(t)
        f = fd.rings(fd.lat[i] + (v - v[k]) / KM_LAT, fd.lng[i] + (u - u[k]) / KM_LNG)
        if 0.6 * want <= f[:, 0].sum() <= 1.5 * want and f[real[:, 0] == 1, 0].mean() <= 0.5:
            return f
    raise SystemExit("노선을 옮겨 놓을 자리를 못 찾았습니다")


def main() -> int:
    ap = argparse.ArgumentParser(description="예정 역 둘레의 모델 잔차")
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--spec", default="M2", choices=("M2", "M3"))
    ap.add_argument("--without", nargs="+", default=[], help="빼고 잴 구(예: '안양시 동안구')")
    ap.add_argument("--placebo", type=int, default=0, help="가짜 역을 몇 벌 놓아 볼지(200벌에 1분쯤)")
    args = ap.parse_args()
    if not hedonic.available():
        print("모델 의존성이 없습니다. pip install -r requirements.txt")
        return 1
    warnings.filterwarnings("ignore")
    fd = Field(args.months, args.spec, args.without)
    np = fd.np
    line, name = (np.array([p[j] for p in PLANNED]) for j in (0, 1))
    lat, lng = (np.array([p[j] for p in PLANNED], float) for j in (2, 3))
    f, d = fd.rings(lat, lng), fd.km(lat, lng)
    near, mid = f[:, 0] == 1, f[:, 1] == 1
    far, every = ~(near | mid), np.ones(len(near), bool)
    after = fd.out_of_sample(f)
    print(f"== {args.spec} · 최근 {args.months}개월 · 단지 {len(fd.y):,}곳" + (f" · 뺀 구 {args.without}" if args.without else ""))
    print("표본 밖 잔차(%). 오차는 가중 RMSE, 뒤는 거리대 두 열을 모델에 넣었을 때")
    for label, m in (("1km 안", near), ("1~2km", mid), ("2km 밖", far), ("전체", every)):
        print(f"  {label:<8}{m.sum():>5}곳  평균 {fd.mean(m):+5.1f}  오차 {fd.rmse(m):5.1f} → {fd.rmse(m, after):5.1f}"
              f"  25% 넘게 벗어난 단지 {100 * (abs(fd.err[m]) > .25).mean():3.0f}%")
    print(f"거리대 둘을 넣으면 표본 밖 오차 {fd.gain(f):+.2f}%. 계수(법정동으로 묶은 95% 범위):")
    for bands in (RINGS, FINE):
        g = fd.rings(lat, lng, bands)
        print("  " + " · ".join(f"{lo:g}~{hi:g}km {c[0]:+.1f} ({c[1]:+.1f}~{c[2]:+.1f})" for (lo, hi), c in zip(bands, fd.coef(g))))

    print("역마다 1km 안(가장 가까운 역으로) — 평균 잔차(%)")
    own = d.argmin(1)
    for ln in dict.fromkeys(line):
        cells = [(name[j], (own == j) & near) for j in range(len(name)) if line[j] == ln]
        print(f"  {ln}: " + ", ".join(f"{n} {fd.mean(m):+.0f}({m.sum()})" for n, m in cells if m.sum()))

    # 법정동 고정효과가 든 M3 는 동마다의 평균이 거의 0 이라 줄 세울 것이 없다
    rows = sorted(((fd.mean(fd.dong == x), x) for x in set(fd.dong) if (fd.dong == x).sum() >= 5), reverse=True)
    if args.spec == "M2":
        print("잔차가 큰 법정동(단지 5곳부터, 괄호는 단지 수와 예정 역 2km 안의 몫)")
    for part in (rows[:12], rows[-12:]) if args.spec == "M2" else ():
        print("  " + ", ".join(f"{x} {v:+.0f}({(fd.dong == x).sum()}, {100 * (~far)[fd.dong == x].mean():.0f}%)" for v, x in part))

    if args.placebo:
        real = scores(fd, f)
        for label, make in (("흩은 것", lambda r: scattered(fd, r, len(lat))), ("노선째 옮긴 것", lambda r: moved(fd, r, lat, lng, f))):
            rng, got, count = np.random.default_rng(11), defaultdict(list), []
            for _ in range(args.placebo):
                g = make(rng)
                count.append(g[:, 0].sum())
                for k, v in scores(fd, g).items():
                    got[k].append(v)
            print(f"가짜 역 {args.placebo}벌, {label} (1km 안 단지 가운데 {np.median(count):.0f}곳, 실제 {near.sum()}곳)")
            for k, v in real.items():
                xs = np.array(got[k])
                more = (xs <= v) if k.startswith("오차 변화") else (xs >= v)
                print(f"  {k:<18} 실제 {v:+6.2f} | 가짜 5~95% {np.quantile(xs, .05):+6.2f} ~ {np.quantile(xs, .95):+6.2f}"
                      f" | 실제만큼 센 것 {100 * more.mean():.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
