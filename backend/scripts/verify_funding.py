"""자금 조달 산수(`services/funding.py`)와 규칙표(`services/policy_rules.py`)가 맞는지.

## 왜

대출 한도·세율은 틀려도 화면이 멀쩡하다. 규칙이 바뀐 날 옛 한도로 '필요한 내 돈' 을 말하면, 그 말을 믿은
사람이 잔금 날 돈이 모자란다. 계산이 지금 내는 값을 얼려 두는 것은 소용없다 — 지금의 버그가 정답이 된다.
그래서 기대값은 **밖에서** 온다.

1. **표** — 출처가 있고 https 인가, 날짜가 맞나, 같은 규칙의 두 판이 겹치거나 사이가 비지 않나, 구 코드가
   우리 지역인가, 구간표가 커지는 순서이고 끝 칸이 있나, 언론·은행 안내뿐인 규칙에 그렇다고 적었나.
2. **기관이 숫자로 적어 둔 예** — 은행연합회의 실제 적용 스트레스 금리.
3. **손으로 푼 예** — 규칙에서 종이로 계산한 값. 식을 옆에 적는다.
4. **다른 길로 센 값** — 월 상환액은 다달이 이자를 붙이고 갚아 나가 만기에 0 이 되는지로, 최대 대출은
   만원 더 빌리면 규제에 걸리는지로 센다. 닫힌 식을 두 번 쓰면 같은 실수를 두 번 한다. 규제지역·LTV·스트레스는
   이 파일에 **따로 적은 표**로 본다 — 계산이 낸 LTV 를 받아 쓰던 때는 규제지역 몇 곳을 빠뜨려도 통과했다.
5. **은행 대출에 DTI 를 안 재는 까닭** — DSR 을 지킨 대출이 DTI 도 지키는지 수천 가지로 본다.
6. **모르는 날과 알림** — 규칙이 끝난 뒤를 물으면 모른다고 하는가, 끝나기 전에 검진이 알리는가.
7. **화면과** — 집 구하기 탭의 생애최초 숫자(`guide/firstHome.js`)와 같은가.
8. **걸리는 것까지** — 규칙과 계산을 일부러 틀리게 바꾸면 그 이름의 검사가 걸리는가.

끝나는 날에 기대는 예는 `ending()` 으로 그날을 못 박은 표에서 센다. 실제 표의 날짜에 기대면 지정이 연장된 날
맞게 고친 표가 여기서 실패한다.
"""

from __future__ import annotations

NEEDS_DB = False

import dataclasses
import datetime as dt
import random
import re
import sys
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.realestate.clients.molit import DISTRICTS  # noqa: E402
from app.realestate.services import funding, policy_rules  # noqa: E402
from app.realestate.services.funding import Buyer, Home, Terms, plan  # noqa: E402
from app.realestate.services.policy_rules import Rule, RuleGap  # noqa: E402

# 규제지역·허가구역(명단이 같다)을 규칙표와 **따로** 적은 것 — 10·15 의 일곱 곳에 2026-07-01 의 기흥·동탄
REGULATED = {"41111", "41115", "41117", "41465", "41173", "41430", "41290", "41463", "41597"}
FIRST_HOME = Path(__file__).resolve().parents[2] / "frontend/src/realestate/guide/firstHome.js"
ON = policy_rules.CHECKED  # 규칙을 전부 확인한 날. 오늘로 두면 규칙이 끝나는 날 CI 가 깨진다
fails: list[str] = []

SUJI, GWACHEON, DONGTAN, GWONSEON, OSAN = "41465", "41290", "41597", "41113", "41370"


def check(ok: bool, what: str) -> bool:
    print(f"  [{'OK' if ok else 'FAIL'}] {what}")
    if not ok:
        fails.append(what)
    return ok


# ──────────────────────────────────────────────────────────
# 1) 표
# ──────────────────────────────────────────────────────────
def table_faults(rules: tuple[Rule, ...], sources: dict, pending: tuple) -> list[str]:
    out = []
    used = {k for r in rules for k in r.src}
    out += [f"없는 출처: {k}" for k in sorted(used - set(sources))]
    out += [f"안 쓰는 출처: {k}" for k in sorted(set(sources) - used)]
    for k, s in sources.items():
        if not s.url.startswith("https://"):
            out.append(f"https 가 아님: {k}")
        if s.tier not in ("law", "official", "press"):
            out.append(f"모르는 출처 등급: {k}")
    by_id: dict[str, list[Rule]] = {}
    for r in rules:
        by_id.setdefault(r.id, []).append(r)
        if not r.src:
            out.append(f"출처 없음: {r.id}")
        elif all(sources[k].tier == "press" for k in r.src if k in sources) and not r.note:
            out.append(f"언론·은행 안내뿐인데 note 가 없음: {r.id}")
        try:
            a = dt.date.fromisoformat(r.since)
            b = dt.date.fromisoformat(r.until) if r.until else None
        except ValueError:
            out.append(f"날짜가 아님: {r.id}")
            continue
        if b and b < a:
            out.append(f"끝이 시작보다 앞: {r.id}")
        if r.since > ON and not any(x.id == r.id and x.since <= ON for x in rules):
            out.append(f"확인한 날에 값이 없음: {r.id}")
        if r.id.startswith("zone.") and not r.value <= set(DISTRICTS):
            out.append(f"우리 지역이 아닌 코드: {r.id}")
        for steps in _step_tables(r.value):
            keys = [row[0] for row in steps]
            if keys[-1] is not None and r.id not in OPEN_END:
                out.append(f"끝 칸이 없는 구간표: {r.id}")
            nums = [k for k in keys if k is not None]
            if nums != sorted(set(nums)) or None in keys[:-1]:
                out.append(f"커지는 순서가 아닌 구간표: {r.id}")
    for rid, rs in by_id.items():
        rs.sort(key=lambda r: r.since)
        for a, b in zip(rs, rs[1:]):
            if a.until is None or a.until >= b.since:
                out.append(f"두 판이 겹침: {rid}")
            elif dt.date.fromisoformat(a.until) + dt.timedelta(days=1) != dt.date.fromisoformat(b.since):
                out.append(f"두 판 사이가 빔: {rid}")
    by_rate = {k: max(v, key=lambda r: r.since).value for k, v in by_id.items() if k in OPEN_END}
    if set(by_rate) == OPEN_END:
        out += _rate_faults(by_rate)
    for p in pending:
        out += [f"PENDING 이 없는 규칙을 가리킴: {t}" for t in p.touches if t not in by_id]
        if p.watch <= ON:
            out.append(f"PENDING 의 볼 날이 확인한 날보다 앞: {p.what[:20]}")
    return out


# 소득 구간이 상품 자격의 끝에서 멈춘다 — 그 위는 '안 됨' 이라 끝 칸이 없는 것이 맞다.
OPEN_END = {"didimdol.rate", "newlywed.rate", "newborn.rate"}


# 기금 상품 안내 페이지가 적은 '최저~최고'. 신혼 생애최초 표의 칸은 은행 공시에서, 나머지 둘은 마이홈포털에서 왔다
RATE_ENDS = {"didimdol.rate": (2.85, 4.15), "newlywed.rate": (2.55, 3.85), "newborn.rate": (1.80, 4.50)}


def _rate_faults(tables: dict) -> list[str]:
    """소득이 많을수록·오래 빌릴수록 비싸고, 신혼 생애최초는 디딤돌보다 모든 칸이 0.3%p 싸다."""
    out = []
    for rid, table in tables.items():
        grid = [rates for _, rates in table]
        if (grid[0][0], grid[-1][-1]) != RATE_ENDS[rid]:
            out.append(f"금리표의 양 끝이 안내와 다름: {rid}")
        lines = [*grid, *zip(*grid)]
        if any(a >= b for line in lines for a, b in zip(line, line[1:])):
            out.append(f"금리표가 커지는 순서가 아님: {rid}")
    did, new = tables["didimdol.rate"], tables["newlywed.rate"]
    if [(k, tuple(round(r - 0.3, 2) for r in rates)) for k, rates in did] != list(new):
        out.append("신혼 생애최초 금리가 디딤돌보다 0.3%p 낮지 않은 칸이 있음")
    return out


def _step_tables(value) -> list:
    found = []
    if isinstance(value, tuple) and value and all(isinstance(x, tuple) for x in value):
        found.append(value)
    if isinstance(value, dict):
        for v in value.values():
            found += _step_tables(v)
    return found


# ──────────────────────────────────────────────────────────
# 2·3) 기대값이 밖에서 온 예
# ──────────────────────────────────────────────────────────
def loan(home: Home, buyer: Buyer, terms: Terms = Terms(4.8), which: str = "bank", on: str = ON) -> dict:
    return next(x for x in plan(home, buyer, terms, on)["loans"] if x["id"] == which)


def cost(home: Home, buyer: Buyer = Buyer(), item: str | None = None, borrowed: int = 0) -> float:
    c = funding.costs(home, buyer, borrowed, funding.Book(ON))
    return c["total"] if item is None else next((x["amount"] for x in c["items"] if x["id"] == item), 0)


def bond(official: int) -> float:
    c = funding.costs(Home(SUJI, 120000, 84, official_price=official), Buyer(), 0, funding.Book(ON), 10.0)
    return next(x["amount"] for x in c["items"] if x["id"] == "bond")


def relief(price: int, sgg: str = SUJI, deposit: int = 0, lease: int | None = None, **buyer) -> float:
    return cost(Home(sgg, price, 84, deposit=deposit, lease_months=lease), Buyer(**buyer), "relief")


def born_ok(born: str, on: str) -> bool:
    """`on` 에 산 집이 출산·양육 감면을 받나."""
    return funding._relief(Home(SUJI, 90000, 84), Buyer(born=born), funding.Book(on), 10**8, [])[0] > 0


def stress(kind: str, fixed: int = 5, years: int = 30) -> float:
    return funding.stress(funding.Book(ON), Terms(4.0, years, kind, fixed))


def secured(sgg: str = GWONSEON, price: int = 90000, deposit: int = 0, insured: bool = False) -> int:
    return funding._secured(funding.Book(ON), Home(sgg, price, 84, deposit=deposit), insured)


def ending(prefix: str, until: str) -> tuple[Rule, ...]:
    """`prefix` 로 시작하는 규칙이 `until` 에 끝나고 그 뒤는 모르는 표 — 실제 표가 연장돼도 예가 그대로 선다."""
    rules = [r for r in policy_rules.RULES if not (r.id.startswith(prefix) and r.since > until)]
    last = {r.id: r for r in sorted(rules, key=lambda r: r.since) if r.id.startswith(prefix)}
    return tuple(dataclasses.replace(r, until=until) if last.get(r.id) is r else r for r in rules)


def notes_of(home: Home, buyer: Buyer, on: str = ON) -> dict[str, str]:
    return {n["id"]: n["text"] for n in plan(home, buyer, Terms(4.8), on)["notices"]}


def digits(text: str) -> list[int]:
    return [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", text)]


def fund(**kw) -> Buyer:
    """디딤돌 계열의 자격 가운데 소득·집 말고는 다 갖춘 사람."""
    return Buyer(**{"married": True, "householder": True, "assets": 1, **kw})


def states(which: str, *pairs) -> list[str]:
    return [loan(h, b, which=which)["state"] for h, b in pairs]


OSAN5 = Home(OSAN, 50000, 84)
CASES: dict[str, tuple[Callable[[], object], object]] = {
    # ── 기관이 적어 둔 숫자
    "기관 · 변동형 스트레스 3.0%p (은행연합회)": (lambda: stress("variable"), 3.0),
    "기관 · 혼합형 5년 2.40 / 9년 1.80 / 15년 1.20 / 21년 0": (
        lambda: [stress("mixed", y) for y in (5, 9, 15, 21)], [2.4, 1.8, 1.2, 0.0]),
    "기관 · 주기형 5년 1.20 / 9년 0.90 / 15년 0.60 / 21년 0": (
        lambda: [stress("periodic", y) for y in (5, 9, 15, 21)], [1.2, 0.9, 0.6, 0.0]),
    "기관 · 고정이 5년보다 짧으면 변동형과 같다": (lambda: [stress("mixed", 4), stress("periodic", 4)], [3.0, 3.0]),
    "기관 · 2027년 상반기에도 3.0%p": (
        lambda: funding.stress(funding.Book("2027-01-02"), Terms(4.0, 30, "variable")), 3.0),
    "만기까지 고정이면 스트레스가 없다": (lambda: stress("fixed"), 0.0),
    # ── 지역과 LTV
    "규제지역 9곳 — 9억 무주택은 어디나 9억×40%−4,800만": (
        lambda: {loan(Home(s, 90000, 84), Buyer())["max"] for s in REGULATED}, {31200}),
    "규제지역이 아닌 8곳은 무주택도 70%": (
        lambda: {loan(Home(s, 90000, 84), Buyer())["ltv"] for s in set(DISTRICTS) - REGULATED}, {0.7}),
    "규제지역 12억 무주택 = 12억×40%−4,800만": (lambda: loan(Home(SUJI, 120000, 84), Buyer())["max"], 43200),
    "규제지역 8억 생애최초 = 8억×70%−4,800만": (
        lambda: loan(Home(SUJI, 80000, 84), Buyer(first_home=True))["max"], 51200),
    "규제지역 8억 서민·실수요자 = 8억×60%−4,800만": (
        lambda: loan(Home(SUJI, 80000, 84), Buyer(income=9000, householder=True))["limits"][0]["amount"], 43200),
    "서민·실수요자는 집값 8억·소득 9천만까지": (
        lambda: [loan(Home(SUJI, p, 84), Buyer(income=i, householder=True))["ltv"]
                 for p, i in ((80000, 9000), (80001, 9000), (80000, 9001))], [0.6, 0.4, 0.4]),
    "서민·실수요자는 무주택 세대주나 그 배우자다": (
        lambda: [loan(Home(SUJI, 80000, 84), Buyer(income=9000, **b))["ltv"] for b in (
            {"householder": False}, {"householder": False, "householder_spouse": True},
            {"householder": True, "homes": 1, "dispose": True}, {})], [0.4, 0.6, 0.4, 0.4]),
    "소득이나 세대주를 모르면 40% 로 세고 60% 면 얼마인지 말한다": (
        lambda: [(lambda x: [x["max"], [digits(t) for t in x["upside"]]])(loan(Home(SUJI, 80000, 84), Buyer(first_home=False, **b)))
                 for b in ({}, {"householder": True}, {"income": 9000}, {"income": 9001})],
        [[27200, [[9000, 60, 4, 3200]]], [27200, [[9000, 60, 4, 3200]]], [27200, [[9000, 60, 4, 3200]]], [27200, []]]),
    # 8억×70%−4,800만. 비규제는 생애최초도 70% 라 더 나올 것이 없고, 집이 있는 사람은 생애최초일 수 없다
    "생애최초인지 모르면 아닌 것으로 세고, 생애최초면 얼마인지 말한다": (
        lambda: [(lambda x: [x["max"], [digits(t) for t in x["upside"]]])(loan(Home(s, 80000, 84), Buyer(income=20000, **b)))
                 for s, b in ((SUJI, {}), (SUJI, {"first_home": False}), (SUJI, {"homes": 1, "dispose": True}), (GWONSEON, {}))],
        [[27200, [[70, 5, 1200]]], [27200, []], [27200, []], [51200, []]]),
    # 8억×70%−3.5억. 40% 로는 0원이다
    "생애최초면 나올 집을 '안 된다' 고 하지 않는다": (
        lambda: [(lambda x: [x["state"], x["max"], x["need"], [digits(t) for t in x["upside"]]])(
            loan(Home(SUJI, 80000, 84, deposit=35000, lease_months=3), Buyer(income=12000, **b)))
            for b in ({}, {"first_home": True}, {"first_home": False}, {"homes": 1, "dispose": True})],
        [["unknown", 0, ["생애최초인가"], [[70, 2, 1000]]], ["yes", 21000, [], []], ["no", 0, [], []], ["no", 0, [], []]]),
    # 10억×70%−4.5억 = 2.5억(1억을 넘어 소득을 본다). 1.2억×70%−4,800만 = 3,600만(안 본다)
    "생애최초라야 나올 집이면 소득은 그 대출이 1억원을 넘을 때만 묻는다": (
        lambda: [(lambda x: [x["state"], x["need"], [digits(t)[1:] for t in x["upside"]]])(loan(h, Buyer(householder=False))) for h in (
            Home(SUJI, 100000, 84, deposit=45000, lease_months=3), Home("41111", 12000, 25, deposit=1000, lease_months=2))],
        [["unknown", ["연소득", "생애최초인가"], [[2, 5000]]], ["unknown", ["생애최초인가"], [[3600]]]]),
    "더 나올 수 있다는 금액은 그 소득으로 정말 나와야 한다 — 변동형이면 9,000만의 DSR 이 막는다": (
        lambda: [[digits(t) for t in loan(Home(SUJI, 80000, 84), Buyer(first_home=False), Terms(4.8, 30, "variable"))["upside"]],
                 loan(Home(SUJI, 80000, 84), Buyer(income=9000, householder=True), Terms(4.8, 30, "variable"))["max"]],
        [[[9000, 60, 4, 1674]], 41674]),
    # 8억×40% < 보증금 3.5억 < 8억×60%
    "40% 로는 0원이라도 60% 면 나올 집은 '확인 필요' 다": (
        lambda: [(lambda x: [x["state"], x["max"], x["need"], [digits(t)[3:] for t in x["upside"]]])(
            loan(Home(SUJI, 80000, 84, deposit=35000, lease_months=3), Buyer(first_home=False, **b)))
            for b in ({}, {"income": 8000}, {"income": 8000, "householder": True}, {"income": 9001})],
        [["unknown", 0, ["연소득", "신청인이 세대주인가"], [[3000]]], ["unknown", 0, ["신청인이 세대주인가"], [[3000]]],
         ["yes", 13000, [], []], ["no", 0, [], []]]),
    "비규제 6억 무주택 = 6억×70%−4,800만": (lambda: loan(Home(GWONSEON, 60000, 84), Buyer())["max"], 37200),
    "방공제 — 권선·동탄 4,800 / 오산 2,500, 싼 집은 집값의 반까지": (
        lambda: [secured(), secured(DONGTAN), secured(OSAN), secured(OSAN, 4000)], [4800, 4800, 2500, 2000]),
    "보증금이 방 하나 몫보다 적으면 방 하나 몫을, 많으면 보증금을 뺀다": (
        lambda: [secured(deposit=1000), secured(deposit=5000)], [4800, 5000]),
    "모기지보험이면 방공제가 없고 보증금만 뺀다": (
        lambda: [secured(insured=True), secured(deposit=1000, insured=True)], [0, 1000]),
    "집을 두고 더 사면 어디서도 대출이 없다": (
        lambda: [(lambda x: [x["state"], x["max"]])(loan(Home(s, 40000, 84), Buyer(homes=n)))
                 for s, n in ((OSAN, 1), (OSAN, 2), (SUJI, 1))], [["no", 0]] * 3),
    "처분 조건 1주택은 무주택과 같다": (
        lambda: loan(Home(SUJI, 120000, 84), Buyer(homes=1, dispose=True))["max"], 43200),
    "시세가 매매가보다 낮으면 시세로": (
        lambda: loan(Home(SUJI, 120000, 84, appraisal=110000), Buyer())["max"], 39200),
    # 시세 8억을 5억에 사면 5억×70%−4,800만. 시세로 세면 5.12억이 나와 필요한 내 돈이 음수였다
    "매매가가 시세보다 낮으면 LTV 는 매매가로": (
        lambda: [loan(Home("41591", 50000, 84, appraisal=80000), b, which=w)["max"] for w, b in (
            ("bank", Buyer(income=20000)), ("newborn", fund(newborn=True, income=9000)))], [30200, 30200]),
    "세입자 보증금 5억을 넘겨받으면 LTV 에서 뺀다(70% 5.6억−5억)": (
        lambda: loan(Home(GWONSEON, 80000, 84, deposit=50000, lease_months=3), Buyer())["max"], 6000),
    "보증금이 한도보다 크면 '안 된다' — 0원까지 된다고 하지 않는다": (
        lambda: (lambda x: [x["state"], x["max"], "보증금" in x["why"][0], x["income_needed"], x["need"]])(
            loan(Home(GWONSEON, 80000, 84, deposit=60000, lease_months=3), Buyer())), ["no", 0, True, None, []]),
    "싼 집에서 0 을 만든 것이 방공제면 보증금 탓을 하지 않는다": (
        lambda: "방 하나 몫" in loan(Home("41111", 12000, 25, deposit=1000, lease_months=2), Buyer(income=5000, householder=False,
                                                                                               first_home=False))["why"][0], True),
    # 2억×70%−4,800만 = 9,200만. 빚 2,000만이 있으면 총대출이 1억을 넘는다: (9,200만·6%·30년의 한 해 661.9 + 300)÷40%
    "소득을 안 보는 1억원 이하 대출이면 소득을 묻지 않는다": (
        lambda: [(lambda x: [x["state"], x["need"], x["income_needed"]])(loan(Home(s, 20000, 45), Buyer(**b))) for s, b in (
            (GWONSEON, {}), (GWONSEON, {"other_debt": 2000, "other_annual": 300}))],
        [["yes", [], None], ["unknown", ["연소득"], 2405]]),
    "빚의 잔액 없이 갚는 돈만 주면 받지 않는다": (lambda: Buyer(other_annual=1500), ValueError),
    # 파이썬은 이 꼴도 날짜로 읽는다. 문자열로 견주면 열 달 된 아이가 아직 안 태어난 아이가 된다
    "낳은 날을 붙여 쓰면 받지 않는다": (lambda: Buyer(born="20260301"), ValueError),
    "낳은 날을 주 번호로 쓰면 받지 않는다": (lambda: Buyer(born="2026-W09-7"), ValueError),
    "계산하는 날을 붙여 쓰면 받지 않는다": (lambda: plan(OSAN5, Buyer(), Terms(4.8, 30, "fixed"), "20261231"), ValueError),
    "소득이 없고 다른 빚이 1억을 넘으면 '안 된다'": (
        lambda: (lambda x: [x["state"], x["max"], "소득" in x["why"][0]])(
            loan(Home(GWONSEON, 80000, 84), Buyer(income=0, credit=12000, credit_rate=5.0))), ["no", 0, True]),
    "소득을 모르면 규정 한도만 내고 '확인 필요' 로 둔다": (
        lambda: (lambda x: [x["state"], x["need"], x["max"], x["income_needed"] > 0])(loan(Home(SUJI, 120000, 84), Buyer())),
        ["unknown", ["연소득"], 43200, True]),
    "수도권 주담대 만기는 30년까지": (lambda: loan(Home(SUJI, 120000, 84), Buyer(), Terms(4.8, 31)), ValueError),
    # ── 세입자가 있는 집
    "허가구역 — 임대차 4개월까지는 되고, 넘으면 무주택은 확인·유주택은 안 된다": (
        lambda: [loan(Home(SUJI, 120000, 84, deposit=20000, lease_months=m), b, on="2026-12-31")["state"] for m, b in (
            (4, Buyer(income=30000)), (5, Buyer(income=30000)), (5, Buyer(income=30000, homes=1, dispose=True)),
            (None, Buyer(income=30000)))], ["yes", "unknown", "no", "unknown"]),
    "허가구역 밖 — 6개월까지는 되고, 넘으면 무주택은 확인·유주택은 안 된다": (
        lambda: [loan(Home(OSAN, 50000, 84, deposit=5000, lease_months=m), b, on="2026-12-31")["state"] for m, b in (
            (6, Buyer(income=30000)), (7, Buyer(income=30000)), (7, Buyer(income=30000, homes=1, dispose=True)))],
        ["yes", "unknown", "no"]),
    # 처분 1주택: 지정이 살아 있으면 넉 달을 넘어 안 되고, 없으면 여섯 달까지 된다. 일곱 달은 어느 쪽이든 안 된다.
    # 무주택의 일곱 달은 거꾸로다 — 지정이 **연장됐을 때만** 실거주를 미룰 길이 있다. 그 길도 끝났으면 안 된다
    "허가구역인지 모르는 날에는 세입자 있는 집을 '된다' 고 하지 않는다": (
        lambda: with_rules(ending("zone.permit.molit", "2026-12-31"), lambda: [
            (lambda x: [x["state"], [t.split(" — ")[0] for t in x["need"]]])(
                loan(Home(SUJI, 80000, 84, deposit=10000, lease_months=m), b, on="2027-01-01"))
            for m, b in ((4, Buyer(income=30000)), (5, Buyer(income=30000)), (5, Buyer(income=30000, homes=1, dispose=True)),
                         (7, Buyer(income=30000)), (7, Buyer(income=30000, homes=1, dispose=True)))]),
        [["yes", []], *[["unknown", ["토지거래허가구역 지정이 연장됐는지"]]] * 2,
         ["unknown", ["토지거래허가구역 지정이 연장됐고 실거주를 미룰 조건이 맞나"]], ["no", []]]),
    "허가구역인지 모르고 미뤄 주는 규칙도 다 끝났으면 긴 임대차는 안 된다": (
        lambda: with_rules(ending("zone.permit.molit", "2026-12-31"), lambda: with_rules(
            ending("permit.lease_defer", "2026-12-31"), lambda: [
                loan(Home(SUJI, 80000, 84, deposit=10000, lease_months=m), Buyer(income=30000), on="2027-01-01")["state"]
                for m in (6, 7)])), ["unknown", "no"]),
    "전입을 미뤄 주던 것이 끝난 뒤에는 무주택도 안 된다": (
        lambda: with_rules(ending("loan.movein_defer", "2026-12-31"), lambda: loan(
            Home(OSAN, 50000, 84, deposit=5000, lease_months=7), Buyer(income=30000), on="2027-01-02")["state"]), "no"),
    # ── 금액 한도 — 경계 양쪽
    "금액 한도 15억까지 6억, 25억까지 4억, 그 위 2억": (
        lambda: [loan(Home(GWACHEON, p, 84), Buyer(first_home=True))["max"] for p in (150000, 150001, 250000, 250001)],
        [60000, 40000, 40000, 20000]),
    # ── DSR. 연 6,000만×40%÷12 = 월 200만. 4.8+1.2 = 6%·30년에 월 200만을 갚는 원금은 3억 3,358만
    "수지 12억·소득 6,000만·4.8% 주기형": (
        lambda: (lambda x: [x["max"], x["binding"], x["test_rate"]])(loan(Home(SUJI, 120000, 84), Buyer(income=6000))),
        [33358, "dsr", 6.0]),
    "월 상환액은 스트레스 없는 금리로 — 4억 3,200만·4.8%·30년 226.7만": (
        lambda: loan(Home(SUJI, 120000, 84), Buyer())["monthly"], 226.7),
    "총대출 1억원까지는 소득이 0 이어도 막히지 않는다": (
        lambda: loan(Home(GWONSEON, 60000, 84), Buyer(income=0))["max"], 10000),
    "다른 빚 4천만원이 있으면 그 문턱이 6천만원": (
        lambda: loan(Home(GWONSEON, 60000, 84), Buyer(income=0, other_debt=4000, other_annual=500))["max"], 6000),
    # 1억 2천 신용대출: 원금 2,400 + 이자 12,000×(5+1.5)% = 780 → 3,180
    "신용대출은 원금 5년 분할 + 1억 넘으면 1.5%p": (
        lambda: funding._other_annual(funding.Book(ON), Buyer(credit=12000, credit_rate=5.0)), 3180.0),
    # 10,000÷5 + 500 = 2,500. 만원만 넘어도 2,000.2 + 10,001×6.5% = 2,650.265
    "신용대출 1억원까지는 스트레스가 안 붙는다": (
        lambda: [round(funding._other_annual(funding.Book(ON), Buyer(credit=c, credit_rate=5.0)), 3) for c in (10000, 10001)],
        [2500.0, 2650.265]),
    # ── 디딤돌
    "과밀억제권역 5억 아파트 디딤돌 = 3.5억−4,800만": (
        lambda: loan(Home("41410", 50000, 84), fund(children=2, income=6000), which="didimdol")["limits"][0]["amount"], 30200),
    "디딤돌 상품 한도 — 일반 2억 · 생애최초 2.4억 · 신혼 3.2억 · 2자녀 3.2억": (
        lambda: [loan(OSAN5, b, which="didimdol")["limits"][1]["amount"] for b in (
            fund(income=5000), fund(income=5000, first_home=True), fund(income=5000, newlywed=True),
            fund(income=5000, children=2))], [20000, 24000, 32000, 32000]),
    "디딤돌 소득 — 일반 6천 · 생애최초·2자녀 7천 · 신혼 8.5천": (
        lambda: [states("didimdol", *((OSAN5, fund(income=i + d, **k)) for d in (0, 1))) for i, k in (
            (6000, {"first_home": False}), (7000, {"first_home": True}), (7000, {"children": 2}), (8500, {"newlywed": True}))],
        [["yes", "no"]] * 3 + [["yes", "unknown"]]),
    "디딤돌 — 생애최초라야 되는 소득이면 묻고, 생애최초면 더 나오는 만큼을 말한다": (
        lambda: [(lambda x: [x["state"], x["max"], [t for t in x["need"] if "생애최초" in t], [digits(t) for t in x["upside"]]])(
            loan(OSAN5, fund(income=i, **k), which="didimdol")) for i, k in (
            (6000, {}), (6001, {}), (7001, {}), (6001, {"homes": 1, "dispose": True}))],
        [["yes", 20000, [], [[2, 4000]]], ["unknown", 24000, ["생애최초인가(아니면 안 된다)"], []], ["no", 0, [], []], ["no", 0, [], []]]),
    "디딤돌은 세대주의 배우자를 세대주로 치지 않는다 — 세대주인지 다시 묻지도 않는다": (
        lambda: [(lambda x: [x["state"], x["why"]])(loan(
            OSAN5, fund(income=5000, householder=h, householder_spouse=True), which="didimdol")) for h in (None, False)],
        [["no", ["세대주만 된다"]]] * 2),
    # 3억×70%−2,500만 = 1억 8,500만. 단독세대의 한도는 1.5억. 84㎡ 나 28세면 미혼은 아예 안 되므로 결혼한 것으로 센다
    "디딤돌 — 혼인 여부를 모르면 단독세대의 한도로 세고, 결혼했으면 얼마인지 말한다": (
        lambda: [(lambda x: [x["state"], x["max"], x["need"], [digits(t) for t in x["upside"]]])(loan(
            Home(OSAN, 30000, a), fund(income=5000, married=None, first_home=False, age=g), which="didimdol"))
            for a, g in ((59, 35), (59, None), (84, 35), (59, 28))],
        [*[["unknown", 15000, ["혼인 여부"], [[2, 1, 8500]]]] * 2, *[["unknown", 18500, ["혼인 여부"], []]] * 2]),
    "디딤돌 5억·85㎡까지, 신혼은 6억까지": (
        lambda: states("didimdol", *((Home(OSAN, p, a), fund(income=6000, newlywed=n)) for p, a, n in (
            (50000, 85, False), (50001, 84, False), (50000, 85.1, False), (60000, 84, True), (60001, 84, True)))),
        ["yes", "no", "no", "yes", "no"]),
    "디딤돌 자격 — 1주택·세대주 아님은 안 되고, 세대주를 모르면 확인": (
        lambda: states("didimdol", (OSAN5, fund(income=5000, homes=1, dispose=True)), (OSAN5, fund(income=5000, householder=False)),
                       (OSAN5, fund(income=5000, householder=None))), ["no", "no", "unknown"]),
    "디딤돌 순자산 — 2026년 5.11억, 2027년 5.39억까지": (
        lambda: [funding.didimdol(OSAN5, fund(income=5000, assets=a), funding.Book(d))["state"] for d, a in (
            ("2026-12-31", 51100), ("2026-12-31", 51101), ("2027-01-01", 53900), ("2027-01-01", 53901))],
        ["yes", "no", "yes", "no"]),
    "디딤돌은 한 달 안에 들어가 살아야 한다": (
        lambda: states("didimdol", *((Home(OSAN, 50000, 84, deposit=1000, lease_months=m), fund(income=5000))
                                     for m in (1, 2, None))), ["yes", "no", "unknown"]),
    "디딤돌 미혼 단독은 3억·60㎡, 30세부터": (
        lambda: states("didimdol", *((Home(OSAN, p, a), fund(married=False, age=g, income=5000)) for p, a, g in (
            (30000, 60, 30), (30001, 59, 30), (30000, 60.1, 30), (30000, 59, 29)))), ["yes", "no", "no", "no"]),
    "아이가 있으면 미혼이어도 단독세대가 아니다": (
        lambda: states("didimdol", (OSAN5, fund(married=False, children=1, income=5000))), ["yes"]),
    "나이를 몰라도 단독세대주의 조건으로 센다": (
        lambda: [(lambda x: [x["state"], x["max"], x["need"]])(loan(Home(s, p, 59), fund(married=False, income=5000), which="didimdol"))
                 for s, p in ((SUJI, 45000), (OSAN, 30000))], [["no", 0, []], ["unknown", 15000, ["나이"]]]),
    "디딤돌 미혼 단독 한도 1.5억, 생애최초 2억": (
        lambda: [loan(Home(OSAN, 30000, 59), fund(married=False, age=35, income=5000, first_home=f), which="didimdol")
                 ["limits"][1]["amount"] for f in (False, True)], [15000, 20000]),
    "디딤돌 금리 — 신혼 생애최초는 0.3%p 낮고, 만기 15년이면 15년 칸": (
        lambda: [loan(OSAN5, b, Terms(4.8, y), "didimdol")["rate"] for b, y in (
            (fund(newlywed=True, income=5000), 30), (fund(newlywed=True, first_home=True, income=5000), 30),
            (fund(newlywed=True, income=5000), 15))], [3.8, 3.5, 3.65]),
    # 3.2억 3.80% 30년
    "디딤돌 월 상환액 — 신혼 소득 5,000만": (
        lambda: loan(OSAN5, fund(newlywed=True, income=5000), which="didimdol")["monthly"], 149.1),
    # 2,500×60%÷12 = 월 125만, 3.45% 30년
    "디딤돌 DTI — 신혼 소득 2,500만이면 소득이 막는다": (
        lambda: (lambda x: [x["max"], x["binding"]])(loan(OSAN5, fund(newlywed=True, income=2500), which="didimdol")),
        [28010, "dti"]),
    # (3,000×60% − 3,000×5.5%)÷12 = 월 136.25만, 3.45% 30년. 원금은 DTI 에 안 들어간다
    "디딤돌 DTI — 신용대출은 이자만 뺀다": (
        lambda: loan(OSAN5, fund(newlywed=True, income=3000, credit=3000, credit_rate=5.5), which="didimdol")["max"], 30531),
    # (6,000×60% − 1,800)÷12 를 3.55% 10년, (8,500×60% − 2,400)÷12 를 3.90% 10년, (1.3억×60% − 6,000)÷12 를 3.20%
    # 10년 — 다달이 갚아 구한 값. 첫째는 자격의 끝(6,000만)이 금리표 구간의 끝(7,000만)보다 낮은 경우다
    "디딤돌 계열도 소득을 모르면 자격 상한 소득의 DTI 까지 잰다": (
        lambda: [(lambda x: [x["max"], x["binding"], digits(x["limits"][2]["label"])])(loan(
            OSAN5, fund(other_debt=9000, other_annual=y, **k), Terms(4.8, 10), w)) for w, y, k in (
            ("didimdol", 1800, {}), ("didimdol", 2400, {"newlywed": True}), ("newborn", 6000, {"newborn": True}))],
        [[15133, "dti", [6000]], [22327, "dti", [8500]], [15386, "dti", [1, 3000]]]),
    # (5,000×60% − 1,500)÷12 = 월 125만, 2.65% 30년
    "신생아 특례 DTI 는 60%": (
        lambda: (lambda x: [x["max"], x["binding"]])(
            loan(OSAN5, fund(newborn=True, income=5000, other_debt=5000, other_annual=1500), which="newborn")), [31020, "dti"]),
    "디딤돌은 소득을 모르면 '모름' 이지 '됨' 이 아니다": (
        lambda: (lambda x: [x["state"], "연소득" in x["need"], x["monthly"]])(
            loan(OSAN5, fund(), which="didimdol")), ["unknown", True, None]),
    "신혼의 합산 소득이 넘으면 신청인 한 사람의 소득을 묻는다 — 2026-10-19 부터": (
        lambda: [(lambda x: [x["state"], x["rate"], [digits(t) for t in x["need"]]])(
            funding.didimdol(OSAN5, fund(newlywed=True, income=8501), funding.Book(d))) for d in ("2026-10-18", "2026-10-19")],
        [["no", None, []], ["unknown", None, [[6000]]]]),
    # ── 신생아 특례
    "신생아 특례 — 9억·85㎡·합산 1.3억까지, 맞벌이 1.3억~2억은 각자의 소득을 묻는다": (
        lambda: states("newborn", *((Home(SUJI, p, a), fund(newborn=True, income=i, dual_income=d)) for p, a, i, d in (
            (90000, 85, 13000, False), (90001, 84, 13000, False), (90000, 85.1, 13000, False), (90000, 84, 13001, False),
            (90000, 84, 13000, True), (90000, 84, 20000, True), (90000, 84, 20001, True)))),
        ["yes", "no", "no", "no", "yes", "unknown", "no"]),
    "신생아 특례 — 출산 없으면·집이 있으면·순자산이 넘으면 안 된다": (
        lambda: states("newborn", *((Home(GWONSEON, 80000, 84), fund(income=9000, **k)) for k in (
            {}, {"newborn": True, "homes": 1, "dispose": True}, {"newborn": True, "assets": 60000}, {"newborn": True}))),
        ["no", "no", "no", "yes"]),
    "신생아 특례도 한 달 안에 들어가 살아야 한다": (
        lambda: states("newborn", *((Home(OSAN, 50000, 84, deposit=1000, lease_months=m), fund(newborn=True, income=5000))
                                    for m in (1, 2))), ["yes", "no"]),
    "신생아 특례 한도 4억, LTV 70%": (
        lambda: (lambda x: [x["max"], x["limits"][0]["amount"]])(
            loan(Home(GWONSEON, 80000, 84), fund(newborn=True, income=13000), which="newborn")), [40000, 51200]),
    "신생아 특례 30년 금리 아홉 구간 — 경계와 그 바로 위": (
        lambda: [[loan(OSAN5, fund(newborn=True, income=i + d, dual_income=True), which="newborn")["rate"]
                  for i in (2000, 4000, 6000, 8500, 10000, 13000, 15000, 17000, 20000)] for d in (0, 1)],
        [[2.05, 2.40, 2.65, 2.90, 3.20, 3.50, 3.80, 4.15, 4.50], [2.40, 2.65, 2.90, 3.20, 3.50, 3.80, 4.15, 4.50, None]]),
    "정책대출 만기 10·15·20년 칸 — 소득 5,000만": (
        lambda: [[(lambda x: (x["years"], x["rate"]))(loan(OSAN5, fund(newborn=n, income=5000), Terms(4.8, y), w))
                  for y in (10, 15, 20)] for w, n in (("didimdol", False), ("newborn", True), ("bogeumjari", False))],
        [[(10, 3.55), (15, 3.65), (20, 3.75)], [(10, 2.40), (15, 2.50), (20, 2.60)], [(10, 5.0), (15, 5.1), (20, 5.15)]]),
    "신생아 특례 문장의 숫자 — 각자 1.3억, 처음 5년, 2년 안 출산": (
        lambda: [digits(t) for x in (
            loan(OSAN5, fund(newborn=True, dual_income=True, income=15000), which="newborn"), loan(OSAN5, fund(), which="newborn"))
            for t in (*x["need"][:1], *x["note"], *x["why"])], [[1, 3000], [5], [5], [2]]),
    # ── 보금자리론
    # 6억×60% = 3.6억. 생애최초는 70% 인 4.2억. 실수요자(7천만 이하)는 LTV 70% 지만 상품 한도 3.6억
    "보금자리론 규제지역 — 일반 60%, 생애최초·실수요자 70%, 처분 1주택은 60%": (
        lambda: [loan(Home(SUJI, 60000, 84), b, which="bogeumjari")["limits"][0]["amount"] for b in (
            Buyer(newlywed=True, income=8500), Buyer(first_home=True, income=7000), Buyer(income=7000),
            Buyer(homes=1, dispose=True, income=7000))], [36000, 42000, 42000, 36000]),
    "보금자리론 — 소득을 몰라도 자격 상한이 7천만이면 70%, 신혼이면 60% 로 세고 70% 를 말한다": (
        lambda: [(lambda x: [x["ltv"], [digits(t) for t in x["upside"]]])(
            loan(Home(SUJI, 50000, 84), b, which="bogeumjari")) for b in (
                Buyer(first_home=False), Buyer(first_home=False, newlywed=True))],
        [[0.7, []], [0.6, [[7000, 70, 3, 5000]]]]),
    # 7,000×60%÷12 = 월 350만, 5.0% 10년. 자격이 되는 어떤 소득으로도 상품 한도 3.6억은 못 받는다
    "보금자리론 — 소득을 모르면 자격 상한 소득의 DTI 까지 잰다": (
        lambda: (lambda x: [x["max"], x["binding"], digits(x["limits"][2]["label"]), x["income_needed"]])(
            loan(Home(OSAN, 60000, 84), Buyer(), Terms(4.8, 10), "bogeumjari")), [32998, "dti", [7000], 7000]),
    # 6억×60% 와 6억×70%. 규제지역 밖은 LTV 가 같아 상품 한도(3.6억 → 4.2억)만큼 는다
    "보금자리론 — 생애최초인지 모르면 생애최초일 때를 말한다": (
        lambda: [(lambda x: [x["max"], [digits(t) for t in x["upside"]]])(
            loan(Home(s, 60000, 84), Buyer(income=8500, newlywed=True), which="bogeumjari")) for s in (SUJI, OSAN)],
        [[36000, [[4, 2000]]], [36000, [[4, 2000]]]]),
    "보금자리론 — 더 나온다던 금액이 지금보다 적으면 말하지 않는다": (
        lambda: loan(Home(DONGTAN, 55000, 84), Buyer(first_home=False, newlywed=True), Terms(4.8, 10), "bogeumjari")["upside"], []),
    # 3.5억·5.2%·30년 월 192.19만 → ×12÷60% = 3,843.8. 규제지역 3억·5.4% 월 168.46만 → 60% 면 3,369.2 라 7천만 아래
    "보금자리론을 다 받는 데 필요한 연소득": (
        lambda: [loan(Home(s, 50000, 84), b, which="bogeumjari")["income_needed"] for s, b in (
            (OSAN, Buyer()), (SUJI, Buyer(newlywed=True)))], [3844, 3370]),
    "낳은 날만 줘도 신생아 특례와 보금자리론이 그 아이를 안다": (
        lambda: [[loan(Home(GWONSEON, 60000, 84), fund(income=8500, born=b), which=w, on="2026-12-31")["state"]
                  for w in ("newborn", "bogeumjari")] for b in ("2026-03-01", "2024-12-31", "2024-12-30", "2007-06-01", "2027-03-01")],
        [["yes", "yes"], ["yes", "yes"], ["no", "yes"], ["no", "no"], ["no", "no"]]),
    "보금자리론 소득 — 일반 7천 · 신혼 8.5천 · 1자녀 9천 · 2자녀 1억, 갓 낳은 아이도 자녀다": (
        lambda: [[loan(OSAN5, Buyer(income=i + d, **k), which="bogeumjari")["state"] for d in (0, 1)] for i, k in (
            (7000, {}), (9000, {"children": 1}), (9000, {"newborn": True}), (10000, {"children": 2}))], [["yes", "no"]] * 4),
    "보금자리론 신혼 — 합산 8.5천을 넘으면 한 사람 7천을 묻는다": (
        # 합산 소득으로 DTI 를 재면 안 된다 — 그 사람의 소득을 아직 모르므로 특례의 상한 소득으로 잰다
        lambda: [(lambda x: [x["state"], [digits(t) for t in x["need"]], digits(x["limits"][2]["label"])])(
            loan(OSAN5, Buyer(newlywed=True, income=i), which="bogeumjari")) for i in (8500, 8501)],
        [["yes", [], []], ["unknown", [[7000]], [7000]]]),
    # 디딤돌 6,000×60%÷12 = 월 300만을 3.55%(생애최초 3.25%) 10년, 보금자리론 7,000×60%÷12 = 월 350만을 5.0% 10년.
    # DTI 를 비워 두던 때는 누구도 못 받는 3억 2,000만·4억 2,000만원을 최대라고 했다
    "신혼 한 사람 소득 특례 — 그 상한 소득으로 갚을 수 있는 만큼만": (
        lambda: [[loan(Home(OSAN, 60000, 59), fund(newlywed=True, income=11000, first_home=f), Terms(4.8, 10), w)["max"]
                  for w in ("didimdol", "bogeumjari")] for f in (False, True)], [[30266, 32998], [30700, 32998]]),
    # 7,000×60% < 5,200. 빚이 배우자 것이면 디딤돌은 상품 한도 3.2억, 보금자리론은 5억×70%
    "신혼 특례는 빚도 한 사람 것만 센다 — 부부 빚으로 0원이어도 '안 된다' 고 하지 않는다": (
        lambda: [[(lambda x: [x["state"], x["max"], [digits(t) for t in x["upside"]]])(loan(OSAN5, fund(
            newlywed=True, first_home=False, income=i, other_debt=26000, other_annual=5200), which=w))
            for w in ("didimdol", "bogeumjari")] for i in (None, 11000, 8500)],
        [*[[["unknown", 0, [[6000, 3, 2000]]], ["unknown", 0, [[7000, 3, 5000]]]]] * 2, [["no", 0, []]] * 2]),
    "보금자리론 한도 — 3.6억 · 2자녀 4억 · 생애최초 4.2억": (
        lambda: [loan(Home(OSAN, 60000, 84), Buyer(income=7000, **k), which="bogeumjari")["max"] for k in (
            {}, {"children": 2}, {"first_home": True}, {"first_home": True, "children": 2})], [36000, 40000, 42000, 42000]),
    "보금자리론 생애최초 상품 한도": (
        lambda: loan(OSAN5, Buyer(income=7000, first_home=True), which="bogeumjari")["limits"][1]["amount"], 42000),
    "보금자리론 2027년 1월 공시 금리": (
        lambda: [funding.bogeumjari(OSAN5, Buyer(income=7000), funding.Book("2027-01-15"), y)["rate"] for y in (10, 15, 20, 30)],
        [5.0, 5.1, 5.15, 5.2]),
    "보금자리론 금리 — 만기별, 규제지역 +0.2": (
        lambda: [loan(Home(s, 60000, 84), Buyer(income=7000), Terms(4.8, y), "bogeumjari")["rate"]
                 for s, y in ((OSAN, 10), (OSAN, 15), (OSAN, 20), (OSAN, 30), (SUJI, 30))], [5.0, 5.1, 5.15, 5.2, 5.4]),
    # (8,500×50% − 2,400)÷12 = 월 154.17만, 5.4% 30년
    "보금자리론 규제지역 DTI 는 50%": (
        lambda: (lambda x: [x["max"], x["binding"]])(loan(
            Home(SUJI, 60000, 84), Buyer(newlywed=True, income=8500, other_debt=5000, other_annual=2400), which="bogeumjari")),
        [27454, "dti"]),
    "보금자리론은 매매가·시세 하나라도 6억을 넘으면 안 되고, 낮은 쪽으로 센다": (
        lambda: [(lambda x: [x["state"], x["limits"] and x["limits"][0]["amount"]])(
            loan(Home(OSAN, p, 84, appraisal=v), Buyer(income=7000), which="bogeumjari"))
            for p, v in ((60000, 60000), (60001, 59000), (59000, 60001), (45000, 50000), (50000, 45000))],
        [["yes", 42000], ["no", []], ["no", []], ["yes", 31500], ["yes", 31500]]),
    "보금자리론 생애최초는 세입자가 있으면 일반 한도": (
        lambda: loan(Home(OSAN, 60000, 84, deposit=100, lease_months=2), Buyer(first_home=True, income=7000),
                     which="bogeumjari")["limits"][1]["amount"], 36000),
    "보금자리론은 처분할 1주택까지": (
        lambda: states("bogeumjari", (OSAN5, Buyer(income=7000, homes=1, dispose=True)), (OSAN5, Buyer(income=7000, homes=1)),
                       (OSAN5, Buyer(income=7000, homes=2))), ["yes", "no", "no"]),
    "보금자리론 — 세입자가 6개월 넘게 남으면 허가구역 밖에서는 안 되고 안에서는 확인": (
        lambda: states("bogeumjari", *((Home(s, 60000, 84, deposit=100, lease_months=12), Buyer(income=7000))
                                       for s in (OSAN, SUJI))), ["no", "unknown"]),
    "정책대출에 없는 만기는 바로 위 칸으로 세고 그렇게 적는다": (
        lambda: (lambda x: [x["years"], bool(x["note"])])(loan(OSAN5, Buyer(income=7000), Terms(4.8, 25), "bogeumjari")),
        [30, True]),
    # ── 세금과 비용
    "취득세율 6억 1% · 6.1억 1.07% · 7억 1.67% · 7.5억 2% · 8.9억 2.93% · 9억부터 3%": (
        lambda: [float(funding.acquisition_rate(funding.Book(ON), p)) for p in (60000, 61000, 70000, 75000, 89000, 90000, 95000)],
        [0.01, 0.0107, 0.0167, 0.02, 0.0293, 0.03, 0.03]),
    "7억원 집의 취득세 1,169만원": (lambda: cost(Home(GWONSEON, 70000, 84), item="acq"), 1169.0),
    "중과 — 규제 2주택 8%·3주택 12%, 비규제 2주택 표준·3주택 8%·4주택 12%": (
        lambda: [round(cost(Home(s, 100000, 84), Buyer(homes=n), "acq") / 100000, 4) for s, n in (
            (SUJI, 1), (SUJI, 2), (GWONSEON, 1), (GWONSEON, 2), (GWONSEON, 3))], [0.08, 0.12, 0.03, 0.08, 0.12]),
    "중과 때 지방교육세 0.4%, 85㎡ 넘으면 농특세 0.6%·1.0%": (
        lambda: [[cost(Home(SUJI, 100000, 114.8), Buyer(homes=n), i) for i in ("edu", "rural")] for n in (1, 2)],
        [[400.0, 600.0], [400.0, 1000.0]]),
    "처분할 1주택은 중과하지 않는다": (
        lambda: cost(Home(SUJI, 100000, 84), Buyer(homes=1, dispose=True), "acq"), 3000.0),
    "생애최초 감면 200만까지, 12억 넘으면 0 — 1.5억 집은 낸 세금 150만까지만": (
        lambda: [relief(120000, first_home=True), relief(120001, first_home=True), relief(15000, OSAN, first_home=True)],
        [-200.0, 0, -150.0]),
    "출산 감면 500만까지, 12억 넘으면 0, 생애최초와 겹치면 큰 것 하나": (
        lambda: [relief(120000, born="2026-03-01"), relief(120001, born="2026-03-01"),
                 relief(90000, born="2026-03-01", first_home=True)], [-500.0, 0, -500.0]),
    "출산 감면 — 2024년부터 낳은 아이, 낳은 날부터 5년 안": (
        lambda: [born_ok(b, d) for b, d in (("2023-12-31", "2026-12-31"), ("2024-01-01", "2026-12-31"),
                                            ("2024-01-01", "2029-01-01"), ("2024-01-01", "2029-01-02"),
                                            ("2028-12-31", "2029-06-01"), ("2029-01-01", "2029-06-01"))],
        [False, True, True, False, True, False]),
    "모르면 감면을 세지 않는다 — 낳은 날 없음, 아직 안 태어남, 지금 집이 있음, 세입자가 1년 넘게 남음": (
        lambda: [relief(90000, children=1, newborn=True), relief(90000, born="2027-06-01"),
                 relief(90000, born="2026-03-01", homes=1, dispose=True),
                 *(relief(60000, OSAN, 30000, m, born="2026-03-01") for m in (12, 13, None)),
                 *(relief(60000, OSAN, 30000, m, first_home=True) for m in (12, 13, None))],
        [0, 0, 0, -500.0, 0, 0, -200.0, 0, 0]),
    "세지 않은 감면과 도로 낼 조건을 말한다": (
        lambda: [[digits(t) for t in funding.costs(Home(SUJI, 90000, 84), b, 0, funding.Book(ON))["notes"][:1]] for b in (
            Buyer(children=1), Buyer(born="2027-06-01"), Buyer(born="2028-06-01"),
            Buyer(homes=1, dispose=True, born="2026-03-01"), Buyer(first_home=True), Buyer(born="2026-03-01"),
            Buyer(homes=1, dispose=True))], [[[500]], [[1, 500]], [], [[3, 500]], [[3]], [[3]], [[2, 3]]]),
    "감면 안내 — 두 채가 되는 사람에게는 없고, 세입자가 1년 넘게 남으면 받는다고 하지 않는다": (
        lambda: [[digits(t) for t in funding.costs(Home(OSAN, 50000, 84, deposit=d, lease_months=m), b, 0, funding.Book(ON))["notes"]]
                 for d, m, b in ((0, None, Buyer(homes=1, children=1)), (10000, 24, Buyer(homes=1, dispose=True, born="2026-03-01")),
                                 (10000, 24, Buyer(born="2027-06-01")), (10000, 24, Buyer(born="2026-03-01")))],
        [[], [[12]], [[12]], [[12]]]),
    # 농특세 0.2% = 200만, 감면 200만의 20% = 40만
    "85㎡ 초과 농특세 0.2%, 감면받으면 감면세액의 20% 더": (
        lambda: [cost(Home(SUJI, 100000, a), b, "rural") for a, b in (
            (85, Buyer()), (85.1, Buyer()), (85.1, Buyer(first_home=True)))], [0, 200.0, 240.0]),
    "중개보수 상한 — 한도에 걸리는 4.9천만 25만·1.9억 80만, 구간이 바뀌는 9억 450만·12억 720만·15억 1,050만": (
        lambda: [cost(Home(SUJI, p, 84), item="broker")
                 for p in (4000, 4900, 5400, 19000, 21000, 89000, 90000, 120000, 150000)],
        [24.0, 25.0, 27.0, 80.0, 84.0, 356.0, 450.0, 720.0, 1050.0]),
    "등기 신청 수수료 1.8만원, 중개보수 부가세 10%": (
        lambda: [cost(Home(SUJI, 120000, 84), item=i) for i in ("registry", "vat")], [1.8, 72.0]),
    "인지세 — 매매 1억까지 0·10억까지 15만·그 위 35만, 대출은 그 절반": (
        lambda: [[cost(Home(SUJI, p, 84), item="stamp") for p in (10000, 10001, 100000, 100001)],
                 [cost(Home(SUJI, 120000, 84), item="stamp_loan", borrowed=b)
                  for b in (5000, 5001, 10000, 10001, 100000, 100001)]],
        [[0, 15.0, 15.0, 35.0], [0, 3.5, 3.5, 7.5, 7.5, 17.5]]),
    # 12억: 취득 3,600 + 교육 360 + 중개 720 + 부가세 72 + 인지 35 + 등기 1.8 = 4,788.8 → 올려 4,789
    "12억 집 대출 없이 드는 비용 — 세금은 시세가 아니라 산 값으로": (
        lambda: [cost(Home(SUJI, 120000, 84)), cost(Home(SUJI, 120000, 84, appraisal=100000))], [4789, 4789]),
    # 12억 − 4.32억 + (4,788.8 + 대출 인지세 15만의 절반 7.5) = 7억 6,800 + 4,797
    "12억 무주택의 필요한 내 돈": (lambda: loan(Home(SUJI, 120000, 84), Buyer())["own_money"], 81597),
    # 8억 − 보증금 5억 + 비용(취득 2.33% 1,864 + 교육 186.4 + 중개 320 + 부가세 32 + 인지 15 + 등기 1.8 = 2,419.2 → 2,420)
    "대출 없이 전세 끼고 — 보증금만큼 덜 들고, 돌려줄 돈은 따로 말한다": (
        lambda: (lambda p: [p["cash"]["own_money"], p["deposit_due"]])(
            plan(Home(GWONSEON, 80000, 84, deposit=50000, lease_months=3), Buyer(), Terms(4.8), ON)),
        [32420, {"amount": 50000, "months": 3}]),
    # 공시 7억 × 2.6% = 1,820만 매입, 할인 10% = 182만
    "국민주택채권 — 공시가격 구간 일곱의 안과 경계, 할인율 10%": (
        lambda: [[bond(v) for v in (1900, 4000, 9000, 15000, 25000, 50000, 70000)],
                 [bond(v) for v in (2000, 5000, 10000, 16000, 26000, 60000)]],
        [[0, 5.2, 12.6, 24.0, 45.0, 105.0, 182.0], [2.6, 7.0, 16.0, 28.8, 54.6, 156.0]]),
    # ── 그 집에 걸리는 의무
    "알림 — 허가구역 무주택": (lambda: list(notes_of(Home(SUJI, 120000, 84), Buyer())), ["permit", "jeonse"]),
    "알림 — 비규제에서 은행·디딤돌·보금자리론이 다 되는 사람": (
        lambda: list(notes_of(OSAN5, fund(income=5000))), ["movein", "fund_live"]),
    "알림 — 규제지역 처분 1주택에 신용대출 1.2억": (
        lambda: list(notes_of(Home(SUJI, 100000, 84), Buyer(homes=1, dispose=True, credit=12000, credit_rate=5.0))),
        ["permit", "permit_other_home", "dispose", "credit", "jeonse"]),
    "알림 — 비규제 처분 1주택이 세입자 있는 집을": (
        lambda: list(notes_of(Home(OSAN, 50000, 84, deposit=20000, lease_months=3), Buyer(homes=1, dispose=True, income=7000))),
        ["deposit_due", "movein", "dispose", "dispose_bogeumjari"]),
    "알림 — 허가구역의 세입자 있는 집": (
        lambda: list(notes_of(Home(SUJI, 120000, 84, deposit=30000, lease_months=3), Buyer())),
        ["deposit_due", "permit", "permit_tenant", "jeonse"]),
    "알림 — 서민·실수요자 집값 기준이 갈리는 8억~9억, 전세대출 회수는 3억 넘는 집": (
        lambda: [[k in notes_of(Home(SUJI, p, 84), Buyer(householder=True)) for p in ps] for k, ps in (
            ("lowincome_gap", (80000, 80001, 90000, 90001)), ("jeonse", (30000, 30001)))],
        [[False, True, True, False], [False, True]]),
    "알림 — 세대주의 배우자도 서민·실수요자 안내를 받는다": (
        lambda: "lowincome_gap" in notes_of(Home(SUJI, 85000, 84), Buyer(householder=False, householder_spouse=True)), True),
    "알림 — 전입을 미뤄야 나오는 대출에 여섯 달 안에 들어가라고 하지 않는다": (
        lambda: [digits(notes_of(Home(GWONSEON, 50000, 59, deposit=10000, lease_months=m), Buyer(income=8000), "2026-12-31")["movein"])
                 for m in (6, 24)], [[6], [1]]),
    "알림의 숫자": (
        lambda: (lambda a, b, c, d: [digits(a["permit"]), digits(a["permit_other_home"]), digits(a["dispose"]), digits(a["credit"]),
                                     digits(b["movein"]), digits(b["fund_live"]), digits(c["dispose_bogeumjari"]),
                                     digits(c["deposit_due"]), digits(d["lowincome_gap"])])(
            notes_of(Home(SUJI, 100000, 84), Buyer(homes=1, dispose=True, credit=12000, credit_rate=5.0)),
            notes_of(OSAN5, fund(income=5000)),
            notes_of(Home(OSAN, 50000, 84, deposit=20000, lease_months=3), Buyer(homes=1, dispose=True, income=7000)),
            notes_of(Home(SUJI, 85000, 84), Buyer(householder=True))),
        [[4, 2], [6], [6, 3], [1, 1], [6], [1, 2], [3, 3], [3, 2], [8, 9, 9000]]),
    "허가구역 세입자 문구 — 넉 달 안에 끝남 / 유주택 / 무주택": (
        lambda: [digits(notes_of(Home(SUJI, 120000, 84, deposit=30000, lease_months=m), b)["permit_tenant"]) for m, b in (
            (4, Buyer()), (5, Buyer(homes=1, dispose=True)), (5, Buyer()))],
        [[4, 2], [4], [4, 2026, 5, 12, 2026, 10, 1, 2027, 12, 31, 2, 2]]),
    "허가구역 밖 세입자 — 전입을 미룰 조건의 숫자": (
        lambda: digits(loan(Home(OSAN, 50000, 84, deposit=5000, lease_months=7), Buyer(income=30000), on="2026-12-31")
                       ["need"][0]), [2, 2026, 4, 1, 1]),
    "가정 — 안 준 것을 어느 쪽으로 셌는지, 실제로 센 대로 적는다": (
        lambda: [[any(w in t for t in plan(h, b, t_, ON)["assumed"]) for w in (
            "시세를 몰라", "매매가로 셌다. 은행이", "5년 주기형", "변동형이면", "방 하나 몫", "생애최초가 아닌", "신혼(혼인", "아이가 없는",
            "외벌이", "평균 가계대출금리", "원리금을 통째로", "다른 빚이 없는", "2년 소득이 20%")] for h, b, t_ in (
            (Home(SUJI, 100000, 84), Buyer(), Terms(4.8)),
            (Home(SUJI, 100000, 84, appraisal=120000, deposit=20000, lease_months=3),
             Buyer(first_home=False, newlywed=True, born="2026-03-01", income=7000, credit=1000, credit_rate=5.0),
             Terms(4.8, 30, "variable")),
            (Home(SUJI, 100000, 84, appraisal=100000), Buyer(homes=2, income=7000, other_debt=5000, other_annual=500), Terms(4.8)))],
        [[True, False, True, True, True, True, True, True, False, False, False, True, False],
         [False, True, False, False, False, False, False, False, True, True, False, False, True],
         [False, False, True, True, False, False, False, False, False, False, True, False, True]]),
    "가정 — 방 하나 몫을 어느 대출에서 뺐는지": (
        lambda: [[t.split("은 방")[0] for t in plan(Home(GWONSEON, 50000, 84), fund(income=5000), t_, ON)["assumed"] if "방 하나" in t]
                 for t_ in (Terms(4.8), Terms(4.8, insured=True))], [["은행 주택담보대출·디딤돌대출"], ["디딤돌대출"]]),
    "가정 — 고정기간이 5년보다 짧으면 변동형과 같게 셌다고 말한다": (
        lambda: [[any(w in t for t in plan(OSAN5, Buyer(), Terms(4.8, 30, k, y), ON)["assumed"])
                  for w in ("변동형과 같게", "변동형이면")] for k, y in (("periodic", 3), ("mixed", 4), ("mixed", 5), ("variable", 5))],
        [[True, False], [True, False], [False, True], [False, False]]),
    "가정 — 낳은 날만 주면 아이를 하나로 셌다고 말한다": (
        lambda: [any("아이가 하나인" in t for t in plan(OSAN5, Buyer(income=9000, **b), Terms(4.8), ON)["assumed"]) for b in (
            {"born": "2026-03-01"}, {"newborn": True}, {"born": "2026-03-01", "children": 1}, {"born": "2026-03-01", "children": 2}, {})],
        [True, True, False, False, False]),
    "가정 — 맞벌이인지는 신생아 특례가 달라질 사람에게만 말한다": (
        lambda: [any("외벌이" in t for t in plan(OSAN5, fund(newborn=True, income=9000, **b), Terms(4.8), ON)["assumed"]) for b in (
            {}, {"dual_income": True}, {"homes": 1, "dispose": True}, {"married": False})], [True, False, False, False]),
    "가정 — 신용대출만 적어도 다른 빚과 지금 집의 주담대를 안 셌다고 말한다": (
        lambda: [[any(w in t for t in plan(OSAN5, Buyer(homes=1, dispose=True, **b), Terms(4.8), ON)["assumed"])
                  for w in ("신용대출 말고", "지금 집의 주담대")] for b in (
            {}, {"credit": 1000, "credit_rate": 5.0}, {"other_debt": 1000, "other_annual": 100})],
        [[False, True], [True, True], [False, False]]),
    "시세로 넘은 것을 집값이 넘었다고 하지 않는다": (
        lambda: [[loan(Home(OSAN, p, 84, appraisal=v), fund(income=5000), which=w)["why"][0].split()[0] for w in ("didimdol", "bogeumjari")]
                 for p, v in ((48000, 62000), (62000, 48000 + 14001), (62000, None))], [["시세가"] * 2, ["집값이"] * 2, ["집값이"] * 2]),
    "8억~9억 알림도 무엇이 그 사이인지 말한다": (
        lambda: [notes_of(Home(SUJI, p, 84, appraisal=v), Buyer(householder=True))["lowincome_gap"].split()[0]
                 for p, v in ((95000, 85000), (70000, 85000), (85000, 85000), (85000, None))], ["시세가", "시세가", "집값이", "집값이"]),
    # ── 날짜
    "동탄은 2026-07-01 부터 규제지역": (
        lambda: [funding.regulated(funding.Book(d), DONGTAN) for d in ("2026-06-30", "2026-07-01")], [False, True]),
    "허가구역 — 동탄은 07-05 부터, 지정이 끝난 뒤는 모름, 권선은 아님": (
        lambda: with_rules(ending("zone.permit.molit", "2027-06-30"), lambda: [
            funding.permit(funding.Book(d), s) for d, s in (("2026-07-04", DONGTAN), ("2026-07-05", DONGTAN),
                                                            ("2027-06-30", SUJI), ("2027-07-01", SUJI), ("2027-07-01", GWONSEON))]),
        [False, True, True, None, False]),
    "허가구역 지정이 끝났으면 확인하라고 알린다": (
        lambda: with_rules(ending("zone.permit.molit", "2026-12-31"), lambda: [
            x["id"] for x in funding.notices(Home(SUJI, 25000, 84), Buyer(), set(), funding.Book("2027-01-01"))]),
        ["permit_unknown"]),
    "보금자리론 금리는 공시가 지난 뒤 잠깐만 쓰고 그렇다고 말한다": (
        lambda: with_rules(ending("bogeumjari.rate", "2027-01-31"), lambda: [
            (lambda p: [[r["expired"] for r in p["rules"] if r["id"] == "bogeumjari.rate"], len(p["loans"][3]["note"])])(
                plan(OSAN5, Buyer(income=7000), Terms(4.8), d)) for d in ("2027-01-31", "2027-02-01")]),
        [[[False], 0], [[True], 1]]),
    "보금자리론 규칙이 끝나도 은행 대출은 센다": (
        lambda: with_rules(ending("bogeumjari.rate", "2027-01-31"), lambda: (
            lambda p: [p["loans"][0]["state"], p["loans"][3]["state"], p["loans"][3]["max"]])(
            plan(OSAN5, Buyer(income=7000), Terms(4.8), "2027-05-01"))), ["yes", "unknown", None]),
}


def case_faults() -> list[str]:
    out = []
    for name, (run, want) in CASES.items():
        try:
            got = run()
        except Exception as e:  # noqa: BLE001 — 틀리게 바꾼 규칙에서는 무엇이든 날 수 있다
            got = type(e) if isinstance(want, type) else f"{type(e).__name__}: {e}"
        if got != want:
            out.append(f"{name} — 기대 {want}, 실제 {got}")
    return out


# ──────────────────────────────────────────────────────────
# 4) 다른 길로
# ──────────────────────────────────────────────────────────
def left_after(principal: float, payment: float, rate: float, months: int) -> float:
    """다달이 이자를 붙이고 `payment` 를 갚아 나간 뒤 남은 돈. 닫힌 식을 쓰지 않는다."""
    r = Fraction(str(rate)) / 1200
    bal, pay = Fraction(principal), Fraction(payment)
    for _ in range(months):
        bal = Fraction(round((bal * (1 + r) - pay) * 10**12), 10**12)
    return float(bal)


def payment_faults() -> list[str]:
    out = []
    for p, rate, years in ((10000, 4.0, 30), (43200, 4.8, 30), (60000, 6.0, 30), (20000, 2.05, 20), (36000, 5.4, 10)):
        left = left_after(p, funding.monthly_payment(p, rate, years), rate, years * 12)
        if abs(left) > 0.001:
            out.append(f"월 상환액 — {p}만원 {rate}% {years}년을 갚아도 {left:.3f}만원이 남는다")
    # 1억원·4%·30년의 월 477,415원은 은행 계산기 어디에나 나오는 값이다
    if round(funding.monthly_payment(1e8, 4.0, 30)) != 477415:
        out.append("월 상환액 — 1억원 4% 30년이 477,415원이 아니다")
    return out


def someone(rng: random.Random) -> tuple[Home, Buyer, Terms]:
    price = rng.choice([rng.randrange(15000, 90000, 500), rng.randrange(90000, 300000, 1000)])
    homes = rng.choice([0, 0, 0, 1, 2])
    credit = rng.choice([0, 0, 3000, 12000])
    other = rng.choice([0, 0, 2500])
    tenant = rng.random() < 0.35
    home = Home(rng.choice(sorted(DISTRICTS)), price, rng.choice([59.9, 84.9, 114.8]),
                appraisal=rng.choice([None, int(price * 0.95), int(price * 1.05), int(price * 1.6)]),
                deposit=rng.choice([1000, 5000, int(price * 0.45), int(price * 0.75)]) if tenant else 0,
                lease_months=rng.choice([None, 1, 4, 5, 6, 7, 14]) if tenant else None)
    buyer = Buyer(homes=homes, dispose=homes == 1 and rng.random() < 0.6,
                  first_home=rng.choice([None, False, True]) if homes == 0 else None,
                  householder=rng.choice([None, True, True, False]), householder_spouse=rng.random() < 0.1,
                  income=rng.choice([None, 0, 2500, 5000, 7000, 9000, 13000, 20000]), assets=rng.choice([None, 20000]),
                  married=rng.choice([None, True, False]), newlywed=rng.random() < 0.3, children=rng.choice([0, 1, 2]),
                  newborn=rng.random() < 0.2, age=rng.choice([None, 28, 41]), credit=credit,
                  credit_rate=5.5 if credit else None, other_debt=other, other_annual=600 if other else 0)
    kind = rng.choice(["variable", "mixed", "periodic", "fixed"])
    return home, buyer, Terms(rng.choice([3.6, 4.8, 6.1]), rng.choice([15, 30]), kind, rng.choice([5, 10]),
                              insured=rng.random() < 0.15)


def want_ltv(home: Home, buyer: Buyer) -> float:
    if buyer.homes and not buyer.dispose:
        return 0.0
    if home.sgg not in REGULATED or buyer.first_home:
        return 0.7
    low = (buyer.homes == 0 and (buyer.householder or buyer.householder_spouse) and buyer.income is not None
           and buyer.income <= 9000 and (home.appraisal or home.price) <= 80000)
    return 0.6 if low else 0.4


# 은행연합회 표의 '실제 적용 스트레스 금리' — (고정기간, 만기) 칸만 옮겼다
WANT_STRESS = {("mixed", 5, 30): 2.4, ("mixed", 5, 15): 1.8, ("mixed", 10, 30): 1.8, ("mixed", 10, 15): 1.2,
               ("periodic", 5, 30): 1.2, ("periodic", 5, 15): 0.9, ("periodic", 10, 30): 0.9, ("periodic", 10, 15): 0.6}


def want_test_rate(terms: Terms) -> float:
    more = {"variable": 3.0, "fixed": 0.0}.get(terms.kind)
    return terms.rate + (WANT_STRESS[terms.kind, terms.fixed_years, terms.years] if more is None else more)


def want_state(home: Home, buyer: Buyer, terms: Terms, amount: int) -> str:
    """은행 대출이 되나. `amount` 는 `funding` 이 말한 최대 — 맞는지는 `broken_by` 가 따로 본다."""
    if buyer.homes and not buyer.dispose:
        return "no"
    # 소득은 총대출이 1억원을 넘을 때만 따진다
    unsure = buyer.income is None and amount + buyer.credit + buyer.other_debt > 10000
    if home.deposit:
        zone = home.sgg in REGULATED
        if home.lease_months is None:
            unsure = True
        elif home.lease_months > (4 if zone else 6):
            # 무주택이면 미뤄 주는 규칙이 있다 — 허가구역은 2027년 말, 그 밖은 2026년 말까지
            if buyer.homes or ON > ("2027-12-31" if zone else "2026-12-31"):
                return "no"
            unsure = True
    if broken_by(1, home, buyer, terms):
        # 한 푼도 못 빌리면 되는 것이 아니다. 다만 소득·세대주·생애최초를 몰라서 40% 로 센 집이면 60%·70% 일 때를 본다
        maybe = [dataclasses.replace(buyer, householder=buyer.householder is not False,
                                     income=9000 if buyer.income is None else buyer.income)]
        if buyer.first_home is None and not buyer.homes:
            maybe.append(dataclasses.replace(buyer, first_home=True))
        return "unknown" if any(m != buyer and not broken_by(1, home, m, terms) for m in maybe) else "no"
    return "unknown" if unsure else "yes"


def claimed(text: str) -> int:
    """'… 4억 3,200만원까지' → 43200."""
    m = re.search(r"(?:(\d+)억)? ?(?:([\d,]+)만)?원까지$", text)
    return int(m.group(1) or 0) * 10000 + int((m.group(2) or "0").replace(",", ""))


def _upside_faults(p: dict, home: Home, buyer: Buyer, terms: Terms) -> list[str]:
    """'…면 얼마까지' 라고 한 말마다, 정말 그런 사람을 넣으면 그 금액이 나오나."""
    out = []
    for x in p["loans"]:
        for text in x["upside"]:
            known = ({"first_home": True} if text.startswith("생애최초면") else {"married": True} if text.startswith("결혼했으면")
                     # 합산 소득이 어느 기준보다도 많고 빚이 없는 신혼 — 특례로만 되는 사람이다
                     else {"income": 20000, "credit": 0, "credit_rate": None, "other_debt": 0, "other_annual": 0}
                     if "배우자 것이면" in text
                     else {"householder": True, "income": 9000 if buyer.income is None else buyer.income} if "무주택 세대주" in text
                     else {"income": 7000})
            got = loan(home, dataclasses.replace(buyer, **known), terms, x["id"])["max"]
            if got != claimed(text) or got <= x["max"]:
                out.append(f"더 나올 수 있다는 말 — {x['label']} 지금 {x['max']}만원, '{text}' 인데 넣어 보면 {got}만원")
    return out


def _unknown_income_faults(p: dict, home: Home, buyer: Buyer, terms: Terms) -> list[str]:
    """소득을 모를 때 한 말이, 소득을 알게 된 뒤에도 맞나 — 가능한 소득을 하나씩 넣어 본다."""
    out = []
    bog = p["loans"][3]
    for x in p["loans"][1:]:
        if x["state"] == "no":
            continue
        tried = [loan(home, dataclasses.replace(buyer, income=i), terms, x["id"])
                 for i in (2000, 4000, 6000, 7000, 8500, 9000, 10000, 13000, 15000, 17000, 20000)]
        best = max((t["max"] for t in tried if t["state"] != "no"), default=0)
        if best < x["max"] or best > x["max"] and not x["upside"]:
            out.append(f"소득을 모를 때 — {x['label']} 최대 {x['max']}만원이라는데 어떤 소득으로도 {best}만원이다")
    if bog["income_needed"]:
        for income, enough in ((bog["income_needed"], True), (bog["income_needed"] - 1, False)):
            y = loan(home, dataclasses.replace(buyer, income=income), terms, "bogeumjari")
            if y["ltv"] == bog["ltv"] and (y["max"] >= bog["max"]) is not enough:
                out.append(f"필요한 연소득 — 보금자리론 {income}만원이면 {y['max']}만원인데 {bog['max']}만원이라 했다")
    return out


def broken_by(amount: int, home: Home, buyer: Buyer, terms: Terms) -> set[str]:
    """이 금액을 빌리면 어느 규제에 걸리나 — `funding` 의 한도를 거꾸로 푼 식 대신 앞으로 센다."""
    hit = set()
    value = home.appraisal or home.price
    room = 0 if terms.insured else min(2500 if home.sgg == OSAN else 4800, value // 2)
    if amount + max(home.deposit, room) > min(value, home.price) * want_ltv(home, buyer) + 1e-6:
        hit.add("ltv")
    if amount > (60000 if value <= 150000 else 40000 if value <= 250000 else 20000):
        hit.add("cap")
    debts = buyer.credit + buyer.other_debt
    if buyer.income is not None and amount + debts > 10000:
        pay = buyer.income * 0.4 - other_yearly(buyer)  # 이 대출에 한 해 쓸 수 있는 돈
        if not payable(amount, pay, want_test_rate(terms), terms.years):
            hit.add("dsr")
    return hit


def other_yearly(buyer: Buyer) -> float:
    return buyer.other_annual + buyer.credit / 5 + buyer.credit * (5.5 + (1.5 if buyer.credit > 10000 else 0)) / 100


def payable(amount: int, yearly: float, rate: float, years: int) -> bool:
    """한 해 `yearly` 를 갚으면 만기에 다 갚나."""
    return yearly > 0 and left_float(amount, yearly / 12, rate, years * 12) <= 1e-6


def left_float(bal: float, pay: float, rate: float, months: int) -> float:
    for _ in range(months):
        bal = bal * (1 + rate / 1200) - pay
        if bal <= 0:
            return 0.0
    return bal


def forward_faults(n: int = 2500) -> list[str]:
    rng, out, seen = random.Random(20261231), [], dict.fromkeys(("ltv", "cap", "dsr", "dti", "zero", "zero but", "no", "unknown", "yes"), 0)
    for _ in range(n):
        home, buyer, terms = someone(rng)
        p = plan(home, buyer, terms, ON)
        x, who = p["loans"][0], f"{home} {buyer} {terms}"
        want = want_state(home, buyer, terms, x["max"])
        seen[want] += 1
        seen["zero"] += want == "no" and buyer.one_home_after
        seen["zero but"] += want == "unknown" and not x["max"]
        out += [f"{t}: {who}" for t in _upside_faults(p, home, buyer, terms)]
        if buyer.income is None:
            out += [f"{t}: {who}" for t in _unknown_income_faults(p, home, buyer, terms)]
        if x["state"] != want:
            out.append(f"판정 — 은행 대출이 {want} 여야 하는데 {x['state']}: {who}")
        if x["state"] == "no":
            if x["max"] or not x["why"] or x["own_money"] is not None:
                out.append(f"판정 — 안 된다면서 까닭이 없거나 금액을 말한다: {who}")
        else:
            seen[x["binding"]] += 1
            if x["ltv"] != want_ltv(home, buyer):
                out.append(f"LTV — {want_ltv(home, buyer)} 여야 하는데 {x['ltv']}: {who}")
            if abs(x["test_rate"] - want_test_rate(terms)) > 1e-9:
                out.append(f"DSR 금리 — {want_test_rate(terms):g} 여야 하는데 {x['test_rate']}: {who}")
            if x["max"] and broken_by(x["max"], home, buyer, terms):
                out.append(f"최대 대출 — {x['max']}만원이 규제를 넘는다: {who}")
            if x["binding"] not in broken_by(x["max"] + 1, home, buyer, terms):
                out.append(f"최대 대출 — 만원 더 빌려도 {x['binding']} 에 안 걸린다: {who}")
        # 필요한 연소득을 그대로 넣으면 그 대출이 나와야 하고, 1만원 적으면 안 나와야 한다
        needed = x["income_needed"]
        if needed is None:
            if x["max"] and x["max"] + buyer.credit + buyer.other_debt > 10000:
                out.append(f"필요한 연소득 — 소득을 따지는 대출인데 말하지 않는다: {who}")
        elif not x["max"] or x["max"] + buyer.credit + buyer.other_debt <= 10000:
            out.append(f"필요한 연소득 — 총대출 1억원 이하는 소득을 안 따지는데 말한다: {who}")
        else:
            for income, enough in ((needed, True), (needed - 1, False)):
                if payable(x["max"], income * 0.4 - other_yearly(buyer), want_test_rate(terms), terms.years) is not enough:
                    out.append(f"필요한 연소득 — {income}만원이면 {'모자란다' if enough else '남는다'}: {who}")
        for y in p["loans"]:
            if y["own_money"] is not None and (y["own_money"] <= 0 or
                                               y["own_money"] != home.price - home.deposit - y["max"] + y["costs"]):
                out.append(f"필요한 내 돈 — 집값·대출·비용과 안 맞는다: {y['label']}")
            if y["state"] != "no" and y["max"] and y["rate"]:
                # 만원의 10분의 1 로 반올림한 값이라, 그보다 조금 더 내면 다 갚고 조금 덜 내면 남아야 한다
                if not payable(y["max"], (y["monthly"] + 0.051) * 12, y["rate"], y["years"]) or \
                        payable(y["max"], (y["monthly"] - 0.051) * 12, y["rate"], y["years"]):
                    out.append(f"월 상환액 — {y['label']} {y['monthly']}만원으로는 만기에 0 이 안 된다: {who}")
            if y is not x and y["state"] != "no" and y["rate"] and buyer.income is not None:
                seen["dti"] += y["binding"] == "dti"
                out += [f"DTI — {y['label']} {t}: {who}" for t in _dti_broken(y, home, buyer)]
        if p["cash"]["own_money"] != home.price - home.deposit + p["cash"]["costs"]:
            out.append(f"필요한 내 돈 — 대출 없이 살 때가 안 맞는다: {who}")
        if (p["deposit_due"] or {"amount": 0})["amount"] != home.deposit:
            out.append(f"돌려줄 보증금 — 말하지 않는다: {who}")
    rare = seen.pop("zero but")  # 보증금이 40% 와 60% 사이일 때만 — 드물다
    if min(seen.values()) < n // 60 or not rare:
        out.append(f"최대 대출 — 표본이 고루 안 거친다 {seen}")
    return out


def _dti_broken(y: dict, home: Home, buyer: Buyer) -> list[str]:
    """정책대출이 DTI 를 지키나 — 보금자리론만 규제지역에서 낮고, 생애최초와 실수요자는 거기서도 60% 다."""
    ratio, income = 0.6, buyer.income
    first = buyer.first_home or any("생애최초인가" in t for t in y["need"])
    if y["id"] == "bogeumjari" and home.sgg in REGULATED and not (first and not home.deposit) \
            and not (buyer.homes == 0 and buyer.income <= 7000):
        ratio = 0.5
    if any("신청인 한 사람" in t for t in y["need"]):
        income = 7000  # 금리를 말하는 것은 보금자리론뿐이라 디딤돌의 6,000만은 여기 안 온다
    pay = income * ratio - buyer.credit * 0.055 - buyer.other_annual
    out = []
    if y["max"] and not payable(y["max"], pay, y["rate"], y["years"]):
        out.append(f"{y['max']}만원이 소득의 {ratio:.0%} 를 넘는다")
    if y["binding"] == "dti" and payable(y["max"] + 1, pay, y["rate"], y["years"]):
        out.append("만원 더 빌려도 안 걸린다")
    return out


def dti_faults(n: int = 2000) -> list[str]:
    """은행 DTI: 이 대출의 원리금 + 다른 빚의 이자 ≤ 소득의 40%(투기과열) — DSR 을 지켰으면 참이어야 한다.

    원금이 DSR 에 안 들어가는 빚(보험계약대출)은 표본에 없다. 그 빚이 크면 성립하지 않는다(`funding` 머리)."""
    rng, out, counted = random.Random(7), [], 0
    for _ in range(n):
        home, buyer, terms = someone(rng)
        x = plan(home, buyer, terms, ON)["loans"][0]
        if x["state"] == "no" or not buyer.income or x["max"] + buyer.credit + buyer.other_debt <= 10000:
            continue
        counted += 1
        dti = (x["monthly"] * 12 + buyer.credit * 0.055) / buyer.income
        if dti > 0.4002:  # 월 상환액을 만원의 10분의 1 로 반올림한 만큼
            out.append(f"DTI — DSR 을 지켰는데 DTI {dti:.3f}: {home} {buyer}")
    if counted < n // 5:
        out.append(f"DTI — 견준 것이 {counted}건뿐이다")
    return out


# ──────────────────────────────────────────────────────────
# 6·7) 모르는 날, 화면과
# ──────────────────────────────────────────────────────────
def gap_faults() -> list[str]:
    out = []
    # 끝나는 날을 못 박은 표에서. 스트레스 규칙 셋이 같은 날 끝나므로 하나씩 끝내 본다
    for rid in ("stress.metro", "stress.share", "zone.regulated", "cap.price", "acq.standard"):
        with_rules(ending(rid, "2026-12-31"), lambda: out.extend(_no_answer("2027-01-01")))
    # 신용대출의 스트레스는 신용대출이 있는 사람에게만 걸린다
    with_rules(ending("stress.credit", "2026-12-31"),
               lambda: out.extend(_no_answer("2027-01-01", Buyer(income=9000, credit=12000, credit_rate=5.0))))
    out += _no_answer("2025-06-01")
    try:
        policy_rules.get("ltv.regulatd.homeless", ON)
        out.append("모르는 날 — 오타 난 규칙 이름이 지나간다")
    except RuleGap:
        out.append("모르는 날 — 오타를 '그날을 모른다' 로 돌려준다")
    except KeyError:
        pass
    return out


def _no_answer(day: str, buyer: Buyer = Buyer()) -> list[str]:
    try:
        plan(Home(SUJI, 120000, 84), buyer, Terms(4.8), day)
    except RuleGap:
        return []
    return [f"모르는 날 — {day} 의 규칙이 없는데 값을 낸다"]


def attention_faults() -> list[str]:
    """검진이 제때 알리나 — 경계의 앞뒤 하루씩. 날짜는 전부 표에서 셈하므로 표가 바뀌어도 선다."""
    R, out = policy_rules, []

    def day(d: str, n: int) -> str:
        return (dt.date.fromisoformat(d) + dt.timedelta(days=n)).isoformat()

    def expect(d: str, needle: str, want: bool, what: str) -> None:
        if any(needle in line for line in R.attention(d)) is not want:
            out.append(f"알림 — {what}: {d} 에 '{needle[:24]}' {'가 없다' if want else '가 있다'}")

    waiting = {t for p in R.PENDING for t in p.touches}
    for rid in dict.fromkeys(r.id for r in R.RULES):
        last = R.versions(rid)[-1]
        if last.until is None or last.final or rid in waiting:
            continue
        if last.grace:
            expect(last.until, f"{rid} 이", False, "공시가 아직 유효하다")
        else:
            expect(day(last.until, -R.SOON_DAYS - 1), f"{rid} 이", False, "아직 멀었다")
            expect(day(last.until, -R.SOON_DAYS), f"{rid} 이 {last.until} 에 끝납니다", True, "곧 끝난다")
        expect(day(last.until, 1), f"{rid} 이 {last.until} 에 끝났습니다", True, "끝났다")
    expect(day(R.CHECKED, R.CHECK_DAYS), "원문과 맞춰 본 지", False, "확인한 지 얼마 안 됐다")
    expect(day(R.CHECKED, R.CHECK_DAYS + 1), "원문과 맞춰 본 지", True, "확인한 지 오래됐다")
    for p in R.PENDING:
        expect(day(p.watch, -1), p.what, False, "볼 날이 아니다")
        expect(p.watch, p.what, True, "볼 날이다")
    return out


def screen_faults(js: str) -> list[str]:
    def num(key: str) -> str:
        m = re.search(rf"\b{key}:\s*'?([\d.-]+)", js)
        return m.group(1) if m else "없음"

    r = policy_rules.get("relief.first", ON)
    pairs = (("priceCap", r.value["price"] / 10000), ("limit", r.value["amount"]), ("keepYears", r.value["keep_years"]),
             ("leaseGrace", r.value["lease_months"] / 12))
    out = [f"화면과 다름 — firstHome.js {k} {num(k)}, 규칙표 {v:g}" for k, v in pairs
           if num(k) == "없음" or float(num(k)) != v]
    if num("until") != r.until:
        out.append(f"화면과 다름 — firstHome.js until {num('until')}, 규칙표 {r.until}")
    return out


# ──────────────────────────────────────────────────────────
# 8) 걸리는 것까지
# ──────────────────────────────────────────────────────────
def swapped(rule_id: str, **change) -> tuple[Rule, ...]:
    """규칙표에서 그 규칙의 마지막 판만 바꾼 표. `value` 가 함수면 원래 값에 적용한다."""
    last = policy_rules.versions(rule_id)[-1]
    if callable(change.get("value")):
        change["value"] = change["value"](last.value)
    return tuple(dataclasses.replace(r, **change) if r is last else r for r in policy_rules.RULES)


def with_rules(rules: tuple[Rule, ...], run: Callable):
    keep = policy_rules.RULES
    policy_rules.RULES = rules
    try:
        return run()
    finally:
        policy_rules.RULES = keep


def with_attr(name: str, value, run: Callable[[], list[str]], module=funding) -> list[str]:
    keep = getattr(module, name)
    setattr(module, name, value)
    try:
        return run()
    finally:
        setattr(module, name, keep)


def guard() -> None:
    def caught(faults: list[str], needle: str, what: str) -> None:
        check(any(needle in f for f in faults), f"{what} → '{needle}' 로 걸린다")

    def table(rules=None, sources=None, pending=None):
        return table_faults(rules or policy_rules.RULES, sources or policy_rules.SOURCES, pending or policy_rules.PENDING)

    S = policy_rules.SOURCES
    caught(table(swapped("cap.price", src=("nope",))), "없는 출처: nope", "없는 출처를 달면")
    caught(table(swapped("cap.price", src=())), "출처 없음: cap.price", "출처를 비우면")
    caught(table(sources={**S, "kfb": dataclasses.replace(S["kfb"], url="http://x")}), "https 가 아님: kfb", "http 주소면")
    caught(table(swapped("fund.asset", since="2026-12-01")), "두 판이 겹침: fund.asset", "판이 겹치면")
    caught(table(swapped("fund.asset", since="2027-01-03")), "두 판 사이가 빔: fund.asset", "판 사이가 하루 비면")
    caught(table(swapped("zone.regulated", value=frozenset({"41135"}))), "우리 지역이 아닌 코드", "성남 분당 코드를 넣으면")
    caught(table(swapped("cap.price", value=((250000, 1), (150000, 2), (None, 3)))), "커지는 순서가 아닌 구간표", "구간이 뒤집히면")
    caught(table(swapped("stamp.sale", value=((10000, 0), (100000, 15)))), "끝 칸이 없는 구간표", "끝 칸을 빠뜨리면")
    caught(table(swapped("stamp.loan_share", note="")), "note 가 없음: stamp.loan_share", "은행 안내뿐이라고 안 적으면")
    caught(table(swapped("newlywed.rate", value=lambda v: (v[0], (4000, (2.90, 3.05, 3.10, 3.15)), *v[2:]))), "0.3%p 낮지 않은 칸",
           "금리표 한 칸을 잘못 옮기면")

    # 규칙 값 하나를 틀리게 — 옛 값이거나 흔한 착각인 것으로
    for rid, value, needle in (
        ("ltv.regulated.homeless", 0.5, "규제지역 9곳"),  # 6·27 때 값
        ("ltv.regulated.first", 0.8, "규제지역 8억 생애최초"),  # 감독규정 본문의 값
        ("cap.price", ((None, 60000),), "금액 한도"),  # 6·27 만 알 때
        ("stress.metro", 1.5, "기관 · 변동형"),  # 10·15 앞의 값
        ("room.deduct", lambda v: {**v, "high_in": v["high_in"] - {DONGTAN}}, "방공제"),  # 화성을 '그 밖' 으로
        ("lowincome.terms", lambda v: {**v, "price": 90000}, "서민·실수요자는 집값 8억"),  # 감독규정의 투기과열 값
        ("broker", lambda v: tuple((90001 if a == 90000 else a, b, c) for a, b, c in v), "중개보수 상한"),  # '이하' 로 읽으면
        ("relief.first", lambda v: {**v, "amount": 300}, "생애최초 감면"),
        ("relief.birth", lambda v: {**v, "born_since": "2023-01-01"}, "출산 감면 — 2024년부터"),
        ("newborn.terms", lambda v: {**v, "limit": 50000, "ltv": 0.8}, "신생아 특례 한도"),  # 6·27 앞의 값
        ("single_earner", {"didimdol": 7000, "bogeumjari": 6000}, "신혼의 합산 소득이 넘으면"),  # 둘을 바꿔 적으면
        ("zone.regulated", lambda v: v - {"41430"}, "규제지역 9곳"),
        ("zone.regulated", lambda v: v - {DONGTAN}, "동탄은 2026-07-01"),
        ("bogeumjari.rate", (5.0, 5.1, 5.2, 5.25), "보금자리론 금리"),
        ("bogeumjari.terms", lambda v: {**v, "ltv_regulated": 0.7}, "보금자리론 규제지역"),
    ):
        ids = [r for r in policy_rules.RULES if r.id == rid]
        rules = tuple(dataclasses.replace(r, value=value(r.value) if callable(value) else value) if r in ids else r
                      for r in policy_rules.RULES)
        caught(with_rules(rules, case_faults), needle, f"{rid} 을 틀리면")
    # 계산을 틀리게
    f = funding
    caught(with_attr("monthly_payment", lambda p, r, y: p / (y * 12) + p * r / 1200, payment_faults), "갚아도",
           "월 상환액을 원금균등 첫 달로 세면")
    caught(with_attr("stress", lambda b, t: 0.0, case_faults), "스트레스", "스트레스 금리를 빼먹으면")
    caught(with_attr("_other_annual", lambda b, x: 0.0, lambda: forward_faults(400)), "규제를 넘는다", "다른 빚을 안 세면")
    caught(with_attr("_secured", lambda b, h, i: h.deposit, lambda: forward_faults(400)), "규제를 넘는다", "방공제를 안 하면")
    caught(with_attr("stress", lambda b, t: 0.0, lambda: forward_faults(400)), "DSR 금리", "DSR 에 스트레스를 안 더하면")
    caught(with_attr("lowincome", lambda b, h, x: False, lambda: forward_faults(400)), "LTV", "서민·실수요자를 안 보면")
    caught(with_attr("_tenant_gate", lambda *a: None, lambda: forward_faults(400)), "판정", "세입자의 남은 임대차를 안 보면")
    caught(with_attr("_dti_cap", lambda *a: f._limit("dti", "", None), lambda: forward_faults(400)), "DTI", "DTI 를 안 재면")
    caught(with_attr("notices", lambda *a: [], case_faults), "알림", "알림을 비우면")
    caught(with_attr("attention", lambda today: [], attention_faults, policy_rules), "알림 — 끝났다", "검진 알림을 비우면")
    caught(with_attr("get", lambda rid, on: policy_rules.versions(rid)[-1], gap_faults, policy_rules),
           "값을 낸다", "끝난 규칙의 마지막 값을 돌려주면")
    caught(with_attr("principal_for", lambda p, r, y: 0.9 * p / f.monthly_payment(1.0, r, y), lambda: forward_faults(400)),
           "만원 더 빌려도", "한도를 적게 세면")
    js = FIRST_HOME.read_text(encoding="utf-8")
    caught(screen_faults(re.sub(r"limit: 200", "limit: 300", js)), "limit 300", "화면만 300만원으로 고치면")
    check(not (table() or case_faults() or payment_faults() or gap_faults() or attention_faults() or screen_faults(js)),
          "되돌리면 하나도 안 걸린다")


def section(title: str, faults: list[str], ok: str) -> None:
    print(f"\n== {title} ==")
    for f in faults[:8]:
        check(False, f)
    if len(faults) > 8:
        print(f"    … 그 밖에 {len(faults) - 8}건")
    if not faults:
        check(True, ok)


def main() -> int:
    n = len({r.id for r in policy_rules.RULES})
    section("규칙표", table_faults(policy_rules.RULES, policy_rules.SOURCES, policy_rules.PENDING),
            f"규칙 {n}개·출처 {len(policy_rules.SOURCES)}개 — 출처·날짜·판·구간이 온전하다")
    section("기관이 적어 둔 예와 손으로 푼 예", case_faults(), f"{len(CASES)}가지가 모두 같다")
    section("월 상환액 — 다달이 갚아 본다", payment_faults(), "만기에 0 이 된다")
    section("최대 대출 — 만원 더 빌려 본다", forward_faults(), "2,500가지에서 한도까지는 되고 만원 더는 안 된다. 월 상환액은 만기에 0 이 된다")
    section("은행 대출의 DTI", dti_faults(), "DSR 을 지키면 DTI 도 지킨다")
    section("모르는 날", gap_faults(), "규칙이 없는 날에는 값을 내지 않는다")
    section("검진 알림", attention_faults(), "끝나기 전·끝난 날·확인한 지 오래된 날에 알린다")
    section("집 구하기 탭과", screen_faults(FIRST_HOME.read_text(encoding="utf-8")), "생애최초 감면 숫자가 같다")
    print("\n== 일부러 틀리게 ==")
    guard()
    print(f"\n{'실패 ' + str(len(fails)) + '건' if fails else '모두 통과'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
