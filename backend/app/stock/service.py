"""지수 분석 탭의 응답 — 경제지표의 영향(`effects`)과 지표·S&P 500·정권을 겹친 그림(`overlay`).

영향은 `effects.py`, 지표 목록은 `indicators.py`, 겹친 그림은 `overlay.py` 가 정한다.

구간 예측(다음 1·3개월 범위)은 2026-12-02 요청으로 화면에서 걷었고 응답에서도 뺐다. 후보·백테스트 장치
(`forecast.py`)와 그 미래 엿보기 검사(`scripts/verify_lookahead.py`)는 남겼다 — 다시 세울 때 같은 기점·기준선으로
견주는 장치라서다(docs/stock/indices.md '구간 예측을 걷었다'). 월말 종가는 지금도 거기서 만든다.
"""

from __future__ import annotations

from ..macro import store as macro_store
from . import effects as EF
from . import forecast as F
from . import overlay as OV
from . import store
from . import trading as TR
from . import pick as PK
from . import valuation as VA
from .indicators import BY_ID as INDICATOR, PAIRS, unit_of
from .indices import INDICES, Index

MIN_MONTHS = EF.MIN_N  # 영향을 재는 가장 짧은 표본(3년)보다 짧으면 지수를 내지 않는다


def closes(ix: Index) -> tuple[dict[str, float], list[tuple[str, float]]]:
    """({YYYYMM: 월말 종가}, 일봉)."""
    daily = store.daily(ix.market, ix.symbol)
    _, close = F.month_end_closes(daily)
    return close, daily


def one(ix: Index) -> dict:
    close, daily = closes(ix)
    base = {"id": ix.id, "label": ix.label, "currency": ix.currency, "source": ix.source}
    if len(close) < MIN_MONTHS:
        return {**base, "available": False, "n_days": len(daily)}
    return {**base, "available": True, "effects": effects_of(PAIRS[ix.id], close)}


def _agree(r: dict | None, expect: int) -> str | None:
    """잰 값이 상식의 방향(`indicators.expect`)과 맞나 — 'yes' · 'no' · 'unclear'(범위가 0 을 넘음).

    판정은 95% 범위로 백엔드가 정한 `verdict` 를 그대로 쓴다. 막대가 상식 쪽이어도 범위가 0 을 넘으면
    'unclear' 다 — 회색 막대를 '상식대로' 라고 부르면 뚜렷하지 않은 것을 확인한 것처럼 읽힌다.
    """
    if not r:
        return None
    if r["verdict"] == "none":
        return "unclear"
    return "yes" if (r["verdict"] == "pos") == (expect > 0) else "no"


def effects_of(ids: tuple[str, ...], close: dict[str, float]) -> dict:
    """{시점: {rows: [지표별 영향], joint: 함께 넣은 값}} — 화면의 단추 셋이 이것을 고른다.

    close 는 {YYYYMM: 수준}. 지수는 월말 종가, 종목은 시장 몫을 뺀 계열(`pick.excess`)이다 — 같은 계산을 돌린다.
    """
    xs = {i: EF.movement(INDICATOR[i].kind, macro_store.monthly(i)) for i in ids}
    out = {}
    for hz in EF.HORIZONS:
        rows = []
        for i in ids:
            ind = INDICATOR[i]
            r = EF.one(xs[i], close, hz, ind.pub_lag, ind.kind, ind.split)
            rows.append({"id": i, "label": ind.label, "group": ind.group, "kind": ind.kind,
                         "unit": unit_of(ind), "pub_lag": ind.pub_lag, "source": ind.source,
                         "expect": ind.expect, "why": ind.why, "note": ind.note or None,
                         "split": ind.split or None, "sides": list(ind.sides) if ind.sides else None,
                         **(r or {"n": 0}), "agree": _agree(r, ind.expect),
                         # 뚜렷하지 않아도 막대가 어느 쪽으로 기울었나 — 화면이 '상식 쪽으로 기움' 으로 적는다.
                         "lean": None if not r else (r["bar"] > 0) == (ind.expect > 0)})
        out[hz] = {"rows": rows,
                   "joint": EF.joint(xs, close, hz, {i: INDICATOR[i].pub_lag for i in ids})}
    return out


def overview() -> dict:
    return {"indices": [one(ix) for ix in INDICES], "overlay": OV.overlay()}


_short: dict[tuple, dict] = {}


def short_term() -> dict:
    """단기 매매 탭 — 종가로 재는 기법을 지수마다 돌린 지금 상태·과거 성적·실제 사례(`trading.py`).

    한 번 계산에 몇 초 걸려 지수의 마지막 날로 기억해 둔다 — 새 종가가 적재되면 키가 바뀐다.
    """
    key = tuple(sorted(store.last_dates().items()))
    got = _short.get(key)
    if got is None:
        # 지역 변수로 들고 돌려준다 — 두 요청이 겹치면 다른 쪽의 clear() 가 방금 넣은 것을 지울 수 있다.
        got = TR.overview([(ix, store.daily(ix.market, ix.symbol)) for ix in INDICES])
        _short.clear()
        _short[key] = got
    return got


_long: dict[tuple, dict] = {}


def long_term() -> dict:
    """장기 투자 탭 — 지수 평가 넷의 지금 상태·과거 성적(`valuation.py`).

    가짜 주가 경로를 수천 개 뽑아 몇 초 걸린다. 지수의 마지막 날과 평가 재료의 마지막 시점으로 기억해 둔다 —
    새 값이 적재되면 키가 바뀐다.
    """
    names = [n for src in VA.NEEDS.values() for n in src]
    key = (tuple(sorted(store.last_dates().items())),
           tuple(sorted(macro_store.last_period(names).items())),
           tuple(sorted(macro_store.last_period(names, "Q").items())))
    got = _long.get(key)
    if got is None:
        got = VA.overview()
        _long.clear()
        _long[key] = got
    return got


_picks: dict[tuple, dict] = {}


def picks() -> dict:
    """종목 비교 — 종목마다 시장 몫을 뺀 수익률의 지표 영향과 장기 기법 계열(`pick.py`).

    지표 영향이 종목마다 S&P 500 의 지표 전부 × 시점 셋이라 몇 초 걸린다. 주가 마지막 날·재무 마지막 제출·발표·거시 마지막 달로 기억한다.
    """
    ids = PAIRS["spx"]
    key = (tuple(sorted(store.last_dates().items())), tuple(sorted(store.last_filed().items())),
           tuple(sorted(store.last_release().items())),
           tuple(sorted(macro_store.last_period(list(ids)).items())))
    got = _picks.get(key)
    if got is None:
        out = []
        for co in PK.COMPANIES:
            d = PK.company(co)
            if "missing" not in d:
                close, beta = PK.excess(co)
                d["market_beta"] = beta
                d["effects"] = effects_of(ids, close) if close else None
            out.append(d)
        got = {"companies": out, "erp": PK.ERP}
        _picks.clear()
        _picks[key] = got
    return got
