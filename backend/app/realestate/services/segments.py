"""세그먼트 민감도 — 시장이 내리고 오를 때 가격대·연식·면적 묶음이 서로 얼마나 다르게 움직였나.

근거서의 등급으로는 '전례' 다. **내린 때는 한 번뿐**(2021년 가을 → 2022년 겨울)이라 '원래 그렇다' 가 아니라
'지난 내림에서는 그랬다' 까지만 말한다. 잰 값과 읽는 법은 docs/analysis/segments.md.

## 세는 법

- **같은 집끼리 견준다.** 같은 단지·같은 전용면적이 앞 창과 뒤 창에 다 팔린 것만 쓰고, 로그 가격의 평균이 얼마나
  변했나를 잰다. 평균가를 그냥 견주면 큰 집이 덜 팔린 것이 값이 내린 것으로 보인다.
- **같은 구 안에서 견준다.** 구마다의 평균을 빼고, 세 축을 한 식에 같이 넣는다. 싼 단지는 대개 오래됐고 평형도
  작아서, 하나씩 재면 서로의 몫을 나눠 갖는다.
- **가격대는 견주는 두 창이 아닌 다른 때의 거래로 가른다**(`TIER`). 앞 창의 값으로 가르면 우연히 비싸게 찍힌 집이
  '비싼 묶음' 에 들고, 뒤 창에서 제자리로 오는 것이 '비싼 집이 더 내렸다' 로 보인다. 창이 겹치면 올린다.
- **오차는 법정동으로 묶는다.** 이웃 단지는 같이 움직여서(docs/model/neighbors.md) 단지로 묶으면 범위가 좁게 나온다.

DB 도 numpy 도 안 쓴다. **화면·적합은 past.db 를 못 읽으므로**(`verify_past_trades`) 자료는 명령줄이 넣는다.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import NamedTuple

from app.realestate import pricing
from app.realestate.services.precedent import gap, pct, quantile, solve, span

Window = tuple[str, str]  # (첫 달, 끝 달), YYYYMM


class Deal(NamedTuple):
    complex_id: int
    ym: str
    area: float
    floor: int | None
    price: int
    kind: str  # 국토부 거래 유형. 2021-10 까지는 빈 값이다


class Home(NamedTuple):
    sgg: str
    dong: str  # 구 코드까지 붙인 법정동 — 다른 구의 같은 이름이 한 묶음이 되지 않게
    build_year: int | None
    households: int | None


@dataclass(frozen=True)
class Phase:
    name: str
    before: Window
    after: Window


# 같은 집의 달마다 평균(단지·면적 고정)이 2021-09~11 에 가장 높고 2022-12~2023-02 에 가장 낮았다. 공표 지수의 바닥은
# 구마다 2023-03~2024-06 으로 더 늦고 덜 깊다 — 거래가 아니라 조사한 값이라 뒤따라온다. 거래로 재므로 거래의 때를 쓴다.
PHASES = (
    Phase("오름 2021", ("202101", "202103"), ("202109", "202111")),
    Phase("내림", ("202109", "202111"), ("202212", "202302")),
    Phase("되오름 2023", ("202212", "202302"), ("202309", "202311")),
    Phase("제자리 2024", ("202309", "202311"), ("202412", "202502")),
    Phase("오름 2025~26", ("202412", "202502"), ("202609", "202611")),
)
FALL = PHASES[1]
# 가격대를 가르는 때. 모든 국면에 같은 잣대를 쓴다 — 국면마다 새로 가르면 '비싼 묶음' 이 매번 다른 단지다.
TIER: Window = ("202101", "202106")

MIN_HOMES = 30  # 묶음의 단지 수. 적으면 그 묶음은 내지 않는다(`precedent.MIN_HOMES` 와 같은 까닭)
TIER_DEALS = 3  # 단지의 가격대를 정할 최소 거래

AXES: dict[str, tuple[str, ...]] = {  # 가운데(None 자리)가 견줄 기준이다
    "가격대": ("싼 1/3", "비싼 1/3"),
    "면적": ("60㎡ 미만", "85㎡ 이상"),
    "연식": ("5년 이하", "6~10년", "21~30년", "30년 초과"),
}
BASE = {"가격대": "가운데 1/3", "면적": "60~85㎡", "연식": "11~20년"}

# `pricing` 의 구간을 묶는다. 이름이 바뀌면 조용히 딴 묶음에 들지 않고 KeyError 로 멈춘다.
_AREA = {"초소형(~40㎡)": "60㎡ 미만", "소형(40~60㎡)": "60㎡ 미만", "중소형(60~85㎡)": BASE["면적"],
         "중형(85~102㎡)": "85㎡ 이상", "중대형(102~135㎡)": "85㎡ 이상", "대형(135㎡~)": "85㎡ 이상"}
_AGE = {"신축(5년 이하)": "5년 이하", "준신축(6~10년)": "6~10년", "10~15년": BASE["연식"], "15~20년": BASE["연식"],
        "20~30년": "21~30년", "30년 초과": "30년 초과", "정보없음": None}


def area_of(area: float) -> str:
    return _AREA[pricing.area_band(area)]


def age_of(build_year: int | None, year: int) -> str | None:
    return _AGE[pricing.age_band(build_year, year)]


def months(w: Window) -> set[str]:
    return set(span(w[0], gap(*w) + 1))


def overlaps(a: Window, b: Window) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]


def tiers(deals: Iterable[Deal], homes: Mapping[int, Home], window: Window = TIER) -> dict[int, str]:
    """단지마다 그 구 안에서의 가격대. ㎡당 가격에서 같은 구·같은 면적 묶음의 가운데값을 빼고 단지의 가운데값으로 가른다.

    면적을 안 맞추면 작은 집이 많은 단지가 비싼 쪽에 든다 — 작을수록 ㎡당 값이 높다.
    """
    when, cells = months(window), defaultdict(list)
    for d in deals:
        if d.ym in when:
            cells[homes[d.complex_id].sgg, area_of(d.area)].append((d.complex_id, math.log(d.price / d.area)))
    own: dict[int, list[float]] = defaultdict(list)
    for xs in cells.values():
        mid = quantile([v for _, v in xs], 0.5)
        for c, v in xs:
            own[c].append(v - mid)
    by: dict[str, dict[int, float]] = defaultdict(dict)
    for c, xs in own.items():
        if len(xs) >= TIER_DEALS:
            by[homes[c].sgg][c] = quantile(xs, 0.5)
    out = {}
    for level in by.values():
        lo, hi = (quantile(list(level.values()), q) for q in (1 / 3, 2 / 3))
        for c, v in level.items():
            out[c] = AXES["가격대"][0] if v <= lo else AXES["가격대"][1] if v > hi else BASE["가격대"]
    return out


class Cell(NamedTuple):
    """한 단지의 한 면적 — 앞뒤 로그 가격 평균의 차이와 무게, 축마다 어느 묶음인가."""

    complex_id: int
    sgg: str
    dong: str
    change: float
    weight: float
    labels: dict[str, str]


def cells(deals: Iterable[Deal], homes: Mapping[int, Home], phase: Phase,
          tier: Mapping[int, str] | None) -> list[Cell]:
    """`tier` 가 None 이면 가격대 축 없이. 묶음을 모르는 집(가격대·연식)은 뺀다."""
    a, b = months(phase.before), months(phase.after)
    seen: dict[tuple[int, int], tuple[list, list, float]] = {}
    for d in deals:
        if d.ym in a or d.ym in b:
            pair = seen.setdefault((d.complex_id, pricing.area_type_key(d.area)), ([], [], d.area))
            pair[d.ym in b].append(math.log(d.price))
    out, year = [], int(phase.before[0][:4])
    for (c, _), (x, y, area) in seen.items():
        h = homes[c]
        labels = {"면적": area_of(area), "연식": age_of(h.build_year, year)}
        if tier is not None:
            labels["가격대"] = tier.get(c)
        if x and y and None not in labels.values():
            out.append(Cell(c, h.sgg, h.dong, sum(y) / len(y) - sum(x) / len(x),
                            len(x) * len(y) / (len(x) + len(y)), labels))
    return out


def compare(rows: list[Cell], within: Callable[[Cell], object] = lambda c: c.sgg,
            weigh: Callable[[Cell], float] = lambda c: c.weight, axes: Iterable[str] = AXES) -> dict:
    """묶음마다 기준 묶음보다 몇 % 높게 끝났나(95% 범위). `within` 이 같은 것끼리만 견준다.

    무게 최소제곱이다. 묶음의 단지가 `MIN_HOMES` 보다 적으면 그 집들을 **빼고** 잰다 — 이름표만 떼면 기준 묶음에
    섞여 들어간다.
    """
    axes = [a for a in axes if rows and a in rows[0].labels]
    thin: dict[tuple[str, str], int] = {}
    while True:
        homes: dict[tuple[str, str], set[int]] = {(a, s): set() for a in axes for s in (*AXES[a], BASE[a])}
        for r in rows:
            for a in axes:
                homes[a, r.labels[a]].add(r.complex_id)
        few = {k: len(v) for k, v in homes.items() if len(v) < MIN_HOMES and k not in thin}
        if not few:
            break
        thin |= few
        rows = [r for r in rows if not any((a, r.labels[a]) in few for a in axes)]
    if any((a, BASE[a]) in thin for a in axes) or not rows:
        return {"why": "기준 묶음의 단지가 모자란다"}
    cols = [(a, s) for a in axes for s in AXES[a] if (a, s) not in thin]
    k, w = len(cols), [weigh(r) for r in rows]
    x = [[float(r.labels[a] == s) for a, s in cols] + [r.change] for r in rows]
    groups: dict[object, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        groups[within(r)].append(i)
    for ids in groups.values():  # 구(또는 동·단지)마다의 평균을 뺀다 — 더미를 넣은 것과 같다
        total = sum(w[i] for i in ids)
        mean = [sum(w[i] * x[i][j] for i in ids) / total for j in range(k + 1)]
        for i in ids:
            x[i] = [v - m for v, m in zip(x[i], mean)]
    xx = [[sum(v * r[i] * r[j] for v, r in zip(w, x)) for j in range(k)] for i in range(k)]
    try:
        inv = solve(xx, [[float(i == j) for j in range(k)] for i in range(k)])
    except ZeroDivisionError:
        return {"why": "가를 수 없는 묶음이 있다"}
    xy = [sum(v * r[i] * r[k] for v, r in zip(w, x)) for i in range(k)]
    beta = [sum(a * b for a, b in zip(row, xy)) for row in inv]
    score: dict[str, list[float]] = defaultdict(lambda: [0.0] * k)
    for c, v, r in zip(rows, w, x):
        e = r[k] - sum(b * z for b, z in zip(beta, r))
        s = score[c.dong]
        for i in range(k):
            s[i] += v * r[i] * e
    n = len(score)
    if n < 2:
        return {"why": "법정동이 하나뿐이라 오차를 못 잰다"}
    fix = n / (n - 1)
    out = {}
    for (a, s), b, row in zip(cols, beta, inv):
        se = math.sqrt(fix * sum(sum(p * q for p, q in zip(row, v)) ** 2 for v in score.values()))
        out[a, s] = {"value": pct(b), "low": pct(b - 1.96 * se), "high": pct(b + 1.96 * se), "homes": len(homes[a, s])}
    return {"mean": pct(sum(v * r.change for v, r in zip(w, rows)) / sum(w)), "cells": len(rows),
            "homes": len({r.complex_id for r in rows}), "dongs": n, "each": out, "thin": thin}


def measure(deals: list[Deal], homes: Mapping[int, Home], phase: Phase, window: Window = TIER, **how) -> dict:
    """한 국면. 가격대를 가르는 창이 앞뒤 창과 겹치면 가격대 축을 뺀다 — 겹치면 없던 차이가 생긴다."""
    clash = overlaps(window, phase.before) or overlaps(window, phase.after)
    return compare(cells(deals, homes, phase, None if clash else tiers(deals, homes, window)), **how)
