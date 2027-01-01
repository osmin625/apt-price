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
5. **경계 가격** — 큰 집이 덜 팔린 것을 값이 내린 것으로 읽지 않나, 가격대를 맞추면 심은 답이 나오나, 95% 범위가
   참값을 덮나, 신고가 덜 된 달을 쓰지 않나.
6. **아직 없던 모양** — 한 달에 지정일이 둘이거나 허가구역이 달을 넘기면 조용히 틀리지 않나.
7. **거시 탭 카드** — 심은 답이 그대로 실리나, 못 잰 지정이 말없이 빠지지 않나.
8. **걸리는 것까지** — 표와 계산을 일부러 틀리게 하면 위의 검사가 걸리는가.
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
from app.realestate.services.zone_history import (  # noqa: E402
    ADJUSTED, HISTORY, OVERHEATED, PERMIT, SPECULATIVE)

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

# 그날의 명단을 표와 **따로** 적은 것(전체, 일부). 두 가지다.
#
# - 현황표에서 옮긴 것 — 2019-06-01 조정대상지역(taxtimes.co.kr/news/article.html?no=241330), 2020-12-18 두 줄
#   (같은 곳 no=247671). 세무 매체가 실은 국토교통부 현황표라 이력표와 출처가 다르다.
# - 나머지는 지정·해제 발표에서 끌어냈다. 이력표와 출처가 겹쳐 '발표를 잘못 읽은 것' 은 못 잡고, 옮겨 적다 틀린 것과
#   나중에 잘못 고친 것을 잡는다. **바뀐 날의 앞날과 그날을 쌍으로** 둔다 — 2008-11 해제를 지방이 풀린 2008-01 로
#   적어도 통과하던 때가 있었고, 그러면 벌어진 폭은 그대로인데 견줄 폭만 조용히 넓어진다.
ALL = OLD | HWA
BEFORE_2022_11 = OLD - {CHEOIN}
ROLL: tuple[tuple[str, str, set[str], set[str]], ...] = (
    ("2006-01-01", SPECULATIVE, ALL, set()),
    ("2008-12-31", SPECULATIVE, set(), set()),
    ("2008-11-06", OVERHEATED, ALL, set()),
    ("2008-11-07", OVERHEATED, set(), set()),
    ("2016-11-02", ADJUSTED, set(), set()),
    ("2016-11-03", ADJUSTED, {GWACHEON}, HWA),
    ("2017-08-02", OVERHEATED, set(), set()),
    ("2017-08-03", OVERHEATED, {GWACHEON}, set()),
    ("2019-06-01", ADJUSTED, {GWACHEON, DONGAN, PALDAL, SUJI, GIHEUNG}, {YEONGTONG, JANGAN} | HWA),
    ("2020-03-31", ADJUSTED, OLD - {OSAN, GUNPO, CHEOIN}, HWA),
    ("2020-12-18", ADJUSTED, ALL - {CHEOIN}, {CHEOIN}),
    ("2020-12-18", OVERHEATED, OLD - {OSAN, CHEOIN}, HWA),
    ("2022-07-04", ADJUSTED, ALL - {CHEOIN}, {CHEOIN}),
    ("2022-07-05", ADJUSTED, BEFORE_2022_11, {CHEOIN} | HWA),
    ("2022-11-13", ADJUSTED, BEFORE_2022_11, {CHEOIN} | HWA),
    ("2022-11-13", OVERHEATED, OLD - {OSAN, CHEOIN}, HWA),
    ("2022-11-14", ADJUSTED, {GWACHEON}, set()),
    ("2022-11-14", OVERHEATED, {GWACHEON}, set()),
    ("2023-01-04", ADJUSTED, {GWACHEON}, set()),
    ("2023-01-04", OVERHEATED, {GWACHEON}, set()),
    ("2023-01-05", ADJUSTED, set(), set()),
    ("2023-01-05", OVERHEATED, set(), set()),
    ("2025-10-19", PERMIT, set(), set()),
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
        for want, sggs in (("on", full), ("part", part), ("off", ALL - full - part)):
            wrong = [s for s in sggs if zh.status(s, day, zone, history) != want]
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
    # 구를 줄 세운다. 집합의 순서는 돌릴 때마다 달라, 난수를 차례로 뽑는 검사가 어떤 날만 걸렸다.
    return {s: {m: value(s, m) for m in pc.span(FIRST, MONTHS)} for s in sorted(sggs)}


def find(ym: str) -> pc.Designation:
    return next(d for d in pc.designations(DISTRICTS, "200401", "202612") if d.ym == ym)


def planted_faults() -> list[str]:
    out = []

    def near(got: float, want: float, what: str) -> None:
        if abs(got - want) > 1e-6:
            out.append(f"{what}: {got:.3f} ≠ {want}")

    # 지정된 달 → 묶이기 전 마지막 지수 조사 달. 계산에서 받아 쓰면 틀린 기점으로 심고 틀린 기점으로 재서 늘 맞는다.
    for ym, at in (("201611", "201610"), ("201808", "201808"), ("201812", "201812"), ("202002", "202002"), ("202510", "202510"),
                   ("202607", "202606")):
        d = find(ym)
        # 묶인 구는 지정 뒤 40% 줄고, 지정된 달에는 다섯 배, 그 전 석 달은 두 배로 몰렸다. 안 묶인 쪽은 그대로다.
        data = flat(lambda s, m, d=d: 100.0 * (1 if s not in d.treated else 5 if m == d.ym else
                    0.6 if m > d.ym else 2 if pc.gap(m, d.ym) <= 3 else 1))
        for n in (3, 6, 12):
            r = pc.measure("volume", data, DISTRICTS, d, n)
            if "why" in r:
                continue
            rush = {3: 2, 6: 9 / 6, 12: 15 / 12}[n]
            near(r["after"]["value"], (0.6 / rush - 1) * 100, f"{ym} {n}달 앞 비교")
            near(r["before"]["value"], (rush - 1) * 100, f"{ym} {n}달 지정 전 몰림")
            near(r["after"]["each"][1], 0, f"{ym} {n}달 안 묶인 쪽")
            # 전년 비교의 열두 달 창에는 몰린 석 달이 들어간다(열한 달 가운데 셋). 지정된 달은 안 들어간다
            near(r["year"]["value"], (0.6 / (14 / 11 if n == 12 else 1) - 1) * 100, f"{ym} {n}달 전년 비교")
        # 계절 — 묶인 쪽만 달마다 크게 다르다. 전년 같은 달끼리 견주면 심은 −40% 만 남는다. 한 달만 어긋나도 안 남는다
        data = flat(lambda s, m, d=d: 100.0 * (1 if s not in d.treated else
                    (1 + int(m[4:]) ** 2) * (0.6 if m > d.ym else 1)))
        near(pc.measure("volume", data, DISTRICTS, d, 3)["year"]["value"], -40, f"{ym} 계절")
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


def designation_faults() -> list[str]:
    """아직 없던 모양의 지정 — 다음 줄을 적는 날 조용히 틀리지 않나. 이력은 지어낸 것이다."""
    def row(day: str, zone: str, *sggs: str) -> zh.Change:
        return zh.Change(day, zone, True, frozenset(sggs), ("https://x",))

    out = []
    # 이미 묶인 장안이 5일에 더 세게 묶이고, 권선은 25일에 새로 묶였다. 지정일은 25일이다
    got = pc.designations([JANGAN, GWONSEON], "202401", "202412", (
        row("2024-01-10", ADJUSTED, JANGAN), row("2024-03-05", OVERHEATED, JANGAN), row("2024-03-25", ADJUSTED, GWONSEON)))
    if [(d.ym, d.day, d.treated) for d in got] != [("202401", "2024-01-10", (JANGAN,)), ("202403", "2024-03-25", (GWONSEON,))]:
        out.append(f"다른 구의 날짜를 썼다: {got}")
    # 한 달에 두 구가 다른 날 새로 묶였다 — 합치지 말고 멈춘다
    try:
        pc.designations([JANGAN, GWONSEON], "202401", "202412",
                        (row("2024-03-05", ADJUSTED, JANGAN), row("2024-03-25", ADJUSTED, GWONSEON)))
        out.append("한 달에 지정일이 둘인데 합쳤다")
    except ValueError:
        pass
    # 허가구역이 며칠 뒤, 달을 넘겨 걸렸다 — 같은 지정이고 '또 바뀐 것' 이 아니다
    late = (row("2024-03-25", ADJUSTED, JANGAN), row("2024-04-02", PERMIT, JANGAN))
    d = pc.designations([JANGAN, GWONSEON], "202401", "202412", late)[0]
    if (d.permit, d.months) != ((JANGAN,), ("202403", "202404")) or pc.groups(d, [JANGAN, GWONSEON], "202312", "202406", late) != ([JANGAN], [GWONSEON]):
        out.append(f"달을 넘긴 허가구역: {d}")
    # 같은 허가구역을 구마다 나눠 적어도, 며칠 먼저 걸려도 같은 것이다. 한 구만 걸렸으면 그 구만
    both = (row("2024-03-05", ADJUSTED, JANGAN, GWONSEON),)
    for what, more, want in (
            ("두 줄로 나눈 허가구역", (row("2024-03-09", PERMIT, JANGAN), row("2024-03-09", PERMIT, GWONSEON)), (JANGAN, GWONSEON)),
            ("며칠 먼저 걸린 허가구역", (row("2024-03-02", PERMIT, JANGAN, GWONSEON),), (JANGAN, GWONSEON)),
            ("한 구만 걸린 허가구역", (row("2024-03-09", PERMIT, GWONSEON),), (GWONSEON,)), ("없는 허가구역", (), ())):
        got = pc.designations([JANGAN, GWONSEON], "202401", "202412", (*both, *more))
        if [x.permit for x in got] != [want]:
            out.append(f"{what}: {got}")
    # 따라온 허가구역의 달에 지정이 풀렸다 — 풀린 것까지 '같은 지정' 으로 넘기면 안 된다
    gone = (*late, dataclasses.replace(row("2024-04-20", ADJUSTED, JANGAN), on=False))
    if pc.groups(d, [JANGAN, GWONSEON], "202312", "202406", gone)[0]:
        out.append("창 안에서 풀린 구를 묶인 쪽에 남겼다")
    # 견줄 구는 있는데 자료가 짧다 — '안 묶인 구가 없다' 고 하면 안 된다
    data = flat(lambda s, m: 100.0, {JANGAN})
    why = pc.measure("volume", data, [JANGAN, GWONSEON], d, 3, late).get("why", "")
    if "자료" not in why:
        out.append(f"까닭이 틀렸다: {why}")
    # 지정 전에 벌어져 있던 때만, 그만큼 벌어져 있던 달과 견준다. 옛날에 몰린 달(2012-03)과 처진 달(2015-03)을 하나씩
    # 심었다. 전년과 견주므로 한 해 뒤에는 거꾸로 보인다 — 2016-03 이 몰린 달, 2013-03 이 처진 달이 된다
    d = find("202510")
    past = {1: "201203", -1: "201503"}
    for side, size, want in ((0, 1.0, []), (1, 3.5, ["201203", "201603"]), (-1, 1 / 3.5, ["201303", "201503"])):
        rng = random.Random(1)

        def value(s: str, m: str) -> float:
            v = 300 * math.exp(rng.gauss(0, 0.05))
            if s in d.treated:
                v *= size if 0 < pc.gap(m, d.ym) <= 3 else 1
                v *= next((4.0 ** k for k, at in past.items() if 0 < pc.gap(m, at) <= 3), 1)
            return v

        r = pc.measure("volume", flat(value), DISTRICTS, d, 3)
        got = (r["after"]["similar"] or {}).get("at", [])
        if r["leaning"] != side or got != want:
            out.append(f"지정 전 {size:.1f}배: {r['leaning']}, 견준 달 {got}")
    # 규제가 안 바뀐 달이 두 해가 안 되면 폭을 내지 않는다
    short = {s: {m: v for m, v in x.items() if m >= "202302"} for s, x in flat(lambda s, m: 100.0).items()}
    if pc.measure("volume", short, DISTRICTS, d, 3)["year"]["base"]:
        out.append("몇 달로 견줄 폭을 냈다")
    return out


def reach_faults() -> list[str]:
    """이력표가 우리 지역을 다 덮나, 덮지 않는 것을 물으면 거절하나."""
    out = [f"이력을 조사하지 않은 구: {s}" for s in sorted(set(DISTRICTS) - zh.SGGS)]
    for what, args in (("표가 덮지 않는 날", (SUJI, "2002-01-01", OVERHEATED)), ("조사하지 않은 구(성남 분당)",
                       ("41135", "2018-01-01", OVERHEATED)), ("분구 전 화성시", (zh.HWASEONG, "2026-07-01", ADJUSTED)),
                       ("모르는 제도", (SUJI, "2018-01-01", "투기지역"))):
        try:
            zh.status(*args)
            out.append(f"{what}에 답했다")
        except LookupError:
            pass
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


def card_faults() -> list[str]:
    """거시 탭 카드 — 심은 답이 그대로 실리나, 못 잰 지정이 말없이 빠지지 않나, 평소 크기를 드문 일이라 하지 않나."""
    out = []
    d = find("202510")
    # 달마다 흔들리는 계열에 2025-10 만 심는다. 지정 직전 석 달을 두 배로 몰아, 앞 석 달과 견준 값(−70)이 실리면 걸린다.
    rng = random.Random(7)
    data = flat(lambda s, m: 300 * math.exp(rng.gauss(0, 0.02)) * (
        1 if s not in d.treated else 0.6 if m > d.ym else 2 if 0 < pc.gap(m, d.ym) <= 3 else 1))
    got = pc.card(data, DISTRICTS)
    row = {r["ym"]: r for r in got["rows"]}
    if list(row) != ["202607", "202510", "202006", "202002", "201812", "201808", "201611"]:
        return [f"지정 줄: {list(row)}"]
    if not row["202006"]["why"] or any(r["why"] for ym, r in row.items() if ym != "202006"):
        out.append("못 잰 지정과 잰 지정이 바뀌었다")
    if (got["measured"], got["episodes"], got["permit_measured"], got["permit_episodes"], got["permit_few"]) != (6, 4, 2, 1, True):
        out.append(f"센 수: {({k: v for k, v in got.items() if k != 'rows'})}")
    planted = row["202510"]
    if abs(planted["value"] + 40) > 2 or not planted["outside"] or abs(planted["treated_change"] + 40) > 2 \
            or abs(planted["control_change"]) > 2 or abs(planted["before"] - 100) > 6:
        out.append(f"심은 −40%: {planted}")
    if row["202607"]["dropped"] != [DONGTAN] or set(row["202607"]["permit"]) != {GIHEUNG, DONGTAN}:
        out.append(f"2026-07 의 뺀 구·허가구역: {row['202607']}")
    # 정말 아무 일도 없으면(값이 늘 같으면) 평소 폭 밖이 하나도 없다
    if pc.card(flat(lambda s, m: 100.0), DISTRICTS)["outside"]:
        out.append("아무 일도 없는데 평소 폭 밖이라 했다")
    return out


def border_faults(half: int | None = None) -> list[str]:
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
    half = half or pc.MIN_HOMES
    full = pc.Cover("202507", "202601", {})
    sides = list(range(half)), list(range(half, 2 * half))
    deals = []
    for cid in range(2 * half):
        for m, big in (("202507", 6), ("202601", 1)):
            deals += [(cid, 84.9, m, 100_000 + cid)] * big + [(cid, 59.9, m, 50_000 + cid)] * 3
    r = pc.border_price(deals, *sides, "202510", 3, full)
    if abs(r["raw"]["value"]) > 1e-9 or abs(r["each"][0]) > 1e-9:
        out.append("집 크기가 섞였다")
    # 신고가 덜 된 달에 걸치거나 자료가 창보다 늦게 시작하면 값을 내지 않는다
    for what, have in (("덜 찬 달을 두고", pc.Cover("202507", "202512", {})), ("없는 달을 두고", pc.Cover("202508", "202601", {}))):
        if "why" not in pc.border_price(deals, *sides, "202510", 3, have):
            out.append(f"{what} 값을 냈다")
    # 신고가 다 들어온 달 — 끝의 두 달을 뺀다. 한 구가 먼저 끊기면 그 구에 맞추고 이름을 댄다
    run = lambda first, n, *gone: {m: 5 for m in pc.span(first, n) if m not in gone}
    for what, count, want in (
            ("고르게", {SUJI: run("202410", 27), OSAN: run("202411", 26)}, pc.Cover("202411", "202610", {})),
            ("한 구가 멈춤", {SUJI: run("202410", 27), OSAN: run("202410", 23)}, pc.Cover("202410", "202606", {OSAN: "202608"})),
            ("가운데가 빔", {SUJI: run("202410", 27, "202605"), OSAN: run("202410", 27)},
             pc.Cover("202410", "202602", {SUJI: "202604"}))):
        if pc.cover(count, count) != want:
            out.append(f"신고가 다 들어온 달({what}): {pc.cover(count, count)}")
    if "why" not in pc.border_price(deals, sides[0][:-1], sides[1], "202510", 3, full):
        out.append("단지가 모자란데 값을 냈다")
    # 비싼 단지가 더 오르고(가격 두 배에 +5%), 묶인 쪽에 비싼 단지가 많다. 묶인 몫은 +2% 뿐이다
    deals = []
    for cid in range(2 * half):
        unit = 500 * 2 ** ((cid % half) / half + (0.8 if cid < half else 0))
        up = 1.05 ** math.log2(unit / 500) * (1.02 if cid < half else 1)
        for k in (1, 2):
            deals += [(cid, 60.0, "202507", unit * 60)] * k + [(cid, 60.0, "202601", unit * 60 * up)] * k
    r = pc.border_price(deals, *sides, "202510", 3, full)
    if abs(r["leveled"]["value"] - 2) > 1e-6 or r["raw"]["value"] < 5:
        out.append(f"가격대를 못 맞췄다: {r['raw']['value']:.2f} → {r['leveled']['value']:.2f}")
    # 95% 범위 — 단지마다 다르게 움직이고(4%) 거래마다 흔들릴 때(5%) 참값 +3% 를 덮는 비율. 큰 단지는 거래가 여덟 배다
    for name, sizes in (("고르게", (1, 2, 3, 4)), ("큰 단지가 섞여", (1, 1, 2, 3, 8))):
        hit, runs = {"raw": 0, "leveled": 0}, 200
        for seed in range(runs):
            rng = random.Random(seed)
            deals = []
            for cid in range(2 * half):
                move = rng.gauss(math.log(1.03) if cid < half else 0.0, 0.04)
                for area, price in ((49.9, 40_000), (59.9, 50_000), (74.9, 70_000), (84.9, 90_000)):
                    for m, up in (("202507", 0.0), ("202601", move)):
                        deals += [(cid, area, m, price * math.exp(up + rng.gauss(0, 0.05)))
                                  for _ in range(sizes[cid % len(sizes)])]
            r = pc.border_price(deals, *sides, "202510", 3, full)
            for k in hit:
                hit[k] += r[k]["low"] <= 3 <= r[k]["high"]
        for k, v in hit.items():
            if not 0.89 <= v / runs <= 0.985:
                out.append(f"95% 범위가 참값을 덮는 비율({name}, {k}) {v / runs:.1%}")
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
    def edit(at: str, zone: str, /, **kw):
        assert any((c.day, c.zone) == (at, zone) for c in HISTORY)
        return tuple(sorted((dataclasses.replace(c, **kw) if (c.day, c.zone) == (at, zone) else c for c in HISTORY),
                            key=lambda c: c.day))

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
        ("2008-11 해제를 지방이 풀린 날로", edit("2008-11-07", OVERHEATED, day="2008-01-30", announced=""), roll_faults),
        ("2022-11 해제를 한 달 앞으로", edit("2022-11-14", OVERHEATED, day="2022-10-14", announced=""), roll_faults),
        ("과천 해제를 한 달 뒤로", edit("2023-01-05", ADJUSTED, day="2023-02-05"), roll_faults),
        ("주택투기지역 해제를 빠뜨림",
         tuple(c for c in HISTORY if (c.day, c.zone) != ("2008-11-07", SPECULATIVE)), roll_faults),
        ("발표를 효력 뒤로", edit("2025-10-16", ADJUSTED, announced="2025-10-17"), shape_faults),
    )
    for name, history, faults in tables:
        check(bool(faults(history)), f"걸린다 — {name}")

    span, quiet, survey = pc.span, pc._quiet, pc.survey_before
    late = lambda series, t, c, ym, n: pc._sums(series, t, c, span(pc.add(ym, 1), n), span(pc.add(ym, -10), n))
    year = lambda fn: {**pc.VOLUME, "year": (fn, *pc.VOLUME["year"][1:])}
    whole = lambda series, t, c, ym, n: pc._sums(series, t, c, span(pc.add(ym, 1), n), span(pc.add(ym, -11), n))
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
        ("단지로 안 묶은 오차", "_side",
         lambda homes, level, f=pc._side: f([(i, side, [c]) for i, side, cells in homes for c in cells], level),
         border_faults),
        ("가격대를 안 맞춤", "_side", lambda homes, level, f=pc._side: f(homes, False), border_faults),
        ("끝 달을 다 찬 달로", "settled", lambda last: last, border_faults),
        ("단지 수 하한을 없앰", "MIN_HOMES", 2, lambda: border_faults(30)),
        ("신고 덜 된 달을 한 달만 뺌", "settled", lambda last: pc.add(last, -1), border_faults),
        ("맞춘 값의 오차를 셋으로 나눔", "_side",
         lambda homes, level, f=pc._side: (lambda d, se: (d, se / 3 if level else se))(*f(homes, level)), border_faults),
        ("몰림을 안 가림", "EDGE", 0.5, designation_faults),
        ("벌어진 쪽을 뒤집음", "after_similar",
         lambda a, b, seen, side, f=pc.after_similar: f(a, b, seen, -side), designation_faults),
        ("몇 달로도 폭을 냄", "MIN_BASE", 1, designation_faults),
        ("전년 창을 한 달 밂", "VOLUME", year(late), planted_faults),
        ("전년 창에 지정된 달을 넣음", "VOLUME", year(whole), planted_faults),
        ("자료가 언제 시작하는지 안 봄", "Cover", type("Cover", (pc.Cover,), {
            "lacks": lambda self, first, last, f=pc.Cover.lacks: f(self, self.first, last)}), border_faults),
        ("한 구가 멈춘 것을 안 봄", "cover",
         lambda count, sggs, f=pc.cover: f({"x": {m: 1 for s in sggs for m in count[s]}}, ["x"]), border_faults),
        ("면적을 안 가름", "round", lambda x: 0, border_faults),
        ("카드에 앞 석 달과 견준 값을 실음", "VOLUME", year(pc.volume_after), card_faults),
        ("카드에서 못 잰 지정을 말없이 뺌", "designations",
         lambda *a, f=pc.designations: [d for d in f(*a) if d.ym != "202006"], card_faults),
        ("카드가 적은 사례를 적다고 안 함", "FEW", 0, card_faults),
        ("카드의 평소 폭이 한없이 넓음", "quantile", lambda xs, q: -999 if q < 0.5 else 999, card_faults),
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
                          ("아직 없던 모양의 지정", designation_faults), ("경계", border_faults), ("거시 탭 카드", card_faults),
                          ("해제는 견줄 곳이 없다", lambda: release_faults(HISTORY)), ("덮는 범위", reach_faults)):
        got = faults()
        check(not got, title + (f" — {got[:4]}" if got else ""))
    print("\n일부러 틀리게:")
    broken()
    print(f"\n{'모두 통과' if not fails else f'실패 {len(fails)}건: ' + ' / '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
