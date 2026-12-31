"""넣어 둔 검사들이 **실제로 걸리는지** 시험한다.

사용법:
    python -m scripts.verify_guard

## 왜 이 시험이 따로 있나

검사를 넣어 놓고 **안 걸리면 없는 것과 같다.** 실제로 한 번 그랬다.

`verify_absorb` 에 더미 회귀 실패를 잡는 가드를 넣으면서 `try/except` 로 감쌌는데,
정작 겪은 실패(LAPACK `init_gesdd failed init`)는 **예외를 던지지 않았다.**
statsmodels 가 pinv 결과로 그냥 진행했고, 계수는 0 과 NaN 이 섞인 채 돌아왔고,
스크립트는 종료 코드 0 으로 끝나며 비교 네 개를 전부 FAIL 로 찍었다. 메모리 부족이
정확성 실패와 똑같이 보였고, 가드는 한 번도 걸리지 않았다.

이 저장소의 다른 검사들도 사정이 비슷하다. 적재가 매번 깨끗하게 끝나니 **좌표 범위
검사·0건 검사·페이징 상한 검사가 걸리는 것을 한 번도 본 적이 없다.** 그것들이 실제로
동작하는지는 짐작이지 측정이 아니었다.

그래서 실패 모양을 직접 만들어 넣어 본다. 걸려야 할 때 걸리고, **걸리지 말아야 할 때
안 걸리는지**도 같이 본다 — 후자가 없으면 '전부 걸리게' 만들어 놓고 통과했다고 할 수
있다.
"""

from __future__ import annotations

NEEDS_DB = False  # 실패 모양을 메모리에서 만든다 — checkup --no-db(CI)가 이것으로 거른다

import contextlib
import datetime as dt
import http.client
import io
import re
import subprocess
import sys
from types import SimpleNamespace
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402

from app.realestate.clients import sdsc  # noqa: E402
from app.realestate.services import hedonic  # noqa: E402

# 페이징 경우는 가짜 클라이언트를 쓰지만 stores_in_radius 가 그보다 먼저 키를 본다.
# 키가 없으면(backend/.env 가 없는 워크트리) 그 자리에서 SdscError 가 나서 '걸리지
# 말아야 할' 둘이 실패로 찍히고, '총건수에 못 미침' 은 **엉뚱한 이유로 통과**한다 —
# 페이징 검사가 아니라 키 검사가 걸린 것이다. 2026-10-18 checkup 에서 그렇게 보였다.
# 네트워크는 타지 않으므로 아무 값이나 채운다. 진짜 키가 있으면 건드리지 않는다.
if not sdsc.settings.molit_service_key:
    sdsc.settings.molit_service_key = "verify-guard-dummy"

import checkup  # noqa: E402
import ingest_amenity  # noqa: E402
import probe_site  # noqa: E402
import verify_absorb as V  # noqa: E402


class Case:
    __slots__ = ("name", "fn", "should_raise", "exc")

    def __init__(self, name, fn, should_raise, exc=Exception):
        self.name = name
        self.fn = fn
        self.should_raise = should_raise
        self.exc = exc


def run_group(title: str, cases: list[Case]) -> bool:
    print(f"\n== {title} ==")
    print(f"  {'경우':<34}{'걸려야':>7}{'걸림':>6}  판정")
    ok = True
    for c in cases:
        msg = ""
        try:
            c.fn()
            raised = False
        except c.exc as exc:  # noqa: BLE001
            raised = True
            msg = str(exc).replace("\n", " ")[:62]
        except Exception as exc:  # noqa: BLE001
            raised = True
            msg = f"[다른 예외 {type(exc).__name__}] {exc}"[:62]
        good = raised == c.should_raise
        ok &= good
        print(f"  {c.name:<34}{'O' if c.should_raise else 'X':>7}"
              f"{'O' if raised else 'X':>6}  {'통과' if good else '실패'}")
        if raised and good:
            print(f"      → {msg}...")
    return ok


# ──────────────────────────────────────────────────────────
# 1. verify_absorb — 더미 회귀가 실제로 풀렸는지
# ──────────────────────────────────────────────────────────
SHAPE = (116919, 2055)


def absorb_cases() -> list[Case]:
    def c(params, rss_d, rss_a):
        return lambda: V.check_dummy_fit(np.array(params, dtype=float),
                                         rss_d, rss_a, SHAPE)

    return [
        Case("정상", c([1.0, -2.0, 0.5], 100.0, 100.0), False, V.DummyPathFailed),
        Case("부동소수 오차만큼 다름", c([1.0, -2.0], 100.0000001, 100.0),
             False, V.DummyPathFailed),
        Case("허용 오차 안(0.5%)", c([1.0, -2.0], 100.5, 100.0),
             False, V.DummyPathFailed),
        Case("NaN 섞임", c([1.0, np.nan, 0.5], 100.0, 100.0), True, V.DummyPathFailed),
        Case("inf 섞임", c([1.0, np.inf], 100.0, 100.0), True, V.DummyPathFailed),
        Case("계수가 0 으로 뭉개짐(RSS 악화)", c([0.0, 0.0], 180.0, 100.0),
             True, V.DummyPathFailed),
        Case("조금 악화(2%)", c([1.0, -2.0], 102.0, 100.0), True, V.DummyPathFailed),
    ]


# ──────────────────────────────────────────────────────────
# 2. 소상공인 API — 인증·한도·페이징
# ──────────────────────────────────────────────────────────
class _Resp:
    """httpx.Response 흉내. 본문과 JSON 만 있으면 된다."""

    def __init__(self, payload: dict | None, text: str | None = None):
        import json as _json
        self._payload = payload
        self.text = text if text is not None else _json.dumps(payload or {})
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _Client:
    """반경 조회 응답을 흉내내는 가짜 클라이언트.

    `total` 과 실제로 돌려줄 `pages` 를 따로 줘서, **총건수에 못 미치는** 상황을
    만들 수 있다. 그게 조용히 적게 세어지는 실패 모양이다.
    """

    def __init__(self, total: int, pages: list[list[dict]]):
        self.total = total
        self.pages = pages
        self.calls = 0

    def get(self, url, params=None, **kw):
        i = int((params or {}).get("pageNo", 1)) - 1
        items = self.pages[i] if i < len(self.pages) else []
        return _Resp({"body": {"totalCount": self.total, "items": items}})


def sdsc_cases() -> list[Case]:
    item = {"lon": 127.0, "lat": 37.2, "indsLclsNm": "음식",
            "indsMclsNm": "주점", "indsSclsNm": "요리 주점"}

    def auth(text):
        return lambda: sdsc._check_auth(text)

    def radius(total, pages):
        return lambda: sdsc.stores_in_radius(
            127.0, 37.2, 500, client=_Client(total, pages)
        )

    return [
        Case("정상 응답", auth('{"body":{"items":[]}}'), False, sdsc.SdscError),
        Case("활용신청 안 됨", auth('{"errMsg":"SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}'),
             True, sdsc.SdscError),
        Case("일일 한도 초과",
             auth('{"errMsg":"LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR"}'),
             True, sdsc.SdscError),
        Case("페이징 — 한 장에 다 옴", radius(2, [[item, item]]), False, sdsc.SdscError),
        Case("페이징 — 두 장에 나눠 옴", radius(3, [[item, item], [item]]),
             False, sdsc.SdscError),
        Case("페이징 — 총건수에 못 미침", radius(2000, [[item] * 3]),
             True, sdsc.SdscError),
    ]


# ──────────────────────────────────────────────────────────
# 3. 입지 적재 — 좌표 범위
# ──────────────────────────────────────────────────────────
def coord_cases() -> list[Case]:
    class OutOfRange(RuntimeError):
        pass

    def chk(lng, lat):
        def f():
            if ingest_amenity.out_of_range(lng, lat):
                raise OutOfRange(f"({lng}, {lat}) 가 경기 남부 밖")
        return f

    return [
        Case("수원 영통 (정상)", chk(127.0714, 37.2497), False, OutOfRange),
        Case("과천 (정상)", chk(126.9890, 37.4260), False, OutOfRange),
        Case("경도/위도 뒤바뀜", chk(37.2497, 127.0714), True, OutOfRange),
        Case("서울 강북 (범위 밖)", chk(127.0, 37.9), True, OutOfRange),
        Case("0, 0", chk(0.0, 0.0), True, OutOfRange),
    ]


# ──────────────────────────────────────────────────────────
# 4. 요인 유의성 — '검출 안 됨' 경로
# ──────────────────────────────────────────────────────────
def joint_cases() -> list[Case]:
    class NotDetected(RuntimeError):
        pass

    def chk(p):
        def f():
            d = hedonic._joint_fields(p)
            if d.get("significant") is False:
                raise NotDetected(d["joint_note"])
            if d.get("significant") is None and p is not None:
                raise AssertionError("p 를 줬는데 판정이 없습니다")
        return f

    return [
        Case("p=0.0 (뚜렷)", chk(0.0), False, NotDetected),
        Case("p=0.0138 (유흥주점 수준)", chk(0.0138), False, NotDetected),
        Case("p=0.049 (경계 안)", chk(0.049), False, NotDetected),
        Case("p=0.051 (경계 밖)", chk(0.051), True, NotDetected),
        Case("p=0.9 (전혀 아님)", chk(0.9), True, NotDetected),
    ]


# ──────────────────────────────────────────────────────────
# 5. 적재 중단 조건 — 더 돌려도 소용없는 오류인가
# ──────────────────────────────────────────────────────────
def fatal_cases() -> list[Case]:
    """`is_fatal` 은 **메시지 문자열로 가린다.** 클라이언트 쪽 문구를 고치면 이
    판정이 조용히 틀어져, 한도를 넘긴 뒤에도 2,469곳을 끝까지 때리게 된다.
    그래서 가짜 문구가 아니라 **sdsc 가 실제로 던지는 예외**로 시험한다.
    """
    class ShouldStop(RuntimeError):
        pass

    def chk(make_exc):
        def f():
            try:
                make_exc()
            except Exception as exc:  # noqa: BLE001
                if ingest_amenity.is_fatal(exc):
                    raise ShouldStop(str(exc)) from None
        return f

    def auth(text):
        return lambda: sdsc._check_auth(text)

    return [
        Case("활용신청 안 됨 → 멈춰야",
             chk(auth('{"errMsg":"SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}')),
             True, ShouldStop),
        Case("일일 한도 초과 → 멈춰야",
             chk(auth('{"errMsg":"LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR"}')),
             True, ShouldStop),
        Case("페이징 미달 → 계속해야",
             chk(lambda: sdsc.stores_in_radius(
                 127.0, 37.2, 500,
                 client=_Client(2000, [[{"lon": 127.0, "lat": 37.2}]]))),
             False, ShouldStop),
        Case("일시적 호출 실패 → 계속해야",
             chk(lambda: (_ for _ in ()).throw(
                 sdsc.SdscError("호출 실패(page 1): ReadTimeout "))),
             False, ShouldStop),
    ]


def closing_cases() -> list[Case]:
    """검진이 **안 돌린 것을 말하나.** `--fast` 가 싱크 검사를 빼고 '이상 없음' 으로 끝나,
    그 말을 믿고 푸시한 PR 넷이 CI 에서 실패했다(checkup.Report.closing).
    """
    class Told(RuntimeError):
        pass

    def told(skipped=(), partial=(), rows=()):
        def f():
            rep = checkup.Report()
            rep.skipped += skipped
            rep.partial += partial
            rep.rows += rows
            last = rep.closing()
            if not last or "\n" in last:
                raise AssertionError("한 줄이 아니다 — 마지막 줄만 읽으면 놓친다")
            # 이름까지 말해야 말한 것이다. 멀쩡하다는 말로 시작해도 안 된다.
            if all(n in last for n in (*skipped, *partial)) and not last.startswith("이상 없음"):
                raise Told(last)
        return f

    def left_out(name, slow, db, fast, no_db):
        def f():
            if checkup.suite_args(name, slow, db, fast, no_db) is None:
                raise Told(f"{name} 안 돌림")
        return f

    def run_with(outputs, want_skipped, want_partial, **kw):
        """run_suites 를 가짜 검사로 돌려 목록이 맞게 차나. 위의 것들은 목록을 손으로 채우므로,
        채우는 줄이 지워져도 모른다. 출력은 삼킨다 — '건너뜀' 이 새면 검진이 이 시험을 '일부' 로 센다.
        """
        def f():
            rep = checkup.Report()
            keep = checkup.suites, checkup.needs_db, checkup.subprocess
            checkup.suites = lambda: [(f"scripts.{n}", n, slow) for n, (slow, _, _) in outputs.items()]
            checkup.needs_db = lambda n: outputs[n][1]
            checkup.subprocess = SimpleNamespace(run=lambda cmd, **_: SimpleNamespace(
                returncode=0, stderr=b"", stdout=outputs[cmd[2].split(".")[-1]][2].encode("utf-8")))
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    checkup.run_suites(rep, **kw)
            finally:
                checkup.suites, checkup.needs_db, checkup.subprocess = keep
            if (rep.skipped, [p.split("(")[0] for p in rep.partial]) != (want_skipped, want_partial):
                raise Told(f"안 돌림 {rep.skipped} · 일부 {rep.partial}")
            if "verify_sync" in want_partial and "응답 키" not in rep.closing():
                raise Told(f"무엇이 빠졌는지 안 말함: {rep.closing()}")
        return f

    # {이름: (느린가, DB 가 필요한가, 출력)}
    fake = {"verify_sync": (True, False, "싱크 어긋남 없음"),
            "verify_name_match": (True, True, "통과"),
            "verify_charts": (False, False, "2~4. node 가 없어 건너뜀"),
            "verify_spline": (False, False, "전부 통과"),
            "verify_tenure": (False, True, "전부 통과")}

    def says_partial(text):
        def f():
            if checkup.LEFT_OUT.search(text):
                raise Told("일부")
        return f

    return [
        Case("통째로 뺀 검사가 있으면 → 이름을 말해야", told(skipped=["verify_absorb"]), True, Told),
        Case("일부만 돌았으면 → 이름을 말해야", told(partial=["verify_sync"]), True, Told),
        Case("실패가 있어도 → 뺀 것을 말해야",
             told(skipped=["verify_absorb"], rows=[("X", "정합성", "실패")]), True, Told),
        Case("다 돌았으면 → '이상 없음' 그대로", told(), False, Told),
        Case("--fast 의 싱크 검사 → 돌아야", left_out("verify_sync", True, False, True, False),
             False, Told),
        Case("--fast 의 전수 대조 → 빠진다", left_out("verify_name_match", True, True, True, False),
             True, Told),
        Case("--no-db 의 DB 검사 → 빠진다", left_out("verify_tenure", False, True, False, True),
             True, Told),
        Case("전체 검진 → 안 빠진다", left_out("verify_name_match", True, True, False, False),
             False, Told),
        # 이름에 그 말을 그대로 적으면 이 시험의 출력이 걸려 검진이 verify_guard 를 '일부' 로 센다(겪었다).
        # 두 모양은 따로 넣는다 — 한 줄에 다 있으면 정규식의 어느 한쪽이 지워져도 통과한다.
        Case("검사가 [--] 줄만 찍으면 → 일부", says_partial("1. 통과\n  [--] 재무가 아직 적재되지 않았다"),
             True, Told),
        Case("검사가 말로만 적으면 → 일부", says_partial("2~4. node 가 없어 건너뜀(CI 백엔드 칸)"),
             True, Told),
        Case("--fast 로 돌리면 목록이 맞게 차나",
             run_with(fake, ["verify_name_match"], ["verify_sync", "verify_charts"], fast=True), False, Told),
        Case("--no-db 로 돌리면 목록이 맞게 차나",
             run_with(fake, ["verify_name_match", "verify_tenure"], ["verify_charts"], fast=False, no_db=True),
             False, Told),
        Case("그런 줄이 없으면 → 전부", says_partial("1. 통과\n전부 통과 — 12개"), False, Told),
    ]


def site_cases() -> list[Case]:
    """공개 사이트가 묵은 것을 잡나 — 실제로 겪은 세 모양과, 멀쩡한 하루."""
    class Stale(RuntimeError):
        pass

    now = dt.datetime(2026, 12, 31, 0, 17, tzinfo=dt.timezone.utc)

    def ago(h):
        return now - dt.timedelta(hours=h)

    def chk(meta, waiting):
        def f():
            bad = probe_site.judge(meta, waiting, now)
            if bad:
                raise Stale(" / ".join(bad))
        return f

    def meta(h):
        return {"generated_at": ago(h).isoformat(), "git_head": "113f9086"}

    def unknown(head):
        def f():
            if probe_site.waiting_since(head, "HEAD") is None:
                raise Stale(f"{head!r} 는 main 에 없다")
        return f

    def fetch(*steps):
        """urlopen 을 바꿔 끼운다 — 단계마다 오류를 던지거나 본문을 준다."""
        class Body(io.BytesIO):
            def read(self, *a):
                if isinstance(self.fail, Exception):
                    raise self.fail
                return super().read(*a)

        def f():
            left = list(steps)

            def urlopen(req, timeout):
                s = left.pop(0)
                if isinstance(s, http.client.RemoteDisconnected):
                    raise s
                b = Body(b"" if isinstance(s, Exception) else s)
                b.fail = s
                return b
            keep = probe_site.urllib.request.urlopen
            probe_site.urllib.request.urlopen = urlopen
            try:
                got = probe_site.fetch_meta(tries=3, pause=0)
            except probe_site.FETCH_ERRORS as exc:
                raise Stale(f"{type(exc).__name__} — {len(steps) - len(left)}번 해 봄") from exc
            finally:
                probe_site.urllib.request.urlopen = keep
            if got != {"git_head": "113f9086"} or left:
                raise AssertionError(f"엉뚱한 값 {got} · 남은 단계 {len(left)}")
        return f

    def bare():
        """site.yml 에 적힌 그대로, 라이브러리 없이(-S) 불러 본다. 네트워크는 안 탄다 — 이름을 바꿔
        부르므로 main() 앞에서 멈춘다. '표준 라이브러리만 쓴다' 고 적어 놓고 첫 실행이
        `scripts/__init__.py` 의 라이브러리 검사에 걸려 실패했다(2026-12-31).
        """
        yml = (probe_site.ROOT / ".github/workflows/site.yml").read_text(encoding="utf-8")
        cmd = re.search(r"^\s*run: python (.+)$", yml, re.M).group(1).split()
        load = ("import runpy, sys; a = sys.argv[1:]; "
                "runpy.run_module(a[1], run_name='x') if a[0] == '-m' else runpy.run_path(a[0], run_name='x')")
        p = subprocess.run([sys.executable, "-S", "-c", load, *cmd], cwd=probe_site.ROOT / "backend",
                           capture_output=True)
        if p.returncode:
            raise Stale(" ".join(p.stderr.decode("utf-8", "replace").split())[:80])

    ok = b'{"git_head": "113f9086"}'
    gone = http.client.RemoteDisconnected("closed")
    cut = http.client.IncompleteRead(b"{")

    return [
        Case("Actions 처럼 라이브러리 없이 → 불러져야", bare, False, Stale),
        Case("한 번 끊기고 그다음 받음 → 안 울려야", fetch(gone, ok), False, Stale),
        Case("받다가 끊기고 그다음 받음 → 안 울려야", fetch(cut, ok), False, Stale),
        Case("세 번 다 못 받음", fetch(gone, cut, b"<html>"), True, Stale),
        Case("컴퓨터가 꺼져 스냅샷이 묵음", chk(meta(44), []), True, Stale),
        Case("main 이 들어갔는데 미룸이 길어짐", chk(meta(20), [ago(2), ago(19)]), True, Stale),
        Case("만들다 만 브랜치가 올라감", chk(meta(1), None), True, Stale),
        Case("generated_at 이 없음", chk({"git_head": "113f9086"}, []), True, Stale),
        Case("시간대 없는 generated_at", chk({"generated_at": "2026-12-31T06:33:00"}, []), True, Stale),
        Case("아침에 올린 평소 → 안 울려야", chk(meta(3), []), False, Stale),
        Case("하루 빠져 26시간 규칙이 메우는 중 → 안 울려야", chk(meta(27), []), False, Stale),
        Case("방금 머지해 아직 안 나감 → 안 울려야", chk(meta(3), [ago(1)]), False, Stale),
        # git 이 받아 주는 이름이어야 시험이 된다. 처음에는 '--upload-pack=x' 를 넣었는데, 확인을
        # 빼도 git 이 거절해 통과했다. 'HEAD' 는 확인이 없으면 '밀린 것 0건' 이 된다.
        Case("해시가 아닌 git_head(HEAD) → 모르는 소스", unknown("HEAD"), True, Stale),
        Case("git_head 가 비어 있음", unknown(None), True, Stale),
    ]


def main() -> int:
    groups = [
        ("verify_absorb — 더미 풀이가 실제로 풀렸나", absorb_cases()),
        ("소상공인 API — 인증·한도·페이징", sdsc_cases()),
        ("입지 적재 — 좌표 범위", coord_cases()),
        ("입지 적재 — 멈출 오류와 넘길 오류", fatal_cases()),
        ("요인 유의성 — '검출 안 됨' 경로", joint_cases()),
        ("검진 — 안 돌린 것을 말하나", closing_cases()),
        ("공개 사이트 — 묵은 것을 잡나", site_cases()),
    ]
    ok = True
    for title, cases in groups:
        ok &= run_group(title, cases)

    n = sum(len(c) for _, c in groups)
    print(f"\n{'전부 통과' if ok else '실패한 경우가 있습니다'} — {n}개 경우")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
