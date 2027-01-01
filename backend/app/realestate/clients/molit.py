"""국토교통부 아파트 매매 실거래가 Open API 클라이언트.

공공데이터포털 '국토교통부_아파트 매매 실거래가 상세 자료' (데이터 15126468)
https://www.data.go.kr/data/15126468/openapi.do

기본 자료(15126469, RTMSDataSvcAptTrade)가 아니라 상세 자료를 쓴다.
상세 자료에만 동(aptDong)·계약 해제 여부(cdealType)·거래 유형(dealingGbn)이
들어 있다. 해제건을 걸러내지 못하면 시세가 왜곡되고, 직거래를 구분하지 못하면
증여성 거래의 할인이 시세로 들어온다.
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import httpx

from ...core.config import settings
from ...core.scrub import scrub, scrub_errors

# 대상 시군구 법정동 코드 → 표시명.
#
# ## 이 표를 손으로 믿지 않는다
#
# 처음에 화성시를 `41590` 으로 적었다가 실거래 0건을 받았다. 화성시가 **구로 나뉘면서**
# 코드가 41591/41593/41595/41597 로 갈린 것이었다. 기억에 있는 코드가 현행이라는 보장이
# 없다는 뜻이다.
#
# 그래서 아래 표는 전부 **확인하고 적었다**: 코드마다 실거래를 한 달치 받아 법정동을
# 꺼낸 뒤, 카카오 주소 API 의 `b_code` 앞 5자리가 그 코드와 맞는지 대조했다.
# 코드를 추가할 때도 같은 방식으로 확인할 것 — 틀린 코드는 0건으로 조용히 지나간다.
#
# 범위는 **수원 생활권**이다. 수원과 철도·생활권으로 이어지는 인접 시만 넣는다.
# 더 멀리(평택·안성·이천) 가면 강남 소요시간 범위는 넓어지지만 시장이 이질적이라
# 단일 시장 가정이 약해진다.
DISTRICTS: dict[str, str] = {
    # 수원시
    "41111": "수원시 장안구",
    "41113": "수원시 권선구",
    "41115": "수원시 팔달구",
    "41117": "수원시 영통구",
    # 용인시 — 신분당선·수인분당선·에버라인
    "41461": "용인시 처인구",
    "41463": "용인시 기흥구",
    "41465": "용인시 수지구",
    # 화성시 — 2026년 분구. 동탄은 GTX-A·SRT 로 강남 접근성이 수원과 크게 다르다.
    "41591": "화성시 만세구",
    "41593": "화성시 효행구",
    "41595": "화성시 병점구",
    "41597": "화성시 동탄구",
    # 안양시 — 1호선·4호선
    "41171": "안양시 만안구",
    "41173": "안양시 동안구",
    # 단일 코드 시
    "41370": "오산시",
    "41430": "의왕시",
    "41410": "군포시",
    "41290": "과천시",
}



# 접속 오류·5xx 를 다시 묻는 횟수와 간격(초). 재시도가 없으면 잠깐 끊긴 달이 통째로 빠진다 —
# K-apt 에서 그렇게 시군구 6곳이 빠졌다.
NET_RETRY = 4
NET_WAIT = 2.0


class MolitError(RuntimeError):
    pass


@dataclass
class RawTrade:
    sgg_cd: str
    umd_nm: str
    apt_nm: str
    jibun: str | None
    apt_dong: str | None
    build_year: int | None
    exclusive_area: float
    floor: int | None
    deal_amount: int  # 만원
    deal_year: int
    deal_month: int
    deal_day: int
    # '중개거래' | '직거래' | '' (옛 건은 비어 있다)
    #
    # 직거래는 **같은 단지·같은 전용면적 안에서도 16.6% 싸다**(190칸 중 171칸이
    # 음수). 증여성 거래나 친족 간 이전이 섞여 있어서다. 전체의 3.7% 뿐이지만
    # 그대로 두면 직거래가 많은 단지의 시세가 통째로 내려간다.
    #
    # **빼지는 않는다.** 그 거래도 층·면적·시점 식별에는 멀쩡히 기여하므로,
    # Stage 1 에 더미를 넣어 할인만 흡수하게 한다(세대수 결측을 버리지 않고
    # 표시자로 처리한 것과 같은 발상이다).
    deal_type: str | None
    # 국토부의 단지 일련번호(`41117-123`). 이름이 바뀌어도 같은 단지를 잇는 열쇠라 옛 실거래에 담아 둔다.
    apt_seq: str | None = None


@dataclass
class Month:
    """한 구·한 달의 응답. `total` 은 국토부가 말한 건수, `cancelled` 는 그중 계약이 해제된 건."""

    trades: list[RawTrade]
    total: int
    cancelled: int


def _text(item: ET.Element, tag: str) -> str:
    node = item.find(tag)
    return (node.text or "").strip() if node is not None and node.text else ""


def _int(item: ET.Element, tag: str) -> int | None:
    raw = _text(item, tag).replace(",", "")
    try:
        return int(raw)
    except ValueError:
        return None


def _parse_item(item: ET.Element) -> RawTrade | None:
    # cdealType == "O" 는 계약 해제건. 시세 왜곡을 막기 위해 제외한다.
    if _text(item, "cdealType").upper() == "O":
        return None

    area = _text(item, "excluUseAr")
    amount = _int(item, "dealAmount")
    year = _int(item, "dealYear")
    month = _int(item, "dealMonth")
    day = _int(item, "dealDay")
    if not area or amount is None or not (year and month and day):
        return None

    try:
        exclusive_area = float(area)
    except ValueError:
        return None
    if exclusive_area <= 0:
        return None

    return RawTrade(
        sgg_cd=_text(item, "sggCd"),
        umd_nm=_text(item, "umdNm"),
        apt_nm=_text(item, "aptNm"),
        jibun=_text(item, "jibun") or None,
        apt_dong=_text(item, "aptDong") or None,
        build_year=_int(item, "buildYear"),
        exclusive_area=exclusive_area,
        floor=_int(item, "floor"),
        deal_amount=amount,
        deal_year=year,
        deal_month=month,
        deal_day=day,
        deal_type=_text(item, "dealingGbn") or None,
        apt_seq=_text(item, "aptSeq") or None,
    )


def _get(params: dict) -> ET.Element:
    """한 쪽을 받아 XML 뿌리를 준다. 접속 오류·5xx 는 다시 묻고, 끝내 안 되면 그 예외를 그대로 올린다."""
    for left in reversed(range(NET_RETRY)):
        try:
            with scrub_errors():
                resp = httpx.get(settings.molit_base_url + "/getRTMSDataSvcAptTradeDev",
                                 params=params, timeout=30.0)
                resp.raise_for_status()
            break
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            # 4xx(키·한도)는 다시 물어도 같다.
            if not left or (isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500):
                raise
            time.sleep(NET_WAIT * (NET_RETRY - left))

    try:
        root = ET.fromstring(resp.text)
    except ET.ParseError as exc:
        raise MolitError(f"응답 파싱 실패: {scrub(resp.text, 200)}") from exc

    code = root.findtext(".//resultCode") or ""
    if code not in ("00", "000", ""):
        msg = root.findtext(".//resultMsg") or "알 수 없는 오류"
        raise MolitError(scrub(f"API 오류 [{code}] {msg}"))
    # 포털 관문의 오류(한도 초과·미등록 키)는 `resultCode` 없이 다른 칸으로 온다. 그대로 두면 거래 0건으로
    # 읽힌다 — 정말 0건인 응답에는 `totalCount` 가 0 으로 들어 있다.
    if not (root.findtext(".//totalCount") or "").strip().isdigit():
        msg = root.findtext(".//returnAuthMsg") or root.findtext(".//errMsg") or resp.text
        raise MolitError(f"응답에 totalCount 가 없습니다: {scrub(msg, 200)}")
    return root


def fetch_month_full(lawd_cd: str, deal_ymd: str, rows: int = 1000) -> Month:
    """특정 시군구·특정 월의 실거래와 건수. deal_ymd 형식은 'YYYYMM'.

    받은 건수가 국토부가 말한 건수(`totalCount`)와 다르면 올린다. 쪽 하나가 비어 와도 오류가 아니라
    거래가 적은 달로 보이기 때문이다.
    """
    if not settings.molit_service_key:
        raise MolitError(
            "MOLIT_SERVICE_KEY 가 설정되지 않았습니다. backend/.env 를 확인하세요."
        )

    trades: list[RawTrade] = []
    got = cancelled = 0
    page = 1
    while True:
        root = _get({
            "serviceKey": settings.molit_service_key,
            "LAWD_CD": lawd_cd,
            "DEAL_YMD": deal_ymd,
            "pageNo": page,
            "numOfRows": rows,
        })
        items = root.findall(".//item")
        got += len(items)
        for item in items:
            cancelled += _text(item, "cdealType").upper() == "O"
            parsed = _parse_item(item)
            if parsed:
                trades.append(parsed)

        total = int(root.findtext(".//totalCount") or 0)
        if page * rows >= total or not items:
            break
        page += 1

    if got != total:
        raise MolitError(f"{lawd_cd} {deal_ymd}: {total}건이라는데 {got}건만 왔습니다")
    return Month(trades, total, cancelled)


def fetch_month(lawd_cd: str, deal_ymd: str, rows: int = 1000) -> list[RawTrade]:
    """`fetch_month_full` 의 거래만."""
    return fetch_month_full(lawd_cd, deal_ymd, rows).trades
