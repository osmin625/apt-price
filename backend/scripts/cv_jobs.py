"""업무지구 — 일자리에 가까운 단지가 지금 모델의 추정보다 비싼가, 일하는 사람은 실제로 얼마나 멀리서 오나.

사용법 (backend/ 에서, DB 사본에 `DATABASE_URL` 을 걸고):
    python -m scripts.cv_jobs                          # M2, 최근 12개월
    python -m scripts.cv_jobs --spec M3 --months 36
    python -m scripts.cv_jobs --who                    # 업무지구마다 일하는 사람이 어디 사나
    python -m scripts.cv_jobs --which                  # 가격이 어느 업무지구를 따라가나
    python -m scripts.cv_jobs --placebo 200            # 일자리 지도를 돌리고 옮긴 가짜와 견준다
    python -m scripts.cv_jobs --samsung filed|split|none

무엇을 왜 이렇게 쟀는지와 결과는 docs/model/jobs.md 에 있다.
"""

from __future__ import annotations

import argparse
import csv
import sys
import warnings
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal  # noqa: E402
from app.realestate.models import Complex  # noqa: E402
from app.realestate.planned import KM_LAT, KM_LNG  # noqa: E402
from app.realestate.services import hedonic  # noqa: E402
from scripts.cv_planned import Field  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data" / "manual"

# 삼성전자는 국민연금에 본사(매탄동) 한 곳으로 신고한다. 사업장별 인원은 공표된 것이 없다 — split 은 **가정**이고,
# 그래서 셋을 다 재서 결론이 바뀌는지만 본다. 좌표는 카카오 장소 검색의 사업장 자리다.
SAMSUNG = 126_193
SITES = (("수원시 영통구", 37.2552, 127.0515, 40_000), ("용인시 기흥구", 37.2289, 127.0808, 20_000),
         ("화성시", 37.2190, 127.0680, 35_000), ("평택시", 37.0357, 127.0534, 20_000))

# 이름이 알려진 업무지구 — 가격이 어느 곳까지의 거리를 따라가는지 줄 세울 때 쓴다(`--which`).
# 경기 쪽 자리는 일자리 표에서 반경 1.5km 안에 2만 명이 넘는지 실행할 때 확인한다.
CENTERS = (("강남", 37.498, 127.028), ("여의도", 37.522, 126.924), ("광화문·종로", 37.570, 126.980), ("가산·구로", 37.480, 126.883),
           ("판교", 37.401, 127.108), ("과천 지식정보타운", 37.414, 126.977), ("안양 평촌·인덕원", 37.400, 126.964), ("군포·안양 공단", 37.368, 126.948),
           ("수원 삼성", 37.255, 127.051), ("기흥·화성 반도체", 37.224, 127.071), ("동탄", 37.200, 127.097), ("평택 고덕", 37.036, 127.053),
           ("이천 하이닉스", 37.283, 127.486), ("안산 반월공단", 37.315, 126.790))
WORKS = ("서울 강남구", "서울 서초구", "성남시 분당구", "수원시 영통구", "화성시", "용인시 기흥구", "안양시 동안구", "군포시", "과천시", "평택시", "이천시")
BANDS = ((0, 2), (2, 4), (4, 7), (7, 10))
KAPPAS = (1.5, 2, 3, 5, 8, 12)


def points(samsung: str, seoul: bool = True, pay: str = "workers"):
    """(시군구, 위도, 경도, 사람 수). pay 는 평균 월급이 그만큼 넘는 회사의 사람만(w400·w500·w550) 또는 그 나머지(-w500).
    구마다의 합은 국가교통조사의 출근 도착량에 맞춘다 — 본사 신고의 쏠림이 구 사이에서는 풀린다."""
    import numpy as np

    with open(DATA / "jobs_202611.csv", encoding="utf-8") as f:
        rows = [(r["sgg"], float(r["lat"]), float(r["lng"]), float(r["workers"]),
                 float(r["workers"]) - float(r[pay[1:]]) if pay[0] == "-" else float(r[pay])) for r in csv.DictReader(f)]
    if samsung == "filed":
        rows.append((*SITES[0][:3], SAMSUNG, SAMSUNG * (pay[0] != "-")))
    elif samsung == "split":
        rows += [(*s, s[3] * (pay[0] != "-")) for s in SITES]  # 평균 월급이 가장 높은 묶음에 든다
    arrive, got = defaultdict(float), defaultdict(float)
    for _, work, n in commute():
        arrive[work] += n
    for g, _, _, n, _ in rows:
        got[g] += n
    if missing := sorted(g for g in got if not arrive[g]):
        raise SystemExit(f"통근 표에 없는 시군구: {missing}")
    rows = [(g, a, b, n * arrive[g] / got[g]) for g, a, b, _, n in rows if n and (seoul or not g.startswith("서울"))]
    return np.array([r[0] for r in rows]), *(np.array([r[i] for r in rows], float) for i in (1, 2, 3))


def commute():
    with open(DATA / "commute_2021.csv", encoding="utf-8") as f:
        return [(r["home"], r["work"], float(r["trips"])) for r in csv.DictReader(f)]


def decay(samsung: str, homes=None, trips=None):
    """가격을 안 보고 통근만으로 잰 거리 감쇠. 사는 구마다 '어느 구로 가나' 의 가능도를 가장 크게 하는 κ."""
    import numpy as np

    gu, la, lo, n = points(samsung)
    if homes is None:
        with SessionLocal() as db:
            homes = [(s if not s.startswith("화성시") else "화성시", a, b, h or 300) for s, a, b, h in db.execute(
                select(Complex.sgg_name, Complex.lat, Complex.lng, Complex.household_count).where(Complex.lat.is_not(None)))]
    names, works = sorted({h[0] for h in homes}), sorted(set(gu))
    real = np.zeros((len(names), len(works)))
    for a, b, t in trips or commute():
        if a in names and b in works:
            real[names.index(a), works.index(b)] += t
    if (real.sum(1) == 0).any():
        raise SystemExit(f"통근 표에 없는 사는 곳: {[a for a, t in zip(names, real.sum(1)) if not t]}")
    hg, hw = np.array([names.index(h[0]) for h in homes]), np.array([h[3] for h in homes], float)
    d = np.hypot((np.array([h[2] for h in homes])[:, None] - lo) * KM_LNG, (np.array([h[1] for h in homes])[:, None] - la) * KM_LAT)
    at = np.array([works.index(g) for g in gu])
    out = []
    for k in np.arange(2, 20.1, 0.5):
        pull = np.zeros((len(homes), len(works)))
        e = np.exp(-d / k) * n
        for j in range(len(works)):
            pull[:, j] = e[:, at == j].sum(1)
        p = np.array([(pull[hg == i] * hw[hg == i][:, None]).sum(0) for i in range(len(names))])
        p /= p.sum(1, keepdims=True)
        out.append((float((real * np.log(p)).sum()), float(k), p))
    _, k, p = max(out, key=lambda t: t[0])
    return k, names, works, real, p


def reach(fd: Field, la, lo, n, k):
    """단지마다 거리로 깎아 더한 일자리 수의 로그(밑 2) — 계수가 '닿는 일자리가 두 배면 몇 %' 로 읽힌다."""
    np = fd.np
    return np.log2(np.exp(-fd.km(la, lo) / k) @ n + 1)[:, None]


def peaks(la, lo, n, top: int, apart: float = 3.0, r: float = 1.5):
    """반경 1.5km 안의 일자리가 많은 자리를 서로 3km 넘게 떨어뜨려 고른다."""
    import numpy as np

    d = np.hypot((lo[:, None] - lo) * KM_LNG, (la[:, None] - la) * KM_LAT)
    near = (d <= r) @ n
    got = []
    for i in np.argsort(-near):
        if all(d[i, j] > apart for j, _ in got):
            got.append((i, near[i]))
            if len(got) == top:
                break
    return got


def coarse(la, lo, n, km=1.0):
    """가짜를 수백 벌 놓을 때만 쓰는 1km 칸."""
    import numpy as np

    c = defaultdict(lambda: np.zeros(3))
    for a, b, w in zip(la, lo, n):
        c[round(a * KM_LAT / km), round(b * KM_LNG / km)] += (a * w, b * w, w)
    v = np.array(list(c.values()))
    return v[:, 0] / v[:, 2], v[:, 1] / v[:, 2], v[:, 2]


def who(args) -> int:
    """어느 업무지구로 일하러 가는 사람이 어디 사나 — 통근 표 그대로. 끝에서 사는 구의 가격 수준과 나란히 놓는다."""
    import numpy as np

    trips, out, into = defaultdict(float), defaultdict(float), defaultdict(float)
    for a, b, t in commute():
        trips[a, b] += t
        out[a] += t
        into[b] += t
    with SessionLocal() as db:
        code = {c: "화성시" if s.startswith("화성시") else s for c, s in db.execute(select(Complex.sgg_cd, Complex.sgg_name).distinct())}
        homes = sorted(set(code.values()))
        fit = hedonic.fit(hedonic.load_rows(db, months=args.months), spec="M1")["alpha"]
    if gone := [h for h in homes if not out[h]]:
        raise SystemExit(f"통근 표에 없는 사는 곳: {gone}")
    print("일하는 곳마다 — 그곳에서 일하는 수도권 사람 가운데 어디 사나(%). 괄호는 그 사는 곳의 통근자 가운데 그리로 가는 몫(%)")
    for w in WORKS:
        top = sorted(homes, key=lambda h: -trips[h, w])[:6]
        print(f"  {w:<9} 우리 지역 {100 * sum(trips[h, w] for h in homes) / into[w]:.0f}% | "
              + ", ".join(f"{h} {100 * trips[h, w] / into[w]:.0f} ({100 * trips[h, w] / out[h]:.0f})" for h in top))
    fit["home"] = fit["sgg_cd"].map(code)
    price = fit.groupby("home")["alpha"].median()
    south = [f"서울 {g}" for g in ("강남구", "서초구", "송파구")]
    table = {h: (100 * (np.exp(price[h] - price.median()) - 1), 100 * sum(trips[h, w] for w in south) / out[h],
                 100 * trips[h, "성남시 분당구"] / out[h], 100 * trips[h, h] / out[h]) for h in homes}
    print("사는 곳마다 — 가격 수준(면적·층·시점만 맞춘 단지 중위, 구들의 중위 대비 %) · 강남3구로 가는 몫 · 분당 · 제 구 안")
    for h, v in sorted(table.items(), key=lambda t: -t[1][0]):
        print(f"  {h:<9} {v[0]:+5.0f}%  강남3구 {v[1]:4.1f}  분당 {v[2]:4.1f}  제 구 {v[3]:4.1f}")
    v = np.array(list(table.values())).T
    rank = lambda x: np.argsort(np.argsort(x))  # noqa: E731
    print(f"가격 수준과의 순위 상관({len(homes)}곳): " + " · ".join(
        f"{k} {np.corrcoef(rank(v[0]), rank(x))[0, 1]:+.2f}" for k, x in (("강남3구 몫", v[1]), ("강남3구+분당 몫", v[1] + v[2]), ("제 구 안 몫", v[3]))))
    return 0


def far(fd: Field, a, b):
    """한 곳까지의 거리 — 로그와 그 제곱. 첫 열의 계수는 거리가 두 배 멀 때의 값이다."""
    z = fd.np.log2(fd.km([a], [b])[:, 0] + 1)
    return fd.np.column_stack([z - z.mean(), (z - z.mean()) ** 2])


def which(args) -> int:
    """강남까지 전철 시간을 뺀 모델에 업무지구까지의 직선거리를 하나씩 넣어 줄을 세운다. 모양은 거리의 로그와 그 제곱이다."""
    fd = Field(args.months, args.spec, [], keep_planned=True, region=not args.no_region, drop=("gangnam_min",))
    full = Field(args.months, args.spec, [], keep_planned=True, region=not args.no_region)
    np = fd.np
    _, la, lo, n = points(args.samsung)
    rmse = lambda f: float(np.average(f.err**2, weights=f.w)) ** .5  # noqa: E731
    print(f"== {args.spec} · 최근 {args.months}개월" + (" · 지역 더미 없이" if args.no_region else "")
          + f" · 강남 전철 시간을 뺀 모델이 기준. 그 시간을 넣으면 {100 * (rmse(full) / rmse(fd) - 1):+.2f}%")
    cols, out = {}, []
    for name, a, b in CENTERS:
        jobs = n[np.hypot((lo - b) * KM_LNG, (la - a) * KM_LAT) <= 1.5].sum()
        if jobs < 20_000:
            raise SystemExit(f"{name}: 반경 1.5km 에 일자리가 {jobs:,.0f}명뿐입니다 — 자리를 다시 보세요")
        cols[name] = far(fd, a, b)
        out.append((fd.gain(cols[name]), full.gain(cols[name]), fd.coef(cols[name][:, :1])[0], name, jobs))
    print("하나씩 넣으면(오차가 많이 줄수록 가격이 그곳을 따라간다). 계수는 거리가 두 배 멀 때의 %")
    for g, h, c, name, jobs in sorted(out):
        print(f"  {name:<12} 오차 {g:+.2f}%  · 강남 전철 시간이 든 모델에 얹으면 {h:+.2f}%  · 두 배 멀면 {c[0]:+.1f} ({c[1]:+.1f}~{c[2]:+.1f})  [{jobs:,.0f}명]")
    # 지도에 3km 마다 점을 찍어 같은 것을 재 본다. 남북 기울기만으로도 오차는 줄기 때문에, 그곳이 특별한지는
    # 아무 점이나 찍었을 때와 견줘야 안다
    grid = [(a, b) for a in np.arange(36.95, 37.63, 3 / KM_LAT) for b in np.arange(126.70, 127.55, 3 / KM_LNG)]
    for label, f in (("강남 시간을 뺀 모델", fd), ("강남 시간이 든 모델", full)):
        g = np.array([f.gain(far(f, *at)) for at in grid])
        top = ", ".join(f"{grid[i][0]:.2f},{grid[i][1]:.2f} {g[i]:+.2f}%" for i in np.argsort(g)[:6])
        print(f"지도의 점 {len(grid)}곳 — {label}에서 가장 많이 줄이는 자리 {top}")
        print("  그보다 더 줄이는 점의 비율: " + ", ".join(
            f"{name} {100 * (g <= f.gain(cols[name])).mean():.0f}%" for name in ("강남", "판교", "과천 지식정보타운", "수원 삼성", "기흥·화성 반도체", "동탄")))
    picked, left, best = [], dict(cols), 0.0
    while left and len(picked) < 4:
        g, name = min((fd.gain(np.hstack([*(cols[p] for p in picked), v])), k) for k, v in left.items())
        if g > best - 0.1:
            break
        picked, best = [*picked, name], g
        del left[name]
        print(f"  차례로 더하기 {' + '.join(picked)}: {g:+.2f}%")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="업무지구와 단지 가격")
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--spec", default="M2", choices=("M2", "M3"))
    ap.add_argument("--samsung", default="split", choices=("filed", "split", "none"))
    ap.add_argument("--placebo", type=int, default=0)
    ap.add_argument("--pay", default="workers", help="가짜와 견줄 일자리(workers·w400·w500·w550·-w500)")
    ap.add_argument("--top", type=int, default=16, help="일자리 봉우리를 몇 곳까지 볼지")
    ap.add_argument("--no-region", action="store_true", help="구·법정동 더미를 걷고 잰다 — 지역 사이의 차이까지 일자리에 맡겨 본다")
    ap.add_argument("--change", nargs=3, metavar=("시작", "가르는달", "끝"), help="수준 대신 두 기간 사이에 오른 폭")
    ap.add_argument("--who", action="store_true", help="업무지구마다 일하는 사람이 어디 사는지")
    ap.add_argument("--which", action="store_true", help="이름난 업무지구를 하나씩 넣어 줄을 세운다")
    ap.add_argument("--brief", action="store_true", help="봉우리마다의 표를 건너뛴다")
    args = ap.parse_args()
    if not hedonic.available():
        print("모델 의존성이 없습니다. pip install -r requirements.txt")
        return 1
    warnings.filterwarnings("ignore")
    if args.who:
        return who(args)
    if args.which:
        return which(args)
    fd = Field(args.months, args.spec, [], args.change, keep_planned=True, region=not args.no_region)
    np = fd.np
    say = lambda c: f"{c[0]:+.1f} ({c[1]:+.1f}~{c[2]:+.1f})"  # noqa: E731
    print(f"== {args.spec} · 최근 {args.months}개월 · 단지 {len(fd.y):,}곳 · 삼성전자 {args.samsung}"
          + (" · 지역 더미 없이" if args.no_region else "") + (" · 오른 폭 {} ~ {} ~ {}".format(*args.change) if args.change else ""))
    k0, names, works, real, p = decay(args.samsung)
    share = real / real.sum(1, keepdims=True)
    print(f"통근으로 잰 거리 감쇠 κ = {k0:g}km (사는 구 × 일하는 구 비율의 상관 {np.corrcoef(share.ravel(), p.ravel())[0, 1]:.2f})")

    print("닿는 일자리가 두 배일 때 단지 가격(%), 괄호는 법정동으로 묶은 95%. 뒤는 표본 밖 오차의 변화")
    for label, seoul in (("서울 넣고", True), ("경기만", False)):
        _, la, lo, n = points(args.samsung, seoul)
        for k in sorted({*KAPPAS, k0}):
            x = reach(fd, la, lo, n, k)
            print(f"  {label} κ={k:>4g}km{' *' if k == k0 else '  '} {say(fd.coef(x)[0]):<26} 오차 {fd.gain(x):+.2f}%"
                  f"  (단지 사이 5~95% 폭 {np.quantile(x, .95) - np.quantile(x, .05):.1f}배승)")

    print("월급이 높은 회사의 일자리만(경기만) — 회사 평균 월급 400·500·550만원 넘는 곳, 그리고 500만원 안 되는 곳")
    for pay in ("w400", "w500", "w550", "-w500"):
        _, la, lo, n = points(args.samsung, False, pay)
        for k in sorted({2, 3, 5, 8, k0}):
            x = reach(fd, la, lo, n, k)
            print(f"  {pay:<6} κ={k:g}km {say(fd.coef(x)[0]):<24} 오차 {fd.gain(x):+.2f}%")
    for k in sorted({3, 5, 8, k0}):
        x = np.hstack([reach(fd, *points(args.samsung, False, p)[1:], k) for p in ("w500", "-w500")])
        a, b = fd.coef(x)
        print(f"  둘을 함께 κ={k:g}km  높은 쪽 {say(a)} · 나머지 {say(b)} · 오차 {fd.gain(x):+.2f}%")

    gu, la, lo, n = points(args.samsung, seoul=False)
    print("일자리 봉우리(반경 1.5km) — 단지에서 가까운 것만. 거리대 계수(%)는 10km 밖과 견준 것")
    for i, near in () if args.brief else peaks(la, lo, n, args.top * 2):
        d = fd.km([la[i]], [lo[i]])[:, 0]
        if (d <= 7).sum() < 40:
            continue
        f = np.column_stack([(d <= hi) & ((d > a) | (a == 0)) for a, hi in BANDS]).astype(float)
        ok = f.sum(0) >= 8
        c = iter(fd.coef(f[:, ok]))
        print(f"  {gu[i]:<9} {la[i]:.3f},{lo[i]:.3f} {near:>8,.0f}명 오차 {fd.gain(f[:, ok]):+.2f}%  "
              + " · ".join(f"{a}~{b}km {say(next(c))} [{int(m)}]" if good else f"{a}~{b}km - [{int(m)}]"
                           for (a, b), good, m in zip(BANDS, ok, f.sum(0))))

    # 봉우리 여덟 곳까지의 거리를 저마다 한 열로(e^(-d/κ)) — 업무지구마다 값이 달라도 되게 푼다. 가짜는 단지 자리 여덟 곳
    near8 = [i for i, _ in peaks(la, lo, n, 40) if (fd.km([la[i]], [lo[i]])[:, 0] <= 7).sum() >= 40][:8]
    eight = lambda a, b: np.exp(-fd.km(a, b) / k0)  # noqa: E731
    real8 = fd.gain(eight(la[near8], lo[near8]))
    print(f"큰 봉우리 여덟 곳({', '.join(f'{gu[i]} {la[i]:.2f},{lo[i]:.2f}' for i in near8)})을 저마다 한 열로: 오차 {real8:+.2f}%")
    if args.placebo:
        rng, fake = np.random.default_rng(7), []
        for _ in range(args.placebo):
            pick: list[int] = []
            for i in rng.permutation(len(fd.y)):
                if all(np.hypot((fd.lng[i] - fd.lng[j]) * KM_LNG, (fd.lat[i] - fd.lat[j]) * KM_LAT) > 3 for j in pick):
                    pick.append(int(i))
                    if len(pick) == 8:
                        break
            fake.append(fd.gain(eight(fd.lat[pick], fd.lng[pick])))
        print(f"  아무 데나 찍은 여덟 곳이 이만큼 줄인 것 {100 * (np.array(fake) <= real8).mean():.1f}% (가짜 중위 {np.median(fake):+.2f}%)")
        la, lo, n = coarse(*points(args.samsung, False, args.pay)[1:])
        rng, c0 = np.random.default_rng(11), (fd.lat.mean(), fd.lng.mean())
        ks = sorted({2, 3, 5, k0})
        got = {k: [] for k in ks}
        for _ in range(args.placebo):
            t, s, i = rng.uniform(0, 2 * np.pi), rng.choice([-1, 1]), rng.integers(len(fd.y))
            e, m = (lo - c0[1]) * KM_LNG * s, (la - c0[0]) * KM_LAT
            # 가운데를 아무 단지로 절반만 옮긴다 — 다 옮기면 일자리가 단지 밖 들판으로 나간다
            at = (c0[0] + (e * np.sin(t) + m * np.cos(t)) / KM_LAT + (fd.lat[i] - c0[0]) / 2,
                  c0[1] + (e * np.cos(t) - m * np.sin(t)) / KM_LNG + (fd.lng[i] - c0[1]) / 2)
            for k in ks:
                x = reach(fd, *at, n, k)
                got[k].append((fd.gain(x), fd.coef(x)[0][0]))
        print(f"일자리 지도(경기만, {args.pay})를 통째로 돌리고 옮긴 가짜 {args.placebo}벌")
        for k in ks:
            x, g = reach(fd, la, lo, n, k), np.array(got[k])
            a, b = fd.gain(x), fd.coef(x)[0][0]
            print(f"  κ={k:g}km 오차 {a:+.2f}% — 가짜가 이만큼 줄인 것 {100 * (g[:, 0] <= a).mean():.1f}%"
                  f" · 계수 {b:+.1f}% — 가짜가 이만큼 큰 것 {100 * (g[:, 1] >= b).mean():.1f}%"
                  f" (가짜 5~95% {np.quantile(g[:, 1], .05):+.1f}~{np.quantile(g[:, 1], .95):+.1f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
