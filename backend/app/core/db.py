from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

# SQLite 는 쓰기를 한 번에 하나만 허용한다. 적재 스크립트가 도는 동안 API 나 다른
# 스크립트가 읽기만 해도 커밋이 `database is locked` 로 즉시 실패한다.
# 실제로 동 좌표 수집(수 분짜리 작업)이 이 때문에 중간에 죽었다.
#   - timeout: 즉시 실패하지 말고 30초까지 기다린다.
#   - WAL: 읽기와 쓰기가 서로를 막지 않게 한다.
#
# 자산마다 DB 파일이 따로라(apt.db·macro.db·…) 같은 설정을 함수 하나로 만든다.
def make_engine(url: str):
    sqlite = url.startswith("sqlite")
    eng = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": 30.0} if sqlite else {},
    )
    if sqlite:
        @event.listens_for(eng, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()
    return eng


def sqlite_path(url: str) -> Path | None:
    """`sqlite:///경로` 의 파일 경로. 메모리 DB·URI 형식·다른 DB 는 None — 파일이 없을 수 없다."""
    if not url.startswith("sqlite:///"):
        return None
    rest = url[len("sqlite:///"):].split("?", 1)[0]
    if rest in ("", ":memory:") or rest.startswith("file:"):
        return None
    return Path(rest)


class AptDbMissing(RuntimeError):
    """apt.db(DATABASE_URL 이 가리키는 SQLite 파일)가 없다."""


# ## apt.db 가 없으면 만들지 않고 시끄럽게 실패한다
#
# SQLite 는 없는 파일을 열면 **빈 파일을 새로 만들고** 오류는 'no such table' 로 난다. macro.db·stock.db 는
# 이 확인을 먼저 갖췄는데(`core/dbfile.py`) apt.db 엔진만 없었다. 2026-12-01 에 실제로 겪었다 — DB 없는 워크트리에서
# `verify_sync` 를 돌리자 데이터 절이 엔진을 열어 `backend/data/apt.db` 가 4KB 빈 파일로 생겼고, 머지 관문은
# '워크트리에 apt.db 가 있으면 그것을 본다' 는 규칙대로 그 빈 파일로 `checkup --fast` 를 돌려
# `no such table: trades` 로 막았다. 무엇이 빠졌는지는 어디에도 안 나왔다.
#
# 그래서 연결을 맺기 전에 파일부터 본다. 만드는 것은 처음 적재하는 스크립트만 — `allow_create()` 를 부른 프로세스다
# (`seed_demo`·`ingest_trades`). API 서버도 없는 DB 를 만들지 않는다 — 빈 DB 로 뜨면 화면이 '데이터 없음' 으로
# 멀쩡히 보인다.
_create_ok = False
_FIX = ("본 저장소의 DB 를 쓰려면 DATABASE_URL 을 그 파일로 거세요(워크트리). 처음 만드는 것이면 backend 에서 "
        "`python -m scripts.seed_demo`(합성) 나 `python -m scripts.ingest_trades`(실거래) 로 만듭니다.")


def allow_create() -> None:
    """이 프로세스에서는 apt.db 가 없으면 만들어도 된다. 처음 적재하는 스크립트만 부른다."""
    global _create_ok
    _create_ok = True
    p = sqlite_path(settings.database_url)
    if p is not None:
        p.parent.mkdir(parents=True, exist_ok=True)


engine = make_engine(settings.database_url)
_APT = sqlite_path(settings.database_url)


@event.listens_for(engine, "do_connect")
def _apt_must_exist(_dialect, _rec, _cargs, _cparams):
    if _APT is not None and not _create_ok and not _APT.exists():
        raise AptDbMissing(f"apt.db 가 없습니다({_APT}). {_FIX}")


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
