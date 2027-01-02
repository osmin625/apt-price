"""세그먼트 민감도가 없는 차이를 만들지 않고, 있는 차이를 찾는지.

1. **심은 답** — 묶음마다 다르게 움직이게 만든 거래에서 심은 값이 나오는지, 구 더미를 넣은 numpy 회귀와 같은지.
   비싼 집이 더 팔린 달이 섞여도 그대로인지.
2. **함정** — 모두 똑같이 움직인 거래인데 가격대를 앞 창으로 가르면 '비싼 집이 더 내렸다' 가 나오는지(나와야 함정이
   맞다), 다른 때로 가르면 안 나오는지, 창이 겹치면 가격대 축을 빼는지.
3. **95% 범위** — 같은 동이 같이 움직이는 거래에서 참값을 95% 안팎으로 덮는지, 동을 무시하면 덜 덮는지.
4. **적은 묶음** — 단지가 모자란 묶음을 기준에 섞지 않고 빼는지. 구간 이름이 `pricing` 과 맞는지.
5. **실제 자료** — past.db 가 있으면: 내림 국면의 두 창이 정말 꼭대기와 바닥인지.
"""

from __future__ import annotations

NEEDS_DB = False  # 1~4 는 합성 거래만 쓴다. 5 는 past.db 가 있을 때만

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from app.realestate import past_store as past  # noqa: E402
from app.realestate import pricing  # noqa: E402
from app.realestate.services import segments as sg  # noqa: E402

bad = 0
CHEAP, DEAR = (("가격대", s) for s in sg.AXES["가격대"])
SMALL, LARGE = (("면적", s) for s in sg.AXES["면적"])


def check(ok: bool, what: str) -> None:
    global bad
    print(f"  {'OK  ' if ok else 'FAIL'} {what}")
    bad += not ok


def world(seed: int, effect: dict | None = None, noise: float = 0.06, dong_noise: float = 0.0, n: int = 360,
          deals_per: int = 3) -> tuple[list[sg.Deal], dict[int, sg.Home]]:
    """단지 n곳, 구 4, 구마다 동 15. 가격대 순위는 단지의 참 수준이 정하고 `effect` 가 내림 국면에 얹힌다."""
    rng, effect = np.random.default_rng(seed), effect or {}
    homes, deals = {}, []
    level = rng.normal(0, 0.25, n)
    shared = {d: rng.normal(0, dong_noise) if dong_noise else 0.0 for d in range(60)}
    rank = {c: float((level[c % 4::4] < level[c]).mean()) for c in range(n)}
    for c in range(n):
        dong = c % 60  # 구 = dong % 4
        year = int(rng.choice([1985, 1996, 2006, 2013, 2018]))
        homes[c] = sg.Home(f"g{dong % 4}", f"d{dong}", year, 500)
        for area in (50.0, 75.0, 110.0):
            d = -0.3 + 0.05 * (dong % 4) + shared[dong]
            tags = {("면적", sg.area_of(area)), ("연식", sg.age_of(year, 2021)),
                    CHEAP if rank[c] < 1 / 3 else DEAR if rank[c] >= 2 / 3 else None}
            d += sum(v for k, v in effect.items() if k in tags)
            base = math.log(area * 800) + level[c] - 0.2 * math.log(area / 75)
            for when, shift in ((sg.TIER, 0.0), (sg.FALL.before, 0.1), (sg.FALL.after, 0.1 + d)):
                for _ in range(rng.integers(1, deals_per + 1)):
                    price = math.exp(base + shift + rng.normal(0, noise))
                    deals.append(sg.Deal(c, str(rng.choice(sorted(sg.months(when)))), area, 5, price, ""))
    return deals, homes


def dummies(rows: list[sg.Cell], cols: list[tuple[str, str]]) -> np.ndarray:
    """따로 쓴 답 — 구마다 상수를 넣고 무게의 제곱근을 곱해 푼다."""
    gus = sorted({r.sgg for r in rows})
    x = np.array([[float(r.sgg == g) for g in gus] + [float(r.labels[a] == s) for a, s in cols] for r in rows])
    w = np.sqrt([r.weight for r in rows])
    beta = np.linalg.lstsq(x * w[:, None], np.array([r.change for r in rows]) * w, rcond=None)[0]
    return 100 * (np.exp(beta[len(gus):]) - 1)


def check_planted() -> None:
    print("== 1. 심은 답 ==")
    effect = {CHEAP: 0.06, LARGE: 0.05, ("연식", "5년 이하"): -0.04}
    deals, homes = world(1, effect, noise=0.02)
    got = sg.measure(deals, homes, sg.FALL)["each"]
    off = {k: round(v["value"] - 100 * (math.exp(effect.get(k, 0.0)) - 1), 2) for k, v in got.items()}
    check(len(got) == 8 and max(map(abs, off.values())) < 1.0, f"여덟 묶음이 심은 값과 1%p 안에서 같다(가장 먼 것 {max(off.values(), key=abs)})")
    rows = sg.cells(deals, homes, sg.FALL, sg.tiers(deals, homes))
    gap = np.abs(dummies(rows, list(got)) - [v["value"] for v in got.values()]).max()
    check(gap < 1e-8, f"구 더미를 넣은 numpy 회귀와 같다({gap:.0e})")
    # 뒤 창에서 큰 집만 더 팔려도(같은 값으로) 단순 평균가는 뛰지만 이 값은 그대로여야 한다
    late = sg.months(sg.FALL.after)
    more = deals + [d for d in deals if d.ym in late and d.area > 100] * 3
    again = sg.measure(more, homes, sg.FALL)["each"]
    mean = lambda ds: math.log(np.mean([d.price for d in ds if d.ym in late]))
    check(mean(more) - mean(deals) > 0.1 and abs(again[LARGE]["value"] - got[LARGE]["value"]) < 0.5,
          "뒤에 큰 집이 더 팔려 평균가가 뛰어도 값이 그대로다")


def check_trap() -> None:
    print("\n== 2. 가격대를 앞 창으로 가르는 함정 ==")
    wrong, right = [], []
    for seed in range(20):
        deals, homes = world(100 + seed, noise=0.15, deals_per=2)
        for store, window in ((wrong, sg.FALL.before), (right, sg.TIER)):
            r = sg.compare(sg.cells(deals, homes, sg.FALL, sg.tiers(deals, homes, window)))["each"]
            store.append(r[DEAR]["value"] - r[CHEAP]["value"])
    check(np.mean(wrong) < -3, f"모두 똑같이 내렸는데 앞 창으로 가르면 비싼 쪽이 더 내린 것처럼 나온다({np.mean(wrong):+.1f}%)")
    check(abs(np.mean(right)) < 1, f"다른 때로 가르면 안 나온다({np.mean(right):+.1f}%)")
    deals, homes = world(3)
    for w in (sg.FALL.before, ("202111", "202201"), sg.FALL.after):
        check(CHEAP not in sg.measure(deals, homes, sg.FALL, window=w)["each"], f"창이 겹치면({w[0]}~{w[1]}) 가격대를 안 낸다")
    check(not sg.overlaps(sg.TIER, sg.FALL.before) and not sg.overlaps(sg.TIER, sg.FALL.after)
          and CHEAP in sg.measure(deals, homes, sg.FALL)["each"], "지금 쓰는 창은 내림 국면과 안 겹친다")


def check_range() -> None:
    print("\n== 3. 95% 범위가 참값을 덮나 ==")
    hit, alone, n = 0, 0, 0
    for seed in range(60):
        deals, homes = world(1000 + seed, {CHEAP: 0.05}, dong_noise=0.05, n=240, deals_per=2)
        # 연식·가격대는 단지의 성질이라 동의 몫을 나눠 갖는다. 단지를 동마다 한 묶음으로 몰아 둬야 문제가 드러난다
        homes = {c: h._replace(build_year=(1996, 2006, 2018)[int(h.dong[1:]) % 3]) for c, h in homes.items()}
        rows = sg.cells(deals, homes, sg.FALL, sg.tiers(deals, homes))
        lone = [r._replace(dong=f"{r.complex_id}") for r in rows]
        for store, data in (("hit", rows), ("alone", lone)):
            r = sg.compare(data)["each"]
            ok = sum(v["low"] <= (100 * (math.exp(0.05) - 1) if k == CHEAP else 0) <= v["high"] for k, v in r.items())
            if store == "hit":
                hit, n = hit + ok, n + len(r)
            else:
                alone += ok
    check(0.90 <= hit / n <= 0.985, f"동이 같이 움직여도 {100 * hit / n:.0f}% 덮는다({n}번)")
    check(alone / n < hit / n - 0.04, f"동을 무시하고 단지로만 묶으면 덜 덮는다({100 * alone / n:.0f}%)")


def check_thin() -> None:
    print("\n== 4. 적은 묶음과 구간 이름 ==")
    deals, homes = world(5, {LARGE: 0.5}, noise=0.02)
    rows = [r for r in sg.cells(deals, homes, sg.FALL, sg.tiers(deals, homes))
            if r.labels["면적"] != LARGE[1] or r.complex_id < sg.MIN_HOMES - 5]
    r = sg.compare(rows)
    check(LARGE not in r["each"] and r["thin"].get(LARGE, 0) > 0, f"단지가 {sg.MIN_HOMES}곳이 안 되는 묶음은 안 낸다")
    clean = sg.compare([c for c in rows if c.labels["면적"] != LARGE[1]])
    check(r["each"] == clean["each"] and r["cells"] == clean["cells"] < len(rows), "그 집들이 기준 묶음에 섞이지 않는다")
    check("why" in sg.measure([d for d in deals if d.complex_id < 20], homes, sg.FALL), "전부 적으면 못 잰다고 한다")
    check("why" in sg.compare([]), "빈 표본도 못 잰다고 한다")
    check(set(sg._AREA) == set(pricing.AREA_BANDS) and set(sg._AGE) == set(pricing.AGE_BANDS),
          "면적·연식 구간이 pricing 의 것을 빠짐없이 담는다")
    check({*sg._AREA.values()} == {*sg.AXES["면적"], sg.BASE["면적"]}
          and {*sg._AGE.values()} - {None} == {*sg.AXES["연식"], sg.BASE["연식"]}, "묶은 이름이 축의 이름과 같다")
    check([sg.area_of(a) for a in (59.99, 60.0, 84.99, 85.0)] == ["60㎡ 미만", "60~85㎡", "60~85㎡", "85㎡ 이상"]
          and [sg.age_of(2021 - k, 2021) for k in (5, 6, 11, 20, 21, 31)]
          == ["5년 이하", "6~10년", "11~20년", "11~20년", "21~30년", "30년 초과"], "경계의 값이 맞는 묶음에 든다")


def month_level(unit: np.ndarray, month: np.ndarray, y: np.ndarray, k: int) -> np.ndarray:
    """집(단지·면적)을 고정한 달마다의 수준. 번갈아 평균을 빼서 푼다."""
    b = np.zeros(k)
    for _ in range(500):
        a = np.bincount(unit, y - b[month]) / np.bincount(unit)
        new = np.bincount(month, y - a[unit], k) / np.bincount(month, minlength=k)
        new -= new[0]
        if np.abs(new - b).max() < 1e-7:
            return new
        b = new
    return b


def extremes(level: dict[str, float]) -> tuple[sg.Window, sg.Window]:
    """석 달 평균이 가장 높은 때와, 그 뒤 가장 낮은 때."""
    ms = sorted(level)
    avg = {(ms[i], ms[i + 2]): sum(level[m] for m in ms[i:i + 3]) for i in range(len(ms) - 2)}
    top = max(avg, key=avg.get)
    return top, min((w for w in avg if w[0] > top[1]), key=avg.get)


def check_real() -> None:
    print("\n== 5. 실제 자료 ==")
    ms = past.months()
    fake = {m: -abs(i - 10) for i, m in enumerate(ms)}
    check(extremes(fake)[0] != sg.FALL.before, "꼭대기가 다른 달이면 걸린다")
    try:
        db = past.reader()
    except past.PastMissing:
        print("  [--] past.db 가 없어 건너뜀(CI)")
        return
    from sqlalchemy import select

    p = past.PastTrade
    with db:
        rows = db.execute(select(p.sgg_cd, p.umd_nm, p.apt_nm, p.exclusive_area, p.deal_ym, p.deal_amount)
                          .where(p.dup_no == 0, p.deal_type != "직거래")).all()
    at, unit = {m: i for i, m in enumerate(ms)}, {}
    u = np.array([unit.setdefault((r[0], r[1], pricing.name_key(r[2]), pricing.area_type_key(r[3])), len(unit)) for r in rows])
    level = month_level(u, np.array([at[r[4].replace("-", "")] for r in rows]), np.log([r[5] for r in rows]), len(ms))
    top, low = extremes(dict(zip(ms, level)))
    check((top, low) == (sg.FALL.before, sg.FALL.after), f"내림 국면의 두 창이 같은 집 값의 꼭대기·바닥이다({top} → {low})")


def main() -> int:
    check_planted()
    check_trap()
    check_range()
    check_thin()
    check_real()
    print("\n이상 없음" if not bad else f"\n[X] 실패 {bad}개")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
