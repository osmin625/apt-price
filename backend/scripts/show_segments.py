"""세그먼트 민감도 — 내리고 오를 때 가격대·연식·면적 묶음이 얼마나 다르게 움직였나를 글로 찍는다.

    python -m scripts.show_segments                 # 국면마다
    python -m scripts.show_segments --check         # 내림 국면을 흔들어 본다(창·표본·견주는 범위)
    python -m scripts.show_segments --without 만세 효행

2021-01~2024-09 는 past.db, 그 뒤는 apt.db 의 실거래다. 세는 법은 `realestate/services/segments.py`, 잰 값과 읽는 법은
docs/analysis/segments.md. **내린 때는 한 번뿐이라** '원래 그렇다' 로 읽지 않는다.
"""

from __future__ import annotations

import argparse
from collections import defaultdict

from sqlalchemy import select

from app.core.db import SessionLocal
from app.realestate import past_store as past
from app.realestate import pricing
from app.realestate.clients.molit import DISTRICTS
from app.realestate.models import Complex, Trade
from app.realestate.services import segments as sg
from scripts.show_precedents import district, names


def load() -> tuple[list[sg.Deal], dict[int, sg.Home]]:
    """두 파일의 거래를 지금 단지 번호로 잇는다. 이름이 안 맞는 옛 거래는 버린다(docs/data/past-trades.md)."""
    with SessionLocal() as db:
        homes, by_name = {}, {}
        for c in db.execute(select(Complex.id, Complex.sgg_cd, Complex.umd_nm, Complex.name_key, Complex.build_year,
                                   Complex.household_count)):
            homes[c.id] = sg.Home(c.sgg_cd, c.sgg_cd + c.umd_nm, c.build_year, c.household_count)
            by_name[c.sgg_cd, c.umd_nm, c.name_key] = c.id
        new = [sg.Deal(c, ym.replace("-", ""), a, f, p, k or "") for c, ym, a, f, p, k in db.execute(
            select(Trade.complex_id, Trade.deal_ym, Trade.exclusive_area, Trade.floor, Trade.deal_amount,
                   Trade.deal_type).where(Trade.source == "molit"))]
    if not new:
        raise SystemExit("실거래가 비어 있습니다 — python -m scripts.ingest_trades 를 먼저 돌리십시오")
    p = past.PastTrade
    with past.reader() as db:
        gone = past.missing(db)
        if gone:
            raise SystemExit(f"past.db 에 빠진 (구, 월)이 {len(gone)}개 있습니다 — python -m scripts.ingest_past_trades")
        rows = db.execute(select(p.sgg_cd, p.umd_nm, p.apt_nm, p.deal_ym, p.exclusive_area, p.floor, p.deal_amount,
                                 p.deal_type).where(p.dup_no == 0)).all()
    old = [sg.Deal(c, ym.replace("-", ""), a, f or None, amt, k) for s, u, n, ym, a, f, amt, k in rows
           if (c := by_name.get((s, u, pricing.name_key(n)))) is not None]
    print(f"옛 거래 {len(rows):,}건 가운데 {len(old):,}건({100 * len(old) / len(rows):.1f}%)을 지금 단지에 이었다."
          f" 지금 거래 {len(new):,}건")
    return old + new, homes


def dash(w: sg.Window) -> str:
    return f"{w[0][:4]}-{w[0][4:]}~{w[1][4:]}"


def cell(v: dict | None) -> str:
    """'*' 는 95% 범위가 0 을 안 담는다는 표시다."""
    if v is None:
        return f"{'—':>24}"
    mark = "*" if v["low"] > 0 or v["high"] < 0 else " "
    return f"{v['value']:+6.1f}{mark}({v['low']:+5.1f}~{v['high']:+5.1f})".rjust(24)


def phases(deals: list[sg.Deal], homes: dict[int, sg.Home]) -> None:
    got = {p: sg.measure(deals, homes, p) for p in sg.PHASES}
    print("\n국면마다, 같은 구 안에서 기준 묶음보다 몇 % 높게 끝났나. 세 축을 함께 맞췄다. 괄호는 95% 범위")
    for p, r in got.items():
        print(f"  {p.name:<12} {dash(p.before)} → {dash(p.after)}: 전체 {r['mean']:+.1f}%,"
              f" 단지 {r['homes']}곳(면적까지 {r['cells']}칸, 법정동 {r['dongs']})")
    print(f"\n{'':18}" + "".join(p.name.rjust(21) for p in got))
    for axis, segs in sg.AXES.items():
        print(f"{axis} (기준 {sg.BASE[axis]})")
        for s in segs:
            print(f"  {s:<12}" + "".join(cell(r["each"].get((axis, s))) for r in got.values()))
    for p, r in got.items():
        for (axis, s), n in r["thin"].items():
            print(f"  {p.name} {axis} {s}: 단지 {n}곳이라 안 낸다({sg.MIN_HOMES}곳부터)")
        if not any(a == "가격대" for a, _ in r["each"]):
            print(f"  {p.name} 가격대: 가격대를 가른 때({dash(sg.TIER)})와 창이 겹쳐 안 낸다")


SHORT_2021 = {"41117", "41113", "41171"}  # 2021~2022년 건수가 공표보다 크게 모자란 구(docs/data/past-trades.md)


def check(deals: list[sg.Deal], homes: dict[int, sg.Home], every: list[sg.Deal]) -> None:
    f = sg.FALL
    keys = [("가격대", s) for s in sg.AXES["가격대"]] + [("면적", s) for s in sg.AXES["면적"]]
    keys += [("연식", s) for s in sg.AXES["연식"]]
    print(f"\n내림({dash(f.before)} → {dash(f.after)})을 흔들어 본 값\n{'':26}" + "".join(s.rjust(20) for _, s in keys))

    def line(label: str, r: dict) -> None:
        if "why" in r:
            print(f"  {label:<24} 못 잰다 — {r['why']}")
            return
        print(f"  {label:<24}" + "".join(cell(r["each"].get(k)) for k in keys) + f"  전체 {r['mean']:+.1f}%, {r['cells']}칸")

    rows = sg.cells(deals, homes, f, sg.tiers(deals, homes))
    big = lambda c: (homes[c.complex_id].households or 0) >= 300
    line("그대로", sg.compare(rows))
    line("같은 법정동 안", sg.compare(rows, within=lambda c: c.dong))
    line("같은 단지 안(면적만)", sg.compare(rows, within=lambda c: c.complex_id, axes=["면적"]))
    line("300세대 이상만", sg.compare([c for c in rows if big(c)]))
    line("300세대 이상, 법정동 안", sg.compare([c for c in rows if big(c)], within=lambda c: c.dong))
    line("집마다 같은 무게", sg.compare(rows, weigh=lambda c: 1.0))
    line("2021년이 모자란 구 빼고", sg.compare([c for c in rows if c.sgg not in SHORT_2021]))
    line("1~2층 빼고", sg.measure([d for d in deals if (d.floor or 0) > 2], homes, f))
    line("직거래도 넣고", sg.measure(every, homes, f))
    line("가격대를 2021-06~08 로", sg.measure(deals, homes, f, window=("202106", "202108")))
    for a, b in ((("202107", "202112"), ("202211", "202304")), (("202111", "202204"), ("202212", "202302")),
                 (("202109", "202111"), ("202309", "202311")), (("202109", "202111"), ("202412", "202502"))):
        line(f"{dash(a)[2:]} → {dash(b)[2:]}", sg.measure(deals, homes, sg.Phase("", a, b)))

    print("\n구 하나씩 뺀 값의 폭")
    out = [sg.compare([c for c in rows if c.sgg != s])["each"] for s in DISTRICTS]
    for k in keys:
        v = [r[k]["value"] for r in out if k in r]
        if v:
            print(f"  {k[0]} {k[1]:<10} {min(v):+.1f} ~ {max(v):+.1f}")

    print("\n구마다 따로(%, 괄호는 면적까지 센 집 수. 다섯 이상인 구만) — 단순 평균의 차이라 방향만 본다")
    for axis, s in (("가격대", "싼 1/3"), ("면적", "85㎡ 이상")):
        by: dict[tuple[str, str], list[sg.Cell]] = defaultdict(list)
        for c in rows:
            by[c.sgg, c.labels[axis]].append(c)
        mean = lambda xs: sum(c.change * c.weight for c in xs) / sum(c.weight for c in xs)
        got = [(mean(by[g, s]) - mean(by[g, sg.BASE[axis]]), g, len(by[g, s])) for g in DISTRICTS
               if min(len(by[g, s]), len(by[g, sg.BASE[axis]])) >= 5]
        print(f"  {axis} {s}: " + ", ".join(f"{names([g])} {sg.pct(d):+.0f}({n})" for d, g, n in sorted(got, reverse=True)))


def main() -> int:
    ap = argparse.ArgumentParser(description="세그먼트 민감도")
    ap.add_argument("--check", action="store_true", help="내림 국면을 여러 방법으로 다시 잰다")
    ap.add_argument("--without", type=district, nargs="+", action="extend", default=[], help="빼고 볼 구")
    args = ap.parse_args()
    every, homes = load()
    if args.without:
        print(f"뺀 구: {names(args.without)}")
        every = [d for d in every if homes[d.complex_id].sgg not in args.without]
    # 직거래는 뺀다(증여성 거래가 섞여 싸게 찍힌다). 2021-10 까지는 유형이 비어 있어 그 앞의 직거래는 남는다.
    deals = [d for d in every if d.kind != "직거래"]
    if args.check:
        check(deals, homes, every)
    else:
        phases(deals, homes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
