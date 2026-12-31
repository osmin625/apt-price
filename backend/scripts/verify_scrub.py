"""client 의 실패 글에 API 키가 안 실리는지.

저장소가 공개라 오류 한 줄이 PR 이나 문서에 붙으면 키도 공개된다. 실제로 Alpha Vantage 의 한도 안내문이
우리 키를 적어 보냈고, 그 문구가 예외에 담겨 적재 로그에 남았다(`app/core/scrub.py`).

**client 를 목록에 적지 않는다.** `app/*/clients/*.py` 를 찾아 돈다 — 새 client 는 아무 데도 적지 않아도 걸린다.

1. 설정의 키 칸을 전부 가짜 키로 채우고, 망을 가짜로 바꾼다(httpx·urllib 의 맨 아래 층). 키가 헤더에
   있든 주소의 경로에 있든 **받은 것을 그대로 되돌려 주는 서버**다.
2. client 의 함수를 인자 꼴만 맞춰 모두 불러 본다. 접속 오류·4xx·5xx·깨진 글·XML·JSON 으로 실패시키고,
   나온 예외(매달린 원인까지)와 화면 출력에 키가 8자라도 있는지 본다. JSON·XML 의 칸 이름은 그 client 가
   읽는 이름을 소스에서 꺼낸다 — `Information`·`RESULT` 를 여기 적어 두면 새 client 의 칸은 안 본다.
3. **가리지 않은 판이 걸리는지** 본다. client 마다 `scrub`·`scrub_errors` 를 하나씩 무르게 하고, 먼저 자르고
   가리는 판도 본다. 새로 만든 client 를 임시 폴더에 넣어 폴더를 찾아 도는 것까지 본다.
4. 가린 뒤에도 까닭이 남는지 본다 — 안 가린 판에 있던 '까닭' 은 가린 판에도 있어야 한다.

키는 전부 여기서 만든 가짜다. 망에 나가지 않는다.
"""

from __future__ import annotations

NEEDS_DB = False  # 가짜 키와 가짜 응답만 쓴다

import ast
import contextlib
import html
import http.client
import importlib
import inspect
import io
import itertools
import json
import re
import socket
import sys
import tempfile
import time
import traceback
import types
import urllib.error
import urllib.request
import urllib.response
from collections.abc import Iterator
from dataclasses import dataclass, field
from email.message import Message
from pathlib import Path
from urllib.parse import quote, unquote

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import httpx  # noqa: E402

from app.core import scrub as core  # noqa: E402
from app.core.config import Settings, settings  # noqa: E402

WHY = "LIMIT-REASON"  # 서버가 말한 까닭. 가린 뒤에도 읽혀야 한다
MAX_CALLS = 300       # 한 함수가 이보다 많이 부르면 끝나지 않는 것으로 본다


# ── 가짜 키 ────────────────────────────────────────────────────────────
def secret_fields() -> list[str]:
    """키가 드는 설정 칸. 비워 둘 수 있는 글자 칸 가운데 주소가 아닌 것 — 이름이 `_key` 로 안 끝나도 든다."""
    return [n for n, f in Settings.model_fields.items() if f.default == "" and not n.endswith("_url")]


# 특수문자가 든 키로 시험한다. 글자뿐이면 인코딩한 꼴이 원문과 같아 못 풀어도 통과한다.
FAKES = {n: f"Zq{i}+x7K/w9Vb{i}T=Rm4H{i}p==" for i, n in enumerate(secret_fields())}


def unfold(text: str) -> str:
    for _ in range(5):
        text, before = unquote(html.unescape(text)).replace("\\/", "/"), text
        if text == before:
            break
    return text


def leaked(text: str) -> bool:
    """키가 8자라도 이어져 나오나. 잘려서 반만 남은 키도 센다."""
    t = unfold(text)
    return any(k[i:i + 8] in t for k in FAKES.values() for i in range(len(k) - 7))


def codings(key: str) -> list[str]:
    q = quote(key, safe="")
    return [key, q, re.sub(r"%..", lambda m: m[0].lower(), q), quote(q, safe=""),
            key.replace("+", " "), key.replace("/", "\\/"),
            "".join(c if c.isalnum() else f"&#{ord(c)};" for c in key)]


# ── 받은 것을 되돌려 주는 서버 ─────────────────────────────────────────
@dataclass
class Shape:
    """실패 하나의 모양. `status` 가 0 이면 응답 없이 접속에서 실패한다."""
    name: str
    status: int
    body: object    # 되돌릴 글 → 본문(글자) 또는 JSON 이 될 값
    top: str = ""   # JSON 이면 맨 위의 한 칸


@dataclass
class Wire:
    shape: Shape
    pad: int = 0
    sent: set[str] = field(default_factory=set)  # 요청에 실린 키의 설정 칸
    calls: int = 0
    dag: object = None

    def answer(self, url: str, headers, body: str) -> tuple[int, str]:
        self.calls += 1
        if self.calls > MAX_CALLS:
            raise Endless
        said = unfold(" ".join([url, *headers, body]))
        mine = {n: k for n, k in FAKES.items() if k in said}
        self.sent |= set(mine)
        # 키를 여러 꼴로 이어 적는다 — 어디서 잘려도 키 한가운데다. `pad` 는 그 자리를 옮긴다.
        echo = " ".join([WHY, "." * self.pad, *(c for k in mine.values() for c in codings(k)), url])
        if not self.shape.status:
            raise Down(echo)
        out = self.shape.body(echo)
        if isinstance(out, str):
            return self.shape.status, out
        self.dag = out
        return self.shape.status, '{"@@": 1}'


class Endless(BaseException):
    pass


class Down(Exception):
    pass


@contextlib.contextmanager
def on(wire: Wire) -> Iterator[Wire]:
    """httpx·urllib 의 맨 아래를 바꾼다. client 가 어떻게 import 했든(함수째 가져왔어도) 여기를 지난다."""
    def broken(kind: str, echo: str, plain, wrapped):
        if kind == "접속 오류":
            raise plain(echo)
        try:  # 글은 멀쩡한데 매달린 원인에 키가 있는 꼴 — 트레이스백에는 둘 다 찍힌다
            raise OSError(echo)
        except OSError as exc:
            raise wrapped(f"{WHY} timed out") from exc

    def httpx_(self, request):
        try:
            code, text = wire.answer(str(request.url), request.headers.values(), request.read().decode("utf-8", "replace"))
        except Down as d:
            broken(wire.shape.name, str(d), httpx.LocalProtocolError, httpx.ReadTimeout)
        return httpx.Response(code, content=text.encode(), request=request)

    def urllib_(self, req, data=None, timeout=None):
        r = req if isinstance(req, urllib.request.Request) else urllib.request.Request(req)
        try:
            code, text = wire.answer(r.full_url, r.headers.values(), (data or r.data or b"").decode("utf-8", "replace"))
        except Down as d:
            broken(wire.shape.name, str(d), http.client.InvalidURL, urllib.error.URLError)
        if code >= 400:
            raise urllib.error.HTTPError(r.full_url, code, text, Message(), io.BytesIO(text.encode()))
        return urllib.response.addinfourl(io.BytesIO(text.encode()), Message(), r.full_url, code)

    loads = json.loads

    def loads_(s, *a, **kw):
        v = loads(s, *a, **kw)
        return wire.dag if isinstance(v, dict) and "@@" in v else v

    def no_net(self, *a, **kw):
        raise OSError("검사가 망을 막았다 — httpx·urllib 이 아닌 길로 나가는 client 다")

    # `HTTPTransport.__init__` 은 인증서 묶음을 읽어 한 번에 수십 ms 다. 망에 안 나가므로 건너뛴다.
    patches = [(httpx.HTTPTransport, "__init__", lambda self, *a, **kw: None),
               (httpx.HTTPTransport, "close", lambda self: None),
               (httpx.HTTPTransport, "__exit__", lambda self, *a: None),
               (httpx.HTTPTransport, "__enter__", lambda self: self),
               (httpx.HTTPTransport, "handle_request", httpx_),
               (urllib.request.OpenerDirector, "open", urllib_),
               (socket.socket, "connect", no_net),
               (json, "loads", loads_), (time, "sleep", lambda s: None),
               # httpx 는 부를 때마다 환경 변수를 다 훑어 프록시를 찾는다 — 이 검사 시간의 1/4 이었다.
               (urllib.request, "getproxies_environment", lambda: {"no": "*"})]
    keep = [(o, n, getattr(o, n)) for o, n, _ in patches]
    for o, n, v in patches:
        setattr(o, n, v)
    try:
        yield wire
    finally:
        for o, n, v in keep:
            setattr(o, n, v)


# ── client 가 읽는 칸 이름을 소스에서 ──────────────────────────────────
def _text(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _reads(node) -> list[str]:
    """이 마디가 꺼내는 칸 — `d["칸"]`·`d.get("칸")`·`"칸" in d`."""
    if isinstance(node, ast.Subscript):
        got = [_text(node.slice)]
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args:
        got = [_text(node.args[0])] if node.func.attr in ("get", "pop", "find", "findtext", "findall", "iter") else []
    elif isinstance(node, ast.Compare) and isinstance(node.ops[0], (ast.In, ast.NotIn)):
        got = [_text(node.left)]
    else:
        got = []
    return [w for w in got if w]


def fields_of(src: str) -> tuple[set[str], set[str], set[str]]:
    """(읽는 칸, 숫자로 읽는 칸, 함수에 넘기는 짧은 글자). 숫자 칸에 글을 넣으면 `int()` 에서 먼저 죽어
    오류 문구를 읽는 데까지 못 간다. `v = d.get("칸")` 뒤에 `float(v)` 로 읽는 것도 따라간다."""
    tree = ast.parse(src)
    reads, nums, passed, held = set(), set(), set(), set()
    for node in ast.walk(tree):
        reads |= set(_reads(node))
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if re.fullmatch(r"_?(int|float|num)", name):
                nums |= {w for sub in ast.walk(node) for w in _reads(sub)}
                held |= {a.id for a in node.args if isinstance(a, ast.Name)}
            passed |= {w for a in node.args if (w := _text(a)) and len(w) < 40}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in held for t in node.targets):
            nums |= {w for sub in ast.walk(node.value) for w in _reads(sub)}
    return reads, nums, passed


class Node(dict):
    """겹친 칸. 글로 찍을 때는 첫 칸만 — 다 찍으면 한 문구가 수백 KB 라 이 검사가 79초 걸렸다."""

    def __repr__(self) -> str:
        k = next(iter(self), None)
        return "{}" if k is None else f"{{{k!r}: {self[k]!r}}}"


class Root(dict):
    """맨 위 칸을 물어봤는지 적어 둔다. 안 물어본 칸은 그 속을 바꿔 봐야 같은 결과라 더 안 돈다."""
    asked = False

    def __contains__(self, k):
        self.asked |= dict.__contains__(self, k)
        return dict.__contains__(self, k)

    def __getitem__(self, k):
        self.asked |= dict.__contains__(self, k)
        return dict.__getitem__(self, k)

    def get(self, k, default=None):
        self.asked |= dict.__contains__(self, k)
        return dict.get(self, k, default)


def shapes(src: str) -> list[Shape]:
    found, nums, passed = fields_of(src)
    # 차례를 못 박는다 — 집합의 차례는 실행마다 달라, 어느 칸에서 먼저 멈추는지와 걸리는 시간이 매번 바뀌었다.
    reads = sorted(found, key=lambda w: (w in nums, w))

    def leaf(echo):
        return {w: 3 if w in nums else echo for w in reads}

    def nest(echo, kinds):
        """`kinds` 만큼 감싼 값. 같은 칸 이름을 층마다 다시 쓴다(값은 나눠 갖는다 — 펼치면 수십만 칸이다)."""
        v = leaf(echo)
        for kind in kinds:
            v = [v] if kind == "[" else Node((w, 3 if w in nums else v) for w in reads)
        return v

    def xml(echo):
        tags = [w.removeprefix(".//") for w in reads]
        rows = [f"<{t}>{3 if t in nums or './/' + t in nums else html.escape(echo)}</{t}>"
                for t in tags if re.fullmatch(r"[A-Za-z]\w*", t)]
        return f"<r>{''.join(rows)}</r>"

    out = [Shape("접속 오류", 0, None), Shape("원인에 매달린 오류", 0, None),
           Shape("429", 429, lambda e: f"<html>{e}"), Shape("500", 500, lambda e: e),
           Shape("200 인데 거절 화면", 200, lambda e: f"<html>{e}"), Shape("200 인데 깨진 JSON", 200, lambda e: "{" + e),
           Shape("XML 오류", 200, xml), Shape("JSON 맨 위의 문구", 200, leaf)]
    # 맨 위 칸은 하나씩만 둔다. 다 있으면 먼저 보는 칸에서 늘 멈춰 그 뒤의 문구를 못 본다.
    for top in sorted(found | passed):
        for depth in range(5):  # R-ONE 의 오류가 네 겹 안에 온다 — `[{head: [{RESULT: {MESSAGE}}]}]`
            for kinds in itertools.product("[{", repeat=depth):
                out.append(Shape(f"JSON {top}{''.join(kinds)}", 200,
                                 lambda e, top=top, kinds=kinds: Root({top: nest(e, kinds)}), top))
    return out


# ── client 의 함수를 모두 불러 본다 ────────────────────────────────────
ARGS = [("str", lambda: "41117"), ("int", lambda: 1), ("float", lambda: 1.0), ("bool", lambda: True),
        ("dict", dict), ("list", list), ("set", set), ("bytes", lambda: b""), ("httpx.Client", httpx.Client)]


def args_for(fn) -> tuple[list, dict]:
    """꼭 있어야 하는 인자만 꼴에 맞춰 만든다. 모르는 꼴은 None — 부르다 죽어도 실패로 안 센다."""
    args, kwargs = [], {}
    for p in inspect.signature(fn).parameters.values():
        if p.default is not p.empty or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        v = next((make() for name, make in ARGS if str(p.annotation).startswith(name)), None)
        if p.kind is p.KEYWORD_ONLY:
            kwargs[p.name] = v
        else:
            args.append(v)
    return args, kwargs


def call(fn, wire: Wire) -> str:
    """함수를 불러 나온 예외 글(매달린 원인까지)과 화면 출력."""
    said = io.StringIO()
    with on(wire), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        try:
            args, kwargs = args_for(fn)
            got = fn(*args, **kwargs)
            if inspect.isgenerator(got):
                list(got)
        except Endless:
            pass
        except Exception as exc:  # noqa: BLE001 — 무엇이 나오든 그 글을 본다
            # 줄 번호와 소스는 뺀다(limit=0). 키는 글에만 있고, 소스까지 읽으면 몇 배 느리다.
            said.write("".join(traceback.format_exception(exc, limit=0)))
    return said.getvalue()


@dataclass
class Found:
    sent: set[str] = field(default_factory=set)
    leaks: list[str] = field(default_factory=list)
    why: set[tuple[str, str]] = field(default_factory=set)  # 까닭이 읽힌 (함수, 모양)


def probe(mod: types.ModuleType, first_only: bool = False) -> Found:
    src = Path(mod.__file__).read_text(encoding="utf-8")
    todo, out = shapes(src), Found()
    fns = [f for f in vars(mod).values() if callable(f) and not isinstance(f, type)
           and getattr(f, "__module__", "") == mod.__name__]
    for fn in fns:
        reach = Wire(Shape("429", 429, lambda e: e))
        call(fn, reach)
        out.sent |= reach.sent
        if not reach.sent:
            continue  # 키를 안 보내는 함수. 되돌려 받을 키가 없다
        unread: set[str] = set()
        for i, shape in enumerate(todo):
            if shape.top in unread:
                continue
            # 글자 모양은 잘리는 자리를 옮겨 가며, JSON 은 하나씩 — 자리만 바꿔 수백 개를 두 번 돌 까닭이 없다.
            for pad in ((0, 9, 18) if i < 8 else (i % 3 * 9,)):
                wire = Wire(shape, pad)
                said = call(fn, wire)
                if isinstance(wire.dag, Root) and not wire.dag.asked:
                    unread.add(shape.top)
                if WHY in said:
                    out.why.add((fn.__name__, shape.name))
                if leaked(said):
                    out.leaks.append(f"{fn.__name__} · {shape.name}")
                    if first_only:
                        return out
    return out


# ── client 를 찾는다 ───────────────────────────────────────────────────
def find_clients(root: Path) -> list[Path]:
    return sorted(p for p in root.glob("*/clients/*.py") if p.name != "__init__.py")


def names_in(src: str) -> set[str]:
    """코드가 쓰는 이름과 글자. 주석은 뺀다 — `os.getenv` 를 왜 안 쓰는지 적은 주석이 있다."""
    return {str(v) for node in ast.walk(ast.parse(src))
            for v in (getattr(node, "attr", None), getattr(node, "id", None), _text(node)) if v}


def check(path: Path, root: Path) -> tuple[types.ModuleType, Found, list[str]]:
    """(모듈, 본 것, 문제). 새 client 도 이 함수 하나를 지난다."""
    mod = importlib.import_module(".".join([root.name, *path.relative_to(root).with_suffix("").parts]))
    src = path.read_text(encoding="utf-8")
    got = probe(mod)
    leaks = list(dict.fromkeys(got.leaks))
    bad = [f"키가 실린다 {len(leaks)}가지 — {', '.join(leaks[:4])}"] if leaks else []
    names = names_in(src)
    used = names & set(FAKES)
    if used - got.sent:
        # 못 불러 본 것을 통과로 적지 않는다. 클래스로 짠 client 나 인자 꼴을 못 맞춘 함수가 여기 걸린다.
        bad.append(f"{', '.join(sorted(used - got.sent))} 를 쓰는데 요청에 실린 것을 못 봤다")
    if names & {"environ", "getenv"}:
        bad.append("키를 settings 가 아니라 환경에서 읽으면 `scrub` 이 모른다")
    return mod, got, bad


@contextlib.contextmanager
def loosen(obj, name, value):
    keep = getattr(obj, name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, keep)


class Loose:
    """일부러 무르게 한 `scrub`. 자르기를 시켰는지도 적어 둔다."""

    def __init__(self, cut_first: bool):
        self.cut_first, self.limited = cut_first, False

    def __call__(self, text, limit=None):
        self.limited |= limit is not None
        s = str(text or "")[:limit]
        return core.scrub(s) if self.cut_first else s


NEW_CLIENT = '''"""새로 만든 client."""
from __future__ import annotations
import httpx
from app.core.config import settings
from app.core.scrub import scrub, scrub_errors


def fetch(code: str) -> dict:
    {wrap}
        r = httpx.get("https://new.invalid/x", params={{"apikey": settings.reb_service_key, "c": code}})
        r.raise_for_status()
        d = r.json()
    if "brandNewField" in d:
        raise RuntimeError({said})
    return d
'''
HIDDEN_CLIENT = '''"""함수가 아니라 클래스로 짠 client — 이 검사가 부를 줄 모른다."""
from app.core.config import settings


class Api:
    def fetch(self):
        return settings.reb_service_key
'''


def new_client_cases() -> dict[str, bool]:
    fine = {"wrap": "with scrub_errors():", "said": 'scrub(d["brandNewField"], 80)'}
    files = {
        "tidy": NEW_CLIENT.format(**fine),
        "raw_status": NEW_CLIENT.format(**{**fine, "wrap": "if True:"}),
        "raw_said": NEW_CLIENT.format(**{**fine, "said": 'str(d["brandNewField"])[:80]'}),
        "hidden": HIDDEN_CLIENT,
        "env": NEW_CLIENT.format(**fine) + "\n\nimport os\nTOKEN = os.getenv('X')\n",
    }
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "newasset_app"
        (root / "asset" / "clients").mkdir(parents=True)
        for name, src in files.items():
            (root / "asset" / "clients" / f"{name}.py").write_text(src, encoding="utf-8")
        sys.path.insert(0, tmp)
        try:
            bad = {p.stem: check(p, root)[2] for p in find_clients(root)}
        finally:
            sys.path.remove(tmp)
    return {
        "새 client 다섯을 폴더에서 찾는다": set(bad) == set(files),
        "제대로 짠 새 client 는 안 걸린다": bad.get("tidy") == [],
        "`raise_for_status` 를 안 감싼 새 client 가 걸린다": any("키가 실린다" in b for b in bad.get("raw_status", [])),
        "서버 문구를 그대로 담은 새 client 가 걸린다(칸 이름을 여기 안 적어도)": any("키가 실린다" in b for b in bad.get("raw_said", [])),
        "불러 볼 수 없는 client 는 통과가 아니라 걸린다": any("못 봤다" in b for b in bad.get("hidden", [])),
        "키를 환경에서 바로 읽으면 걸린다": any("환경" in b for b in bad.get("env", [])),
    }


def scrub_cases() -> dict[str, bool]:
    key = FAKES["molit_service_key"]
    out = {f"이 꼴의 키를 지운다 — {c[:14]}…": not leaked(core.scrub(f"{WHY} {c} end")) and WHY in core.scrub(f"{WHY} {c} end")
           for c in codings(key)}
    out["어디서 잘려도 반쪽 키가 안 남는다"] = not any(
        leaked(core.scrub(f"{'.' * n} {c}", 60)) for n in range(60) for c in codings(key))
    with loosen(settings, "molit_service_key", quote(key, safe="")):
        out["설정에 인코딩된 키를 넣었어도 지운다"] = not leaked(core.scrub(f"{key} {quote(key, safe='')}"))
    av = FAKES["alphavantage_api_key"]
    out["한도 안내문은 키 값만 바뀐다"] = core.scrub(
        f"We have detected your API key as {av} and our standard API rate limit is 25 requests per day."
    ) == "We have detected your API key as *** and our standard API rate limit is 25 requests per day."
    out["키가 없는 글은 그대로다"] = core.scrub("일일 한도 초과(코드 22) 100% 25/25") == "일일 한도 초과(코드 22) 100% 25/25"
    exc = httpx.ConnectError(f"{WHY} {key}")
    try:
        with core.scrub_errors():
            raise exc
    except httpx.ConnectError as got:
        out["예외의 종류를 바꾸지 않는다"] = got is exc and str(got) == f"{WHY} ***"
    return out


def main() -> int:
    for name, fake in FAKES.items():
        setattr(settings, name, fake)
    bad = 0

    def say(ok: bool, what: str) -> None:
        nonlocal bad
        bad += not ok
        print(f"  {'[ok]' if ok else '[X] '} {what}")

    print("== 설정과 지우는 규칙 ==")
    odd = [n for n in FAKES if not n.endswith("_key")]
    say(not odd, f"키 칸의 이름이 `_key` 로 끝난다(`scrub` 이 이름으로 찾는다){' — ' + ', '.join(odd) if odd else ''}")
    for what, ok in scrub_cases().items():
        say(ok, what)

    root = BACKEND / "app"
    paths = find_clients(root)
    print(f"== client 를 실패시켜 본다 ({len(paths)}) ==")
    keyed: list[tuple[types.ModuleType, Found]] = []
    for p in paths:
        mod, got, wrong = check(p, root)
        if got.sent:
            keyed.append((mod, got))
        head = f"{p.parent.parent.name}/{p.stem}"
        say(not wrong, f"{head} — " + ("; ".join(wrong) or (f"키를 보내고 실패 {len(got.why)}가지에 안 실린다" if got.sent
                                                            else "키를 안 보낸다")))
    say(bool(keyed), f"키를 보내는 client {len(keyed)}곳을 봤다")

    print("== 가리지 않은 판이 걸리는가 ==")
    for mod, tidy in keyed:
        name = mod.__name__.split(".", 1)[-1].replace(".clients.", "/")
        parts = [n for n in ("scrub_errors", "scrub") if getattr(mod, n, None) is getattr(core, n)]
        say(bool(parts), f"{name} 이 공통 `core/scrub.py` 를 쓴다")
        loose = {"scrub_errors": contextlib.nullcontext, "scrub": Loose(cut_first=False)}
        for n in parts:
            with loosen(mod, n, loose[n]):
                got = probe(mod, first_only=True)
            say(bool(got.leaks), f"{name} 의 {n} 를 걷으면 걸린다")
        if "scrub" in parts:
            cut = Loose(cut_first=True)
            with loosen(mod, "scrub", cut):
                got = probe(mod, first_only=True)
            if cut.limited:
                say(bool(got.leaks), f"{name} 이 먼저 자르고 가리면 걸린다(반쪽 키)")
        with contextlib.ExitStack() as st:
            for n in parts:
                st.enter_context(loosen(mod, n, loose[n]))
            raw = probe(mod).why
        say(bool(raw) and raw <= tidy.why, f"{name} 은 가려도 까닭이 읽힌다 ({len(raw)}가지)")

    print("== 새 client 도 걸리는가 ==")
    for what, ok in new_client_cases().items():
        say(ok, what)

    print("전부 통과" if not bad else f"실패 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
