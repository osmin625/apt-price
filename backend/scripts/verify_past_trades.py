"""옛 실거래(past.db)가 빠짐없이 들었는지, 지금 추정에 새지 않는지.

1. **국토부 응답** — 가짜 응답으로: 말한 건수보다 덜 오면, `totalCount` 없는 관문 오류(한도 초과)가 오면 올리는지.
   끊긴 접속은 다시 묻고, 키 오류(4xx)는 다시 묻지 않는지.
2. **담기** — 0건·다른 구·다른 달·못 읽은 행을 막는지. 두 번 담아도 행 수가 같은지. 같은 날 같은 값의 거래 둘이
   `dup_no` 로 갈리는지. 다시 받을 때 해제된 거래가 빠지는지. 빠진 달·모자란 달을 세는지.
3. **새지 않나** — `app/`·정적 내보내기·실거래 적재가 `past_store` 를 안 가져오는지(가져오는 글을 넣으면 걸리는지까지).
   파일이 없으면 빈 파일을 만들지 않고 실패하는지.
4. **실제 자료** — past.db 가 있으면: (구, 월)이 다 찼는지, 적은 건수와 행 수가 같은지, `trades` 의 첫 달과
   겹치지도 벌어지지도 않는지, 2023년부터의 건수가 한국부동산원 공표 거래량과 구마다 맞는지.
"""

from __future__ import annotations

NEEDS_DB = False  # 1~3 은 가짜 응답과 임시 폴더만 쓴다. 4 는 past.db 가 있을 때만

import re
import sys
import tempfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.realestate import past_store as past  # noqa: E402
from app.realestate.clients import molit  # noqa: E402

bad = 0
SGG = "41117"

# 공표 거래량과의 비(해제 포함 건수 ÷ 공표). **2023년부터만 본다** — 그 앞은 국토부 쪽이 구에 따라 크게 모자라고
# 까닭을 못 찾았다(docs/data/past-trades.md '2021~2022년은 건수를 믿지 않는다'). 달마다는 신고일과 계약일이 달라
# 흔들리므로 기간 합으로 본다. 처음 받았을 때 13개 구가 0.89~1.01 이었고, 거기에 몇 점을 더한 폭이다.
VOLUME_FROM = "202301"
RATIO = (0.85, 1.05)


def check(ok: bool, what: str) -> None:
    global bad
    print(f"  {'OK  ' if ok else 'FAIL'} {what}")
    bad += not ok


def item(day=3, area="84.9", floor="10", amount="90,000", sgg=SGG, ym="202106", off="", name="가나") -> str:
    return (f"<item><sggCd>{sgg}</sggCd><umdNm>영통동</umdNm><aptNm>{name}</aptNm><excluUseAr>{area}</excluUseAr>"
            f"<floor>{floor}</floor><dealAmount>{amount}</dealAmount><dealYear>{ym[:4]}</dealYear>"
            f"<dealMonth>{int(ym[4:])}</dealMonth><dealDay>{day}</dealDay><cdealType>{off}</cdealType>"
            f"<aptSeq>{sgg}-1</aptSeq></item>")


def xml(items: list[str], total: int | None = None) -> str:
    return (f"<response><header><resultCode>000</resultCode></header><body><items>{''.join(items)}</items>"
            f"<totalCount>{len(items) if total is None else total}</totalCount></body></response>")


def ask(*replies, rows: int = 1000):
    """가짜 응답을 차례로 주고 받아 본다. (결과 또는 예외, 부른 횟수)"""
    calls = 0

    def get(url, **kw):
        nonlocal calls
        r = replies[min(calls, len(replies) - 1)]
        calls += 1
        if isinstance(r, Exception):
            raise r
        code, text = r if isinstance(r, tuple) else (200, r)
        return httpx.Response(code, text=text, request=httpx.Request("GET", url))

    saved = (molit.httpx.get, molit.time.sleep, settings.molit_service_key)
    molit.httpx.get, molit.time.sleep, settings.molit_service_key = get, lambda s: None, "fake"
    try:
        return molit.fetch_month_full(SGG, "202106", rows), calls
    except Exception as exc:  # noqa: BLE001 — 무엇이 났는지를 본다
        return exc, calls
    finally:
        molit.httpx.get, molit.time.sleep, settings.molit_service_key = saved


def check_client() -> None:
    print("\n== 1. 국토부 응답 ==")
    m, _ = ask(xml([item(), item(day=4, off="O")]))
    check(isinstance(m, molit.Month) and (m.total, m.cancelled, len(m.trades)) == (2, 1, 1), "해제된 계약은 빼고 센다")
    m, n = ask(xml([item()], 2), xml([item(day=4)], 2), rows=1)
    check(isinstance(m, molit.Month) and len(m.trades) == 2 and n == 2, "여러 쪽을 이어 받는다")
    m, _ = ask(xml([item()], 2), xml([], 2), rows=1)
    check(isinstance(m, molit.MolitError) and "1건만" in str(m), "둘째 쪽이 비어 오면 올린다")
    gate = ("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg><returnAuthMsg>LIMITED_NUMBER"
            "</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>")
    m, _ = ask(gate)
    check(isinstance(m, molit.MolitError) and "LIMITED_NUMBER" in str(m), "관문 오류를 0건으로 읽지 않고 까닭을 남긴다")
    m, n = ask(httpx.ConnectError("끊김"), (502, ""), xml([item()]))
    check(isinstance(m, molit.Month) and n == 3, "끊긴 접속·5xx 는 다시 묻는다")
    m, n = ask((401, ""))
    check(isinstance(m, httpx.HTTPStatusError) and n == 1, "키 오류(4xx)는 다시 묻지 않는다")
    m, n = ask(httpx.ConnectError("끊김"))
    check(isinstance(m, httpx.ConnectError) and n == molit.NET_RETRY, "끝내 안 되면 접속 오류를 그대로 올린다")


def month(items: list[str], ym="202106") -> molit.Month:
    m, _ = ask(xml(items))
    assert isinstance(m, molit.Month), m
    return m


def check_store() -> None:
    print("\n== 2. 담기 ==")
    saved = settings.past_database_url
    with tempfile.TemporaryDirectory() as tmp:
        try:
            path = Path(tmp) / "past.db"
            settings.past_database_url = f"sqlite:///{path}"
            try:
                past.reader()
                check(False, "없는 past.db 를 읽으면 PastMissing")
            except past.PastMissing:
                check(not path.exists(), "없는 past.db 를 읽으면 PastMissing — 빈 파일도 안 만든다")

            for what, m in (("0건", month([])), ("다른 구", month([item(sgg="41111")])),
                            ("다른 달", month([item(ym="202105")])), ("못 읽은 거래", month([item(area="")]))):
                with past.writer() as db:
                    try:
                        past.save_month(db, SGG, "202106", m)
                        check(False, f"{what} 를 막는다")
                    except ValueError as exc:
                        check(what in str(exc), f"{what} 를 막는다")

            def rows() -> list[tuple]:
                with past.reader() as db:
                    return list(db.execute(select(past.PastTrade.deal_date, past.PastTrade.dup_no)
                                           .order_by(past.PastTrade.id)).tuples())

            def save(items) -> None:
                with past.writer() as db:
                    past.save_month(db, SGG, "202106", month(items))
                    db.commit()

            three = [item(), item(), item(day=4)]
            save(three)
            once = rows()
            save(three)
            check(len(once) == 3 and rows() == once, "두 번 담아도 행 수가 같다")
            check(sorted(n for _, n in once) == [0, 0, 1], "같은 날 같은 값의 거래 둘을 dup_no 로 가른다")
            save([item(), item(), item(day=4, off="O")])
            check(len(rows()) == 2, "뒤에 해제된 거래는 다시 받을 때 빠진다")
            with past.writer() as db:
                gone = past.missing(db)
                check((SGG, "202106") not in gone and len(gone) == len(past.wanted()) - 1, "빠진 (구, 월)을 센다")
                check(not past.short(db), "적은 건수와 행 수가 같으면 조용하다")
                db.delete(db.scalars(select(past.PastTrade)).first())
                db.flush()
                check(past.short(db) == [(SGG, "202106", 2, 1)], "행이 사라지면 모자란 달로 잡는다")
                db.rollback()
        finally:
            past.FILE.dispose()
            settings.past_database_url = saved


IMPORTS = re.compile(r"^\s*(?:from|import)\b.*\bpast_store\b", re.M)


def leaks(files: dict[str, str]) -> list[str]:
    return [name for name, text in files.items() if IMPORTS.search(text)]


def check_leak() -> None:
    print("\n== 3. 지금 추정에 새지 않나 ==")
    files = {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8")
             for p in [*(ROOT / "app").rglob("*.py"), ROOT / "scripts" / "export_static.py",
                       ROOT / "scripts" / "ingest_trades.py"] if p.name != "past_store.py"}
    got = leaks(files)
    check(not got, f"화면·적합·내보내기가 past_store 를 안 가져온다({len(files)}개 파일) {got or ''}")
    for line in ("from ..past_store import reader", "from .. import past_store as p", "import app.realestate.past_store"):
        check(leaks({**files, "x.py": line}) == ["x.py"], f"가져오면 걸린다 — `{line}`")
    months = past.months()
    check(len(months) == 45 and months[0] == past.FIRST and months[-1] == past.LAST and "202112" in months
          and "202200" not in months, "받을 달 목록이 해를 제대로 넘긴다")


def seam(first_ym: str) -> str | None:
    """`trades` 의 첫 달('YYYY-MM')이 옛 범위 바로 다음이 아니면 그 까닭."""
    a, b = (int(x[:4]) * 12 + int(x[-2:]) for x in (past.LAST, first_ym))
    return None if b - a == 1 else ("겹친다" if b <= a else "벌어졌다")


def volume_ratio(ours: dict, pub: dict, first: str, last: str) -> dict[str, float]:
    """{구: 받은 건수 ÷ 공표 건수}. 그 기간 공표 값이 다 있는 구만."""
    ms = past.months(first, last)
    return {c: sum(ours.get((c, m), 0) for m in ms) / sum(pub[c, m] for m in ms)
            for c in sorted({c for c, _ in pub}) if all((c, m) in pub for m in ms)}


def check_real() -> None:
    print("\n== 4. 실제 자료 ==")
    check(seam("2024-10") is None and seam("2024-09") == "겹친다" and seam("2024-12") == "벌어졌다",
          "이음매 판정이 겹침·벌어짐을 가른다")
    try:
        db = past.reader()
    except past.PastMissing:
        print("  [--] past.db 가 없어 건너뜀(CI) — 1~3 은 위에서 돌았다")
        return
    from app.core.db import SessionLocal
    from app.realestate.models import RebStat, Trade

    with db, SessionLocal() as apt:
        gone = past.missing(db)
        check(not gone, f"(구, 월) {len(past.wanted())}개가 다 찼다 {gone[:5] or ''}")
        check(not (s := past.short(db)), f"적은 건수와 행 수가 같다 {s[:5] or ''}")
        first = apt.scalar(select(func.min(Trade.deal_ym)).where(Trade.source == "molit"))
        why = seam(first) if first else "실거래가 없다"
        check(why is None, f"옛 범위 끝({past.LAST})과 지금 거래의 첫 달({first})이 맞물린다 {why or ''}")

        ours = {(c, ym): n for c, ym, n in db.execute(
            select(past.PastMonth.sgg_cd, past.PastMonth.ym, past.PastMonth.total))}
        pub = {(c, ym): v for c, ym, v in apt.execute(
            select(RebStat.sgg_cd, RebStat.ym, RebStat.value).where(
                RebStat.metric == "trade_volume", RebStat.ym.between(past.FIRST, past.LAST)))}
        ratio = volume_ratio(ours, pub, VOLUME_FROM, past.LAST)
        off = {c: round(r, 3) for c, r in ratio.items() if not RATIO[0] <= r <= RATIO[1]}
        check(len(ratio) >= 10 and not off, f"{VOLUME_FROM}부터 공표 거래량 대비 {len(ratio)}개 구 "
              f"{min(ratio.values(), default=0):.3f}~{max(ratio.values(), default=0):.3f} {off or ''}")
        # 한 구의 한 해가 반쪽만 와도 위에서 걸리는지
        half = {k: n // 2 if k[0] == SGG and k[1] >= "202401" else n for k, n in ours.items()}
        check(volume_ratio(half, pub, VOLUME_FROM, past.LAST)[SGG] < RATIO[0], "한 구의 아홉 달이 반쪽만 오면 걸린다")
        for a, b in (("202101", "202112"), ("202201", "202212")):
            r = volume_ratio(ours, pub, a, b)
            print(f"       (참고) {a[:4]}년 {min(r.values(), default=0):.2f}~{max(r.values(), default=0):.2f} — 건수로 쓰지 않는다")
        rest = [c for c in molit.DISTRICTS if c not in ratio]
        print(f"       견줄 공표 값이 없는 구: {', '.join(molit.DISTRICTS[c] for c in rest) or '없음'}")


def main() -> int:
    check_client()
    check_store()
    check_leak()
    check_real()
    print("\n이상 없음" if not bad else f"\n[X] 실패 {bad}개")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
