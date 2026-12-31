"""국토교통부 건축HUB — 건축물대장 표제부.

멸실이 시군구로 공표되지 않아서 쓴다. 공표 통계(R-ONE·KOSIS·통계누리)는 셋 다
시도 단위다. 그래서 **우리가 직접 전수를 떠서 해마다 비교한다** — 지난번에 있었는데
이번에 없는 건축물이 그 사이 멸실된 것이다.

## 이 API 는 **조용히 0 을 돌려준다**

가장 중요한 성질이다. 간헐적으로 `totalCount: 0` 을 `resultCode: "00"`(NORMAL
SERVICE)과 함께 보낸다. 오류가 아니라 **정상 응답 모양의 빈 결과**다.

실제로 겪었다. 법정동 439개를 두 번 세었더니 265,799동과 295,324동이 나왔다 —
**10% 차이**다. 수원 권선구 세류동은 5,565동인데 어떤 호출에서는 0 이었고, 화성
동탄구 능동(938동)은 한 번에 통째로 0 으로 와서 '건축물이 없는 구' 로 보였다.

K-apt 에서 겪은 것과 같은 모양이다(일시 오류에 재시도가 없어 시군구 6곳이 통째로
빠졌다). 그래서 여기서는 **0 을 성공으로 받지 않는다.**

- 0 이 오면 쉬었다가 다시 묻는다(기본 4번)
- 그래도 0 이면 **빈 결과가 아니라 실패**로 돌려준다. 부르는 쪽이 판단한다
- 호출 사이에 간격을 둔다. 몰아치면 0 이 늘어난다(재서 확인했다)

## 한도

응답 헤더에 `x-ratelimit-limit: 10000`, `x-ratelimit-remaining` 이 온다. 전수 한 번이
약 2,700~3,000콜이라 하루 한 번은 넉넉하다. 남은 수를 읽어 두면 중간에 끊길지
미리 알 수 있다.

## 조회 단위

(시군구코드 5자리 + 법정동코드 5자리)다. 법정동 목록은 행정표준코드관리시스템에서
받아 `backend/data/manual/bjdong_*.tsv` 에 둔다 — API 가 목록을 주지 않는다.
우리 17개 구에 439개(동 198 + 리 241)가 있다.

## 한 필지만 묻기 — 단지의 총괄표제부

지번(`bun`·`ji`)을 주면 그 필지의 대장만 온다. 단지 하나의 세대수·용적률·대지면적은
총괄표제부에 있고, **한 동짜리 단지는 총괄표제부가 없어** 표제부로 대신한다(`fetch_lot`).
여기서는 0 이 정상일 수 있다 — 그래서 총괄·표제부를 번갈아 여러 번 묻고, 끝까지
비었으면 '없음' 으로 돌려주되 **접속 오류는 0 과 섞지 않고 올린다.** 처음 받을 때 접속
오류를 빈 결과로 적었다가 용인 세 구 351곳이 통째로 '대장 없음' 이 됐다.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from urllib.parse import unquote

import httpx

from ...core.config import settings

BASE = "http://apis.data.go.kr/1613000/BldRgstHubService"

# 한 번에 받는 행. **상한이 100 이다** — 500·1000 을 줘도 100행만 온다(재서 확인).
PAGE = 100

# 0 이 왔을 때 다시 묻는 횟수와 간격. 간격 없이 재시도하면 또 0 이 온다.
ZERO_RETRY = 4
ZERO_WAIT = 0.6

# 호출 사이 간격. 몰아치면 0 이 늘어난다 — 439콜을 24초에 끝냈을 때 뒤쪽이
# 통째로 0 이었다.
PACE = 0.15


class BldError(RuntimeError):
    pass


class LotError(BldError):
    """그 필지의 응답만 앞뒤가 안 맞는다(총 건수와 줄 수가 다름, 같은 대장이 두 번).

    접속 오류와 가른다. 접속 오류는 다음 필지도 안 되니 멈춰야 하지만, 이쪽은 다시 물어도 같을 수
    있어 거기서 멈추면 매 실행이 같은 단지 앞에서 끝난다.
    """


@dataclass(frozen=True)
class Building:
    pk: str            # mgmBldrgstPk — 관리건축물대장 PK. 스냅샷 비교의 키다.
    sigungu_cd: str
    bjdong_cd: str
    plat_plc: str      # 지번 주소
    bld_nm: str
    main_purps: str    # 주용도명(공동주택·단독주택·제1종근린생활시설 …)
    hhld_cnt: int      # 세대수
    tot_area: float
    use_apr_day: str   # 사용승인일 YYYYMMDD


# 총괄표제부·표제부에서 남기는 칸. 대장 한 줄에는 80칸쯤이 오는데 쓰는 것은 이만큼이다.
LOT_KEEP = ("mgmBldrgstPk", "platPlc", "bldNm", "dongNm", "mainPurpsCdNm", "mainAtchGbCdNm",
            "platArea", "archArea", "bcRat", "totArea", "vlRatEstmTotArea", "vlRat",
            "hhldCnt", "grndFlrCnt", "useAprDay")

# 표제부가 한 줄인 필지에서 총괄표제부를 묻는 횟수. 대부분 정말 없어서 `ZERO_RETRY` 만큼
# 물으면 한 동짜리 650곳에 2,000콜이 더 든다.
SINGLE_RETRY = 2

# 접속 오류에 다시 묻는 횟수와 간격. 0 과 달리 이쪽은 끝까지 안 되면 올린다.
NET_RETRY = 3
NET_WAIT = 1.5


def available() -> bool:
    return bool((settings.molit_service_key or "").strip())


def _said(text) -> str:
    """서버가 한 말의 앞부분. 오류 글에 싣기 전에 **요청 주소와 키를 지운다.**

    게이트웨이의 거절 화면은 요청 주소를 그대로 되돌리기도 하고, 주소에 키가 있다. 자르기 전에
    지운다 — 먼저 자르면 키가 반만 남아 못 알아본다. 키의 특수문자를 어떤 꼴로 바꿔 되돌릴지
    모르므로(%2B·%2b·두 번 바꾼 %252B) 더 안 풀릴 때까지 푼 뒤 지운다.
    """
    s = str(text or "")
    for _ in range(4):
        s, before = unquote(s), s
        if s == before:
            break
    key = unquote((settings.molit_service_key or "").strip())
    for k in {key, key.replace("+", " ")} - {""}:
        s = s.replace(k, "***")
    return re.sub(r"(?i)https?://\S+|serviceKey=\S+", "<주소>", s)[:120]


def _get(op: str, params: dict) -> tuple[dict, str | None]:
    """(body, 남은 호출수). **정상 응답의 모양이 아니면 올린다.**

    상태 코드와 `response.header` 를 본다. 안 볼 때는 한도 초과(429)나 게이트웨이 오류가 header
    없는 JSON 으로 오면 `totalCount` 가 0 으로 읽혔다 — 오류가 '대장 없음' 이 된다.
    `raise_for_status()` 는 쓰지 않는다. 그 예외 글에 요청 주소가 들어가고 주소에 키가 있다.
    """
    q = {"serviceKey": settings.molit_service_key, "_type": "json", **params}
    r = httpx.get(f"{BASE}/{op}", params=q, timeout=60.0)
    if r.status_code >= 400:
        raise BldError(f"{op}: HTTP {r.status_code}")
    if not r.text.lstrip().startswith("{"):
        raise BldError(f"{op}: JSON 이 아닙니다 — {_said(r.text)}")
    try:
        data = r.json()
    except ValueError:
        raise BldError(f"{op}: JSON 이 잘렸습니다 — {len(r.text)}자") from None
    resp = data.get("response")
    head = resp.get("header") if isinstance(resp, dict) else None
    if not isinstance(head, dict) or head.get("resultCode") not in ("00", "0"):
        code, msg = (head.get("resultCode"), head.get("resultMsg")) if isinstance(head, dict) else ("header 없음", "")
        raise BldError(f"{op}: {code} {_said(msg)}".rstrip())
    # 정말 0건인 응답에도 `totalCount: 0` 이 있다. 그 칸이 없으면 0건이 아니라 반쪽 응답이다.
    body = resp.get("body")
    if not isinstance(body, dict) or "totalCount" not in body:
        raise BldError(f"{op}: 응답에 totalCount 가 없습니다")
    return body, r.headers.get("x-ratelimit-remaining")


def count(sigungu_cd: str, bjdong_cd: str) -> tuple[int, str | None]:
    """그 법정동의 건축물 수.

    **0 을 믿지 않는다.** 쉬었다 다시 묻고, 끝까지 0 이면 그대로 0 을 돌려주되
    부르는 쪽이 '빈 동네' 와 '못 받았다' 를 구분할 수 있도록 재시도를 다 썼다는
    사실을 남긴다 — 여기서는 숫자만 주고 판단은 `scripts/ingest_bldrgst.py` 가 한다.
    """
    rem = None
    for attempt in range(ZERO_RETRY):
        body, rem = _get("getBrTitleInfo", {
            "sigunguCd": sigungu_cd, "bjdongCd": bjdong_cd,
            "numOfRows": 1, "pageNo": 1})
        n = int(body.get("totalCount") or 0)
        if n:
            return n, rem
        if attempt < ZERO_RETRY - 1:
            time.sleep(ZERO_WAIT)
    return 0, rem


def _rows(body: dict) -> list[dict]:
    items = body.get("items")
    if not isinstance(items, dict):
        return []
    it = items.get("item")
    if isinstance(it, list):
        return it
    return [it] if it else []


def _one(r: dict, sigungu_cd: str, bjdong_cd: str) -> Building | None:
    pk = str(r.get("mgmBldrgstPk") or "").strip()
    if not pk:
        return None

    def num(v, cast):
        try:
            return cast(v)
        except (TypeError, ValueError):
            return cast(0)

    return Building(
        pk=pk,
        sigungu_cd=str(r.get("sigunguCd") or sigungu_cd),
        bjdong_cd=str(r.get("bjdongCd") or bjdong_cd),
        plat_plc=str(r.get("platPlc") or "").strip()[:160],
        bld_nm=str(r.get("bldNm") or "").strip()[:80],
        main_purps=str(r.get("mainPurpsCdNm") or "").strip()[:40],
        hhld_cnt=num(r.get("hhldCnt"), int),
        tot_area=num(r.get("totArea"), float),
        use_apr_day=str(r.get("useAprDay") or "").strip()[:8],
    )


def fetch_dong(sigungu_cd: str, bjdong_cd: str, expect: int | None = None
               ) -> tuple[list[Building], str | None]:
    """한 법정동의 건축물 전부.

    `expect` 를 주면 **받은 수가 그만큼인지 대조한다.** 페이지 하나가 조용히 비어도
    총합만 보고는 모른다 — 이 API 는 빈 결과를 정상으로 돌려주기 때문이다.
    """
    total, rem = count(sigungu_cd, bjdong_cd)
    if not total:
        return [], rem
    if expect is not None and total != expect:
        # 기대와 다르면 알린다. 건축물은 늘고 줄므로 틀렸다고 단정하지 않는다.
        pass

    out: list[Building] = []
    pages = (total + PAGE - 1) // PAGE
    for page in range(1, pages + 1):
        got: list[dict] = []
        for attempt in range(ZERO_RETRY):
            body, rem = _get("getBrTitleInfo", {
                "sigunguCd": sigungu_cd, "bjdongCd": bjdong_cd,
                "numOfRows": PAGE, "pageNo": page})
            got = _rows(body)
            if got:
                break
            if attempt < ZERO_RETRY - 1:
                time.sleep(ZERO_WAIT)
        if not got:
            raise BldError(
                f"{sigungu_cd}/{bjdong_cd} {page}쪽이 {ZERO_RETRY}번 모두 비었습니다. "
                f"총 {total}동 중 {len(out)}동만 받았습니다 — 빈 결과를 성공으로 "
                f"넘기면 그만큼 멸실로 잘못 세어집니다.")
        for r in got:
            b = _one(r, sigungu_cd, bjdong_cd)
            if b:
                out.append(b)
        time.sleep(PACE)
    return out, rem


def _lot_page(op: str, params: dict) -> tuple[dict, str | None]:
    """접속 오류만 다시 묻는다. **예외 글을 그대로 올리지 않는다** — httpx 의 오류 글에는
    요청 주소가 들어 있고 주소에 키가 있다. 종류만 남긴다."""
    last = ""
    for attempt in range(NET_RETRY):
        try:
            return _get(op, params)
        except httpx.HTTPError as exc:
            last = type(exc).__name__
            if attempt < NET_RETRY - 1:
                time.sleep(NET_WAIT)
    raise BldError(f"{op}: 접속 오류 {last} — {NET_RETRY}번 모두 실패")


def _lot_rows(op: str, key: dict) -> tuple[list[dict], str | None]:
    """한 필지의 그 종류 대장 전부. 쪽이 넘어가면 끝까지 받고, 총 건수와 대조한다."""
    out: list[dict] = []
    rem = None
    page = 1
    total = 0
    while True:
        body, rem = _lot_page(op, {**key, "numOfRows": PAGE, "pageNo": page})
        time.sleep(PACE)
        got = _rows(body)
        if page == 1:
            total = int(body.get("totalCount") or 0)  # 첫 쪽의 값을 쥔다. 뒤 쪽이 0 으로 오기도 한다
        out += got
        if len(out) >= total or not got:
            break
        page += 1
    if len(out) != total:
        # 총 건수는 있는데 줄이 비었거나 뒤쪽이 빈 채로 끝났다. 세대수를 합하면 조용히 모자란
        # 값이 되고, 줄이 하나도 없으면 '대장 없음' 으로 읽힌다.
        raise LotError(f"{op}: 총 {total}줄 중 {len(out)}줄만 받았습니다")
    pks = [pk for r in out if (pk := str(r.get("mgmBldrgstPk") or "").strip())]
    if len(set(pks)) != len(pks):
        raise LotError(f"{op}: 같은 대장이 두 번 왔습니다(쪽이 겹쳤다) — {len(pks) - len(set(pks))}줄")
    return [{k: r.get(k) for k in LOT_KEEP} for r in out], rem


def fetch_lot(sigungu_cd: str, bjdong_cd: str, plat_gb: str, bun: str, ji: str
              ) -> tuple[str, list[dict], str | None]:
    """(종류, 줄들, 남은 호출수). 종류는 'recap'(총괄표제부)·'title'(표제부)·''(없음).

    총괄표제부를 먼저 묻고 없으면 표제부를 묻는다. 둘 다 비면 쉬었다가 다시 — 이 API 는
    있는 것도 가끔 0 으로 준다. `ZERO_RETRY` 번 다 비어야 '없음' 이다.

    **표제부가 여러 줄이면 총괄표제부가 없다는 것을 한 번에 믿지 않는다.** 동이 여럿인
    단지는 총괄표제부가 있는 것이 보통이라, 그때의 0 은 빈 응답일 수 있다. 한 줄짜리
    (한 동짜리 단지)는 총괄표제부가 없는 것이 보통이지만 **한 번은 더 묻는다** — 총괄표제부가
    있는데 표제부가 한 줄인 필지가 받은 것 중 다섯 곳 있었다.
    """
    key = {"sigunguCd": sigungu_cd, "bjdongCd": bjdong_cd, "platGbCd": plat_gb,
           "bun": bun, "ji": ji}
    rem = None
    titles: list[dict] = []
    for attempt in range(ZERO_RETRY):
        rows, rem = _lot_rows("getBrRecapTitleInfo", key)
        if rows:
            return "recap", rows, rem
        if not titles:
            titles, rem = _lot_rows("getBrTitleInfo", key)
        if len(titles) == 1 and attempt >= SINGLE_RETRY - 1:
            break
        if attempt < ZERO_RETRY - 1:
            time.sleep(ZERO_WAIT)
    return ("title", titles, rem) if titles else ("", [], rem)


def fetch_lot_titles(sigungu_cd: str, bjdong_cd: str, plat_gb: str, bun: str, ji: str
                     ) -> tuple[list[dict], str | None]:
    """그 필지의 동별 표제부. 총괄표제부가 있는 단지도 받는다 — 동 이름·층수를 실거래와 견주고,
    총괄에 대지면적·세대수가 빈 옛 단지를 메운다."""
    key = {"sigunguCd": sigungu_cd, "bjdongCd": bjdong_cd, "platGbCd": plat_gb,
           "bun": bun, "ji": ji}
    rem = None
    for attempt in range(ZERO_RETRY):
        rows, rem = _lot_rows("getBrTitleInfo", key)
        if rows:
            return rows, rem
        if attempt < ZERO_RETRY - 1:
            time.sleep(ZERO_WAIT)
    return [], rem
