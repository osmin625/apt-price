"""전례 — 규제지역으로 묶인 구에서 그 전후 거래량과 가격이, 묶이지 않은 구와 견줘 어땠나.

**방향을 내지 않는다.** '묶이면 거래가 준다' 가 아니라 '몇 번 있었고, 그때 이만큼 벌어졌고, 아무 일 없던 달에도
이만큼은 벌어진다' 까지만 말한다. 이유가 셋이다.

1. **오르고 몰린 곳을 골라 묶는다.** 지정된 구는 그 전부터 달랐으므로 뒤의 차이를 지정 탓으로 돌릴 수 없다.
   그래서 지정 **앞**의 차이를 늘 같이 낸다.
2. **몇 번 없다.** 지정이 여러 번이어도 12개월 안에 이어지면 한 시기로 센다(`EPISODE_GAP`, `regime.py` 와 같다).
3. **아무 달이나 골라도 벌어진다.** 구 몇 곳의 거래량 비는 원래 크게 흔들린다. 같은 묶음을 규제가 바뀌지 않은
   달마다 놓아 본 값(`base`)을 나란히 둔다.

## 세는 법

- **지정된 쪽** — 그 달에 규제지역이 아니던(또는 일부만이던) 구 전체가 새로 묶인 곳.
- **견줄 쪽** — 앞뒤 창 내내 규제지역도 허가구역도 아니던 곳. 일부라도 묶인 구는 양쪽에서 다 뺀다. 견줄 쪽도
  지정의 영향을 받는다(살 사람이 옆 구로 간다). 그래서 벌어진 폭을 묶인 쪽이 줄어든 폭으로 읽으면 안 되고,
  양쪽의 변화(`each`)를 따로 낸다.
- **창** — 지정된 달은 어느 쪽에도 넣지 않는다. 그 달에는 묶이기 전 계약과 뒤 계약이 섞여 있다.
- 창 안에서 규제가 또 바뀐 구는 뺀다. 한쪽이 비면 **재지 않고 까닭을 말한다**(2008-11·2020-06·2022-11 처럼
  한꺼번에 묶이거나 풀리면 견줄 곳이 없다).

DB 도 numpy 도 안 쓴다. 자료는 부르는 쪽이 `{구: {YYYYMM: 값}}` 으로 넣는다.
"""

from __future__ import annotations

import calendar
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.realestate.services import zone_history as zh
from app.realestate.services.zone_history import HISTORY, Change

Series = Mapping[str, Mapping[str, float]]

EPISODE_GAP = 12  # 이만큼 안에 이어지는 지정은 한 시기다
FEW = 2           # 시기가 이만큼뿐이면 '사례 적음'
MIN_BASE = 24     # 아무 일 없던 달이 이보다 적으면 견줄 폭을 내지 않는다 — 2년은 있어야 계절이 두 번 돈다
MIN_YEARS = 3     # 자료가 이보다 짧은 구는 뺀다. 전년 같은 달과 흔한 폭을 함께 낼 수 없다(분구된 화성의 네 구)
# 월간 지수는 15일이 든 주의 월요일부터 한 주 조사한다(국토교통부 정책 Q&A 873). 15일 뒤에 묶였으면 그 달 지수는
# '묶이기 전' 이다.
SURVEY_DAY = 15


def add(ym: str, k: int) -> str:
    n = int(ym[:4]) * 12 + int(ym[4:]) - 1 + k
    return f"{n // 12}{n % 12 + 1:02d}"


def gap(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[4:]) - int(a[4:])


def span(first: str, n: int) -> list[str]:
    return [add(first, k) for k in range(n)]


def last_day(ym: str) -> str:
    return f"{ym[:4]}-{ym[4:]}-{calendar.monthrange(int(ym[:4]), int(ym[4:]))[1]:02d}"


@dataclass(frozen=True)
class Designation:
    ym: str
    day: str
    treated: tuple[str, ...]  # 새로 묶인 구
    permit: bool              # 허가구역도 같은 달에 걸렸나 — 대출·청약만 걸린 때와 다른 규제다


def _regulated(sgg: str, ym: str, history: tuple[Change, ...]) -> str:
    """그 달 말일의 규제지역 상태. 두 제도 가운데 센 쪽."""
    got = {zh.status(sgg, last_day(ym), z, history) for z in zh.REGULATED}
    return "on" if "on" in got else "part" if "part" in got else "off"


def designations(sggs: Iterable[str], first: str, last: str,
                 history: tuple[Change, ...] = HISTORY) -> list[Designation]:
    """first~last 달에 `sggs` 가운데 어디라도 새로 묶인 달. 이미 묶인 구가 더 세게 묶인 것은 세지 않는다."""
    sggs = sorted(sggs)
    out = []
    for ym in sorted({c.day[:4] + c.day[5:7] for c in history if c.zone in zh.REGULATED and c.on}):
        if not first <= ym <= last:
            continue
        treated = tuple(s for s in sggs if _regulated(s, add(ym, -1), history) != "on"
                        and _regulated(s, ym, history) == "on")
        if treated:
            here = [c for c in history if c.on and c.day[:4] + c.day[5:7] == ym]
            day = min(c.day for c in here if c.zone in zh.REGULATED)
            permit = any(c.zone == zh.PERMIT and set(c.sggs) & {k for s in treated for k in zh.codes(s)} for c in here)
            out.append(Designation(ym, day, treated, permit))
    return out


def episodes(yms: Iterable[str]) -> list[list[str]]:
    """`EPISODE_GAP` 안에 이어지는 달을 한 시기로 묶는다."""
    out: list[list[str]] = []
    for ym in sorted(yms):
        if out and gap(out[-1][-1], ym) <= EPISODE_GAP:
            out[-1].append(ym)
        else:
            out.append([ym])
    return out


def _changes(sggs: Iterable[str], history: tuple[Change, ...]) -> set[str]:
    """그 구들 가운데 어디라도 규제가 바뀐 달 전부."""
    return {c.day[:4] + c.day[5:7] for s in sggs for c in zh.changed_in(s, "000001", "999912", history)}


def _quiet(sgg: str, first: str, last: str, history: tuple[Change, ...], but: str = "") -> bool:
    """그 사이에 규제가 안 바뀌었나. `but` 은 세지 않을 달(지정된 그 달)."""
    return not any(first <= m <= last and m != but for m in _changes([sgg], history))


def groups(d: Designation, sggs: Iterable[str], first: str, last: str,
           history: tuple[Change, ...] = HISTORY) -> tuple[list[str], list[str]]:
    """(지정된 쪽, 견줄 쪽). first~last 는 재는 데 쓰는 달 전부다."""
    sggs = sorted(sggs)
    treated = [s for s in d.treated if s in sggs and _quiet(s, first, last, history, but=d.ym)]
    control = [s for s in sggs if s not in d.treated and _quiet(s, first, last, history)
               and set(zh.state(s, last_day(d.ym), history)) == {"off"}]
    return treated, control


# ── 재는 법. 전부 (지정된 쪽의 변화, 견줄 쪽의 변화)를 로그로 낸다. 벌어진 폭은 둘의 차다.
#
# 둘을 합쳐 버리면 '묶인 곳이 줄었다' 와 '안 묶인 곳이 늘었다' 가 같은 숫자로 보인다.
#
# 거래량은 구들의 **합**으로 센다. 과천처럼 한 달 거래가 0건인 구가 있어 구마다 로그를 내면 깨진다.
# 가격지수는 구마다의 변화를 평균한다 — 지수의 높이는 구끼리 견줄 수 없다.

Pair = tuple[float, float]


def _sums(series: Series, t: list[str], c: list[str], later: list[str], earlier: list[str]) -> Pair | None:
    out = []
    for sggs in (t, c):
        try:
            a, b = (sum(series[s][m] for s in sggs for m in ms) for ms in (later, earlier))
        except KeyError:
            return None
        if a <= 0 or b <= 0:
            return None
        out.append(math.log(a / b))
    return out[0], out[1]


def volume_after(series: Series, t: list[str], c: list[str], ym: str, n: int) -> Pair | None:
    """앞 n달 대비 뒤 n달. 지정 직전에 거래가 몰리면 부풀려진다 — `volume_year` 와 같이 읽는다."""
    return _sums(series, t, c, span(add(ym, 1), n), span(add(ym, -n), n))


def volume_year(series: Series, t: list[str], c: list[str], ym: str, n: int) -> Pair | None:
    """전년 같은 달 대비 뒤 n달. 직전의 몰림과 계절이 들어가지 않는다."""
    return _sums(series, t, c, span(add(ym, 1), n), span(add(ym, 1 - 12), n))


def volume_before(series: Series, t: list[str], c: list[str], ym: str, n: int) -> Pair | None:
    """전년 같은 달 대비 앞 n달 — 묶이기 전에 이미 얼마나 몰려 있었나."""
    return _sums(series, t, c, span(add(ym, -n), n), span(add(ym, -n - 12), n))


def _index_change(series: Series, t: list[str], c: list[str], a: str, b: str) -> Pair | None:
    try:
        x, y = (sum(math.log(series[s][b] / series[s][a]) for s in sggs) / len(sggs) for sggs in (t, c))
    except KeyError:
        return None
    return x, y


def price_after(series: Series, t: list[str], c: list[str], ym: str, n: int) -> Pair | None:
    """기점 달의 지수에서 n달 뒤까지. `ym` 은 지정된 달이 아니라 **묶이기 전 마지막 조사 달**(`survey_before`)이다."""
    return _index_change(series, t, c, ym, add(ym, n))


def price_before(series: Series, t: list[str], c: list[str], ym: str, n: int) -> Pair | None:
    return _index_change(series, t, c, add(ym, -n), ym)


def pct(x: float) -> float:
    return (math.exp(x) - 1) * 100


def survey_before(day: str) -> str:
    ym = day[:4] + day[5:7]
    return ym if int(day[8:]) > SURVEY_DAY else add(ym, -1)


# 재는 법마다 (함수, 쓰는 달의 앞 끝, 뒤 끝). 기저를 낼 때 이 창 안에서 규제가 바뀐 달을 버린다.
VOLUME = {
    "after": (volume_after, lambda n: -n, lambda n: n),
    "year": (volume_year, lambda n: 1 - 12, lambda n: n),
    "before": (volume_before, lambda n: -n - 12, lambda n: -1),
}
PRICE = {
    "after": (price_after, lambda n: 0, lambda n: n),
    "before": (price_before, lambda n: -n, lambda n: 0),
}


def quantile(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo = math.floor(k)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (k - lo)


def base(series: Series, t: list[str], c: list[str], how, n: int, months: Iterable[str],
         history: tuple[Change, ...] = HISTORY) -> dict[str, float]:
    """같은 두 묶음을 **규제가 안 바뀐 달마다** 놓아 본 값. 지정 없이도 이만큼은 벌어진다.

    두 묶음의 규제가 서로 달랐던 때(한쪽만 묶여 있던 때)도 창 안에서 안 바뀌었으면 쓴다 — 재는 것이 수준이
    아니라 변화라서다.
    """
    fn, lo, hi = how
    out, changed = {}, _changes((*t, *c), history)
    for ym in months:
        first, last = add(ym, lo(n)), add(ym, hi(n))
        if last_day(first) < zh.COVERS_FROM or any(first <= m <= last for m in changed):
            continue
        v = fn(series, t, c, ym, n)
        if v is not None:
            out[ym] = pct(v[0] - v[1])
    return out


def place(value: float, dist: Mapping[str, float], width: int) -> dict | None:
    """그 값이 아무 일 없던 달들 가운데 어디쯤인가. 달이 너무 적으면 내지 않는다.

    `width` 는 창이 덮는 달 수. 이웃한 달은 창이 겹쳐 같은 일을 여러 번 센 것이라, 안 겹치는 창이 몇 개쯤인지
    (`apart`)를 같이 낸다 — '200달 가운데 0번' 이 200번 본 것은 아니다.
    """
    xs = list(dist.values())
    if len(xs) < MIN_BASE:
        return None
    return {"months": len(xs), "apart": len(xs) // width, "median": quantile(xs, 0.5), "low": quantile(xs, 0.1), "high": quantile(xs, 0.9),
            "below": sum(x <= value for x in xs)}


def after_similar(dist_after: Mapping[str, float], dist_before: Mapping[str, float], seen: float) -> dict | None:
    """지정 전만큼 이미 벌어져 있던 달들의 그 뒤. 몰린 뒤에는 규제가 없어도 되돌아온다 — 그 몫을 가른다."""
    got = {m: dist_after[m] for m, v in dist_before.items() if m in dist_after and v >= seen}
    if not got:
        return None
    return {"months": len(got), "episodes": len(episodes(got)), "median": quantile(list(got.values()), 0.5),
            "min": min(got.values()), "max": max(got.values())}


def measure(kind: str, series: Series, sggs: Iterable[str], d: Designation, n: int,
            history: tuple[Change, ...] = HISTORY) -> dict:
    """지정 한 번을 창 n달로. `kind` 는 'volume' 이나 'price'."""
    how = VOLUME if kind == "volume" else PRICE
    at = d.ym if kind == "volume" else survey_before(d.day)
    have = [s for s in sggs if len(series.get(s, ())) >= MIN_YEARS * 12]
    first, last = add(at, min(lo(n) for _, lo, _ in how.values())), add(at, max(hi(n) for _, _, hi in how.values()))
    have = [s for s in have if all(m in series[s] for m in span(first, gap(first, last) + 1))]
    # 묶음은 지정 앞뒤 n달만 깨끗하면 된다. 전년 같은 달까지 요구하면 넉 달 새 두 번 묶인 2018년이 통째로 빠진다.
    t, c = groups(d, have, add(at, -n), add(at, n), history)
    out = {"ym": d.ym, "n": n, "treated": t, "control": c, "permit": d.permit,
           "dropped": sorted(set(d.treated) - set(t))}
    if not t:
        return out | {"why": f"묶인 구가 앞뒤 {n}달 안에 또 바뀌었다" if set(d.treated) & set(have)
                      else "묶인 구의 자료가 짧거나 뒤가 아직 없다"}
    if not c:
        return out | {"why": f"앞뒤 {n}달 내내 안 묶인 구가 없다"}
    months = sorted(set.intersection(*(set(series[s]) for s in (*t, *c))))
    dists = {}
    for name, (fn, lo, hi) in how.items():
        x, y = fn(series, t, c, at, n)
        dists[name] = base(series, t, c, how[name], n, months, history)
        value = pct(x - y)
        out[name] = {"value": value, "each": (pct(x), pct(y)), "base": place(value, dists[name], hi(n) - lo(n) + 1)}
    for name in how:
        if name != "before":
            out[name]["similar"] = after_similar(dists[name], dists["before"], out["before"]["value"])
    return out


# ── 경계 — 맞닿은 단지끼리


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """가까운 두 점(위도, 경도) 사이. 몇 km 안에서는 평면으로 봐도 같다."""
    mid = math.radians((a[0] + b[0]) / 2)
    return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * math.cos(mid))


def border(points: Mapping[int, tuple[str, float, float]], treated: Iterable[str], control: Iterable[str],
           within: float) -> tuple[list[int], list[int]]:
    """지정된 구의 단지와 안 묶인 구의 단지 가운데 서로 `within` km 안에 있는 것."""
    t = {i: p[1:] for i, p in points.items() if p[0] in set(treated)}
    c = {i: p[1:] for i, p in points.items() if p[0] in set(control)}
    near_t, near_c = set(), set()
    for i, a in t.items():
        for j, b in c.items():
            if abs(a[0] - b[0]) * 111 <= within and km(a, b) <= within:
                near_t.add(i)
                near_c.add(j)
    return sorted(near_t), sorted(near_c)


def same_home_change(deals: Iterable[tuple[int, float, str, float]], ids: Iterable[int], ym: str,
                     n: int) -> dict[int, list[tuple[float, float]]]:
    """같은 단지·같은 전용면적의 앞 n달 가운데값 → 뒤 n달 가운데값. 단지마다 [(로그 변화, 무게)].

    평균가를 그냥 견주면 큰 집이 덜 팔린 것이 값이 내린 것으로 보인다.
    """
    mine, before, after = set(ids), {}, {}
    early, late = set(span(add(ym, -n), n)), set(span(add(ym, 1), n))
    for cid, area, m, price in deals:
        if cid in mine and (m in early or m in late):
            (before if m in early else after).setdefault((cid, round(area)), []).append(price)
    out: dict[int, list[tuple[float, float]]] = {}
    for key in before.keys() & after.keys():
        a, b = before[key], after[key]
        out.setdefault(key[0], []).append(
            (math.log(quantile(b, 0.5) / quantile(a, 0.5)), len(a) * len(b) / (len(a) + len(b))))
    return out


def _mean_se(cells: Mapping[int, list[tuple[float, float]]]) -> tuple[float, float]:
    """무게 평균과 단지로 묶은 표준오차. 한 단지의 평형들은 같이 움직여서 따로 세면 오차가 작게 나온다."""
    w = sum(q for v in cells.values() for _, q in v)
    m = sum(x * q for v in cells.values() for x, q in v) / w
    return m, math.sqrt(sum(sum(q * (x - m) for x, q in v) ** 2 for v in cells.values())) / w


def border_price(deals: list[tuple[int, float, str, float]], t: list[int], c: list[int], ym: str, n: int) -> dict:
    """같은 집 값의 변화 — 지정된 쪽 − 맞닿은 쪽(%), 95% 범위.

    창이 자료 밖으로 나가면 재지 않는다. 있는 달만으로 내면 '뒤 여섯 달' 이라고 적힌 석 달 값이 나온다.
    """
    have = {m for _, _, m, _ in deals}
    if not have or min(have) > add(ym, -n) or max(have) < add(ym, n):
        return {"why": f"앞뒤 {n}달의 거래가 다 있지 않다", "homes": (0, 0)}
    a, b = same_home_change(deals, t, ym, n), same_home_change(deals, c, ym, n)
    if len(a) < 10 or len(b) < 10:
        return {"why": "앞뒤로 다 팔린 단지가 10곳이 안 된다", "homes": (len(a), len(b))}
    (ma, sa), (mb, sb) = _mean_se(a), _mean_se(b)
    d, se = ma - mb, math.hypot(sa, sb)
    return {"value": pct(d), "low": pct(d - 1.96 * se), "high": pct(d + 1.96 * se), "homes": (len(a), len(b)),
            "each": (pct(ma), pct(mb))}
