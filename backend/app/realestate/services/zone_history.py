"""규제지역 지정·해제 이력 — 구마다 언제 묶이고 언제 풀렸나. **손으로 유지하는 목록**이다.

지금 걸린 규제와 그 값(대출 비율·한도)은 `policy_rules.py` 가 든다. 여기는 **지나간 일**이다 — 지정 전후에
거래량과 가격이 어땠는지를 `precedent.py` 가 이 표로 잰다.

## 규칙

- **확인한 것만 적는다.** 2003~2012 는 관보 원문, 그 뒤는 정책브리핑·국토교통부 공고·언론으로 한 줄씩 대조했고,
  다른 출처로 한 번 더 되짚었다(2026-12-31). 명단에 없는 구는 '없다' 를 확인한 것이지 빠뜨린 것이 아니다.
- **구 전체인가 일부인가를 가른다.** 광교지구나 동탄2지구처럼 택지지구만 묶인 때가 있다. 그 구를 '지정' 으로도
  '미지정' 으로도 세면 틀리므로 `part` 로 적는다. 재는 쪽은 일부인 동안 그 구를 어느 쪽에도 넣지 않는다.
- **해제는 '남은 것이 있나' 로 적는다.** 일부만 묶여 있던 구가 다 풀리면 `sggs`(남은 것 없음)다. `part` 는 풀린
  뒤에도 그 제도가 남은 때뿐이다(2022-07-05 화성 서신면).

## 줄로 적지 않은 것

아래는 이 구들에도 걸려 있던 것이다. 표에 없다고 **'없었다' 로 읽으면 안 된다.**

- **2017-11-10** 과천·동탄2 의 조정대상지역. 새로 묶인 것이 아니라 근거가 주택공급규칙에서 주택법 제63조의2 로
  바뀐 날이다. 적으면 풀린 적 없이 두 번 묶인 것이 된다.
- **2027-01-01** 토지거래허가구역 연장. 끝나는 날은 `policy_rules.py` 의 `zone.permit.molit` 에 있다.
- 아파트를 겨냥하지 않은 토지거래허가구역(신도시 예정지·개발제한구역·재개발 후보지), 외국인·법인만 걸리는
  허가구역(2020-10~2022-04, 2025-08~), 토지투기지역.
- **주택거래신고지역.** 아파트 거래를 보름 안에 신고하게 한 제도다. 2005-07-08 부터 안양 동안·수원 영통에, 그 전부터
  과천과 용인 일부 동에 걸려 있었다(경향신문 2005-07-06). 더 걸린 곳과 풀린 날은 조사하지 않았다.
- 2003-06-07 전의 일부 지정(화성 태안읍·봉담·동탄지구, 용인 동백지구). 지정일이 출처마다 갈려 적지 않았다.

화성시는 2026년에 네 구로 나뉘었다. 그 전의 일은 시 코드(`HWASEONG`)로 적는다. 용인도 2005년 10월에 구가 생겼지만
그 전 지정이 모두 시 전체라 세 구에 그대로 적었다.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

ADJUSTED, OVERHEATED = "조정대상지역", "투기과열지구"
SPECULATIVE, PERMIT = "주택투기지역", "토지거래허가구역(아파트)"
ZONES = (ADJUSTED, OVERHEATED, SPECULATIVE, PERMIT)
# 대출·청약 규제가 걸리는 '규제지역'. 주택투기지역은 2003~2005년에는 양도세를 실거래가로 물리는 제도여서 섞지 않는다.
REGULATED = (ADJUSTED, OVERHEATED)

# 이 날부터는 빠짐없이 적었다. 그 앞의 일부 지정은 날짜가 갈려 적지 않았다(위 '줄로 적지 않은 것').
COVERS_FROM = "2003-06-07"
CHECKED = "2026-12-31"  # 마지막으로 전부 대조한 날

HWASEONG = "41590"  # 2026년 분구 전의 화성시
CITY = {"수원": ("41111", "41113", "41115", "41117"), "안양": ("41171", "41173"),
        "용인": ("41461", "41463", "41465")}
_ALL = (*CITY["수원"], *CITY["안양"], *CITY["용인"], "41290", "41370", "41410", "41430", HWASEONG)
# 이력을 조사한 구. 지역을 넓히면 조사부터 하고 여기에 더한다 — `DISTRICTS` 를 그대로 쓰면 조사하지 않은 구가
# '늘 안 묶여 있던 구' 가 되어 견줄 쪽에 조용히 들어간다.
SGGS = frozenset(_ALL) - {HWASEONG} | {"41591", "41593", "41595", "41597"}

_KOREA = "https://www.korea.kr/news/policyNewsView.do?newsId="
_BRIEF = "https://www.korea.kr/briefing/policyBriefingView.do?newsId="
_MOLIT = "https://www.molit.go.kr/USR/viewer.do?mode=pc&type=I0204&num=1&id="


def _gwanbo(content: str, toc: str) -> str:
    return f"https://gwanbo.go.kr/ezpdf/customLayout.jsp?contentId={content}&tocId={toc}&isTocOrder=N"


@dataclass(frozen=True)
class Change:
    day: str  # 효력이 생긴 날
    zone: str
    on: bool  # True 지정, False 해제
    sggs: frozenset[str]  # 구 전체가 지정된 곳, 또는 그 제도가 남김없이 풀린 곳
    urls: tuple[str, ...]
    part: frozenset[str] = field(default_factory=frozenset)  # 일부만 바뀐 곳
    announced: str = ""  # 발표일. 관보 공고일밖에 모르면 비운다
    note: str = ""

    def __post_init__(self) -> None:
        dt.date.fromisoformat(self.day)
        if self.announced:
            dt.date.fromisoformat(self.announced)


def _c(day: str, zone: str, on: bool, sggs, *urls: str, part=(), announced: str = "", note: str = "") -> Change:
    return Change(day, zone, on, frozenset(sggs), urls, frozenset(part), announced, note)


_G2008 = "00000000000000001320071946992000"

HISTORY: tuple[Change, ...] = (
    _c("2003-05-29", SPECULATIVE, True, (*CITY["수원"], *CITY["안양"], "41290", HWASEONG),
       _gwanbo("00000000000000001319027581877000", "00000000000000001319027594601000"), announced="2003-05-26"),
    _c("2003-06-07", OVERHEATED, True, _ALL,
       _gwanbo("00000000000000001319027692112000", "00000000000000001319027697155000"), announced="2003-05-23",
       note="경기도 전역. 화성의 섬 둘(우정면 국화리·서신면 제부리)만 빠져 화성도 전체로 적었다."),
    _c("2003-06-14", SPECULATIVE, True, ("41410",),
       _gwanbo("00000000000000001319027782035000", "00000000000000001319027785486000"), announced="2003-06-11"),
    _c("2003-07-19", SPECULATIVE, True, CITY["용인"],
       _gwanbo("00000000000000001319028227182000", "00000000000000001319028232788000")),
    _c("2003-08-18", SPECULATIVE, True, ("41370",),
       _gwanbo("00000000000000001319028546399000", "00000000000000001513567290342000"), announced="2003-08-11"),
    _c("2004-05-29", SPECULATIVE, True, ("41430",),
       _gwanbo("00000000000000001319031194268000", "00000000000000001319031203510000"), announced="2004-05-25"),
    _c("2004-12-29", SPECULATIVE, False, ("41410", "41430"),
       _gwanbo("00000000000000001319033228088000", "00000000000000001319033236035000")),
    _c("2005-05-30", SPECULATIVE, True, ("41430",),
       _gwanbo("00000000000000001319034836919000", "00000000000000001319034840777000"), announced="2005-05-25"),
    _c("2005-07-20", SPECULATIVE, True, ("41410",),
       _gwanbo("00000000000000001319035367442000", "00000000000000001319035370501000"), announced="2005-07-15"),
    _c("2008-11-07", SPECULATIVE, False, _ALL, _gwanbo(_G2008, "00000000000000001320071956148000"),
       announced="2008-11-03"),
    _c("2008-11-07", OVERHEATED, False, _ALL, _gwanbo(_G2008, "00000000000000001320071951070000"),
       announced="2008-11-03"),
    _c("2016-11-03", ADJUSTED, True, ("41290",), _BRIEF + "148824250",
       "https://www.seoul.co.kr/news/economy/2016/11/03/20161103800042", part=(HWASEONG,), announced="2016-11-03",
       note="조정대상지역이 처음 생긴 날. 화성은 동탄2지구의 공공택지만."),
    _c("2017-08-03", OVERHEATED, True, ("41290",), _KOREA + "148840552", announced="2017-08-02"),
    _c("2018-08-28", ADJUSTED, True, ("41173",), _KOREA + "148853464",
       "https://www.taxtimes.co.kr/news/article.html?no=241330",
       part=("41117", "41115", "41111", "41465", "41463"), announced="2018-08-27",
       note="일부는 광교택지개발지구. 구·동 범위는 세무 매체가 옮긴 공고문으로 확인했다."),
    _c("2018-12-31", ADJUSTED, True, ("41115", "41465", "41463"),
       "https://www.yongin.go.kr/user/bbs/BD_selectBbs.do?q_bbsCode=1020&q_bbscttSn=20221110090644892",
       "https://www.khan.co.kr/article/201812281031001", announced="2018-12-28",
       note="광교지구는 넉 달 앞서 묶여 있었다. 팔달구는 언론으로만 확인했다."),
    _c("2020-02-21", ADJUSTED, True, ("41117", "41113", "41111", "41171", "41430"),
       "https://www.fsc.go.kr/no010101/74147", _MOLIT + "17015", announced="2020-02-20"),
    _c("2020-06-19", ADJUSTED, True, ("41410", "41370", HWASEONG), _MOLIT + "17018",
       "https://www.molit.go.kr/USR/viewer.do?mode=mb&type=NEWS&id=208017&num=2", part=("41461",),
       announced="2020-06-17",
       note="처인은 포곡·모현·백암·양지와 원삼면 여섯 리가 빠졌다. 화성시는 관보의 대상지역 줄에서 빠졌다가 "
            "2020-06-29 에 정정됐다."),
    _c("2020-06-19", OVERHEATED, True, (*CITY["수원"], *CITY["안양"], "41410", "41430", "41463", "41465"),
       _MOLIT + "17017", "https://kyeonggi.com/article/202006171129451", part=(HWASEONG,), announced="2020-06-17",
       note="화성은 동탄2지구만."),
    _c("2022-07-05", ADJUSTED, False, (), _BRIEF + "148903052", part=(HWASEONG,), announced="2022-06-30",
       note="화성 서신면만 풀렸다."),
    _c("2022-11-14", ADJUSTED, False,
       (*CITY["수원"], *CITY["안양"], *CITY["용인"], "41370", "41410", "41430", HWASEONG), _BRIEF + "148908107",
       "https://mobile.newsis.com/view/NISX20221110_0002080422", announced="2022-11-10"),
    _c("2022-11-14", OVERHEATED, False,
       (*CITY["수원"], *CITY["안양"], "41410", "41430", "41463", "41465", HWASEONG), _BRIEF + "148908107",
       announced="2022-11-10"),
    _c("2023-01-05", ADJUSTED, False, ("41290",), "https://economist.co.kr/article/view/ecn202301030164",
       announced="2023-01-03", note="효력일은 언론으로만 확인했다."),
    _c("2023-01-05", OVERHEATED, False, ("41290",), "https://economist.co.kr/article/view/ecn202301030164",
       announced="2023-01-03", note="효력일은 언론으로만 확인했다."),
    # 명단은 앞의 것, 효력일('내일부터')은 뒤의 브리핑에 있다.
    _c("2025-10-16", ADJUSTED, True, ("41111", "41115", "41117", "41173", "41290", "41430", "41465"),
       _KOREA + "148950973", _BRIEF + "156722073", announced="2025-10-15"),
    _c("2025-10-16", OVERHEATED, True, ("41111", "41115", "41117", "41173", "41290", "41430", "41465"),
       _KOREA + "148950973", _BRIEF + "156722073", announced="2025-10-15"),
    _c("2025-10-20", PERMIT, True, ("41111", "41115", "41117", "41173", "41290", "41430", "41465"),
       _KOREA + "148950973",
       "https://www.suwon.go.kr/web/board/BD_board.view.do?bbsCd=1043&seq=20251021095720343",
       announced="2025-10-15"),
    _c("2026-07-01", ADJUSTED, True, ("41463", "41597"), _KOREA + "148967354", announced="2026-06-30"),
    _c("2026-07-01", OVERHEATED, True, ("41463", "41597"), _KOREA + "148967354", announced="2026-06-30"),
    _c("2026-07-05", PERMIT, True, ("41463", "41597"),
       "https://gnews.gg.go.kr/briefing/brief_gongbo_view.do?BS_CODE=S017&number=70759", announced="2026-06-30"),
)


def codes(sgg: str) -> tuple[str, ...]:
    """그 구의 이력을 볼 코드. 화성의 네 구는 분구 전의 시 이력을 물려받는다.

    조사하지 않은 구는 거절한다. 분구 전 화성시(`HWASEONG`)도 그렇다 — 분구 뒤의 날을 물으면 답이 없다.
    """
    if sgg not in SGGS:
        raise LookupError(f"{sgg} 은 이력을 조사하지 않은 구다")
    return (HWASEONG, sgg) if sgg.startswith("4159") else (sgg,)


def status(sgg: str, day: str, zone: str, history: tuple[Change, ...] = HISTORY) -> str:
    """그날 그 구가 그 제도에 걸려 있었나 — 'on' 전체, 'part' 일부, 'off' 아님.

    적기 시작한 날보다 앞을 물으면 답하지 않는다 — 빈 표를 '규제가 없었다' 로 읽게 되기 때문이다.
    """
    if day < COVERS_FROM:
        raise LookupError(f"{day} 은 이력표가 덮는 {COVERS_FROM} 보다 앞이다")
    if zone not in ZONES:
        raise LookupError(f"모르는 제도: {zone}")
    now, mine = "off", codes(sgg)
    for c in sorted(history, key=lambda c: c.day):
        if c.zone != zone or c.day > day:
            continue
        if c.sggs & set(mine):
            now = "on" if c.on else "off"
        elif c.part & set(mine):
            now = "part" if not c.on or now == "off" else now
    return now


def state(sgg: str, day: str, history: tuple[Change, ...] = HISTORY) -> tuple[str, ...]:
    """규제지역과 허가구역의 상태 묶음. 두 날의 이것이 같으면 그 사이 끝에서 규제가 같다."""
    return tuple(status(sgg, day, z, history) for z in (*REGULATED, PERMIT))


def changed_in(sgg: str, first: str, last: str, history: tuple[Change, ...] = HISTORY) -> list[Change]:
    """first~last(YYYYMM, 양 끝 포함) 달에 그 구의 규제지역·허가구역이 바뀐 줄."""
    mine = set(codes(sgg))
    return [c for c in history if c.zone in (*REGULATED, PERMIT) and (c.sggs | c.part) & mine
            and first <= c.day[:4] + c.day[5:7] <= last]
