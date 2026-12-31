"""전례 — 규제지역으로 묶일 때마다 그 전후 거래량·가격이 안 묶인 구와 얼마나 벌어졌나를 글로 찍는다.

    python -m scripts.show_precedents                # 공표 통계(2006~), 지정마다
    python -m scripts.show_precedents --months 6
    python -m scripts.show_precedents --border       # 최근 지정, 경계 1.5km 안 단지의 실거래(계약월)

**방향을 말하지 않는다.** 시기 수와 '규제가 안 바뀐 달에도 이만큼은 벌어진다' 를 늘 나란히 찍는다. 세는 법은
`realestate/services/precedent.py`, 이력은 `zone_history.py`, 읽는 법은 docs/analysis/precedents.md.
"""

from __future__ import annotations

import argparse
import collections

from sqlalchemy import select

from app.core.db import SessionLocal
from app.realestate.clients.molit import DISTRICTS
from app.realestate.models import Complex, RebStat, Trade
from app.realestate.services import precedent as pc

LABEL = {"volume": {"after": "앞 대비", "year": "전년 같은 달 대비", "before": "지정 전 몰림(전년비)"},
         "price": {"after": "지정 뒤", "before": "지정 전"}}


def names(sggs) -> str:
    return "·".join(DISTRICTS[s].split()[-1] for s in sggs) or "없음"


def series(db, metric: str) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for sgg, ym, v in db.execute(select(RebStat.sgg_cd, RebStat.ym, RebStat.value).where(RebStat.metric == metric)):
        out.setdefault(sgg, {})[ym] = v
    if not out:
        raise SystemExit(f"{metric} 이 비어 있습니다 — python -m scripts.ingest_reb 를 먼저 돌리십시오")
    return out


def line(label: str, r: dict) -> str:
    text = f"    {label:<14} {r['value']:+6.1f}%  (묶인 쪽 {r['each'][0]:+.1f}, 안 묶인 쪽 {r['each'][1]:+.1f})"
    b = r["base"]
    if b:
        text += (f"  | 규제가 안 바뀐 {b['months']}달(안 겹치면 {b['apart']}번): {b['low']:+.1f} ~ {b['high']:+.1f},"
                 f" 이보다 낮은 달 {b['below']}")
    s = r.get("similar")
    if s:
        text += (f"\n{'':19}지정 전만큼 벌어져 있던 {s['months']}달({s['episodes']}시기)의 그 뒤:"
                 f" 가운데 {s['median']:+.1f}, {s['min']:+.1f} ~ {s['max']:+.1f}")
    return text


def published(db, n: int) -> None:
    data = {"volume": series(db, "trade_volume"), "price": series(db, "sale_index")}
    found = pc.designations(DISTRICTS, "200401", max(ym for s in data["price"].values() for ym in s))
    eps = pc.episodes([d.ym for d in found])
    print(f"새로 묶인 달 {len(found)}번, 12개월 안에 이어진 것을 묶으면 {len(eps)}시기"
          + (" — 사례 적음" if len(eps) <= pc.FEW else ""))
    print(f"아래는 '묶인 쪽의 변화가 안 묶인 쪽보다 얼마나 컸나', 앞뒤 {n}달. 지정된 달은 뺐다.\n")
    for d in found:
        print(f"{d.day}  {names(d.treated)}{'  + 토지거래허가구역' if d.permit else ''}")
        for kind, title in (("volume", "거래량(신고월)"), ("price", "가격지수")):
            r = pc.measure(kind, data[kind], DISTRICTS, d, n)
            if "why" in r:
                print(f"  {title}: 못 잰다 — {r['why']}")
                continue
            gone = f", 뺀 구 {names(r['dropped'])}" if r["dropped"] else ""
            print(f"  {title}: {names(r['treated'])} ↔ {names(r['control'])}{gone}")
            for key, label in LABEL[kind].items():
                print(line(label, r[key]))
        print()


def border(db, within: float, n: int) -> None:
    points = {i: (s, la, ln) for i, s, la, ln in
              db.execute(select(Complex.id, Complex.sgg_cd, Complex.lat, Complex.lng).where(Complex.lat.is_not(None)))}
    # 직거래는 뺀다. 증여성 거래가 섞여 같은 집도 싸게 찍힌다(`Trade.deal_type` 주석의 실측).
    deals = [(c, a, m.replace("-", ""), p) for c, a, m, p in
             db.execute(select(Trade.complex_id, Trade.exclusive_area, Trade.deal_ym, Trade.deal_amount)
                        .where(Trade.deal_type != "직거래", Trade.source == "molit"))]
    first, last = min(x[2] for x in deals), max(x[2] for x in deals)
    count = collections.Counter((x[0], x[2]) for x in deals)
    print(f"\n경계 {within}km 안 단지의 중개거래, 계약월. 자료 {first}~{last} — 끝의 한두 달은 신고가 덜 됐다.")
    for d in pc.designations(DISTRICTS, pc.add(first, n), last):
        t, c = pc.groups(d, DISTRICTS, pc.add(d.ym, -n), pc.add(d.ym, n))
        a, b = pc.border(points, t, c, within)
        by = collections.Counter(points[i][0] for i in b)
        print(f"\n{d.day}  묶인 쪽 {names(t)} {len(a)}곳 ↔ 안 묶인 쪽 {len(b)}곳("
              + ", ".join(f"{names([s])} {k}" for s, k in by.most_common()) + ")")
        total = {side: {m: sum(count[i, m] for i in ids) for m in pc.span(first, pc.gap(first, last) + 1)}
                 for side, ids in (("t", a), ("c", b))}
        for m in total["t"]:
            if -6 <= pc.gap(d.ym, m) <= 14:
                print(f"    {m[:4]}-{m[4:]} {total['t'][m]:>5} {total['c'][m]:>5}{'  ← 지정' if m == d.ym else ''}")
        for label, fn in (("앞 대비", pc.volume_after), ("전년 같은 달 대비", pc.volume_year)):
            x = fn(total, ["t"], ["c"], d.ym, n)
            print(f"    거래량 {label}: " + ("자료가 모자란다" if x is None else
                  f"{pc.pct(x[0] - x[1]):+.1f}% (묶인 쪽 {pc.pct(x[0]):+.1f}, 안 묶인 쪽 {pc.pct(x[1]):+.1f})"))
        # 지정 전 — 지정 직전 n달을 그 앞 n달과. 전부터 벌어지고 있었으면 뒤의 차이를 지정 탓으로 못 돌린다.
        for label, at in (("지정 앞뒤", d.ym), ("지정 전", pc.add(d.ym, -n - 1))):
            r = pc.border_price(deals, a, b, at, n)
            print(f"    같은 단지·같은 면적의 가격, {label}: " + (r["why"] if "why" in r else
                  f"{r['value']:+.1f}% ({r['low']:+.1f} ~ {r['high']:+.1f}), 묶인 쪽 {r['each'][0]:+.1f} · 안 묶인 쪽 "
                  f"{r['each'][1]:+.1f}, 앞뒤로 다 팔린 단지 {r['homes'][0]}·{r['homes'][1]}곳"))


def main() -> int:
    ap = argparse.ArgumentParser(description="규제지역 지정 전례")
    ap.add_argument("--months", type=int, default=3, choices=(3, 6, 12), help="앞뒤로 볼 달 수")
    ap.add_argument("--border", action="store_true", help="최근 지정의 경계 단지를 실거래로")
    ap.add_argument("--within", type=float, default=1.5, help="경계에서 몇 km")
    args = ap.parse_args()
    with SessionLocal() as db:
        border(db, args.within, args.months) if args.border else published(db, args.months)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
