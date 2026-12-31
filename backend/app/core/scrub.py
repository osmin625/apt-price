"""예외 글에서 API 키를 지운다.

적재 로그는 커밋되지 않지만 저장소가 공개라, 오류 한 줄을 PR 이나 문서에 붙이면 그대로 공개된다.
Alpha Vantage 는 한도를 넘으면 **부른 키를 그대로 적은 안내문**을 보낸다. 그 문구를 예외에 담아
적재 로그에 키가 평문으로 두 줄 남았다(2026-11-15).

키가 섞이는 길은 둘이고, 막는 것도 둘이다.

- **서버가 한 말** — 안내문, 요청 주소를 되돌리는 거절 화면. 글에 싣기 전에 `scrub()`.
- **라이브러리가 던진 예외** — httpx `raise_for_status()` 의 글에는 요청 주소가 통째로 있고, 헤더에 못 쓸
  글자가 섞이면 그 헤더 값을 그대로 적는다. 요청하는 곳을 `scrub_errors()` 로 감싼다.

client 마다 하나씩 두지 않는다. `bldrgst` 에만 있을 때 나머지 client 는 아무도 안 가렸다. 새 client 가
빠뜨리면 `scripts/verify_scrub.py` 가 폴더를 찾아 돌며 잡는다.
"""

from __future__ import annotations

import html
import re
from contextlib import contextmanager
from urllib.parse import unquote

from .config import settings

# 키를 싣는 주소 칸(`serviceKey=`·`apikey=`·`KEY=`). 서버가 키를 우리가 모르는 꼴로 바꿔 되돌려도
# 칸 이름으로 한 번 더 지운다.
KEY_PARAM = re.compile(r"(?i)(\w*key)=[^&\s\"'<>]+")


def _keys() -> set[str]:
    """설정에 든 키 전부. 칸을 손으로 적지 않고 이름(`*_key`)으로 찾는다 — 적어 두면 새 키가 빠진다."""
    raw = {unquote(str(v or "").strip()) for name, v in settings if name.endswith("_key")}
    return {k for key in raw for k in (key, key.replace("+", " "))} - {""}


def scrub(text, limit: int | None = None) -> str:
    """`text` 에서 키 값만 `***` 로 바꾼 글. 왜 실패했는지는 그대로 읽힌다.

    자르는 것도 여기서 한다(`limit`). 먼저 자르면 키가 반만 남아 못 알아본다. 키의 특수문자를 어떤
    꼴로 바꿔 되돌릴지 모르므로(%2B·%2b·두 번 바꾼 %252B·&#43;·JSON 의 \\/) 더 안 풀릴 때까지 푼 뒤 지운다.
    """
    s = str(text or "")
    for _ in range(4):
        s, before = unquote(html.unescape(s)).replace("\\/", "/"), s
        if s == before:
            break
    # 긴 것부터 — 한 키가 다른 키의 앞부분이면 짧은 것을 먼저 지울 때 나머지가 남는다.
    for k in sorted(_keys(), key=len, reverse=True):
        s = s.replace(k, "***")
    return KEY_PARAM.sub(r"\1=***", s)[:limit]


@contextmanager
def scrub_errors():
    """이 안에서 난 예외의 글에서 키를 지우고 **같은 예외를** 올린다.

    종류를 바꾸지 않는다. 부르는 쪽이 종류로 가른다 — 실거래 적재는 `MolitError` 면 그 달만 건너뛰고
    접속 오류면 멈추는데, 하나로 싸면 못 받은 달을 조용히 넘긴다. 원인으로 매달린 예외도 지운다
    (트레이스백에는 그것도 찍힌다).
    """
    try:
        yield
    except Exception as exc:
        seen: set[int] = set()
        todo: list[BaseException | None] = [exc]
        while todo:
            e = todo.pop()
            if e is None or id(e) in seen:
                continue
            seen.add(id(e))
            e.args = tuple(scrub(a) if isinstance(a, str) else a for a in e.args)
            # `URLError.reason` 처럼 글을 인자가 아니라 제 칸에서 읽는 예외가 있다.
            vars(e).update({k: scrub(v) for k, v in vars(e).items() if isinstance(v, str)})
            todo += [e.__cause__, e.__context__, *(a for a in e.args if isinstance(a, BaseException))]
        raise
