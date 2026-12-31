"""규제지역 이력표(`services/zone_history.py`)와 전례 계산(`services/precedent.py`)이 맞는지.

## 왜

전례는 숫자 하나하나가 그럴듯해서 틀려도 티가 안 난다. 구 하나를 '안 묶인 쪽' 에 잘못 넣으면 벌어진 폭이 조용히
달라지고, 한 달을 밀어 적으면 지정 직전의 몰림이 '지정 뒤' 로 들어간다. 지금 나오는 값을 얼려 두지 않는다 — 기대값은
밖에서 온다.

1. **표의 모양** — 출처가 https 인가, 묶이지 않은 것을 풀거나 묶인 것을 또 묶지 않았나, 발표가 효력보다 앞인가.
2. **그날의 명단** — 어느 날에 어디가 묶여 있었는지를 이 파일에 **따로** 적어 두고 견준다. 지금 상태는
   대출 규칙표(`policy_rules.py`)와 같아야 한다.
3. **답을 아는 계열** — 묶인 쪽을 40% 줄여 심으면 −40 이 나오나. 직전에 몰린 만큼은 전년 비교에 안 들어가나.
4. **견줄 폭** — 아무 일도 없는 계열에서 지정이 10~90% 밖에 떨어지는 일이 다섯에 하나쯤인가. 규제가 바뀐 달이
   그 폭에 섞이지 않나.
5. **경계 가격** — 큰 집이 덜 팔린 것을 값이 내린 것으로 읽지 않나, 95% 범위가 참값을 덮나.
6. **걸리는 것까지** — 표와 계산을 일부러 틀리게 하면 위의 검사가 걸리는가.
"""

from __future__ import annotations

NEEDS_DB = False

import dataclasses
import math
import random
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.realestate.clients.molit import DISTRICTS  # noqa: E402
from app.realestate.services import policy_rules  # noqa: E402
from app.realestate.services import precedent as pc  # noqa: E402
from app.realestate.services import zone_history as zh  # noqa: E402
from app.realestate.services.zone_history import ADJUSTED, HISTORY, OVERHEATED, PERMIT  # noqa: E402

fails: list[str] = []


def check(ok: bool, what: str) -> bool:
    print(f"  [{'OK' if ok else 'FAIL'}] {what}")
    if not ok:
        fails.append(what)
    return ok


JANGAN, GWONSEON, PALDAL, YEONGTONG = "41111", "41113", "41115", "41117"
MANAN, DONGAN, GWACHEON, OSAN, GUNPO, UIWANG = "41171", "41173", "41290", "41370", "41410", "41430"
CHEOIN, GIHEUNG, SUJI = "41461", "41463", "41465"
MANSE, HYOHAENG, BYEONGJEOM, DONGTAN = "41591", "41593", "41595", "41597"
OLD = {JANGAN, GWONSEON, PALDAL, YEONGTONG, MANAN, DONGAN, GWACHEON, OSAN, GUNPO, UIWANG, CHEOIN, GIHEUNG, SUJI}
HWA = {MANSE, HYOHAENG, BYEONGJEOM, DONGTAN}

# 그날의 명단을 표와 **따로** 적은 것(전체, 일부). 근거는 그날 기준의 현황표다 — 2019-06-01 과 2021-12 는 세무 매체가
# 실은 국토교통부 현황표, 2008-12 와 2023-02 는 '남은 곳이 어디뿐' 이라는 발표.
ROLL: tuple[tuple[str, str, set[str], set[str]], ...] = (
    ("2007-01-01", OVERHEATED, OLD | HWA, set()),
    ("2008-12-31", OVERHEATED, set(), set()),
    ("2017-01-01", ADJUSTED, {GWACHEON}, HWA),
    ("2019-06-01", ADJUSTED, {GWACHEON, DONGAN, PALDAL, SUJI, GIHEUNG}, {YEONGTONG, JANGAN} | HWA),
    ("2019-06-01", OVERHEATED, {GWACHEON}, set()),
    ("2020-03-31", ADJUSTED, OLD - {OSAN, GUNPO, CHEOIN}, HWA),
    ("2021-12-31", ADJUSTED, (OLD | HWA) - {CHEOIN}, {CHEOIN}),
    ("2021-12-31", OVERHEATED, OLD - {OSAN, CHEOIN}, HWA),
    ("2022-08-01", ADJUSTED, OLD - {CHEOIN}, {CHEOIN} | HWA),
    ("2022-12-01", ADJUSTED, {GWACHEON}, set()),
    ("2022-12-01", OVERHEATED, {GWACHEON}, set()),
    ("2023-02-01", ADJUSTED, set(), set()),
    ("2023-02-01", OVERHEATED, set(), set()),
    ("2025-10-17", PERMIT, set(), set()),
)


def shape_faults(history) -> list[str]:
    """표의 줄 하나하나와, 줄끼리의 앞뒤."""
    out = []
    known = set(DISTRICTS) | {zh.HWASEONG}
    now: dict[tuple[str, str], str] = {}
    days = [c.day for c in history]
    if days != sorted(days):
        out.append("날짜 순서")
    for c in history:
        where = f"{c.day} {c.zone}"
        if c.zone not in zh.ZONES:
            out.append(f"{where}: 모르는 제도")
        if not c.urls or not all(u.startswith("https://") for u in c.urls):
            out.append(f"{where}: 출처")
        if not c.sggs | c.part or not c.sggs | c.part <= known or c.sggs & c.part:
            out.append(f"{where}: 구 코드")
        if c.announced > c.day:
            out.append(f"{where}: 발표가 효력보다 뒤")
        for s in c.sggs | c.part:
            was, full = now.get((s, c.zone), "off"), s in c.sggs
            if c.on and (was == "on" or (was == "part" and not full)):
                out.append(f"{where} {s}: 이미 묶인 곳을 또 묶었다")
            if not c.on and (was == "off" or (was == "part" and not full)):
                out.append(f"{where} {s}: 안 묶인 곳을 풀었다")
            now[s, c.zone] = ("on" if c.on else "off") if full else "part"
    return out


def roll_faults(history) -> list[str]:
    out = []
    for day, zone, full, part in ROLL:
        for want, sggs in (("on", full), ("part", part), ("off", OLD | HWA - full - part - OLD)):
            wrong = [s for s in sggs if s not in (full | part if want == "off" else ())
                     and zh.status(s, day, zone, history) != want]
            if wrong:
                out.append(f"{day} {zone} {want}: {','.join(sorted(wrong))}")
    rules = [("zone.regulated", ADJUSTED), ("zone.regulated", OVERHEATED), ("zone.permit.", PERMIT)]
    starts = {r.since for r in policy_rules.RULES if r.id.startswith("zone.")} | {zh.CHECKED}
    for day in sorted(d for d in starts if d <= zh.CHECKED):
        for prefix, zone in rules:
            want = set().union(*(r.value for r in policy_rules.RULES if r.id.startswith(prefix)
                                 and r.since <= day and (not r.until or day <= r.until)))
            got = {s for s in DISTRICTS if zh.status(s, day, zone, history) == "on"}
            if got != want:
                out.append(f"{day} {zone}: 규칙표와 {','.join(sorted(got ^ want))}")
    return out


# ── 답을 아는 계열

FIRST, MONTHS = "200601", 250


def flat(value: Callable[[str, str], float], sggs=OLD) -> dict[str, dict[str, float]]:
    return {s: {m: value(s, m) for m in pc.span(FIRST, MONTHS)} for s in sggs}


def find(ym: str) -> pc.Designation:
    return next(d for d in pc.designations(DISTRICTS, "200401", "202612") if d.ym == ym)


def planted_faults() -> list[str]:
    out = []

    def near(got: float, want: float, what: str) -> None:
        if abs(got - want) > 1e-6:
            out.append(f"{what}: {got:.3f} ≠ {want}")

    # 지정된 달 → 묶이기 전 마지막 지수 조사 달. 계산에서 받아 쓰면 틀린 기점으로 심고 틀린 기점으로 재서 늘 맞는다.
    for ym, at in (("201812", "201812"), ("202002", "202002"), ("202510", "202510"), ("202607", "202606")):
        d = find(ym)
        # 묶인 구는 지정 뒤 40% 줄고, 지정된 달에는 다섯 배, 그 전 석 달은 두 배로 몰렸다. 안 묶인 쪽은 그대로다.
        data = flat(lambda s, m, d=d: 100.0 * (1 if s not in d.treated else 5 if m == d.ym else
                    0.6 if m > d.ym else 2 if pc.gap(m, d.ym) <= 3 else 1))
        r = pc.measure("volume", data, DISTRICTS, d, 3)
        near(r["year"]["value"], -40, f"{ym} 전년 비교")
        near(r["after"]["value"], -70, f"{ym} 앞 비교")
        near(r["before"]["value"], 100, f"{ym} 지정 전 몰림")
        near(r["after"]["each"][1], 0, f"{ym} 안 묶인 쪽")
        # 지수 — 묶이기 전 마지막 조사까지 5% 오르고, 그 뒤 석 달 2% 오른다
        data = flat(lambda s, m, d=d, at=at: 100.0 if s not in d.treated else
                    100 / 1.05 if m < at else 100.0 if m == at else 102.0)
        r = pc.measure("price", data, DISTRICTS, d, 3)
        near(r["before"]["value"], 5, f"{ym} 지수 앞")
        near(r["after"]["value"], 2, f"{ym} 지수 뒤")
    return out


def group_faults() -> list[str]:
    """누구를 누구와 견줬나 — 손으로 고른 답과."""
    want = {
        ("201611", 3): ({GWACHEON}, OLD - {GWACHEON}),
        ("201808", 3): ({DONGAN}, {GWONSEON, MANAN, OSAN, GUNPO, UIWANG, CHEOIN}),
        ("201812", 3): ({PALDAL, GIHEUNG, SUJI}, {GWONSEON, MANAN, OSAN, GUNPO, UIWANG, CHEOIN}),
        ("201812", 6): (set(), {GWONSEON, MANAN, OSAN, GUNPO, UIWANG, CHEOIN}),
        ("202002", 3): ({YEONGTONG, GWONSEON, JANGAN, MANAN, UIWANG}, {OSAN, GUNPO, CHEOIN}),
        ("202006", 3): ({GUNPO, OSAN}, set()),
        ("202510", 6): ({JANGAN, PALDAL, YEONGTONG, DONGAN, GWACHEON, UIWANG, SUJI},
                        {GWONSEON, MANAN, OSAN, GUNPO, CHEOIN, GIHEUNG}),
        ("202510", 12): ({JANGAN, PALDAL, YEONGTONG, DONGAN, GWACHEON, UIWANG, SUJI},
                         {GWONSEON, MANAN, OSAN, GUNPO, CHEOIN}),
        ("202607", 3): ({GIHEUNG}, {GWONSEON, MANAN, OSAN, GUNPO, CHEOIN}),
    }
    out = []
    for (ym, n), (t, c) in want.items():
        got = pc.groups(find(ym), OLD, pc.add(ym, -n), pc.add(ym, n))
        if (set(got[0]), set(got[1])) != (t, c):
            out.append(f"{ym} {n}달: {got}")
    if [len(e) for e in pc.episodes(d.ym for d in pc.designations(DISTRICTS, "200401", "202612"))] != [1, 2, 2, 2]:
        out.append("시기 수")
    return out


def base_faults(seeds: int = 40) -> list[str]:
    """아무 일도 없는 계열이면 지정도 흔한 달이어야 하고, 규제가 바뀐 달은 견줄 폭에 섞이지 않아야 한다."""
    out, outside, total = [], 0, 0
    for seed in range(seeds):
        rng = random.Random(seed)
        data = flat(lambda s, m, rng=rng: 300 * math.exp(rng.gauss(0, 0.3)))
        for ym in ("201808", "201812", "202002", "202510"):
            b = pc.measure("volume", data, DISTRICTS, find(ym), 3)["after"]
            outside += not b["base"]["low"] <= b["value"] <= b["base"]["high"]
            total += 1
    if not 0.10 <= outside / total <= 0.32:
        out.append(f"없는 일을 드문 일로 읽는 비율 {outside / total:.0%}")
    # 규제가 바뀐 달 앞뒤에만 큰 값을 심는다. 폭이 규제가 안 바뀐 달로만 만들어졌으면 0 그대로다.
    for d in (find("202002"), find("202510")):
        spikes = {c.day[:4] + c.day[5:7] for s in OLD for c in zh.changed_in(s, "200601", "202612")}
        data = flat(lambda s, m, d=d, spikes=spikes: 900.0 if m in spikes and s in d.treated else 100.0)
        r = pc.measure("volume", data, DISTRICTS, d, 3)
        if any(abs(r[k]["base"][q]) > 1e-9 for k in ("after", "year", "before") for q in ("low", "high")):
            out.append(f"{d.ym}: 규제가 바뀐 달이 견줄 폭에 들어갔다")
    return out


def border_faults() -> list[str]:
    out = []
    # 평면 거리 vs 구면 거리(하버사인) — 경기 남부 위도에서 몇 km
    a, b = (37.30, 127.00), (37.31, 127.015)
    p, q = map(math.radians, a), map(math.radians, b)
    (la, lo), (lb, lp) = tuple(p), tuple(q)
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2
    if abs(pc.km(a, b) / (2 * 6371.0 * math.asin(math.sqrt(h))) - 1) > 0.002:
        out.append("거리")
    points = {1: (SUJI, 37.30, 127.0), 2: (GWONSEON, 37.305, 127.0), 3: (GWONSEON, 37.40, 127.0), 4: (OSAN, 37.30, 127.0)}
    if pc.border(points, [SUJI], [GWONSEON], 1.5) != ([1], [2]):
        out.append("경계 고르기")
    # 큰 집이 지정 뒤에 덜 팔린다. 값은 그대로 — 평균가로는 크게 내린다
    deals = []
    for cid in range(40):
        for m, big in (("202507", 6), ("202601", 1)):
            deals += [(cid, 84.9, m, 100_000)] * big + [(cid, 59.9, m, 50_000)] * 3
    r = pc.border_price(deals, list(range(20)), list(range(20, 40)), "202510", 3)
    if abs(r["value"]) > 1e-9 or abs(r["each"][0]) > 1e-9:
        out.append("집 크기가 섞였다")
    if "why" not in pc.border_price(deals, list(range(20)), list(range(20, 40)), "202510", 6):
        out.append("자료가 없는 달을 두고 값을 냈다")
    # 95% 범위 — 단지마다 다르게 움직이고(4%) 거래마다 흔들릴 때(5%) 참값 +3% 를 덮는 비율
    hit, runs = 0, 200
    for seed in range(runs):
        rng = random.Random(seed)
        deals = []
        for cid in range(80):
            move = rng.gauss(math.log(1.03) if cid < 40 else 0.0, 0.04)
            for area, price in ((49.9, 40_000), (59.9, 50_000), (74.9, 70_000), (84.9, 90_000)):
                for m, up in (("202507", 0.0), ("202509", 0.0), ("202511", move), ("202601", move)):
                    deals += [(cid, area, m, price * math.exp(up + rng.gauss(0, 0.05))) for _ in range(rng.randint(1, 4))]
        r = pc.border_price(deals, list(range(40)), list(range(40, 80)), "202510", 3)
        hit += r["low"] <= 3 <= r["high"]
    if not 0.91 <= hit / runs <= 0.985:
        out.append(f"95% 범위가 참값을 덮는 비율 {hit / runs:.1%}")
    return out


def release_faults(history) -> list[str]:
    """문서가 '해제는 견줄 곳이 없어 못 잰다' 고 말한다. 정말 그런가 — 석 달 앞뒤로 안 바뀐 구가 있는 해제가 있나."""
    out = []
    for ym in {c.day[:4] + c.day[5:7] for c in history if not c.on and c.zone in zh.REGULATED and c.sggs}:
        still = [s for s in OLD if not zh.changed_in(s, pc.add(ym, -3), pc.add(ym, 3), history)]
        if still:
            out.append(f"{ym}: {still}")
    return out


def broken() -> None:
    """일부러 틀리게 — 그 검사가 걸리는가."""
    def edit(day: str, zone: str, **kw):
        assert any(c.day == day and c.zone == zone for c in HISTORY)
        return tuple(dataclasses.replace(c, **kw) if (c.day, c.zone) == (day, zone) else c for c in HISTORY)

    row = {(c.day, c.zone): c for c in HISTORY}
    aug, jun = row["2018-08-28", ADJUSTED], row["2020-06-19", ADJUSTED]
    tables = (
        ("출처가 http", edit("2018-08-28", ADJUSTED, urls=("http://x",)), shape_faults),
        ("2020-02 지정을 빠뜨림", tuple(c for c in HISTORY if c.day != "2020-02-21"), roll_faults),
        ("2022-11 해제를 빠뜨림", tuple(c for c in HISTORY if c.day != "2022-11-14"), shape_faults),
        ("일부(광교)를 구 전체로", edit("2018-08-28", ADJUSTED, sggs=aug.sggs | aug.part, part=frozenset()), roll_faults),
        ("일부(처인)를 구 전체로", edit("2020-06-19", ADJUSTED, sggs=jun.sggs | jun.part, part=frozenset()), roll_faults),
        ("서신면 해제를 화성 전체로", edit("2022-07-05", ADJUSTED, sggs=frozenset({zh.HWASEONG}), part=frozenset()),
         shape_faults),
        ("과천 해제를 11월로", edit("2022-11-14", ADJUSTED, sggs=row["2022-11-14", ADJUSTED].sggs | {GWACHEON}), roll_faults),
        ("허가구역에서 수지를 빠뜨림", edit("2025-10-20", PERMIT, sggs=row["2025-10-20", PERMIT].sggs - {SUJI}), roll_faults),
        ("2017-11 전환을 새 지정으로", tuple(sorted((*HISTORY, dataclasses.replace(
            row["2016-11-03", ADJUSTED], day="2017-11-10")), key=lambda c: c.day)), shape_faults),
        ("발표를 효력 뒤로", edit("2025-10-16", ADJUSTED, announced="2025-10-17"), shape_faults),
    )
    for name, history, faults in tables:
        check(bool(faults(history)), f"걸린다 — {name}")

    span, quiet, survey = pc.span, pc._quiet, pc.survey_before
    codes = (
        ("창 안에서 또 바뀐 구를 안 뺌", "_quiet", lambda *a, **k: True, group_faults),
        ("규제가 바뀐 달을 견줄 폭에 넣음", "_changes",
         lambda sggs, h, f=pc._changes: set() if len(tuple(sggs)) > 1 else f(sggs, h), base_faults),
        ("지역 밖 구를 묶인 쪽에 남김", "groups",
         lambda d, *a, f=pc.groups: (list(d.treated), f(d, *a)[1]), group_faults),
        ("창을 한 달 당김(지정된 달이 들어감)", "span", lambda a, n: span(pc.add(a, -1), n), planted_faults),
        ("지수 기점을 지정된 달로", "survey_before", lambda day: day[:4] + day[5:7], planted_faults),
        ("지수 기점을 늘 앞 달로", "survey_before", lambda day: pc.add(day[:4] + day[5:7], -1), planted_faults),
        ("한 시기를 안 묶음", "EPISODE_GAP", 0, group_faults),
        ("가운데값 대신 가장 작은 값", "quantile", lambda xs, q: min(xs), base_faults),
        ("단지로 안 묶은 오차", "_mean_se",
         lambda cells, f=pc._mean_se: f({i: [v] for i, v in enumerate(x for c in cells.values() for x in c)}),
         border_faults),
        ("면적을 안 가름", "round", lambda x: 0, border_faults),
    )
    for name, attr, fake, faults in codes:
        had = attr in vars(pc)
        old = getattr(pc, attr, None)
        setattr(pc, attr, fake)
        try:
            got = faults()
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            got = [repr(e)]
        finally:
            setattr(pc, attr, old) if had else delattr(pc, attr)
        check(bool(got), f"걸린다 — {name}")
    assert (pc.span, pc._quiet, pc.survey_before) == (span, quiet, survey)


def main() -> int:
    for title, faults in (("표의 모양", lambda: shape_faults(HISTORY)), ("그날의 명단", lambda: roll_faults(HISTORY)),
                          ("누구와 견줬나", group_faults), ("심은 답", planted_faults), ("견줄 폭", base_faults),
                          ("경계", border_faults), ("해제는 견줄 곳이 없다", lambda: release_faults(HISTORY))):
        got = faults()
        check(not got, title + (f" — {got[:4]}" if got else ""))
    try:
        zh.status(SUJI, "2002-01-01", OVERHEATED)
        check(False, "표가 덮지 않는 날은 답하지 않는다")
    except LookupError:
        check(True, "표가 덮지 않는 날은 답하지 않는다")
    print("\n일부러 틀리게:")
    broken()
    print(f"\n{'모두 통과' if not fails else f'실패 {len(fails)}건: ' + ' / '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
