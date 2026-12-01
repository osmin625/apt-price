"""apt.db 가 없을 때 빈 파일을 만들지 않고 시끄럽게 실패하는지.

## 왜

SQLite 는 없는 파일을 열면 빈 파일을 새로 만든다. 2026-12-01 에 DB 없는 워크트리에서 `verify_sync` 를
돌리자 `backend/data/apt.db` 가 4KB 빈 파일로 생겼고, 머지 관문은 '워크트리에 apt.db 가 있으면 그것을 본다'
는 규칙대로 그 빈 파일로 검진을 돌려 `no such table: trades` 로 막았다 — 무엇이 빠졌는지는 어디에도 안
나왔다(app/core/db.py 의 `AptDbMissing` 주석). macro.db 는 `verify_macro_store` 가 같은 것을 본다.

그래서 본다. 모듈 수준 엔진이라 경우마다 `DATABASE_URL` 을 바꾼 **새 프로세스**에서 연다.

1. 없는 파일을 가리키면 `AptDbMissing` 을 던지고, **파일을 만들지 않는다**
2. `allow_create()` 를 부른 프로세스(seed_demo·ingest_trades)는 만든다 — 처음 적재는 막히면 안 된다
3. 있는 파일은 그대로 연다 — 걸리지 말아야 할 때 안 걸린다
4. 메모리 DB 는 막지 않는다 — 파일이 없을 수 없다

DB 없이 돈다(임시 폴더에 만든다).
"""

from __future__ import annotations

NEEDS_DB = False  # 임시 폴더만 쓴다 — 실제 apt.db 는 안 연다

import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent

PROBE = """
import sys
from sqlalchemy import text
from app.core import db
if sys.argv[1] == 'create':
    db.allow_create()
try:
    with db.SessionLocal() as s:
        s.execute(text('select 1'))
    print('열림')
except db.AptDbMissing:
    print('막힘')
except Exception as e:
    print('실제: ' + type(e).__name__)
"""


def probe(url: str, mode: str = "read") -> str:
    env = {**os.environ, "DATABASE_URL": url, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "-c", PROBE, mode], cwd=BACKEND, env=env,
                       capture_output=True, timeout=120)
    out = p.stdout.decode("utf-8", "replace").strip().splitlines()
    return out[-1] if out else "실제: 출력 없음 " + p.stderr.decode("utf-8", "replace")[-200:]


def main() -> int:
    bad = 0

    def check(ok: bool, what: str, got: str) -> None:
        nonlocal bad
        print(f"  {'OK  ' if ok else 'FAIL'} {what} — {got}")
        bad += not ok

    with tempfile.TemporaryDirectory() as tmp:
        # 폴더는 있고 파일만 없는 곳 — 워크트리의 `data/` 가 그렇다(manual/ 만 있다).
        f = Path(tmp) / "apt.db"
        url = f"sqlite:///{f.as_posix()}"

        got = probe(url)
        check(got == "막힘", "없는 apt.db 를 열면 AptDbMissing", got)
        check(not f.exists(), "그때 빈 파일을 만들지 않는다", "있음" if f.exists() else "없음")

        got = probe(url, "create")
        check(got == "열림" and f.exists(), "allow_create() 를 부르면 만든다", got)

        got = probe(url)
        check(got == "열림", "있는 파일은 그대로 연다", got)

    got = probe("sqlite:///:memory:")
    check(got == "열림", "메모리 DB 는 막지 않는다", got)

    print("전부 통과" if not bad else f"실패 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
