"""이 집을 이 사람이 사면 — 최대 대출, 필요한 내 돈, 매달 갚는 돈. **예측이 아니라 산수다.**

규칙은 `policy_rules.py` 에서 그날 값을 받아 쓴다. 여기에는 숫자를 적지 않는다. 규칙을 모르는 날이면
`RuleGap` 이 올라온다 — 옛 한도로 계산한 '필요한 돈' 은 빈칸보다 나쁘다.

## 무엇을 내나 — `plan()`

    집(구·값·전용면적·시세·보증금) + 사람(집 수·생애최초·소득·…) + 은행 금리 조건 + 날짜
      → 대출마다: 최대 대출 · 무엇이 막았나 · 월 상환액 · 필요한 내 돈
      → 취득세·중개보수 같은 비용 · 그 집에 걸리는 의무(전입·실거주·처분) · 쓴 규칙의 시행일과 출처

## 모르는 것을 지어내지 않는다

- 대출은 `yes`·`no`·`unknown` 으로 답한다. **안 될 수도 있는데 정보가 없으면** `need` 에 적고 `unknown` 이다.
  정보에 따라 **더 나올 수 있는 것**은 `upside` 에 얼마까지인지와 함께 적는다. 둘을 섞지 않는다.
- **소득을 모르면 은행의 DSR 은 재지 않고** 그 한도에 `None` 을 둔다. 대신 그 대출을 다 받으려면 소득이
  얼마여야 하는지를 낸다(`income_needed`, 은행과 보금자리론) — 매물만 보고 쓰는 근거서에는 이쪽이 쓸모 있다.
  정책대출은 자격이 되는 소득에 끝이 있으므로 그 소득으로 DTI 를 잰다 — 누구도 못 받는 금액을 말하지 않는다.
- 안 준 정보를 어느 한쪽으로 놓고 셌으면 `assumed` 에 적는다. 낼 돈인데 못 센 것은 `costs()['omitted']` 에 적는다.
- **빌릴 수 있는 돈이 0 이면 `no` 다.** '된다, 최대 0원' 은 답이 아니다. 다만 모르는 것에 따라 0 이 아닐 수 있으면
  `unknown` 이다.

## 어느 쪽으로 틀리나

돈이 모자라는 쪽이 더 나쁘므로 애매하면 **내 돈이 더 드는 쪽**으로 센다. 대출은 만원 아래를 버리고,
필요한 돈은 올린다. 방공제는 모기지보험이 없는 것으로 보고, 중개보수는 상한에 부가세까지 넣는다.

필요한 내 돈은 **잔금 날의 돈**이다. 세입자의 보증금을 넘겨받으면 그만큼 덜 들지만 나갈 때 돌려줘야 한다 —
`deposit_due` 와 알림으로 따로 말한다. 말하지 않으면 전세 낀 집이 수억원 싸 보인다.

## DTI 를 은행 대출에 안 쓰는 까닭

은행 주담대에는 DTI(투기과열 40%·생애최초와 비규제 수도권 60%)도 걸린다. 그런데 DSR 은 비율이 40% 로
같거나 작고, 분자에 다른 빚의 원금과 스트레스 금리까지 들어가 보통 더 크다. 총대출 1억원 이하라 DSR 을 안
보는 대출은 DTI 도 뺄 수 있다. **예외는 원금이 DSR 에 안 들어가는 빚**(보험계약대출)이 클 때다 — DTI 는 그
이자를 평균 가계대출금리+1%p 로 세서 더 커질 수 있다. 드물고 그 금리를 갖고 있지 않아 재지 않는다.
정책대출은 반대로 DSR 을 안 보고 DTI 로 자른다.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, replace
from fractions import Fraction

from ..clients.molit import DISTRICTS
from . import policy_rules
from .policy_rules import RuleGap

WON = 10_000  # 만원 → 원


# ──────────────────────────────────────────────────────────
# 입력
# ──────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Home:
    sgg: str
    price: int  # 매매가(만원)
    area: float  # 전용면적(㎡)
    # 시세(한국부동산원·KB 일반평균가, 만원). 은행은 매매가가 아니라 이 값으로 LTV 와 한도 구간을 정한다.
    # 우리에게 그 자료가 없어 비우면 매매가로 대신하고 `assumed` 에 적는다. 매매가가 시세보다 낮으면 LTV 는 매매가로
    # 센다(`ltv_base`).
    appraisal: int | None = None
    deposit: int = 0  # 넘겨받는 세입자의 보증금(만원). 0 이면 빈집
    lease_months: int | None = None  # 그 임대차가 몇 달 남았나
    official_price: int | None = None  # 공시가격(만원) — 국민주택채권에만 쓴다

    def __post_init__(self):
        if self.sgg not in DISTRICTS:
            raise ValueError(f"규칙표에 없는 지역입니다: {self.sgg}")
        if self.price <= 0 or self.area <= 0:
            raise ValueError("집값과 전용면적은 0보다 커야 합니다")
        if not 0 <= self.deposit < self.price:
            raise ValueError("보증금은 0 이상이고 집값보다 작아야 합니다")

    @property
    def value(self) -> int:
        """시세 — 금액 한도의 구간과 자격의 집값 기준."""
        return self.appraisal or self.price

    @property
    def ltv_base(self) -> int:
        """LTV 를 곱하는 값. 시세만 쓰면 시세보다 싸게 산 집의 대출이 집값을 넘어 필요한 내 돈이 음수가 된다.
        은행이 낮은 쪽을 쓴다는 공식 문서는 못 찾았고, 내 돈이 더 드는 쪽으로 골랐다."""
        return min(self.value, self.price)


@dataclass(frozen=True)
class Buyer:
    """사는 세대. 소득은 부부합산 세전 연소득(만원)이고, 합치면 **빚도 부부 것을 합친다**(시행세칙 별표 18 제9호)."""

    homes: int = 0  # 지금 가진 집
    dispose: bool = False  # 그 집을 기한 안에 판다(1주택일 때만 뜻이 있다)
    first_home: bool | None = None  # 세대 모두 집을 가져 본 적이 없다. 모르면 아닌 것으로 세고 그렇게 적는다
    householder: bool | None = None  # 신청인이 세대주인가
    householder_spouse: bool = False  # 신청인이 세대주의 배우자인가 — 은행의 서민·실수요자만 세대주로 쳐 준다
    income: int | None = None
    dual_income: bool = False
    assets: int | None = None  # 순자산
    married: bool | None = None
    newlywed: bool = False  # 혼인신고 7년 안이거나 석 달 안에 결혼
    children: int = 0  # 만 19세 미만
    newborn: bool = False  # 2년 안에 출산·입양 — 신생아 특례대출의 조건
    # 막내를 낳은 날(YYYY-MM-DD, 입양 제외) — 출산·양육 취득세 감면의 조건. `plan` 은 이 날로 `newborn`·`children` 도 채운다
    born: str | None = None
    age: int | None = None
    credit: int = 0  # 신용대출 잔액(만기 일시상환). 마이너스통장은 쓴 돈이 아니라 **한도**를 넣는다(감독규정 별표 6)
    credit_rate: float | None = None
    other_debt: int = 0  # 그 밖의 대출 잔액
    other_annual: int = 0  # 그 대출에 한 해 갚는 원리금(DSR 방식)

    def __post_init__(self):
        if self.first_home and self.homes:
            raise ValueError("집이 있으면 생애최초가 아닙니다")
        if self.dispose and self.homes != 1:
            raise ValueError("처분 조건은 1주택일 때만 있습니다")
        if self.credit and self.credit_rate is None:
            raise ValueError("신용대출이 있으면 그 금리가 필요합니다")
        if self.other_debt and not self.other_annual:
            raise ValueError("다른 대출이 있으면 한 해 갚는 돈이 필요합니다")
        if self.other_annual and not self.other_debt:
            raise ValueError("한 해 갚는 돈이 있으면 그 대출의 잔액이 필요합니다")  # 총대출 1억원 문턱을 잔액으로 본다
        # 날짜는 문자열끼리 견준다. fromisoformat 은 '20260301' 도 받는데, 그대로 두면 열 달 된 아이가 안 태어난 아이가 된다
        if self.born and dt.date.fromisoformat(self.born).isoformat() != self.born:
            raise ValueError(f"낳은 날은 YYYY-MM-DD 로 적습니다: {self.born}")

    @property
    def homeless(self) -> bool:
        return self.homes == 0

    @property
    def one_home_after(self) -> bool:
        """이 집을 사고 나면 한 채가 되나 — 은행이 무주택과 같게 보는 조건."""
        return self.homes == 0 or (self.homes == 1 and self.dispose)

    @property
    def kids(self) -> int:
        """자녀 수. 2년 안에 낳은 아이가 있다고 하고 자녀 수를 안 적으면 하나로 본다 — 0 으로 두면 자녀 가구의
        소득 기준을 못 받아 되는 보금자리론을 '안 된다' 고 했다."""
        return max(self.children, 1 if self.newborn else 0)


@dataclass(frozen=True)
class Terms:
    """은행 대출 조건. 상환은 원리금균등만 센다."""

    rate: float  # 연 %
    years: int = 30
    kind: str = "periodic"  # variable(변동) · mixed(고정 뒤 변동) · periodic(몇 년마다 변동) · fixed(만기까지 고정)
    fixed_years: int = 5  # mixed 의 고정기간, periodic 의 변동주기
    insured: bool = False  # 모기지보험(MCI·MCG)에 들어 방공제를 안 하나

    def __post_init__(self):
        if self.kind not in ("variable", "mixed", "periodic", "fixed"):
            raise ValueError(f"모르는 금리 유형입니다: {self.kind}")
        if self.rate <= 0 or self.years <= 0:
            raise ValueError("금리와 만기는 0보다 커야 합니다")


class Book:
    """그날의 규칙을 꺼내면서 **무엇을 썼는지** 적어 둔다 — 근거서에 시행일과 출처를 달아야 한다."""

    def __init__(self, on: str):
        self.on = on
        self._used: dict[str, policy_rules.Rule] = {}

    def __call__(self, rule_id: str):
        if rule_id not in self._used:
            self._used[rule_id] = policy_rules.get(rule_id, self.on)
        return self._used[rule_id].value

    def maybe(self, rule_id: str):
        """그날 없으면 `None` — 있을 때만 더해 주는 특례에만 쓴다. 한도·세율에 쓰면 모르는 것을 없는 것으로 만든다."""
        try:
            return self(rule_id)
        except RuleGap:
            return None

    def stale(self, rule_id: str) -> str | None:
        """끝난 뒤에도 잠깐 쓰는 규칙(달마다 공시하는 금리)이면 그 공시가 끝난 날."""
        r = self._used[rule_id]
        return r.until if r.until is not None and r.until < self.on else None

    def used(self) -> list[dict]:
        return [
            {"id": r.id, "since": r.since, "until": r.until, "note": r.note, "expired": self.stale(r.id) is not None,
             "sources": [{"org": s.org, "title": s.title, "url": s.url, "tier": s.tier}
                         for s in (policy_rules.SOURCES[k] for k in r.src)]}
            for r in self._used.values()
        ]


def _eok(v: int) -> str:
    """만원 → '6억원', '8,500만원', '5억 1,100만원'."""
    eok, man = divmod(v, 10_000)
    return (" ".join(x for x in (f"{eok}억" if eok else "", f"{man:,}만" if man else "") if x) or "0") + "원"


# ──────────────────────────────────────────────────────────
# 원리금균등
# ──────────────────────────────────────────────────────────
def monthly_payment(principal: float, rate: float, years: int) -> float:
    """매달 같은 돈을 갚을 때의 월 상환액. `principal` 과 같은 단위로 낸다."""
    n, i = years * 12, rate / 1200
    return principal / n if i == 0 else principal * i / (1 - (1 + i) ** -n)


def principal_for(payment: float, rate: float, years: int) -> float:
    """매달 `payment` 를 갚으면 빌릴 수 있는 원금 — 위 식의 거꾸로."""
    return payment / monthly_payment(1.0, rate, years)


# ──────────────────────────────────────────────────────────
# 지역
# ──────────────────────────────────────────────────────────
def regulated(book: Book, sgg: str) -> bool:
    return sgg in book("zone.regulated")


def permit(book: Book, sgg: str) -> bool | None:
    """아파트 토지거래허가구역인가. **None 은 모름** — 지정 기간이 끝났는데 그 뒤를 확인하지 않았다."""
    unknown = False
    for rule_id in ("zone.permit.molit", "zone.permit.gyeonggi"):
        try:
            if sgg in book(rule_id):
                return True
        except RuleGap:
            past = [r for r in policy_rules.versions(rule_id) if r.since <= book.on]
            unknown |= any(sgg in r.value for r in past)
    return None if unknown else False


# ──────────────────────────────────────────────────────────
# 대출에 두루 쓰는 것
# ──────────────────────────────────────────────────────────
def _limit(limit_id: str, label: str, amount: float | None) -> dict:
    return {"id": limit_id, "label": label, "amount": None if amount is None else max(0, math.floor(amount))}


def _binding(limits: list[dict]) -> tuple[int, str]:
    known = [x for x in limits if x["amount"] is not None]
    low = min(known, key=lambda x: x["amount"])
    return low["amount"], low["id"]


def _secured(book: Book, home: Home, insured: bool) -> int:
    """담보에서 먼저 빼는 돈 — 세입자의 보증금과 방 하나 몫(방공제) 가운데 큰 것.

    세입자가 있으면 보증금만 빼던 때가 있었다. 그러면 보증금 100만원짜리 월세가 든 집이 빈집보다 대출이 4,700만원
    더 나왔다. 시행세칙 별표 18 제4호는 보증금이 소액보증금보다 적으면 소액보증금을 빼라고 한다.
    """
    if insured:
        return home.deposit
    r = book("room.deduct")
    room = min(r["high"] if home.sgg in r["high_in"] else r["low"], int(home.value * r["cap"]))
    return max(home.deposit, room)


def _blank(pid: str, label: str, **more) -> dict:
    return {"id": pid, "label": label, "state": "yes", "why": [], "need": [], "upside": [], "note": [], "limits": [],
            "max": 0, "binding": None, "rate": None, "years": None, "monthly": 0.0, "income_needed": None, **more}


def _settle(out: dict, home: Home) -> dict:
    """한도에서 최대 대출과 판정을 낸다. 0 원이면 되는 것이 아니다 — 모르는 것에 따라 0 이 아닐 수 있으면 `unknown`."""
    if out["why"]:
        return {**out, "state": "no", "need": [], "upside": [], "limits": [], "max": 0, "binding": None, "monthly": 0.0}
    amount, binding = _binding(out["limits"])
    out = {**out, "max": amount, "binding": binding, "state": "unknown" if out["need"] else "yes",
           "monthly": None if out["rate"] is None else round(monthly_payment(amount, out["rate"], out["years"]), 1)}
    if amount:
        return out
    if out["upside"]:
        return {**out, "state": "unknown"}
    # 보증금이 있다고 늘 보증금 탓은 아니다. 싼 집은 방공제가 0 을 만든다
    why = ("소득으로 이 대출을 갚을 몫이 남지 않는다" if binding in ("dsr", "dti")
           else "넘겨받는 보증금이 집값으로 빌릴 수 있는 돈보다 크다" if home.deposit + 1 > home.ltv_base * out["ltv"]
           else "집값에서 방 하나 몫의 보증금을 빼면 빌릴 돈이 없다")
    return {**out, "state": "no", "why": [why], "need": []}


def _tenant_gate(home: Home, buyer: Buyer, book: Book, why: list[str], need: list[str], defer_id: str | None) -> None:
    """세입자가 있는 집을 주담대로 살 수 있나 — 허가구역이면 허가가, 아니면 전입 의무가 막는다.

    `defer_id` 는 허가구역 밖에서 전입을 미뤄 주는 규칙이다. 보금자리론 업무처리기준에는 허가증을 낸 경우만 예외로 적혀
    있어 `None` 을 준다.
    """
    if not home.deposit:
        return
    zone = permit(book, home.sgg)
    months = book("permit.terms")["acquire_months"] if zone else book("loan.movein_months")
    if home.lease_months is None:
        need.append("세입자의 남은 임대차 기간")
        return
    if zone is None and home.lease_months > book("permit.terms")["acquire_months"]:
        # 지정이 연장됐으면 허가가 막는다. 모르는 날을 '허가구역 아님' 으로 세면 전날 안 되던 집이 '된다' 가 된다
        if home.lease_months <= months:
            need.append("토지거래허가구역 지정이 연장됐는지")
            return
        # 전입 기한보다도 길면 거꾸로다 — 지정이 끝났으면 전입 의무로 안 되고, 연장됐을 때만 미룰 길이 있다. 그 길도
        # 없으면 어느 쪽이든 안 되므로 아래로 내려보낸다
        d = book.maybe("permit.lease_defer")
        if d and buyer.homeless and not (defer_id and book.maybe(defer_id)):
            need.append(f"토지거래허가구역 지정이 연장됐고 실거주를 미룰 조건이 맞나 — {d['homeless_since']} 부터 계속 무주택이고 "
                        f"{d['lease_on']} 에 이미 세 들어 있던 집. 지정이 끝났으면 {months}개월 안에 전입해야 해서 안 된다")
            return
    if home.lease_months <= months:
        return
    if zone:
        defer = book.maybe("permit.lease_defer")
        if defer and buyer.homeless:
            need.append(f"실거주를 미룰 조건 — {defer['homeless_since']} 부터 계속 무주택이고 {defer['lease_on']} 에 이미 "
                        "세 들어 있던 집인가")
        else:
            why.append(f"세입자의 임대차가 {months}개월 넘게 남아 토지거래허가가 나지 않는다")
        return
    defer = book.maybe(defer_id) if defer_id else None
    if defer and buyer.homeless:
        need.append(f"전입을 미룰 조건 — 파는 사람이 2주택 이상이고, 그 집에 만기일시상환 주담대가 있고, 세입자가 "
                    f"{defer['lease_on']} 에 이미 살고 있었나. 맞으면 임대차가 끝나고 {defer['extra_months']}개월까지 미룬다")
    else:
        why.append(f"대출받고 {months}개월 안에 전입해야 하는데 세입자의 임대차가 더 길게 남았다")


# ──────────────────────────────────────────────────────────
# 은행 주택담보대출
# ──────────────────────────────────────────────────────────
def lowincome(book: Book, home: Home, buyer: Buyer) -> bool | None:
    """서민·실수요자인가. **None 은 정보가 모자라 모름** — 규제지역에서 LTV 가 더 높다."""
    t = book("lowincome.terms")
    head = True if buyer.householder_spouse else buyer.householder
    if not buyer.homeless or home.value > t["price"] or head is False:
        return False
    if buyer.income is not None and buyer.income > t["income"]:
        return False
    return None if buyer.income is None or head is None else True


def bank_ltv(book: Book, home: Home, buyer: Buyer) -> tuple[float, str]:
    if not buyer.one_home_after:
        return book("ltv.owner"), "집을 두고 더 삼"
    if not regulated(book, home.sgg):
        if buyer.first_home:
            return book("ltv.metro.first"), "생애최초"
        return book("ltv.metro.homeless"), "무주택" if buyer.homeless else "처분 조건 1주택"
    if buyer.first_home:
        return book("ltv.regulated.first"), "생애최초"
    if lowincome(book, home, buyer):
        return book("ltv.regulated.lowincome"), "서민·실수요자"
    return book("ltv.regulated.homeless"), "무주택" if buyer.homeless else "처분 조건 1주택"


def stress(book: Book, terms: Terms) -> float:
    """DSR 을 잴 때만 더하는 금리(%p). 실제 이자에는 붙지 않는다."""
    if terms.kind == "fixed":
        return 0.0
    share = book("stress.share")
    kind = terms.kind
    if kind != "variable" and terms.fixed_years < share["min_fixed_years"]:
        kind = "variable"  # 고정·변동주기가 5년이 안 되면 변동형으로 본다
    part = terms.fixed_years / terms.years
    for under, times in share[kind]:
        if under is None or part < under:
            return round(book("stress.metro") * times, 4)
    raise AssertionError("끝 칸이 없는 스트레스 표")


def _other_annual(book: Book, buyer: Buyer) -> float:
    """다른 빚에 한 해 갚는 돈(DSR 방식, 만원)."""
    out = float(buyer.other_annual)
    if buyer.credit:
        s = book("stress.credit")
        rate = buyer.credit_rate + (s["rate"] if buyer.credit > s["over"] else 0)
        out += buyer.credit / book("dsr.credit_years") + buyer.credit * rate / 100
    return out


def bank_loan(home: Home, buyer: Buyer, terms: Terms, book: Book) -> dict:
    if terms.years > book("loan.max_years"):
        raise ValueError(f"수도권 주담대 만기는 {book('loan.max_years')}년까지입니다")
    ltv, who = bank_ltv(book, home, buyer)
    out = _blank("bank", "은행 주택담보대출", rate=terms.rate, years=terms.years, ltv=ltv, **{"as": who})
    if ltv == 0:
        out["why"].append("집을 두고 더 사면 수도권에서는 집을 사는 목적의 주담대가 나오지 않는다")
        return _settle(out, home)
    _tenant_gate(home, buyer, book, out["why"], out["need"], "loan.movein_defer")

    dsr = book("dsr.bank")
    test_rate = terms.rate + stress(book, terms)
    others = _other_annual(book, buyer)
    debts = buyer.credit + buyer.other_debt

    def limits(ratio: float, income: int | None) -> list[dict]:
        cap = next(amount for upto, amount in book("cap.price") if upto is None or home.value <= upto)
        by_income = None
        if income is not None:
            room = max(0.0, income * dsr["ratio"] - others)
            # 총대출이 1억원 이하면 DSR 을 보지 않는다 — 소득이 적어도 그만큼은 막히지 않는다.
            by_income = max(principal_for(room / 12, test_rate, terms.years), dsr["floor"] - debts)
        return [_limit("ltv", "집값 대비(LTV)", round(home.ltv_base * ratio, 6) - _secured(book, home, terms.insured)),
                _limit("cap", "집값 구간별 한도", cap), _limit("dsr", "소득 대비(DSR)", by_income)]

    out["limits"] = limits(ltv, buyer.income)
    now = _binding(out["limits"])[0]
    poor = first = 0  # 서민·실수요자면, 생애최초면 얼마까지 나오나
    if regulated(book, home.sgg) and not buyer.first_home and lowincome(book, home, buyer) is None:
        t, high = book("lowincome.terms"), book("ltv.regulated.lowincome")
        # 말하는 소득으로 정말 나오는 금액이어야 한다 — 소득을 모르면 그 조건의 가장 높은 소득으로 DSR 까지 잰다
        poor = _binding(limits(high, t["income"] if buyer.income is None else buyer.income))[0]
        if poor > now:
            out["upside"].append(f"연소득 {_eok(t['income'])} 이하인 무주택 세대주(배우자 포함)면 LTV {high:.0%} 가 되어 "
                                 f"{_eok(poor)}까지")
    if buyer.homeless and buyer.first_home is None:
        high = book("ltv.regulated.first" if regulated(book, home.sgg) else "ltv.metro.first")
        first = _binding(limits(high, buyer.income))[0]
        if first > now:
            out["upside"].append(f"생애최초면 LTV {high:.0%} 가 되어 {_eok(first)}까지")
    # 총대출이 1억원 이하면 소득이 얼마든 답이 같으므로 묻지 않는다
    most = now or first
    if buyer.income is None and (most and most + debts > dsr["floor"] or not now and poor):
        out["need"].append("연소득")
    if not now and poor and buyer.householder is None and not buyer.householder_spouse:
        out["need"].append("신청인이 세대주인가")
    if not now and first:
        out["need"].append("생애최초인가")
    out = _settle({**out, "test_rate": round(test_rate, 4)}, home)
    # 이 대출을 다 받는 데 필요한 연소득. 총대출 1억원 이하면 소득을 따지지 않고, 빌릴 수 없으면 물을 것이 없다.
    if out["max"] and out["max"] + debts > dsr["floor"]:
        yearly = monthly_payment(out["max"], test_rate, terms.years) * 12 + others
        out["income_needed"] = math.ceil(yearly / dsr["ratio"])
    return out


# ──────────────────────────────────────────────────────────
# 정책대출
# ──────────────────────────────────────────────────────────
def _rate_of(table, income: int | None, years: int, options: tuple[int, ...]) -> float | None:
    if income is None:
        return None
    col = options.index(years)
    for upto, rates in table:
        if income <= upto:
            return rates[col]
    return None


def _policy_years(options: tuple[int, ...], years: int, out: dict) -> int:
    """은행 만기와 견줄 수 있게 같은 만기로. 그 만기가 없으면 바로 위 칸으로 세고 그렇게 적는다."""
    pick = next((y for y in options if y >= years), options[-1])
    if pick != years:
        out["note"].append(f"만기가 {'·'.join(map(str, options))}년뿐이라 {pick}년으로 셌다")
    return pick


def _dti_other(buyer: Buyer) -> float:
    """DTI 분자에 들어가는 다른 빚의 한 해 몫."""
    return buyer.credit * (buyer.credit_rate or 0) / 100 + buyer.other_annual


def _dti_top(buyer: Buyer, dti: float, options: list[tuple[int, float]], years: int) -> dict:
    """소득을 모를 때의 DTI 한도 — 자격이 되는 소득으로 나올 수 있는 가장 큰 금액.

    `options` 는 (그 구간의 가장 높은 소득, 금리)들이다. 이 한도를 비워 두면 10년 만기 보금자리론처럼 자격이 되는 어떤
    소득으로도 못 받는 금액을 최대라고 말한다.
    """
    best = max((_dti_cap(replace(buyer, income=income), dti, rate, years)["amount"], income) for income, rate in options)
    return _limit("dti", f"소득 대비(DTI, 연소득 {_eok(best[1])}일 때)", best[0])


def _tops(table, cap: int, years: int, options: tuple[int, ...]) -> list[tuple[int, float]]:
    """금리표의 구간마다 (자격 안에서 가장 높은 소득, 금리)."""
    below = [min(upto, cap) for i, (upto, _) in enumerate(table) if i == 0 or table[i - 1][0] < cap]
    return [(income, _rate_of(table, income, years, options)) for income in below]


def _dti_cap(buyer: Buyer, dti: float, rate: float | None, years: int) -> dict:
    """DTI 한도. 분자는 이 대출의 원리금과 다른 빚의 **이자**다.

    규정은 다른 빚의 이자를 실제 금리가 아니라 '평균 가계대출금리(잔액기준)+1%p' 로 센다. 그 값을 갖고 있지 않아 자기
    금리로 세고, 다른 빚이 있으면 `assumed` 에 그렇게 적는다. 신용대출 밖의 빚은 원리금만 받으므로 그대로 넣는다.
    """
    if rate is None or buyer.income is None:
        return _limit("dti", "소득 대비(DTI)", None)
    return _limit("dti", "소득 대비(DTI)",
                  principal_for(max(0.0, buyer.income * dti - _dti_other(buyer)) / 12, rate, years))


def _which(price_too: bool) -> str:
    """시세로 판정한 것을 '집값' 이라고 적으면 4억 8,000만원짜리 집에 '집값이 5억원을 넘는다' 고 말하게 된다."""
    return "집값이" if price_too else "시세가"


def _over(what: str, value: float | None, cap: int, out: dict, name: str) -> None:
    if value is None:
        out["need"].append(name)
    elif value > cap:
        out["why"].append(f"{what} {_eok(cap)}을 넘는다")


def _single_earner(book: Book, pid: str, buyer: Buyer, cap: int) -> int | None:
    """신혼의 합산 소득이 기준(`cap`)을 넘어도 신청인 한 사람의 소득으로 볼 수 있으면 그 상한. 소득을 몰라도 낸다."""
    if not buyer.newlywed or buyer.income is not None and buyer.income <= cap:
        return None
    t = book.maybe("single_earner")
    return t[pid] if t else None


def _spouse_debt(out: dict, buyer: Buyer, one: int | None, measure) -> None:
    """그 특례는 **빚도** 신청인 것만 센다. 우리는 부부 빚을 합쳐 받으므로, 배우자 것이면 얼마까지인지를 말한다."""
    if one is None or not (buyer.credit or buyer.other_debt):
        return
    more = _binding(measure(replace(buyer, credit=0, credit_rate=None, other_debt=0, other_annual=0)))[0]
    if more > _binding(out["limits"])[0]:
        out["upside"].append(f"신청인 한 사람의 연소득이 {_eok(one)} 이하인 신혼 특례이고 다른 빚이 배우자 것이면 "
                             f"{_eok(more)}까지")


def _either_first(fn, home: Home, buyer: Buyer, book: Book, years: int) -> dict:
    """정책대출을 센다. 생애최초인지 모르면 아닌 것으로 세고, 생애최초면 얼마까지인지를 옆에 말한다.

    아니면 안 되고 생애최초면 되는 대출은 되는 쪽으로 세고 묻는다 — 디딤돌은 생애최초의 소득 기준이 1,000만원 높아서,
    아닌 것으로만 세면 되는 사람이 '소득이 넘는다' 는 말을 듣고 만다.
    """
    out = fn(home, buyer, book, years)
    if buyer.first_home is not None or not buyer.homeless:
        return out
    first = fn(home, replace(buyer, first_home=True), book, years)
    if out["state"] == "no" and first["state"] != "no":
        return {**first, "state": "unknown", "need": [*first["need"], "생애최초인가(아니면 안 된다)"]}
    if first["max"] > out["max"]:
        out["upside"].append(f"생애최초면 {_eok(first['max'])}까지")
    return out


def _fund_common(home: Home, buyer: Buyer, book: Book, out: dict, price: int, area: int) -> None:
    """디딤돌 계열(주택도시기금)에 같이 걸리는 조건."""
    if not buyer.homeless:
        out["why"].append("무주택 세대만 된다")
    if buyer.householder is None and not buyer.householder_spouse:  # 배우자라고 했으면 세대주가 아니라고 답한 것이다
        out["need"].append("신청인이 세대주인가")
    elif not buyer.householder:
        out["why"].append("세대주만 된다")
    if home.value > price:
        out["why"].append(f"{_which(home.price > price)} {_eok(price)}을 넘는다")
    if home.area > area:
        out["why"].append(f"전용면적이 {area}㎡를 넘는다")
    _over("순자산이", buyer.assets, book("fund.asset"), out, "순자산")
    months = book("didimdol.live")["movein_months"]
    if home.deposit and home.lease_months is None:
        out["need"].append("세입자의 남은 임대차 기간")
    elif home.deposit and home.lease_months > months:
        out["why"].append(f"대출받고 {months}개월 안에 들어가 살아야 하는데 세입자의 임대차가 더 길게 남았다")


def didimdol(home: Home, buyer: Buyer, book: Book, years: int = 30) -> dict:
    t = book("didimdol.terms")
    out = _blank("didimdol", "디딤돌대출", ltv=t["ltv"])
    out["years"] = years = _policy_years(t["years"], years, out)
    family = buyer.newlywed or buyer.kids >= 2
    price, area = (t["price_family"] if family else t["price"]), t["area"]
    limit = t["limit_family"] if family else t["limit_first"] if buyer.first_home else t["limit"]
    wed = None  # 혼인 여부를 몰라 단독세대의 한도로 셌을 때, 결혼했으면 되는 한도
    # 미혼 단독세대주는 조건이 따로다. 자녀가 있으면 단독세대가 아니다.
    if not family and not buyer.kids and buyer.married is not True:
        s = t["single"]
        alone = s["limit_first"] if buyer.first_home else s["limit"]
        too_young = buyer.age is not None and buyer.age < s["age"]
        if buyer.married is None:
            out["need"].append("혼인 여부")
            if home.value <= s["price"] and home.area <= s["area"] and not too_young:
                wed, limit = limit, alone
        elif too_young:
            out["why"].append(f"만 {s['age']}세가 안 된 미혼 단독세대주는 원칙적으로 안 된다")
        else:
            # 나이를 몰라도 단독세대주의 조건으로 센다 — 되는 나이라면 이것이고, 일반 조건이 맞는 나이는 없다
            if buyer.age is None:
                out["need"].append("나이")
            price, area, limit = s["price"], s["area"], alone
    _fund_common(home, buyer, book, out, price, area)

    cap = (t["income_newlywed"] if buyer.newlywed
           else t["income_first"] if buyer.first_home or buyer.kids >= 2 else t["income"])
    table = book("newlywed.rate" if buyer.newlywed and buyer.first_home else "didimdol.rate")
    one = _single_earner(book, "didimdol", buyer, cap)
    special = one is not None and buyer.income is not None
    if special:
        out["need"].append(f"신청인 한 사람의 연소득({_eok(one)} 이하면 신혼 특례)")
    else:
        _over("부부합산 연소득이", buyer.income, cap, out, "연소득")
        out["rate"] = _rate_of(table, buyer.income, years, t["years"])

    def limits(who: Buyer, product: int, top: int) -> list[dict]:
        return [_limit("ltv", "집값 대비(LTV)", round(home.ltv_base * t["ltv"], 6) - _secured(book, home, False)),
                _limit("cap", "상품 한도", product),
                _dti_top(who, t["dti"], _tops(table, top, years, t["years"]), years) if special or who.income is None
                else _dti_cap(who, t["dti"], out["rate"], years)]

    top = one if special else cap
    out["limits"] = limits(buyer, limit, top)
    if wed:
        more = _binding(limits(buyer, wed, top))[0]
        if more > _binding(out["limits"])[0]:
            out["upside"].append(f"결혼했으면 상품 한도가 {_eok(wed)}이 되어 {_eok(more)}까지")
    _spouse_debt(out, buyer, one, lambda who: limits(who, limit, one))
    return _settle(out, home)


def newborn(home: Home, buyer: Buyer, book: Book, years: int = 30) -> dict:
    t = book("newborn.terms")
    out = _blank("newborn", "신생아 특례 디딤돌대출", ltv=t["ltv"])
    out["years"] = years = _policy_years(t["years"], years, out)
    out["note"].append(f"특례금리는 처음 {t['special_years']}년이고 그 뒤에는 오른다")
    if not buyer.newborn:
        out["why"].append(f"{t['birth_years']}년 안에 출산하거나 입양한 세대만 된다")
    _fund_common(home, buyer, book, out, t["price"], t["area"])
    cap, table = t["income_dual"] if buyer.dual_income else t["income"], book("newborn.rate")
    _over("부부합산 연소득이", buyer.income, cap, out, "연소득")
    if buyer.dual_income and buyer.income is not None and t["income"] < buyer.income <= t["income_dual"]:
        out["need"].append(f"부부 각자의 연소득(둘 다 {_eok(t['income_dual_each'])} 이하여야 한다)")
    out["rate"] = _rate_of(table, buyer.income, years, t["years"])
    out["limits"] = [_limit("ltv", "집값 대비(LTV)", round(home.ltv_base * t["ltv"], 6) - _secured(book, home, False)),
                     _limit("cap", "상품 한도", t["limit"]),
                     _dti_top(buyer, t["dti"], _tops(table, cap, years, t["years"]), years) if buyer.income is None
                     else _dti_cap(buyer, t["dti"], out["rate"], years)]
    return _settle(out, home)


def bogeumjari(home: Home, buyer: Buyer, book: Book, years: int = 30) -> dict:
    t = book("bogeumjari.terms")
    out = _blank("bogeumjari", "보금자리론")
    out["years"] = years = _policy_years(t["years"], years, out)
    if not buyer.one_home_after:
        out["why"].append("무주택이거나 지금 집을 팔 1주택만 된다")
    # 시세·매매가 가운데 하나라도 넘으면 안 된다
    if max(home.value, home.price) > t["price"]:
        out["why"].append(f"{_which(home.price > t['price'])} {_eok(t['price'])}을 넘는다")
    _tenant_gate(home, buyer, book, out["why"], out["need"], None)

    caps = [t["income"]]
    if buyer.newlywed:
        caps.append(t["income_newlywed"])
    if buyer.kids:
        caps.append(t["income_one"] if buyer.kids == 1 else t["income_two"])
    one = _single_earner(book, "bogeumjari", buyer, max(caps))
    special = one is not None and buyer.income is not None
    if special:
        out["need"].append(f"신청인 한 사람의 연소득({_eok(one)} 이하면 신혼 특례)")
    else:
        _over("부부합산 연소득이", buyer.income, max(caps), out, "연소득")

    # 생애최초 보금자리론은 대출받는 날 임대차가 있으면 안 된다(업무처리기준 제11장) — 그때는 일반으로 센다.
    first = bool(buyer.first_home) and not home.deposit
    limit = max(t["limit_two"] if buyer.kids >= 2 else t["limit"], t["limit_first"] if first else 0)
    ltv, dti = t["ltv"], t["dti"]
    out["rate"] = book("bogeumjari.rate")[t["years"].index(years)]
    if (day := book.stale("bogeumjari.rate")):
        out["note"].append(f"금리는 {day} 까지 신청분의 공시다. 그 뒤 새 금리는 확인하지 않았다")
    if regulated(book, home.sgg):
        out["rate"] = round(out["rate"] + book("bogeumjari.rate_regulated"), 4)

    # 아파트는 방공제가 없다. 세입자가 있으면 그 보증금만 뺀다. 집값은 시세와 매매가 중 낮은 금액이다.
    def limits(who: Buyer, ratio: float, dti_ratio: float, top: int) -> list[dict]:
        return [_limit("ltv", "집값 대비(LTV)", round(home.ltv_base * ratio, 6) - home.deposit),
                _limit("cap", "상품 한도", limit),
                _dti_top(who, dti_ratio, [(top, out["rate"])], years) if special or who.income is None
                else _dti_cap(who, dti_ratio, out["rate"], years)]

    # 자격이 되는 가장 높은 소득. 특례에서 DTI 를 비워 두던 때는 10년 만기에 누구도 못 받는 4억 2,000만원을 말했다
    top = one if special else max(caps)
    if regulated(book, home.sgg) and not first \
            and not (buyer.homeless and (top if buyer.income is None else buyer.income) <= t["exempt_income"]):
        ltv, dti = t["ltv_regulated"], t["dti_regulated"]
    out["ltv"], out["limits"] = ltv, limits(buyer, ltv, dti, top)
    if ltv < t["ltv"] and buyer.homeless and buyer.income is None:
        more = _binding(limits(buyer, t["ltv"], t["dti"], t["exempt_income"]))[0]
        if more > _binding(out["limits"])[0]:
            out["upside"].append(f"연소득 {_eok(t['exempt_income'])} 이하면 LTV {t['ltv']:.0%} 가 되어 {_eok(more)}까지")
    _spouse_debt(out, buyer, one, lambda who: limits(who, ltv, dti, one))
    out = _settle(out, home)
    if out["max"] and not special:
        yearly = monthly_payment(out["max"], out["rate"], years) * 12 + _dti_other(buyer)
        needed = math.ceil(yearly / t["dti"])
        # 규제지역이라도 이 소득 아래의 무주택자는 높은 DTI 를 쓴다
        out["income_needed"] = needed if dti == t["dti"] or buyer.homeless and needed <= t["exempt_income"] \
            else math.ceil(yearly / dti)
    return out


# ──────────────────────────────────────────────────────────
# 취득세와 부대비용
# ──────────────────────────────────────────────────────────
def acquisition_rate(book: Book, price: int) -> Fraction:
    """1~3% 구간의 취득세율. 6억~9억은 소수 넷째 자리(0.01%)로 반올림한다 — 7억이면 1.67%."""
    t = book("acq.standard")
    if price <= t["low"]:
        return Fraction(str(t["low_rate"]))
    if price > t["high"]:
        return Fraction(str(t["high_rate"]))
    percent = Fraction(price * 2, 30_000) - 3
    return Fraction(math.floor(percent * 100 + Fraction(1, 2)), 10_000)


def _homes_kind(book: Book, home: Home, buyer: Buyer) -> str:
    """취득세가 표준인가 중과인가 — `standard`·`mid`(8%)·`top`(12%)."""
    after = buyer.homes + 1
    if after == 2 and buyer.dispose:
        return "standard"  # 일시적 2주택
    if regulated(book, home.sgg):
        return "standard" if after == 1 else "mid" if after == 2 else "top"
    return "standard" if after <= 2 else "mid" if after == 3 else "top"


def _step(table, value: int, *, below: bool) -> tuple:
    """구간표에서 `value` 의 칸. `below` 면 '미만', 아니면 '이하' 로 끊는 표다."""
    for row in table:
        if row[0] is None or (value < row[0] if below else value <= row[0]):
            return row
    raise AssertionError("끝 칸이 없는 구간표")


def _years_after(day: str, n: int) -> str:
    d = dt.date.fromisoformat(day)
    # 2월 29일에 태어난 아이는 평년의 2월 28일로
    return (d.replace(year=d.year + n) if (d.month, d.day) != (2, 29) else dt.date(d.year + n, 2, 28)).isoformat()


def _relief(home: Home, buyer: Buyer, book: Book, tax: int, notes: list[str]) -> tuple[int, str]:
    """취득세 감면(원)과 이름. 겹치면 큰 것 하나만이다(지방세특례제한법 제180조)."""
    offers = []
    if buyer.first_home:
        try:
            offers.append(("생애최초", book("relief.first")))
        except RuleGap:
            notes.append("생애최초 취득세 감면이 이날에도 있는지 확인하지 못했다")
    r = book("relief.birth")
    amount = f"출산·양육 취득세 감면(최대 {_eok(r['amount'])})"

    def tenant_blocks(rule: dict, label: str) -> bool:
        """세를 놓은 것으로 보면 추징된다. 남은 임대차가 1년 안일 때만 괜찮다 — 모르면 감면을 세지 않는다."""
        if not home.deposit or home.lease_months is not None and home.lease_months <= rule["lease_months"]:
            return False
        notes.append(f"세입자가 {rule['lease_months']}개월 안에 나가지 않으면 {label} 취득세 감면을 못 받을 수 있어 세지 않았다")
        return True

    if home.price > r["price"] or not buyer.one_home_after:
        pass  # 집값이 넘거나 사고 나서 두 채면 낳은 날이 언제든 대상이 아니다
    elif buyer.born is None:
        if buyer.kids:
            notes.append(f"아이를 낳은 날을 알면 {amount}을 따질 수 있다")
    elif (r["born_since"] <= buyer.born <= r["born_until"]
          and buyer.born <= book.on <= _years_after(buyer.born, r["within_years"])):
        if buyer.homeless:
            offers.append(("출산·양육", r))
        elif not tenant_blocks(r, "출산·양육"):
            notes.append(f"지금 집을 {r['one_home_months']}개월 안에 팔아 한 채가 되면 {amount}을 받는다. 여기서는 세지 않았다")
    elif book.on < buyer.born <= min(r["born_until"], _years_after(book.on, r["before_years"])):
        if not tenant_blocks(r, "출산·양육"):
            notes.append(f"아이가 태어나기 전 {r['before_years']}년 안에 산 집도 태어난 뒤에 {amount}을 신청할 수 있다. "
                         "여기서는 세지 않았다")
    best, name, keep = 0, "", 0
    for label, r in offers:
        if home.price > r["price"] or tenant_blocks(r, label):
            continue
        got = min(tax, r["amount"] * WON)
        if got > best:
            best, name, keep = got, label, r["keep_years"]
    if best:
        start = "세입자의 임대차가 끝난 날" if home.deposit else "산 날"
        notes.append(f"{name} 감면은 {start}부터 {keep}년 안에 팔거나 세를 놓으면 도로 낸다")
        notes.append("감면을 받을 때 지방교육세가 같이 주는지는 자료가 갈린다. 줄지 않는 쪽으로 셌고, "
                     f"준다면 {float(best * Fraction(str(book('edu.standard')))) / WON:g}만원까지 덜 든다")
    return best, name


def costs(home: Home, buyer: Buyer, loan: int, book: Book, bond_discount: float | None = None) -> dict:
    """사는 데 드는 비용(만원). `bond_discount` 는 그날의 국민주택채권 할인율(%)."""
    won = home.price * WON  # 세금과 중개보수는 시세가 아니라 산 값으로
    kind = _homes_kind(book, home, buyer)
    rate = acquisition_rate(book, home.price) if kind == "standard" else Fraction(str(book("acq.heavy")[kind]))

    def cut(x) -> int:  # 지방세·국세는 10원 아래를 버린다
        return math.floor(x / 10) * 10

    acq = cut(won * rate)
    edu = cut(won * rate * Fraction(str(book("edu.standard")))) if kind == "standard" \
        else cut(won * Fraction(str(book("edu.heavy"))))
    rural_t = book("rural")
    big = home.area > rural_t["over"]
    rural = cut(won * Fraction(str(rural_t[kind]))) if big else 0

    notes: list[str] = []
    items = [{"id": "acq", "label": "취득세", "won": acq}]
    relief, relief_label = _relief(home, buyer, book, acq, notes) if kind == "standard" else (0, "")
    if relief:
        items.append({"id": "relief", "label": f"취득세 감면({relief_label})", "won": -relief})
        if big:
            rural += cut(relief * Fraction(str(rural_t["on_relief"])))
    items.append({"id": "edu", "label": "지방교육세", "won": edu})
    if rural:
        items.append({"id": "rural", "label": "농어촌특별세", "won": rural})

    _, broker_rate, broker_cap = _step(book("broker"), home.price, below=True)
    fee = math.floor(won * Fraction(str(broker_rate)))
    if broker_cap is not None:
        fee = min(fee, broker_cap * WON)
    items.append({"id": "broker", "label": "중개보수 상한", "won": fee})
    items.append({"id": "vat", "label": "중개보수 부가세", "won": math.floor(fee * Fraction(str(book("vat"))))})
    items.append({"id": "stamp", "label": "매매계약서 인지세",
                  "won": _step(book("stamp.sale"), home.price, below=False)[1] * WON})
    if loan:
        half = Fraction(str(book("stamp.loan_share")))
        items.append({"id": "stamp_loan", "label": "대출 약정서 인지세",
                      "won": int(_step(book("stamp.loan"), loan, below=False)[1] * WON * half)})
    items.append({"id": "registry", "label": "소유권이전 등기 수수료", "won": round(book("registry.fee") * WON)})

    omitted = ["법무사 보수", "근저당 설정 비용", "이사·수리비"]
    if home.official_price and bond_discount is not None:
        # 매입액은 만원 단위로, 5천원 이상이면 올린다
        buy = math.floor(home.official_price * Fraction(str(_step(book("bond"), home.official_price, below=True)[1]))
                         + Fraction(1, 2))
        items.append({"id": "bond", "label": "국민주택채권 할인",
                      "won": math.ceil(buy * WON * Fraction(str(bond_discount)) / 100)})
    else:
        omitted.insert(0, "국민주택채권 할인(공시가격과 그날 할인율이 있어야 한다)")
    if kind == "standard" and buyer.homes == 1 and buyer.dispose and regulated(book, home.sgg):
        y = book("acq.temp_years")
        notes.append(f"지금 집을 {y['both_regulated']}년 안에 팔아야 취득세가 중과되지 않는다"
                     f"(지금 집이 조정대상지역 밖이면 {y['else']}년)")
    total = sum(x["won"] for x in items)
    return {"kind": kind, "rate": float(rate), "items": [{**x, "amount": x["won"] / WON} for x in items],
            "total": math.ceil(total / WON), "omitted": omitted, "notes": notes}


# ──────────────────────────────────────────────────────────
# 이 집에 걸리는 의무
# ──────────────────────────────────────────────────────────
def notices(home: Home, buyer: Buyer, usable: set[str], book: Book) -> list[dict]:
    """돈 말고 알아야 할 것. 문장 안의 숫자는 전부 규칙에서 온다. `usable` 은 받을 수 있는 대출의 id."""
    out: list[dict] = []

    def say(nid: str, text: str) -> None:
        out.append({"id": nid, "text": text})

    zone = permit(book, home.sgg)
    if home.deposit:
        when = "세입자가 나갈 때" if home.lease_months is None else f"{home.lease_months}개월 뒤 세입자가 나갈 때"
        text = f"{when} 보증금 {_eok(home.deposit)}을 돌려줘야 한다. 필요한 내 돈에는 들어 있지 않다."
        if zone:
            text += " 직접 살아야 하는 집이라 새 세입자의 보증금으로 메울 수 없다."
        say("deposit_due", text)
    if zone is None:
        say("permit_unknown", "토지거래허가구역 지정 기간이 지났다. 연장됐는지 시·군·구청에 확인한다.")
    elif zone:
        p = book("permit.terms")
        say("permit", f"아파트 토지거래허가구역이다. 계약하기 전에 허가를 받고, 허가받은 날부터 {p['acquire_months']}개월 안에 "
                      f"잔금과 등기를 마치고, 산 날부터 {p['live_years']}년을 직접 산다.")
        if buyer.homes:
            say("permit_other_home", f"집이 있으면 허가받은 날부터 {p['other_home_months']}개월 안에 그 집을 팔거나 "
                                     "세를 놓는 계획을 내야 한다.")
        if home.deposit:
            say("permit_tenant", _tenant_text(book, home, buyer, p))
    if usable & {"bank", "bogeumjari"}:
        if zone:
            book.maybe("loan.movein_waived_in_permit")  # 전입 의무를 말하지 않는 근거로 남긴다
        elif home.deposit and home.lease_months is not None and home.lease_months > book("loan.movein_months"):
            # 이 길이의 임대차에서 남는 주담대는 전입을 미룬 것뿐이다 — 여섯 달 안에 들어가라는 말은 지킬 수 없다
            defer = book.maybe("loan.movein_defer")
            if defer:
                say("movein", f"이 집의 주담대는 전입을 미룰 조건이 맞을 때만 나온다. 그때는 임대차가 끝나고 "
                              f"{defer['extra_months']}개월 안에 전입한다.")
        else:
            say("movein", f"주담대를 받으면 {book('loan.movein_months')}개월 안에 전입해야 한다.")
    if usable & {"didimdol", "newborn"}:
        d = book("didimdol.live")
        say("fund_live", f"디딤돌대출은 받은 날부터 {d['movein_months']}개월 안에 전입하고 {d['live_years']}년을 산다.")
    if buyer.homes == 1 and buyer.dispose:
        if "bank" in usable:
            d = book("loan.dispose")
            say("dispose", f"은행 대출을 받은 날부터 {d['months']}개월 안에 지금 집을 넘겨야 한다. "
                           f"어기면 대출을 바로 갚고 {d['ban_years']}년 동안 주택 대출을 못 받는다.")
        if "bogeumjari" in usable:
            d = book("bogeumjari.dispose")
            say("dispose_bogeumjari", f"보금자리론은 받은 날부터 {d['years']}년 안에 지금 집을 처분한다. "
                                      f"어기면 대출을 바로 갚고 {d['ban_years']}년 동안 보금자리론을 못 받는다.")
    if regulated(book, home.sgg):
        t = book("lowincome.terms")
        if (buyer.homeless and not buyer.first_home and (buyer.householder_spouse or buyer.householder is not False)
                and (buyer.income is None or buyer.income <= t["income"]) and t["price"] < home.value <= t["price_law"]):
            say("lowincome_gap", f"{_which(t['price'] < home.price <= t['price_law'])} {_eok(t['price'])}과 "
                                 f"{_eok(t['price_law'])} 사이다. 연소득 {_eok(t['income'])} 이하인 무주택 세대주(배우자 포함)면 "
                                 "은행에 따라 서민·실수요자 한도를 줄 수도 있으니 물어본다. 여기서는 세지 않았다.")
        c = book("credit.no_buy")
        if buyer.credit > c["over"]:
            say("credit", f"신용대출이 {_eok(c['over'])}을 넘으면 그 대출을 받은 날부터 {c['years']}년 동안 규제지역 집을 "
                          "사지 못한다. 사면 신용대출을 갚아야 한다.")
        if home.value > book("jeonse.recall"):
            say("jeonse", "내 전세대출이 있으면 이 집 세입자의 임대차와 내 전세대출 가운데 먼저 끝나는 날까지 갚아야 한다."
                if home.deposit else "내 전세대출이 있으면 이 집을 등기하는 날 갚아야 한다.")
    return out


def _tenant_text(book: Book, home: Home, buyer: Buyer, p: dict) -> str:
    m = p["acquire_months"]
    if home.lease_months is not None and home.lease_months <= m:
        return (f"세입자의 임대차가 {m}개월 안에 끝나므로 허가를 신청할 수 있다. 세입자가 나간 뒤 들어가 살고, 산 날부터 "
                f"{p['live_years']}년을 채운다.")
    head = f"세입자의 임대차가 {m}개월 넘게 남았으면 원칙적으로 허가가 나지 않는다."
    d = book.maybe("permit.lease_defer")
    if d is None:
        return head
    if not buyer.homeless:
        return head + " 실거주를 미뤄 주는 예외는 무주택자에게만 있다."
    return (f"{head} 다만 {d['homeless_since']} 부터 계속 무주택이고, {d['lease_on']} 에 이미 세 들어 있던 집이고, "
            f"{d['apply_by']} 까지 허가를 신청하면 그 임대차가 끝날 때까지(세입자가 계약갱신을 "
            f"요구하면 최장 {d['renew_years']}년 더) 실거주를 미룰 수 있다. "
            f"그때는 임대차가 끝난 날부터 {p['live_years']}년을 산다.")


# ──────────────────────────────────────────────────────────
# 합치기
# ──────────────────────────────────────────────────────────
def _assumed(home: Home, buyer: Buyer, said: Buyer, terms: Terms, loans: list[dict], book: Book) -> list[str]:
    """안 준 것을 어느 쪽으로 놓고 셌나. `said` 는 낳은 날로 채우기 전, 받은 그대로의 사람이다."""
    out = []
    if home.appraisal is None:
        out.append("은행은 매매가가 아니라 시세로 한도를 정한다. 시세를 몰라 매매가로 셌다")
    elif home.price < home.appraisal:
        out.append("매매가가 시세보다 낮아 집값 대비 한도는 매매가로 셌다. 은행이 시세로 보면 더 나올 수 있다")
    kind = {"variable": "변동형", "mixed": f"{terms.fixed_years}년 고정 뒤 변동형",
            "periodic": f"{terms.fixed_years}년 주기형", "fixed": "만기까지 고정형"}[terms.kind]
    more = "" if terms.kind == "variable" else ". 변동형이면 소득 한도가 더 작다"
    if terms.kind in ("mixed", "periodic") and "test_rate" in loans[0] \
            and terms.fixed_years < book("stress.share")["min_fixed_years"]:
        more = ". 그 기간이 짧아 소득 한도는 변동형과 같게 셌다"
    out.append(f"은행 금리는 {kind}으로 봤다{more}")
    # 디딤돌 계열은 모기지보험이 있어도 빼고, 보금자리론은 안 뺀다 — 어느 대출에서 뺐는지까지 말한다
    cut = [x["label"] for x in loans if x["limits"] and x["id"] != "bogeumjari"
           and _secured(book, home, terms.insured and x["id"] == "bank") > home.deposit]
    if cut:
        out.append(f"{'·'.join(cut)}은 방 하나 몫의 보증금을 담보에서 뺐다")
    out.append("은행이 스스로 더 낮게 두는 한도는 세지 않았다")
    if buyer.homeless and buyer.first_home is None:
        out.append("생애최초가 아닌 것으로 셌다. 생애최초면 대출 한도와 취득세 감면이 늘 수 있다")
    if buyer.one_home_after:
        # 정책대출의 소득·집값 기준과 한도를 바꾸는 것들 — 빠뜨리면 되는 대출을 '소득이 넘는다' 고 듣고 만다
        unsaid = [text for hit, text in (
            (not buyer.newlywed and buyer.married is not False, "신혼(혼인 7년 안)이 아닌 것"),
            (not buyer.kids, "아이가 없는 것"), (buyer.kids == 1 and not said.children, "아이가 하나인 것"),
            (buyer.newborn and buyer.homeless and buyer.married is not False and not buyer.dual_income, "외벌이인 것"),
        ) if hit]
        if unsaid:
            out.append(f"{'·'.join(unsaid)}으로 셌다. 다르면 정책대출의 소득·집값 기준과 한도가 올라갈 수 있다")
    if buyer.credit:
        out.append("정책대출은 신용대출의 이자를 실제 금리가 아니라 평균 가계대출금리에 1%p 를 더해 센다. 여기서는 준 금리로 "
                   "셌으니, 그보다 낮은 금리면 한도가 더 작다")
    if buyer.other_debt:
        out.append("정책대출은 다른 빚의 이자만 세는데 여기서는 한 해 원리금을 통째로 뺐다. 한도가 더 클 수 있다")
    else:
        out.append(("신용대출 말고 다른 빚은 없는" if buyer.credit else "다른 빚이 없는") + " 것으로 셌다"
                   + ("(지금 집의 주담대도 빚이다)" if buyer.homes else ""))
    if buyer.income is not None:
        r = book("dsr.income_average")
        out.append(f"소득은 준 값 그대로 썼다. 최근 {r['years']}년 소득이 {r['over']}% 넘게 차이 나면 은행은 평균으로 본다")
    out.append("모든 규칙을 이 날짜의 것으로 봤다. 잔금이 나중이면 세금과 금리는 그날의 규칙을 따른다")
    return out


def _with_child(buyer: Buyer, book: Book) -> Buyer:
    """낳은 날을 줬으면 아이가 있는 사람으로. 안 이으면 한 결과 안에서 취득세는 출산 감면을 세고 신생아 특례는 '출산한
    세대만 된다' 며 거절한다."""
    if buyer.born is None or buyer.born > book.on:
        return buyer
    young = book.on < _years_after(buyer.born, book("bogeumjari.terms")["child_under"])
    recent = book.on <= _years_after(buyer.born, book("newborn.terms")["birth_years"])
    return replace(buyer, children=max(buyer.children, int(young)), newborn=buyer.newborn or recent)


def plan(home: Home, buyer: Buyer, terms: Terms, on: str, bond_discount: float | None = None) -> dict:
    """대출 넷을 나란히. 서로 합치지 않는다 — 정책대출과 은행 대출을 한 집에 함께 받을 수 있는지는 확인하지 못했다."""
    book = Book(on)
    said, buyer = buyer, _with_child(buyer, book)
    loans = [bank_loan(home, buyer, terms, book)]
    for fn, pid, label in ((didimdol, "didimdol", "디딤돌대출"), (newborn, "newborn", "신생아 특례 디딤돌대출"),
                           (bogeumjari, "bogeumjari", "보금자리론")):
        try:
            loans.append(_either_first(fn, home, buyer, book, terms.years))
        except RuleGap as gap:
            # 정책대출 하나의 규칙이 끝났다고 은행 대출 계산까지 멈추지는 않는다. 은행 쪽 규칙이 없으면 위에서 멈춘다.
            loans.append(_blank(pid, label, state="unknown", max=None, monthly=None,
                                need=[f"{on} 의 규칙({gap.rule_id})"]))
    for x in loans:
        if x["state"] == "no" or x["max"] is None:
            x["costs"] = x["own_money"] = None
            continue
        c = costs(home, buyer, x["max"], book, bond_discount)
        x["costs"] = c["total"]
        x["own_money"] = home.price - home.deposit - x["max"] + c["total"]
    usable = {x["id"] for x in loans if x["state"] != "no" and (x["max"] or x["upside"])}
    cash = costs(home, buyer, 0, book, bond_discount)
    return {
        "on": on, "grade": "산수", "home": {"sgg": home.sgg, "sgg_name": DISTRICTS[home.sgg], "price": home.price,
                                              "appraisal": home.appraisal},
        "regulated": regulated(book, home.sgg), "permit": permit(book, home.sgg),
        "loans": loans,
        # 대출 없이 살 때 드는 돈 — 필요한 내 돈의 위쪽 끝
        "cash": {"costs": cash["total"], "own_money": home.price - home.deposit + cash["total"]},
        # 필요한 내 돈에 안 들어 있는, 나중에 돌려줄 돈
        "deposit_due": {"amount": home.deposit, "months": home.lease_months} if home.deposit else None,
        "costs": cash, "notices": notices(home, buyer, usable, book),
        "assumed": _assumed(home, buyer, said, terms, loans, book), "rules": book.used(), "checked": policy_rules.CHECKED,
    }
