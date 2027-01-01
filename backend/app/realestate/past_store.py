"""past.db — 지금 추정이 쓰지 않는 옛 실거래(2021-01 ~ 2024-09).

## 왜 `trades` 에 넣지 않나

`trades` 를 읽는 곳이 모두 기간을 거르지는 않는다. 옛 거래를 섞으면

- 단지 최고층 추정(`complexes.max_floor` — 관측된 최고 거래층)이 올라가 **지금 거래의 층 구간**이 바뀌고,
- 지금은 거래가 없는 단지가 새로 생겨 좌표·도보·입지가 빈 채로 남고,
- 매물 매칭이 세는 단지별 거래 수와 동이 달라진다.

그래서 파일을 따로 두고, 단지는 만들지도 잇지도 않는다. 국토부가 준 이름·지번·일련번호를 그대로 담고, 지금 단지와
잇는 것은 읽는 쪽이 한다. 이 표를 화면·적합에서 읽지 않는다 — `scripts/verify_past_trades.py` 가 지킨다.

## 건수는 2023년부터만 믿는다

2021~2022년은 국토부가 주는 건수가 공표 거래량보다 구에 따라 크게 모자란다(docs/data/past-trades.md). 거래량이
필요하면 `reb_stats` 의 `trade_volume` 을 쓴다.

## 받은 달을 따로 적는다

거래 행만 있으면 '거래가 없던 달' 과 '못 받은 달' 이 똑같이 빈칸이다. `past_months` 에 (구, 월)마다 국토부가 말한
건수를 적어, 빠진 달과 모자란 달을 셀 수 있게 한다.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, String, UniqueConstraint, delete, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from ..core.config import settings
from ..core.dbfile import DbFile, DbMissing
from .clients.molit import DISTRICTS, Month

PastMissing = DbMissing

# 범위의 끝은 `trades` 의 첫 달 바로 앞이다. 겹치면 두 곳을 이어 셀 때 같은 거래가 두 번 들어가고, 벌어지면
# 그 사이가 조용히 빈다. 어긋나면 `verify_past_trades` 가 잡는다.
FIRST, LAST = "202101", "202409"


class PastBase(DeclarativeBase):
    """apt.db 의 `Base` 와 따로 둔다 — 같은 Base 면 create_all 이 apt.db 에 이 표를 만든다."""


class PastTrade(PastBase):
    __tablename__ = "past_trades"
    __table_args__ = (UniqueConstraint("sgg_cd", "umd_nm", "apt_nm", "deal_date", "exclusive_area",
                                       "floor", "deal_amount", "dup_no", name="uq_past_trade"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sgg_cd: Mapped[str] = mapped_column(String(5), index=True)
    umd_nm: Mapped[str] = mapped_column(String(50))
    apt_nm: Mapped[str] = mapped_column(String(100))
    apt_seq: Mapped[str] = mapped_column(String(20), default="", index=True)
    jibun: Mapped[str] = mapped_column(String(50), default="")
    apt_dong: Mapped[str] = mapped_column(String(20), default="")
    build_year: Mapped[int | None] = mapped_column(Integer)
    deal_date: Mapped[date] = mapped_column(Date, index=True)
    deal_ym: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM — trades 와 같은 꼴
    exclusive_area: Mapped[float] = mapped_column(Float)
    # 층이 없는 거래는 0. UNIQUE 가 NULL 끼리를 다른 값으로 보기 때문이다.
    floor: Mapped[int] = mapped_column(Integer, default=0)
    deal_amount: Mapped[int] = mapped_column(Integer)  # 만원
    deal_type: Mapped[str] = mapped_column(String(10), default="")
    # 같은 단지·날짜·면적·층·금액의 몇 번째 거래인가(0부터). `trades` 는 이런 거래를 하나만 남긴다 —
    # **`trades` 와 나란히 쓸 때는 `dup_no == 0` 만** 읽어야 같은 규칙이 된다.
    dup_no: Mapped[int] = mapped_column(Integer, default=0)


class PastMonth(PastBase):
    __tablename__ = "past_months"

    sgg_cd: Mapped[str] = mapped_column(String(5), primary_key=True)
    ym: Mapped[str] = mapped_column(String(6), primary_key=True)
    total: Mapped[int] = mapped_column(Integer)      # 국토부가 말한 건수(해제 포함)
    cancelled: Mapped[int] = mapped_column(Integer)  # 그중 계약 해제 — 담지 않는다
    kept: Mapped[int] = mapped_column(Integer)       # 담은 건수
    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


FILE = DbFile(lambda: settings.past_url, PastBase,
              "backend 에서 `python -m scripts.ingest_past_trades` 로 만들거나 PAST_DATABASE_URL 을 거세요.")
reader = FILE.reader
writer = FILE.writer


def months(first: str = FIRST, last: str = LAST) -> list[str]:
    a, b = (int(x[:4]) * 12 + int(x[4:]) - 1 for x in (first, last))
    return [f"{k // 12:04d}{k % 12 + 1:02d}" for k in range(a, b + 1)]


def wanted() -> list[tuple[str, str]]:
    """받아야 하는 (구, 월) 전부. 구를 더하면 그 구의 옛 달이 저절로 '빠진 달' 이 된다."""
    return [(c, ym) for c in DISTRICTS for ym in months()]


def faults(sgg_cd: str, ym: str, m: Month) -> str | None:
    """담으면 안 되는 응답이면 그 까닭."""
    if not m.total:
        # 17개 구는 거래가 끊기다시피 한 2022년에도 달마다 거래가 있었다(가장 적은 달이 과천 2022-02 의 1건).
        # 0건은 코드가 틀렸거나 못 받은 것이다(화성시 옛 코드 41590 은 오류 없이 0건으로 온다).
        return "0건 — 코드가 틀렸거나 못 받은 달이다"
    if (odd := {t.sgg_cd for t in m.trades} - {sgg_cd}):
        return f"다른 구의 거래가 섞였다({', '.join(sorted(odd))})"
    if any(f"{t.deal_year:04d}{t.deal_month:02d}" != ym for t in m.trades):
        return "다른 달의 거래가 섞였다"
    if (lost := m.total - m.cancelled - len(m.trades)):
        return f"해제도 아닌데 못 읽은 거래가 {lost}건 있다"
    return None


def save_month(db: Session, sgg_cd: str, ym: str, m: Month) -> int:
    """그 (구, 월)을 통째로 바꿔 넣는다. 두 번 받아도 같은 행 수다. 커밋은 부르는 쪽이 한다."""
    if (why := faults(sgg_cd, ym, m)):
        raise ValueError(f"{sgg_cd} {ym}: {why}")
    dash = f"{ym[:4]}-{ym[4:]}"
    db.execute(delete(PastTrade).where(PastTrade.sgg_cd == sgg_cd, PastTrade.deal_ym == dash))
    seen: dict[tuple, int] = {}
    for t in m.trades:
        key = (t.umd_nm, t.apt_nm, t.deal_day, t.exclusive_area, t.floor or 0, t.deal_amount)
        n = seen[key] = seen.get(key, -1) + 1
        db.add(PastTrade(
            sgg_cd=sgg_cd, umd_nm=t.umd_nm, apt_nm=t.apt_nm, apt_seq=t.apt_seq or "", jibun=t.jibun or "",
            apt_dong=t.apt_dong or "", build_year=t.build_year,
            deal_date=date(t.deal_year, t.deal_month, t.deal_day), deal_ym=dash,
            exclusive_area=t.exclusive_area, floor=t.floor or 0, deal_amount=t.deal_amount,
            deal_type=t.deal_type or "", dup_no=n))
    db.merge(PastMonth(sgg_cd=sgg_cd, ym=ym, total=m.total, cancelled=m.cancelled, kept=len(m.trades),
                       fetched_at=datetime.now()))
    return len(m.trades)


def missing(db: Session) -> list[tuple[str, str]]:
    """아직 못 받은 (구, 월)."""
    have = set(db.execute(select(PastMonth.sgg_cd, PastMonth.ym)).tuples())
    return [k for k in wanted() if k not in have]


def short(db: Session) -> list[tuple[str, str, int, int]]:
    """받았다고 적은 건수와 실제 행 수가 다른 (구, 월, 적은 수, 있는 수)."""
    rows = dict(((c, ym.replace("-", "")), n) for c, ym, n in db.execute(
        select(PastTrade.sgg_cd, PastTrade.deal_ym, func.count()).group_by(PastTrade.sgg_cd, PastTrade.deal_ym)))
    kept = {(c, ym): k for c, ym, k in db.execute(select(PastMonth.sgg_cd, PastMonth.ym, PastMonth.kept))}
    return [(*k, kept.get(k, 0), rows.get(k, 0)) for k in sorted(set(rows) | set(kept))
            if kept.get(k, 0) != rows.get(k, 0)]
