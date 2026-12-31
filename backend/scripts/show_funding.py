"""이 집을 이 사람이 사면 — 최대 대출, 필요한 내 돈, 매달 갚는 돈을 글로 찍는다.

    python -m scripts.show_funding --sgg 수지 --price 12억 --area 84.9
    python -m scripts.show_funding --sgg 41465 --price 80000 --area 59 --first --income 7000 --married

돈은 만원이거나 '12억', '8억5000' 꼴이다. 금리를 안 주면 한국은행 신규취급액 주담대 평균(macro.db)의 마지막 달을 쓴다.
계산은 `realestate/services/funding.py`, 규칙은 `policy_rules.py` 가 한다. 화면은 아직 없다
(docs/analysis/funding.md).
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys

from app.realestate.clients.molit import DISTRICTS
from app.realestate.services.funding import Buyer, Home, Terms, plan
from app.realestate.services.policy_rules import RuleGap

MARK = {"yes": "된다", "no": "안 된다", "unknown": "확인 필요"}


def money(text: str) -> int:
    """'12억' '8억5000' '8억 5,000만' '85000' → 만원."""
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)억)?(\d+)?만?원?", re.sub(r"[\s,]", "", text))
    if not m or not any(m.groups()):
        raise argparse.ArgumentTypeError(f"돈으로 못 읽었습니다: {text}")
    return round(float(m.group(1) or 0) * 10_000) + int(m.group(2) or 0)


def district(text: str) -> str:
    hits = [c for c, name in DISTRICTS.items() if text == c or text in name]
    if len(hits) != 1:
        raise argparse.ArgumentTypeError(
            f"지역을 하나로 못 정했습니다: {text} → {[DISTRICTS[c] for c in hits] or list(DISTRICTS.values())}")
    return hits[0]


def won(v: float | None) -> str:
    if v is None:
        return "모름"
    eok, man = divmod(round(v), 10_000)
    return (" ".join(x for x in (f"{eok}억" if eok else "", f"{man:,}만" if man else "") if x) or "0") + "원"


def last_rate() -> tuple[float, str]:
    from app.macro import store

    rates = store.monthly("mortgage_rate")
    ym = max(rates)
    return rates[ym], f"한국은행 신규취급액 주담대 평균 {ym[:4]}-{ym[4:]}"


def main() -> int:
    ap = argparse.ArgumentParser(description="자금 조달 산수")
    ap.add_argument("--sgg", type=district, required=True, help="구 코드나 이름")
    ap.add_argument("--price", type=money, required=True, help="매매가")
    ap.add_argument("--area", type=float, required=True, help="전용면적 ㎡")
    ap.add_argument("--appraisal", type=money, help="시세(은행이 보는 값). 없으면 매매가")
    ap.add_argument("--deposit", type=money, default=0, help="넘겨받는 세입자 보증금")
    ap.add_argument("--lease-months", type=int, help="그 임대차의 남은 달")
    ap.add_argument("--official", type=money, help="공시가격 — 국민주택채권 계산에만")
    ap.add_argument("--bond", type=float, help="국민주택채권 할인율 %%")
    ap.add_argument("--homes", type=int, default=0, help="지금 가진 집 수")
    ap.add_argument("--dispose", action="store_true", help="그 집을 기한 안에 판다")
    ap.add_argument("--first", action=argparse.BooleanOptionalAction, help="생애최초")
    ap.add_argument("--householder", action=argparse.BooleanOptionalAction, help="신청인이 세대주인가")
    ap.add_argument("--householder-spouse", action="store_true", help="세대주의 배우자 — 은행 서민·실수요자는 된다")
    ap.add_argument("--income", type=money, help="부부합산 연소득")
    ap.add_argument("--assets", type=money, help="순자산")
    ap.add_argument("--married", action=argparse.BooleanOptionalAction, help="결혼했나")
    ap.add_argument("--newlywed", action="store_true")
    ap.add_argument("--dual", action="store_true", help="맞벌이")
    ap.add_argument("--children", type=int, default=0)
    ap.add_argument("--newborn", action="store_true", help="2년 안에 출산·입양 — 신생아 특례대출")
    ap.add_argument("--born", help="막내를 낳은 날 YYYY-MM-DD — 출산·양육 취득세 감면")
    ap.add_argument("--age", type=int)
    ap.add_argument("--credit", type=money, default=0, help="신용대출(마이너스통장은 한도)")
    ap.add_argument("--credit-rate", type=float)
    ap.add_argument("--other-debt", type=money, default=0, help="그 밖의 대출 잔액(배우자 것까지)")
    ap.add_argument("--other-annual", type=money, default=0, help="그 대출에 한 해 갚는 원리금")
    ap.add_argument("--rate", type=float, help="은행 주담대 금리 %%")
    ap.add_argument("--years", type=int, default=30)
    ap.add_argument("--kind", default="periodic", choices=["variable", "mixed", "periodic", "fixed"])
    ap.add_argument("--fixed-years", type=int, default=5)
    ap.add_argument("--insured", action="store_true", help="모기지보험에 들어 방공제를 안 한다")
    ap.add_argument("--on", default=dt.date.today().isoformat(), help="계약일 YYYY-MM-DD")
    ap.add_argument("--rules", action="store_true", help="쓴 규칙의 시행일과 출처까지")
    a = ap.parse_args()

    rate, rate_from = (a.rate, "직접 준 값") if a.rate else last_rate()
    try:
        p = plan(
            Home(a.sgg, a.price, a.area, a.appraisal, a.deposit, a.lease_months, a.official),
            Buyer(homes=a.homes, dispose=a.dispose, first_home=a.first, income=a.income, dual_income=a.dual,
                  assets=a.assets, married=True if a.newlywed else a.married, newlywed=a.newlywed, children=a.children,
                  householder=a.householder, householder_spouse=a.householder_spouse, newborn=a.newborn, born=a.born,
                  age=a.age, credit=a.credit, credit_rate=a.credit_rate, other_debt=a.other_debt,
                  other_annual=a.other_annual),
            Terms(rate, a.years, a.kind, a.fixed_years, a.insured), a.on, a.bond)
    except (ValueError, RuleGap) as e:
        print(e)
        return 1

    zone = {True: "토지거래허가구역", False: "허가구역 아님", None: "허가구역인지 모름"}[p["permit"]]
    print(f"{p['home']['sgg_name']} · {won(a.price)}{f' (시세 {won(a.appraisal)})' if a.appraisal else ''} · 전용 {a.area:g}㎡ · {p['on']} 기준")
    print(f"{'규제지역' if p['regulated'] else '규제지역 아님'} · {zone} · 은행 금리 {rate:g}% ({rate_from})\n")
    for x in p["loans"]:
        ltv = f"{x['as']} {x['ltv']:.0%}" if x.get("as") and x["ltv"] else f"LTV {x['ltv']:.0%}" if x.get("ltv") else ""
        terms = " · ".join(t for t in (ltv, f"금리 {x['rate']:g}%" if x["rate"] else "", f"{x['years']}년" if x["years"] else "") if t)
        print(f"■ {x['label']} — {MARK[x['state']]}" + (f" ({terms})" if terms and x["state"] != "no" else ""))
        for t in x["why"]:
            print(f"    · {t}")
        if x["need"]:
            print(f"    확인할 것: {', '.join(x['need'])}")
        if x["state"] == "no" or x["max"] is None:
            continue
        print(f"    최대 {won(x['max'])} · 매달 {won(x['monthly'])} · 필요한 내 돈 {won(x['own_money'])}")
        print("    " + " / ".join(f"{'▶ ' if y['id'] == x['binding'] else ''}{y['label']} {won(y['amount'])}"
                                  for y in x["limits"]))
        if x["income_needed"]:
            print(f"    다 받으려면 연소득 {won(x['income_needed'])} 이상")
        for t in [*x["upside"], *x["note"]]:
            print(f"    · {t}")
    c = p["costs"]
    print(f"\n■ 대출 없이 — 필요한 내 돈 {won(p['cash']['own_money'])} (비용 {won(p['cash']['costs'])})")
    if p["deposit_due"]:
        print(f"    따로 돌려줄 보증금: {won(p['deposit_due']['amount'])}")
    print("    " + " · ".join(f"{y['label']} {y['amount']:,g}만" for y in c["items"]))
    print(f"    안 센 것: {', '.join(c['omitted'])}")
    for t in [*c["notes"], *(n["text"] for n in p["notices"])]:
        print(f"  ! {t}")
    print("\n가정: " + ". ".join(p["assumed"]) + f".\n규칙 확인일 {p['checked']}")
    if a.rules:
        for r in p["rules"]:
            until = f" ~ {r['until']}" if r["until"] else " ~"
            print(f"  {r['id']:26} {r['since']}{until}{' (지난 값)' if r['expired'] else ''}  {r['sources'][0]['url']}")
            if r["note"]:
                print(f"  {'':26} {r['note']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
