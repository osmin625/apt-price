"""전례 — 규제지역으로 묶인 구에서 그 전후 거래량과 가격이, 묶이지 않은 구와 견줘 어땠나.

**방향을 내지 않는다.** '묶이면 거래가 준다' 가 아니라 '몇 번 있었고, 그때 이만큼 벌어졌고, 규제가 안 바뀐 달에도
이만큼은 벌어진다' 까지만 말한다. 이유가 셋이다.

1. **오르고 몰린 곳을 골라 묶는다.** 지정된 구는 그 전부터 달랐으므로 뒤의 차이를 지정 탓으로 돌릴 수 없다.
   그래서 지정 **앞**의 차이를 늘 같이 낸다.
2. **몇 번 없다.** 지정이 여러 번이어도 12개월 안에 이어지면 한 시기로 센다(`EPISODE_GAP`, `regime.py` 와 같다).
3. **아무 달이나 골라도 벌어진다.** 구 몇 곳의 거래량 비는 원래 크게 흔들린다. 같은 묶음을 규제가 바뀌지 않은
   달마다 놓아 본 값(`base`)을 나란히 둔다.

## 세는 법

- **지정된 쪽** — 그 달에 규제지역이 아니던(또는 일부만이던) 구 전체가 새로 묶인 곳.
  광교지구처럼 일부만 묶여 있다가 구 전체로 넓어진 구도 여기 든다. 그 달에 일부만 묶인 구는 세지 않는다.
- **견줄 쪽** — 앞뒤 창 내내 규제지역도 허가구역도 아니던 곳. 일부라도 묶여 있으면 뺀다. 견줄 쪽도
  지정의 영향을 받는다(살 사람이 옆 구로 간다). 그래서 벌어진 폭을 묶인 쪽이 줄어든 폭으로 읽으면 안 되고,
  양쪽의 변화(`each`)를 따로 낸다.
- **창** — 지정된 달은 어느 쪽에도 넣지 않는다. 그 달에는 묶이기 전 계약과 뒤 계약이 섞여 있다.
- 창 안에서 규제가 또 바뀐 구는 뺀다. 한쪽이 비면 **재지 않고 까닭을 말한다**(2008-11·2020-06·2022-11 처럼
  한꺼번에 묶이거나 풀리면 견줄 곳이 없다).

DB 도 numpy 도 안 쓴다. 자료는 부르는 쪽이 `{구: {YYYYMM: 값}}` 으로 넣는다.
"""

from __future__ import annotations

import calendar
import datetime as dt
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.realestate.services import zone_history as zh
from app.realestate.services.zone_history import HISTORY, Change

Series = Mapping[str, Mapping[str, float]]

EPISODE_GAP = 12  # 이만큼 안에 이어지는 지정은 한 시기다
FEW = 2           # 시기가 이만큼뿐이면 '사례 적음'
MIN_BASE = 24     # 규제가 안 바뀐 달이 이보다 적으면 견줄 폭을 내지 않는다 — 2년은 있어야 계절이 두 번 돈다
MIN_YEARS = 3     # 자료가 이보다 짧은 구는 뺀다. 전년 같은 달과 흔한 폭을 함께 낼 수 없다(분구된 화성의 네 구)
MIN_HOMES = 30    # 앞뒤로 다 팔린 단지. 합성 자료로 재니 95% 범위가 열 곳에서 86~91%, 서른 곳에서 93~95% 를 덮는다
EDGE = 0.25       # '지정 전에 이미 벌어져 있었다' — 규제가 안 바뀐 달들의 위나 아래 1/4 에 들 때
WITH_PERMIT = 31  # 지정일 앞뒤 이만큼(일) 안에 걸린 허가구역은 같은 지정이다. 2025-10 과 2026-07 은 나흘 뒤였다
# 월간 지수의 조사기준일은 15일이 든 주의 월요일이고 그날부터 한 주 조사한다(국토교통부 정책 Q&A 873). 15일 뒤에
# 묶였으면 그 달 지수를 '묶이기 전' 으로 쓴다. 조사하는 주 안에 묶이면(2025-10-16) 뒤의 며칠이 섞일 수 있다.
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
    permit: tuple[str, ...] = ()   # 그 가운데 허가구역도 걸린 구. 대출·청약만 걸린 때와 다른 규제다
    months: tuple[str, ...] = ()   # 이 지정으로 규제가 걸린 달 — `ym` 과, 달을 넘겨 따라온 허가구역의 달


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
            # 날짜와 허가구역은 **새로 묶인 그 구의 줄**로만 본다. 같은 달에 다른 구가 다른 날 묶인 것을 섞으면
            # 지수 기점이 조용히 한 달 밀린다.
            days = {min(c.day for c in history if c.on and c.zone in zh.REGULATED
                        and c.day[:4] + c.day[5:7] == ym and c.sggs & set(zh.codes(s))) for s in treated}
            if len(days) > 1:
                raise ValueError(f"{ym}: 한 달에 지정일이 둘이다({sorted(days)}) — 나눠 세는 법을 정해야 한다")
            day = days.pop()
            # 허가구역은 구마다 본다. 한 줄이 묶인 구를 다 담는지로 봤더니, 같은 공고를 두 줄에 나눠 적으면 '허가구역
            # 없음' 이 됐다.
            when = dt.date.fromisoformat(day)
            until = (when + dt.timedelta(WITH_PERMIT)).isoformat()
            permit = tuple(s for s in treated if zh.status(s, until, zh.PERMIT, history) == "on")
            also = {c.day[:4] + c.day[5:7] for s in permit for c in history if c.on and c.zone == zh.PERMIT
                    and c.sggs & set(zh.codes(s)) and abs((dt.date.fromisoformat(c.day) - when).days) <= WITH_PERMIT}
            out.append(Designation(ym, day, treated, permit, tuple(sorted({ym, *also}))))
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


def _quiet(sgg: str, first: str, last: str, history: tuple[Change, ...], but: tuple[str, ...] = ()) -> bool:
    """그 사이에 규제가 안 바뀌었나. `but` 은 새로 걸린 것을 세지 않을 달(`Designation.months`). 풀린 것은 센다."""
    return not any(not (c.on and c.day[:4] + c.day[5:7] in but) for c in zh.changed_in(sgg, first, last, history))


def groups(d: Designation, sggs: Iterable[str], first: str, last: str,
           history: tuple[Change, ...] = HISTORY) -> tuple[list[str], list[str]]:
    """(지정된 쪽, 견줄 쪽). first~last 는 재는 데 쓰는 달 전부다."""
    sggs = sorted(sggs)
    treated = [s for s in d.treated if s in sggs and _quiet(s, first, last, history, but=d.months or (d.ym,))]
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
    """전년 같은 달 대비 뒤 n달. 계절이 들어가지 않고, 여섯 달까지는 직전의 몰림도 안 들어간다.

    열두 달이면 **열한 달**을 견준다. 열두째 달의 전년 짝이 지정된 그 달이다 — 넣었더니 몰린 달이 기준에 들어가
    2025-10 이 −31% 대신 −35% 로 나왔다.
    """
    n = min(n, 11)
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
    """같은 두 묶음을 **그 구들의 규제가 안 바뀐 달마다** 놓아 본 값.

    다른 구가 묶인 달은 들어 있다. 옆 구가 묶이면 이 구들도 흔들리므로 '아무 일 없던 달' 이라고 부르지 않는다.
    열세 구 전부의 규제가 안 바뀐 달로 좁혀 봐도 어느 지정이 폭 밖인지는 같았다(2027-01-01).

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
    """그 값이 규제가 안 바뀐 달들 가운데 어디쯤인가. 달이 너무 적으면 내지 않는다.

    `width` 는 창이 덮는 달 수. 이웃한 달은 창이 겹쳐 같은 일을 여러 번 센 것이라, 안 겹치는 창이 몇 개쯤인지
    (`apart`)를 같이 낸다 — '200달 가운데 0번' 이 200번 본 것은 아니다.
    """
    xs = list(dist.values())
    if len(xs) < MIN_BASE:
        return None
    least = min(dist, key=dist.get)
    return {"months": len(xs), "apart": len(xs) // width, "least": (least, dist[least]),
            "median": quantile(xs, 0.5), "low": quantile(xs, 0.1), "high": quantile(xs, 0.9),
            "below": sum(x <= value for x in xs)}


def leaning(b: dict | None) -> int:
    """그 값이 견줄 폭의 위쪽 끝(1)인가 아래쪽 끝(−1)인가, 어느 쪽도 아닌가(0)."""
    if not b:
        return 0
    at = b["below"] / b["months"]
    return 1 if at >= 1 - EDGE else -1 if at <= EDGE else 0


def after_similar(dist_after: Mapping[str, float], dist_before: Mapping[str, float], seen: float,
                  side: int) -> dict | None:
    """지정 전만큼 이미 벌어져 있던 달들의 그 뒤. 몰린(처진) 뒤에는 규제가 없어도 되돌아온다 — 그 몫을 가른다."""
    got = {m: dist_after[m] for m, v in dist_before.items() if m in dist_after and (v - seen) * side >= 0}
    if not side or not got:
        return None
    return {"at": sorted(got), "months": len(got), "episodes": len(episodes(got)), "median": quantile(list(got.values()), 0.5),
            "min": min(got.values()), "max": max(got.values())}


def measure(kind: str, series: Series, sggs: Iterable[str], d: Designation, n: int,
            history: tuple[Change, ...] = HISTORY) -> dict:
    """지정 한 번을 창 n달로. `kind` 는 'volume' 이나 'price'."""
    how = VOLUME if kind == "volume" else PRICE
    at = d.ym if kind == "volume" else survey_before(d.day)
    sggs = sorted(sggs)
    have = [s for s in sggs if len(series.get(s, ())) >= MIN_YEARS * 12]
    first, last = add(at, min(lo(n) for _, lo, _ in how.values())), add(at, max(hi(n) for _, _, hi in how.values()))
    have = [s for s in have if all(m in series[s] for m in span(first, gap(first, last) + 1))]
    # 묶음은 지정 앞뒤 n달만 깨끗하면 된다. 전년 같은 달까지 요구하면 2018-12 가 빠진다 — 그 세 구는
    # 넉 달 전에 광교지구가 묶였다.
    t, c = groups(d, have, add(at, -n), add(at, n), history)
    out = {"ym": d.ym, "n": n, "treated": t, "control": c, "permit": d.permit,
           "dropped": sorted(set(d.treated) - set(t))}
    if not t:
        return out | {"why": f"묶인 구가 앞뒤 {n}달 안에 또 바뀌었다" if set(d.treated) & set(have)
                      else "묶인 구의 자료가 짧거나 뒤가 아직 없다"}
    if not c:
        some = groups(d, sggs, add(at, -n), add(at, n), history)[1]
        return out | {"why": "안 묶인 구의 자료가 짧다" if some else f"앞뒤 {n}달 내내 안 묶인 구가 없다"}
    months = sorted(set.intersection(*(set(series[s]) for s in (*t, *c))))
    dists = {}
    for name, (fn, lo, hi) in how.items():
        x, y = fn(series, t, c, at, n)
        dists[name] = base(series, t, c, how[name], n, months, history)
        value = pct(x - y)
        out[name] = {"value": value, "each": (pct(x), pct(y)), "base": place(value, dists[name], hi(n) - lo(n) + 1)}
    # 지정 전 차이가 흔한 크기였으면 되돌아올 것도 없다. 그런데도 '그만큼 벌어져 있던 달' 을 모으면 평범한 달의 절반이
    # 들어온다(2025-10 은 지정 전 차이가 0% 라 117달 가운데 61달이 뽑혔다). 처져 있던 때(2018-08)는 처져 있던 달과 견준다.
    out["leaning"] = leaning(out["before"]["base"])
    for name in how:
        if name != "before":
            out[name]["similar"] = after_similar(dists[name], dists["before"], out["before"]["value"], out["leaning"])
    return out


def card(series: Series, sggs: Iterable[str], n: int = 3, history: tuple[Change, ...] = HISTORY) -> dict:
    """거시 탭의 카드 — 지정마다 거래량(전년 같은 달 대비)이 벌어진 폭을 규제가 안 바뀐 달의 폭과 나란히.

    못 잰 지정도 줄을 남긴다. 빼면 '여섯 번 있었다' 로 읽힌다. 가격은 싣지 않는다(2027-01-01 에
    정했다) — 묶인 곳이 지정 전부터 더 오르고 있어 지정 때문에 달라졌는지 가를 수 없다.
    """
    sggs = sorted(sggs)
    last = max(ym for s in sggs for ym in series.get(s, ()))
    rows = []
    for d in designations(sggs, "200401", last, history):
        r = measure("volume", series, sggs, d, n, history)
        row = {"ym": d.ym, "day": d.day, "sggs": d.treated, "permit": d.permit, "dropped": r["dropped"],
               "control": r["control"], "why": r.get("why")}
        if "why" not in r:
            y, b = r["year"], r["year"]["base"]
            row |= {"value": y["value"], "treated_change": y["each"][0], "control_change": y["each"][1],
                    "before": r["before"]["value"], "similar": y["similar"] and {
                        k: y["similar"][k] for k in ("months", "episodes", "median", "min", "max")},
                    "usual": b and {k: b[k] for k in ("low", "high", "months", "apart")},
                    "outside": bool(b) and not b["low"] <= y["value"] <= b["high"]}
        rows.append(row)
    done = [r for r in rows if not r["why"]]
    eras = lambda got: len(episodes(r["ym"] for r in got))
    permit = [r for r in done if r["permit"]]
    return {"months": n, "last": last, "rows": rows[::-1],
            "measured": len(done), "episodes": eras(done), "outside": sum(r["outside"] for r in done),
            "permit_measured": len(permit), "permit_episodes": eras(permit), "permit_few": eras(permit) <= FEW}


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


def settled(last: str) -> str:
    """신고가 다 들어온 마지막 계약월. 신고 기한이 30일이고 달 중간에 적재하므로, 자료의 끝 두 달은 덜 찼을 수 있다."""
    return add(last, -2)


@dataclass(frozen=True)
class Cover:
    """그 구들의 실거래가 다 있는 기간. `stopped` 는 남들보다 먼저 끊긴 구와 끊긴 달."""

    first: str
    done: str
    stopped: dict[str, str]

    def lacks(self, first: str, last: str) -> str:
        if first < self.first:
            return f"자료가 {self.first[:4]}-{self.first[4:]} 부터다"
        if last > self.done:
            return f"신고가 다 들어온 것이 {self.done[:4]}-{self.done[4:]} 까지다"
        return ""


def cover(count: Mapping[str, Mapping[str, int]], sggs: Iterable[str]) -> Cover:
    """구마다 거래가 **끊기지 않고** 이어진 끝을 보고 가장 이른 것을 쓴다.

    모든 구를 합친 마지막 달로 보면, 한 구의 적재만 멈췄을 때 그 구의 빈 달이 거래 0건으로 세어진다. 병점의
    2026-09 뒤를 지워 보니 경고 없이 −72% 가 −29% 가 됐다. 구 전체의 거래가 한 달 0건인 일은 이 지역에 없었다.
    """
    ends, firsts = {}, []
    for s in sorted(sggs):
        have = {m for m, k in count.get(s, {}).items() if k > 0}
        if not have:
            raise LookupError(f"{s} 의 실거래가 없다")
        m = min(have)
        firsts.append(m)
        while add(m, 1) in have:
            m = add(m, 1)
        ends[s] = m
    return Cover(max(firsts), settled(min(ends.values())), {s: m for s, m in ends.items() if m < max(ends.values())})


@dataclass(frozen=True)
class Cell:
    """한 단지의 한 면적 — 앞뒤 가운데값의 로그 변화, 무게, 지정 전 ㎡당 가격(로그)."""

    change: float
    weight: float
    level: float


def same_home_change(deals: Iterable[tuple[int, float, str, float]], ids: Iterable[int], ym: str,
                     n: int) -> dict[int, list[Cell]]:
    """같은 단지·같은 전용면적의 앞 n달 가운데값 → 뒤 n달 가운데값.

    평균가를 그냥 견주면 큰 집이 덜 팔린 것이 값이 내린 것으로 보인다.
    """
    mine, before, after = set(ids), {}, {}
    early, late = set(span(add(ym, -n), n)), set(span(add(ym, 1), n))
    for cid, area, m, price in deals:
        if cid in mine and (m in early or m in late):
            (before if m in early else after).setdefault((cid, round(area)), []).append((price, price / area))
    out: dict[int, list[Cell]] = {}
    for key in before.keys() & after.keys():
        a, b = before[key], after[key]
        out.setdefault(key[0], []).append(Cell(
            math.log(quantile([p for p, _ in b], 0.5) / quantile([p for p, _ in a], 0.5)),
            len(a) * len(b) / (len(a) + len(b)), math.log(quantile([u for _, u in a], 0.5))))
    return out


def _solve(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    """작은 연립방정식 a·x = b (가우스 소거, 부분 피벗)."""
    k = len(a)
    m = [list(r) + list(q) for r, q in zip(a, b)]
    for i in range(k):
        p = max(range(i, k), key=lambda r: abs(m[r][i]))
        if abs(m[p][i]) < 1e-12:
            raise ZeroDivisionError("가를 수 없는 열이 있다")
        m[i], m[p] = m[p], m[i]
        m[i] = [v / m[i][i] for v in m[i]]
        for r in range(k):
            if r != i:
                m[r] = [v - m[r][i] * w for v, w in zip(m[r], m[i])]
    return [r[k:] for r in m]


def _side(homes: Iterable[tuple[int, float, list[Cell]]], level: bool) -> tuple[float, float]:
    """묶인 쪽 − 안 묶인 쪽(로그)과 표준오차. `level` 이면 단지의 지정 전 ㎡당 가격을 맞춘다.

    무게 최소제곱이고 오차는 단지로 묶는다 — 한 단지의 평형들은 같이 움직여서 따로 세면 오차가 작게 나온다.
    """
    rows = []
    for g, (_, side, cells) in enumerate(homes):
        w = sum(c.weight for c in cells)
        own = sum(c.level * c.weight for c in cells) / w
        rows += [(g, c.weight, [1.0, side, own][:3 if level else 2], c.change) for c in cells]
    k = len(rows[0][2])
    if level:  # 가운데로 옮긴다. 안 옮기면 상수와 거의 겹쳐 풀이가 거칠어진다
        mid = sum(w * x[2] for _, w, x, _ in rows) / sum(w for _, w, _, _ in rows)
        rows = [(g, w, [x[0], x[1], x[2] - mid], y) for g, w, x, y in rows]
    xx = [[sum(w * x[i] * x[j] for _, w, x, _ in rows) for j in range(k)] for i in range(k)]
    beta = [r[0] for r in _solve(xx, [[sum(w * x[i] * y for _, w, x, y in rows)] for i in range(k)])]
    score: dict[int, list[float]] = {}
    for g, w, x, y in rows:
        e = y - sum(b * v for b, v in zip(beta, x))
        s = score.setdefault(g, [0.0] * k)
        for i in range(k):
            s[i] += w * x[i] * e
    row = [r[0] for r in _solve(xx, [[float(i == 1)] for i in range(k)])]
    return beta[1], math.sqrt(sum(sum(a * b for a, b in zip(row, s)) ** 2 for s in score.values()))


def border_price(deals: list[tuple[int, float, str, float]], t: list[int], c: list[int], ym: str, n: int,
                 have: Cover) -> dict:
    """같은 집 값의 변화 — 묶인 쪽 − 맞닿은 쪽(%), 95% 범위. `leveled` 는 두 쪽의 가격대를 맞춘 값.

    창이 자료 밖이거나 신고가 덜 된 달(`have.done` 뒤)에 걸치면 재지 않는다. '그 달 거래가 하나라도 있나' 로 보면 새 달의
    첫 거래가 적재되는 순간 '뒤 여섯 달' 이라고 적힌 다섯 달 값이 나온다.
    """
    why = have.lacks(add(ym, -n), add(ym, n))
    if why:
        return {"why": why, "homes": (0, 0)}
    a, b = same_home_change(deals, t, ym, n), same_home_change(deals, c, ym, n)
    out = {"homes": (len(a), len(b))}
    if min(len(a), len(b)) < MIN_HOMES:
        return out | {"why": f"앞뒤로 다 팔린 단지가 {len(a)}·{len(b)}곳이다({MIN_HOMES}곳부터 잰다)"}
    homes = [(i, 1.0, v) for i, v in a.items()] + [(i, 0.0, v) for i, v in b.items()]
    for name, level in (("raw", False), ("leveled", True)):
        d, se = _side(homes, level)
        out[name] = {"value": pct(d), "low": pct(d - 1.96 * se), "high": pct(d + 1.96 * se)}
    mean = lambda side: pct(sum(x.change * x.weight for v in side.values() for x in v)
                            / sum(x.weight for v in side.values() for x in v))
    unit = lambda side: math.exp(quantile([sum(x.level * x.weight for x in v) / sum(x.weight for x in v)
                                           for v in side.values()], 0.5))
    return out | {"each": (mean(a), mean(b)), "unit": (unit(a), unit(b))}
