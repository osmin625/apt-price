"""경제지표와 S&P 500 — 한 그림에(2026-12-02 요청). 부동산 거시 탭의 '요인과 매매지수 — 한 그림에' 와 같은 꼴이다.

지표 카드(`effects`)는 지표 하나와 지수의 관계를 숫자 하나로 접는다. 이 그림은 접지 않고 **시간 위에 펼쳐**
여럿이 함께 어떻게 움직였는지, 그때 누가 정권을 잡고 있었는지(`politics.py`)를 한눈에 보인다.

## 자를 맞춘다 — z

지표는 %p·%·pt·σ 로 제각각이라 값 그대로는 한 축에 놓을 수 없다. 셋 넘게 겹치면 축을 늘릴 수 없으니 모두 **자기
평균에서 표준편차 몇 배**(z)로 바꿔 한 축에 놓는다(docs/screens/conventions.md '단위가 다른 것을 한 그림에 겹칠 때').
공식은 부동산 `regime.hist_z` 와 같다(모집단 표준편차) — 자산끼리 import 하지 않아 `_z` 로 다시 적었다.

지표의 움직임은 지표 카드와 같은 정의다(`effects.movement` — 금리는 1년 변화 %p, 물가·M2 는 1년 상승률, 금리차·
위험·여건은 수준). S&P 500 은 **1년 변화율**이다. 지수 수준은 추세로만 올라 z 가 '요즘이 높다' 만 말한다 — 부동산
매매지수를 1년 변화율로 겹친 것과 같은 이유다.

평균과 폭은 **1953년부터**(`START`, 그 뒤에 시작한 지표는 시작부터) 잰다. S&P 500 은 1871년부터 있지만 대공황의
흔들림을 넣으면 폭이 커져 그림 안의 S&P 500 만 납작해진다. 그림이 보여 주는 기간과 같은 기간으로 잰다.

## S&P 500 의 달 값 — 실러 월평균, 그 뒤는 FRED 일별 종가의 월평균

FRED 의 S&P 500 은 최근 10년뿐이라 실러 자료(1871~, 그 달 일별 종가의 평균)를 쓴다. 정의가 같은 FRED 의 월평균으로
뒤를 잇는다 — 월말 종가로 이으면 이은 달의 1년 변화가 평균 대 월말을 견주는 셈이 된다. 겹치는 달은 적재가 1e-6 안으로
맞춰 본다(`scripts/ingest_stock.py` 의 `shiller_problems`).

실러의 마지막 달은 그 달 첫 거래일 하나로 채운 값이라(표 각주) 버리고 FRED 로 잇는다. FRED 의 마지막 달도 거래일이
`MIN_DAYS` 보다 적으면 버린다 — 12월 1일 하루의 평균이 한 달 값으로 나가면 안 된다.

## 응답의 꼴

계열마다 `from`(첫 달)과 `z` 목록(빈 달은 null)이다. 달마다 {ym, z} 를 적으면 10계열 × 880달이 300KB 를 넘었다.
"""

from __future__ import annotations

import math

from ..macro import store as macro_store
from . import effects as EF
from . import politics
from . import store
from .indicators import BY_ID as INDICATOR, PAIRS, unit_of

START = "195301"
MIN_DAYS = 15


def _next(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[4:])
    return f"{y + 1}01" if m == 12 else f"{y}{m + 1:02d}"


def _z(s: dict[str, float]) -> dict[str, float]:
    vals = list(s.values())
    n = len(vals)
    if not n:
        return {}
    mu = sum(vals) / n
    sd = math.sqrt(sum((x - mu) ** 2 for x in vals) / n)
    return {k: (v - mu) / sd if sd else 0.0 for k, v in s.items()}


def spx_monthly() -> dict[str, float]:
    """{YYYYMM: 그 달 일별 종가의 평균}. 실러(마지막 달 뺌) → FRED 월평균(거래일이 모자란 마지막 달 뺌)."""
    sh = macro_store.monthly("shiller_p")
    keep = sorted(sh)[:-1]
    out = {k: sh[k] for k in keep}
    by: dict[str, list[float]] = {}
    for d, c in store.daily("US", "SPX"):
        by.setdefault(d[:6], []).append(c)
    last = max(by) if by else None
    for k in sorted(by):
        if keep and k <= keep[-1]:
            continue
        if k == last and len(by[k]) < MIN_DAYS:
            continue
        out[k] = sum(by[k]) / len(by[k])
    return out


def _yoy(s: dict[str, float]) -> dict[str, float]:
    out = {}
    for k, v in s.items():
        p = s.get(f"{int(k[:4]) - 1}{k[4:]}")
        if p:
            out[k] = (v / p - 1) * 100
    return out


def _pack(z: dict[str, float]) -> dict | None:
    """{from, z: [..]} — 첫 달부터 마지막 달까지 빈 달 없이(없는 달은 None)."""
    ks = sorted(k for k in z if k >= START)
    if not ks:
        return None
    out, k = [], ks[0]
    while k <= ks[-1]:
        v = z.get(k)
        out.append(None if v is None else round(v, 2))
        k = _next(k)
    return {"from": ks[0], "z": out}


def overlay() -> dict:
    py = {k: v for k, v in _yoy(spx_monthly()).items() if k >= START}
    rows = []
    for i in PAIRS["spx"]:
        ind = INDICATOR[i]
        mv = {k: v for k, v in EF.movement(ind.kind, macro_store.monthly(i)).items() if k >= START}
        packed = _pack(_z(mv))
        if packed:
            rows.append({"id": i, "label": ind.label, "group": ind.group, "kind": ind.kind,
                         "unit": unit_of(ind), **packed})
    return {
        "start": START,
        "price": {"label": "S&P 500 1년 변화", **(_pack(_z(py)) or {"from": START, "z": []})},
        "indicators": rows,
        "presidents": politics.as_months(politics.PRESIDENTS),
        "house": politics.as_months(politics.HOUSE),
        "senate": politics.as_months(politics.SENATE),
        "politics_source": politics.SOURCE,
    }
