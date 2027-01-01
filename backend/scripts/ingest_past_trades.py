"""옛 실거래(2021-01 ~ 2024-09)를 past.db 에 받는다. apt.db 는 건드리지 않는다.

    python -m scripts.ingest_past_trades             # 빠진 (구, 월)만
    python -m scripts.ingest_past_trades --all       # 전부 다시(뒤에 해제된 계약이 빠진다)
    python -m scripts.ingest_past_trades --district 41117

왜 파일을 나눴는지는 `app/realestate/past_store.py`, 쓸 때 조심할 것은 docs/data/past-trades.md.

받는 것은 셋이 나눠 하고 쓰는 것은 하나가 한다 — SQLite 는 한 번에 하나만 쓴다. 한 달이 실패해도 나머지는 받고,
실패한 달은 적지 않으므로 **다시 돌리면 그 달만** 받는다. 하나라도 빠졌으면 종료 코드 1.
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.realestate import past_store as past  # noqa: E402
from app.realestate.clients.molit import DISTRICTS, MolitError, fetch_month_full  # noqa: E402

WORKERS = 3


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true", help="이미 받은 달도 다시")
    ap.add_argument("--district", action="append", choices=list(DISTRICTS), help="시군구 코드(여러 번)")
    args = ap.parse_args()

    began = time.time()
    failed: list[str] = []
    with past.writer() as db:
        jobs = past.wanted() if args.all else past.missing(db)
        if args.district:
            jobs = [j for j in jobs if j[0] in args.district]
        print(f"{past.FILE.path()} — 받을 (구, 월) {len(jobs)}개 / 전체 {len(past.wanted())}개", flush=True)
        rows = 0
        with ThreadPoolExecutor(WORKERS) as ex:
            futs = {ex.submit(fetch_month_full, *j): j for j in jobs}
            for n, f in enumerate(as_completed(futs), 1):
                sgg, ym = futs[f]
                try:
                    rows += past.save_month(db, sgg, ym, f.result())
                    db.commit()
                except (MolitError, httpx.HTTPError, ValueError) as exc:
                    db.rollback()
                    failed.append(f"{DISTRICTS[sgg]} {ym}: {exc}")
                if n % 50 == 0 or n == len(jobs):
                    print(f"  {n}/{len(jobs)} · {rows:,}건 · {time.time() - began:.0f}초", flush=True)
        left = past.missing(db)

    for line in failed:
        print(f"[X] {line}")
    print(f"\n받은 거래 {rows:,}건 / 실패 {len(failed)}개 / 아직 빠진 (구, 월) {len(left)}개")
    return 1 if failed or (left and not args.district) else 0


if __name__ == "__main__":
    sys.exit(main())
