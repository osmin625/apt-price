"""전례 — 규제지역으로 묶일 때마다 그 전후 거래량·가격이 안 묶인 구와 얼마나 벌어졌나를 글로 찍는다.

    python -m scripts.show_precedents                  # 공표 통계(2006~), 지정마다
    python -m scripts.show_precedents --months 6
    python -m scripts.show_precedents --without 수지    # 한 구가 끌고 있나
    python -m scripts.show_precedents --border         # 최근 지정, 경계 1.5km 안 단지의 실거래(계약월)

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

LABEL = {"volume": {"after": "앞 대비", "year": "전년 같은 달 대비", "before": "지정 전(전년비)"},
         "price": {"after": "지정 뒤", "before": "지정 전"}}
TITLE = {"volume": "거래량(신고월)", "price": "가격지수"}


def names(sggs) -> str:
    return "·".join(DISTRICTS[s].split()[-1] for s in sggs) or "없음"


def district(text: str) -> str:
    hits = [c for c, name in DISTRICTS.items() if text == c or text in name]
    if len(hits) != 1:
        raise argparse.ArgumentTypeError(f"지역을 하나로 못 정했습니다: {text} → {[DISTRICTS[c] for c in hits]}")
    return hits[0]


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
        ym, least = b["least"]
        text += (f"  | 규제가 안 바뀐 {b['months']}달(안 겹치면 {b['apart']}번): {b['low']:+.1f} ~ {b['high']:+.1f},"
                 f" 이보다 낮은 달 {b['below']}, 가장 낮은 달 {ym[:4]}-{ym[4:]} {least:+.1f}")
    s = r.get("similar")
    if s:
        text += (f"\n{'':19}지정 전만큼 벌어져 있던 {s['months']}달({s['episodes']}시기)의 그 뒤:"
                 f" 가운데 {s['median']:+.1f}, {s['min']:+.1f} ~ {s['max']:+.1f}")
    return text


def few(yms: list[str]) -> str:
    k = len(pc.episodes(yms))
    return f"{len(yms)}번, {k}시기" + (" — 사례 적음" if k <= pc.FEW else "")


def published(db, n: int, without: list[str]) -> None:
    data = {"volume": series(db, "trade_volume"), "price": series(db, "sale_index")}
    sggs = [s for s in DISTRICTS if s not in without]
    found = pc.designations(sggs, "200401", max(ym for s in data["price"].values() for ym in s))
    got = {(d.ym, kind): pc.measure(kind, data[kind], sggs, d, n) for d in found for kind in data}
    print(f"새로 묶인 것 {len(found)}번({len(pc.episodes(d.ym for d in found))}시기 — 12개월 안에 이어지면 한 시기)")
    for kind, title in TITLE.items():
        # 지정된 수가 아니라 **이 창으로 잰 수**로 센다. 창을 늘리면 대부분 못 재는데 '4시기' 라고 찍고 있었다.
        done = [d for d in found if "why" not in got[d.ym, kind]]
        print(f"  {title}, 앞뒤 {n}달로 잰 것 {few([d.ym for d in done])}"
              f" / 허가구역이 같이 걸린 것 {few([d.ym for d in done if d.permit])}")
    print("아래는 묶인 쪽의 변화 ÷ 안 묶인 쪽의 변화 − 1. 지정된 달은 뺐다.\n")
    for d in found:
        print(f"{d.day}  {names(d.treated)}{'  + 토지거래허가구역' if d.permit else ''}")
        for kind, title in TITLE.items():
            r = got[d.ym, kind]
            if "why" in r:
                print(f"  {title}: 못 잰다 — {r['why']}")
                continue
            gone = f", 뺀 구 {names(r['dropped'])}" if r["dropped"] else ""
            print(f"  {title}: {names(r['treated'])} ↔ {names(r['control'])}{gone}")
            for key, label in LABEL[kind].items():
                print(line(label, r[key]))
            if not r["surged"]:
                print(f"{'':19}지정 전에 벌어져 있지 않아 '되돌아온 몫' 은 견줄 것이 없다")
        print()


def border(db, within: float, n: int, without: list[str]) -> None:
    points = {i: (s, la, ln) for i, s, la, ln in
              db.execute(select(Complex.id, Complex.sgg_cd, Complex.lat, Complex.lng).where(Complex.lat.is_not(None)))}
    # 직거래는 뺀다. 증여성 거래가 섞여 같은 집도 싸게 찍힌다(`Trade.deal_type` 주석의 실측).
    deals = [(c, a, m.replace("-", ""), p) for c, a, m, p in
             db.execute(select(Trade.complex_id, Trade.exclusive_area, Trade.deal_ym, Trade.deal_amount)
                        .where(Trade.deal_type != "직거래", Trade.source == "molit"))]
    if not deals:
        raise SystemExit("실거래가 비어 있습니다 — python -m scripts.ingest_trades 를 먼저 돌리십시오")
    first, last = min(x[2] for x in deals), max(x[2] for x in deals)
    done = pc.settled(last)
    count = collections.Counter((x[0], x[2]) for x in deals)
    sggs = [s for s in DISTRICTS if s not in without]
    print(f"경계 {within}km 안 단지의 중개거래, 계약월. 자료 {first}~{last}, 신고가 다 들어온 것은 {done} 까지")
    for d in pc.designations(sggs, pc.add(first, n), last):
        t, c = pc.groups(d, sggs, pc.add(d.ym, -n), pc.add(d.ym, n))
        a, b = pc.border(points, t, c, within)

        def where(ids: list[int]) -> str:
            by = collections.Counter(points[i][0] for i in ids)
            return f"{len(ids)}곳(" + ", ".join(f"{names([s])} {k}" for s, k in by.most_common()) + ")"

        print(f"\n{d.day}  묶인 쪽 {where(a)} ↔ 안 묶인 쪽 {where(b)}")
        far = [s for s in t if s not in {points[i][0] for i in a}]
        if far:
            print(f"    경계 안에 견줄 단지가 없는 구: {names(far)}")
        total = {side: {m: sum(count[i, m] for i in ids) for m in pc.span(first, pc.gap(first, last) + 1)}
                 for side, ids in (("t", a), ("c", b))}
        for m in total["t"]:
            if -6 <= pc.gap(d.ym, m) <= 14:
                mark = "  ← 지정" if m == d.ym else "  (신고 덜 됨)" if m > done else ""
                print(f"    {m[:4]}-{m[4:]} {total['t'][m]:>5} {total['c'][m]:>5}{mark}")
        full = {side: {m: v for m, v in x.items() if m <= done} for side, x in total.items()}
        for label, fn in (("앞 대비", pc.volume_after), ("전년 같은 달 대비", pc.volume_year)):
            x = fn(full, ["t"], ["c"], d.ym, n)
            print(f"    거래량 {label}: " + ("신고가 다 들어온 달이 모자란다" if x is None else
                  f"{pc.pct(x[0] - x[1]):+.1f}% (묶인 쪽 {pc.pct(x[0]):+.1f}, 안 묶인 쪽 {pc.pct(x[1]):+.1f})"))
        # 지정 전 — 지정 직전 n달을 그 앞 n달과(사이에 한 달을 비워 지정 앞뒤와 간격을 맞춘다). 전부터 벌어지고 있었으면
        # 뒤의 차이를 지정 탓으로 못 돌린다.
        for label, at in (("지정 앞뒤", d.ym), ("지정 전", pc.add(d.ym, -n - 1))):
            r = pc.border_price(deals, a, b, at, n, done)
            if "why" in r:
                print(f"    같은 단지·같은 면적의 가격, {label}: 못 잰다 — {r['why']}")
                continue
            raw, lev = ("{value:+.1f}% ({low:+.1f} ~ {high:+.1f})".format(**r[k]) for k in ("raw", "leveled"))
            print(f"    같은 단지·같은 면적의 가격, {label}: {raw}, 묶인 쪽 {r['each'][0]:+.1f} · 안 묶인 쪽 "
                  f"{r['each'][1]:+.1f}, 앞뒤로 다 팔린 단지 {r['homes'][0]}·{r['homes'][1]}곳\n"
                  f"{'':8}가격대를 맞추면 {lev} — 지정 전 ㎡당 {r['unit'][0]:,.0f}만 ↔ {r['unit'][1]:,.0f}만원")


def main() -> int:
    ap = argparse.ArgumentParser(description="규제지역 지정 전례")
    ap.add_argument("--months", type=int, default=3, choices=(3, 6, 12), help="앞뒤로 볼 달 수")
    ap.add_argument("--without", type=district, nargs="*", default=[], help="빼고 볼 구")
    ap.add_argument("--border", action="store_true", help="최근 지정의 경계 단지를 실거래로")
    ap.add_argument("--within", type=float, default=1.5, help="경계에서 몇 km")
    args = ap.parse_args()
    with SessionLocal() as db:
        if args.border:
            border(db, args.within, args.months, args.without)
        else:
            published(db, args.months, args.without)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
