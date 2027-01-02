"""업무지구 측정(`cv_jobs`)의 두 표가 멀쩡한지, 통근으로 거리 감쇠를 재는 계산이 심은 답을 내는지.

1. **일자리 표** — 칸마다 월급 높은 회사의 사람이 전체보다 많지 않은지, 자리가 수도권 안인지, 시군구가 통근 표에 다 있는지.
2. **통근 표** — 우리 열네 곳이 사는 곳으로 다 있는지, 제 구 안으로 가는 사람이 빠지지 않았는지.
3. **구마다의 합** — 삼성전자를 어떻게 나누든 출근 도착량과 같은지.
4. **거리 감쇠** — κ 를 심은 통근을 넣으면 그 κ 가 나오는지.
5. 표를 일부러 망가뜨리면 걸리는지.
"""

from __future__ import annotations

NEEDS_DB = False

import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from app.realestate.planned import KM_LAT, KM_LNG  # noqa: E402
from scripts import cv_jobs as cj  # noqa: E402

HOMES = {"과천시", "안양시 동안구", "안양시 만안구", "군포시", "의왕시", "수원시 장안구", "수원시 권선구", "수원시 팔달구",
         "수원시 영통구", "용인시 수지구", "용인시 기흥구", "용인시 처인구", "화성시", "오산시"}
bad = 0


def check(ok: bool, what: str) -> None:
    global bad
    print(f"  {'OK  ' if ok else 'FAIL'} {what}")
    bad += not ok


def wrong(jobs: list[dict], trips: list[tuple]) -> list[str]:
    out = []
    for r in jobs:
        n = [int(r[k]) for k in ("workers", "w400", "w500", "w550")]
        if not n[0] >= n[1] >= n[2] >= n[3] >= 0 or n[0] == 0:
            out.append(f"월급 묶음이 전체보다 많다: {r}")
        if not (36.8 < float(r["lat"]) < 37.8 and 126.5 < float(r["lng"]) < 127.8):
            out.append(f"수도권 밖: {r}")
    works = {b for _, b, _ in trips}
    out += [f"통근 표에 없는 일하는 곳: {g}" for g in {r["sgg"] for r in jobs} - works]
    into = {(a, b) for a, b, t in trips if t > 0}
    out += [f"제 구 안 통근이 없다: {h}" for h in HOMES if (h, h) not in into]
    return out


def main() -> int:
    with open(cj.DATA / "jobs_202611.csv", encoding="utf-8") as f:
        jobs = list(csv.DictReader(f))
    trips = cj.commute()
    found = wrong(jobs, trips)
    check(not found, f"두 표 — 칸 {len(jobs):,}곳, 통근 {len(trips):,}줄" + (f" · {found[:3]}" if found else ""))

    arrive = defaultdict(float)
    for _, b, t in trips:
        arrive[b] += t
    for how in ("filed", "split", "none"):
        gu, _, _, n = cj.points(how)
        off = max(abs(n[gu == g].sum() / arrive[g] - 1) for g in set(gu))
        check(off < 1e-9, f"구마다의 합 = 출근 도착량 (삼성전자 {how}, 가장 큰 어긋남 {off:.0e})")
    check(sum(s[3] for s in cj.SITES) <= cj.SAMSUNG, "나눠 놓은 삼성전자가 신고한 사람보다 많지 않다")

    # 심은 답 — 사는 곳을 구마다 몇 점 놓고, κ 로 깎아 보낸 통근을 만든다
    gu, la, lo, n = cj.points("split")
    rng, homes = np.random.default_rng(3), []
    for g in sorted(HOMES):
        for i in rng.choice(np.flatnonzero(gu == g), 12):
            homes.append((g, la[i] + rng.normal(0, .01), lo[i] + rng.normal(0, .01), 300))
    for k in (4.0, 9.0):
        made = []
        for g in HOMES:
            h = np.array([x[1:3] for x in homes if x[0] == g])
            pull = (np.exp(-np.hypot((h[:, 1:] - lo) * KM_LNG, (h[:, :1] - la) * KM_LAT) / k) * n).sum(0)
            made += [(g, w, 1e5 * pull[gu == w].sum() / pull.sum()) for w in set(gu)]
        got = cj.decay("split", homes, made)[0]
        check(got == k, f"심은 κ {k:g}km → {got:g}km")

    worse = [dict(r) for r in jobs]
    worse[0]["w500"] = str(int(worse[0]["workers"]) + 1)
    check(bool(wrong(worse, trips)), "월급 묶음을 전체보다 크게 하면 걸린다")
    check(bool(wrong(jobs, [t for t in trips if t[1] != "화성시"])), "통근 표에서 한 곳이 빠지면 걸린다")
    check(bool(wrong([{**jobs[0], "lat": "35.1"}], trips)), "자리가 수도권 밖이면 걸린다")
    print("\n" + ("실패" if bad else "통과"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
