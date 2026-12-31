"""주택 구입 규칙표 — 지역 규제·대출 한도·정책대출·취득세. **손으로 유지하는 목록**이다.

`policy.py` 의 연표는 '무슨 대책이 언제 나왔나' 이고, 여기는 '그래서 **그날 값이 얼마인가**' 다.
연표에 칸을 더하지 않고 나눈 까닭은 단위가 달라서다. 대책 하나가 규칙 여럿을 바꾸고, 규칙 하나는
여러 대책을 거쳐 바뀐다(규제지역 무주택 LTV 는 6·27 이 50% 로 두고 9·7 이 40% 로 내렸다).

계산은 하지 않는다 — `funding.py` 가 이 표를 읽어 최대 대출·필요한 내 돈·월 상환액을 낸다.

## 규칙

- **그날의 값을 묻는다.** `get(id, on)` 은 `since`~`until` 안의 값만 준다. 없으면 `RuleGap` 이다.
  규칙이 끝났는데 마지막 값을 그냥 돌려주면 화면은 멀쩡하고 돈 계산만 틀린다. 토지거래허가구역은
  끝나는 날이 정해져 있고 스트레스 금리는 반기마다 다시 정한다.
- **`since` 는 시행일이다.** 시행일을 확인하지 못한 것은 '이 값인 것을 확인한 현행본의 시행일' 을 적고
  `note` 에 그렇게 쓴다. 그래서 그 앞 날짜를 물으면 모른다고 답한다 — 옛 규칙은 모으지 않았다.
- **`until` 은 그날까지 유효하다**는 뜻이다(그날 포함). 끝나는 날이 정해지지 않았으면 비운다.
- **출처는 원문을 먼저 단다**(법령 > 부처·기관 > 은행 공시·언론). 언론·은행 안내뿐이면 `note` 에 쓴다.
- **확정되지 않은 것은 `PENDING` 에** 두고 계산에 넣지 않는다. 볼 날이 되면 검진이 알린다.
- 돈은 **만원**, 비율은 소수(0.4), 금리는 %(3.0).

## 무엇을 대조했나

2026-12-31 에 네 갈래(대출·지역·정책대출·세금)를 조사하고 갈래마다 다른 검토자가 다른 출처로 다시
대조했다. 그때 고쳐진 것이 다음에도 틀리기 쉬운 자리다.

- 서민·실수요자의 집값 요건은 감독규정에 투기과열 9억·조정대상 8억이 따로 있다. 경기 규제지역은 둘
  다라서 갈리는데, 금융위 FAQ 가 8억으로 적는다.
- 구입목적 주담대의 6개월 전입 의무는 **토지거래허가 대상 집에는 없다**(2026-05-12). 대신 2년 실거주다.
- 일시적 2주택의 처분 기한은 2026-10-01 부터 두 집이 모두 조정대상지역이면 2년, 아니면 3년이다.
  인터넷에는 '3년' 만 적힌 글이 많다.
- 감독규정 별표의 LTV 본문(무주택 규제지역 50%, 생애최초 80%)은 실제로 걸리는 값이 아니다. 행정지도로
  얹힌 40%·70% 가 걸린다.

## 담지 않은 것

경기 남부 17곳(`molit.DISTRICTS`) 밖, 아파트가 아닌 집, 법인·외국인 매수, 필지 단위 허가구역(개발
예정지), 은행이 스스로 더 낮게 두는 한도, 청년주택드림·청년미래보금자리론. 까닭은
docs/analysis/funding.md '담지 않은 것' 에 있다.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

# 표 전체를 원문과 마지막으로 맞춰 본 날. 규칙을 고칠 때 **전부 다시 본 날에만** 옮긴다.
CHECKED = "2026-12-31"
# 이보다 오래되면 검진이 알린다. 2025-06 ~ 2026-12 에 이 표의 값을 바꾼 발표가 두 달에 한 번꼴이었다
# (6·27, 9·7, 10·15, 2026-04-01, 05-12, 06-30, 08-13, 09-17, 12-18).
CHECK_DAYS = 60
# 끝나는 날이 이만큼 남으면 미리 알린다 — 허가구역 연장은 끝나기 두 주쯤 앞서 발표됐다(2026-12-18).
SOON_DAYS = 14


@dataclass(frozen=True)
class Source:
    org: str
    title: str
    url: str
    tier: str = "official"  # law(법령·고시) · official(부처·기관) · press(은행 공시·언론)


K = "https://www.korea.kr/news/policyNewsView.do?newsId="
LAW = "https://www.law.go.kr/lsLinkProc.do?mode=10&lsNm="
FL = "https://www.law.go.kr/LSW/flDownload.do?flSeq="
NHUF = "https://nhuf.molit.go.kr/FP/FP05/FP0503/"

SOURCES: dict[str, Source] = {
    # ── 지역
    "zone12": Source("국토교통부", "주택시장 안정화 대책 — 규제지역·토지거래허가구역 지정 (2025-10-15)", K + "148950973"),
    "zone3": Source("국토교통부", "화성 동탄·용인 기흥·구리 규제지역 신규 지정 (2026-06-30)", K + "148967354"),
    "zone_keep": Source("국토교통부", "규제지역 유지·토지거래허가구역 연장 (2026-12-18)", K + "148978329"),
    "zone_list": Source("국토교통부", "실거래가 공개시스템 — 규제지역 목록", "https://rt.molit.go.kr/pt/gis/gis.do"),
    "permit3": Source("경기도", "동탄·기흥·구리 토지거래허가구역 지정 (2026-06-30)",
                      "https://gnews.gg.go.kr/briefing/brief_gongbo_view.do?BS_CODE=S017&number=70759"),
    "permit_guide": Source("의왕시", "토지거래허가구역 안내 — 허가 기준과 이용 의무 (2025-10-30)",
                           "https://www.uiwang.go.kr/UWKOROPEN1001/6995881/?curPage=1"),
    "lease_defer": Source("국토교통부", "세입자가 있는 집의 실거주 의무 유예 확대 (2026-09-17)", K + "148972092"),
    "lease_decree": Source("법제처", "부동산 거래신고 등에 관한 법률 시행령 제14조의2 개정문",
                           "https://www.law.go.kr/LSW/lsRvsDocListP.do?lsId=012790&chrClsCd=010202&lsRvsGubun=all",
                           "law"),
    "movein_0512": Source("국토교통부·금융위원회", "허가 대상 주택의 주담대 전입 의무 제외 (2026-05-12)", K + "148964215"),
    # ── 은행 대출
    "fsc_0627": Source("금융위원회", "수도권 중심의 「가계부채 관리 강화 방안」 (2025-06-27)",
                       "https://www.fsc.go.kr/edu/news/84845"),
    "fsc_0907": Source("금융위원회", "긴급 가계부채 점검회의 — 규제지역 LTV 40% (2025-09-07)",
                       "https://www.fsc.go.kr/edu/news/85343"),
    "fsc_faq": Source("금융위원회", "「10.15 주택시장 안정화 대책」 관련 FAQ (2025-10-17)",
                      "https://fsc.go.kr/po020201/85466"),
    "fsc_demand": Source("금융위원회", "대출수요 관리 방안 FAQ (2025-10-15)", "https://fsc.go.kr/po020201/85518"),
    "fsc_0630": Source("금융위원회", "신규 규제지역의 대출 규제 적용 (2026-06-30)",
                       "https://fsc.go.kr/no010101/87222"),
    "fsc_0813": Source("금융위원회", "부동산 시장 안정을 위한 금융 종합대책 — 유지되는 규제 (2026-08-14)", K + "148970085"),
    "annex6": Source("금융위원회", "은행업감독규정 별표 6 — 주택 관련 담보대출 리스크관리기준", FL + "172714937", "law"),
    "annex18": Source("금융감독원", "은행업감독업무시행세칙 별표 18 — LTV·DTI·DSR 산정", FL + "172841959", "law"),
    "kfb": Source("전국은행연합회", "스트레스 금리 공시", "https://portal.kfb.or.kr/compare/stress_loan.php"),
    "small_deposit": Source("법제처", "주택임대차보호법 시행령 제10조",
                            "https://www.law.go.kr/법령/주택임대차보호법시행령/제10조", "law"),
    "capital_area": Source("법제처", "수도권정비계획법 시행령 별표 1 — 과밀억제권역",
                           "https://www.law.go.kr/법령별표서식/(수도권정비계획법시행령,별표1)", "law"),
    "movein_defer": Source("금융위원회", "수도권 다주택자 대출 관리 FAQ — 전입 의무 유예 요건 (2026-04)",
                           "https://www.fsc.go.kr/po020201/87058"),
    # ── 정책대출
    "single_did": Source("주택도시기금", "신혼가구 1인 소득 특례 공지 (2026-10-19 시행)",
                         "https://nhuf.molit.go.kr/FP/FP08/FP0804/FP080402.jsp?id=3&mode=S&currentPage=1&articleId=1316"),
    "single_hf": Source("한국주택금융공사", "보금자리론 신혼가구 1인 소득 기준 (2026-10-19 시행)",
                        "https://corp.hf.go.kr/ko/sub05/KO5_0201_01S.do?mode=view&articleNo=600594"),
    "didimdol": Source("주택도시기금", "내집마련 디딤돌대출", NHUF + "FP05030101.jsp"),
    "newlywed": Source("주택도시기금", "신혼부부전용 구입자금", NHUF + "FP05030601.jsp"),
    "newborn": Source("주택도시기금", "신생아 특례 디딤돌대출", NHUF + "FP05030801.jsp"),
    "asset26": Source("주택도시기금", "2026년도 자산심사 기준금액 공지",
                      "https://nhuf.molit.go.kr/FP/FP08/FP0804/FP080402.jsp?id=3&mode=S&currentPage=1&articleId=1298"),
    "asset27": Source("주택도시기금", "2027년도 자산심사 기준금액 공지",
                      "https://nhuf.molit.go.kr/FP/FP08/FP0804/FP080402.jsp?id=3&mode=S&articleId=1325&currentPage=1"),
    "myhome_did": Source("마이홈포털", "디딤돌대출 금리표",
                         "https://www.myhome.go.kr/hws/portal/cont/selectSteppingStoneLoanView.do"),
    "myhome_baby": Source("마이홈포털", "신생아 특례 디딤돌대출 금리표",
                          "https://www.myhome.go.kr/hws/portal/cont/selectBabySpecialCaseStepStoneLoneView.do"),
    "hana_did": Source("하나은행", "디딤돌대출 상품 공시 — 신혼부부전용 금리표",
                       "https://kebhana.com/cont/mall/mall08/mall0802/mall080203/1420296_115198.jsp", "press"),
    "hf_rule": Source("한국주택금융공사", "보금자리론 업무처리기준 (2026-07-20 개정)",
                      "https://corp.hf.go.kr/_res/hf/ko/etc/01_06_01_260731.pdf"),
    "hana_hf": Source("하나은행", "보금자리론 상품 공시 (2026-11-09)",
                      "https://kebhana.com/cont/mall/mall08/mall0802/mall080202/1420310_115196.jsp", "press"),
    "hf_rate": Source("한국주택금융공사", "보금자리론 금리 안내", "https://corp.hf.go.kr/ko/interest-rate-guidance.do"),
    "hf_rate_jan": Source("한국주택금융공사", "2027년 1월 보금자리론 금리 동결 (2026-12-28)",
                          "https://corp.hf.go.kr/ko/sub05/KO5_0201_01S.do?mode=view&articleNo=601044"),
    "hf_zone_rate": Source("세계일보", "보금자리론 규제지역 가산금리 0.2%p (2026-08-05)",
                           "https://www.segye.com/newsView/20260805519666", "press"),
    # ── 세금·비용
    "acq": Source("법제처", "지방세법 제11조 — 취득세율", LAW + "지방세법&joNo=001100000", "law"),
    "acq_heavy": Source("법제처", "지방세법 제13조의2 — 다주택 중과", LAW + "지방세법&joNo=001302000", "law"),
    "acq_temp": Source("법제처", "지방세법 시행령 제28조의5 — 일시적 2주택", LAW + "지방세법시행령&joNo=002805000", "law"),
    "edu": Source("법제처", "지방세법 제151조 — 지방교육세", LAW + "지방세법&joNo=015100000", "law"),
    "rural": Source("법제처", "농어촌특별세법 제5조", LAW + "농어촌특별세법&joNo=000500000", "law"),
    "rural_free": Source("법제처", "농어촌특별세법 제4조 — 비과세", LAW + "농어촌특별세법&joNo=000400000", "law"),
    "easylaw_tax": Source("법제처", "찾기쉬운 생활법령 — 주택 취득세·부가세 계산",
                          "https://www.easylaw.go.kr/CSA/template/hwp/csm/649/4-3-2-29/parsed/content.view.html"),
    "first": Source("법제처", "지방세특례제한법 제36조의3 — 생애최초 감면",
                    LAW + "지방세특례제한법&joNo=003603001", "law"),
    "birth": Source("법제처", "지방세특례제한법 제36조의5 — 출산·양육 감면",
                    LAW + "지방세특례제한법&joNo=003605001", "law"),
    "birth_from": Source("금천구청", "출산·양육 주택 취득세 감면 안내 — 2024-01-01 이후 출산",
                         "https://www.geumcheon.go.kr/portal/contents.do?key=4562"),
    "one_relief": Source("법제처", "지방세특례제한법 제180조 — 중복 배제",
                         LAW + "지방세특례제한법&joNo=018000000", "law"),
    "broker": Source("경기부동산포털", "주택 중개보수 상한요율", "https://gris.gg.go.kr/reb/selectRebRateView.do"),
    "vat": Source("법제처", "부가가치세법 제30조", LAW + "부가가치세법&joNo=003000000", "law"),
    "stamp": Source("법제처", "인지세법 제3조", LAW + "인지세법&joNo=000300000", "law"),
    "stamp_free": Source("법제처", "인지세법 제6조 — 비과세", LAW + "인지세법&joNo=000600000", "law"),
    "stamp_half": Source("하나은행", "대출 약정서 인지세를 고객과 은행이 절반씩",
                         "https://www.kebhana.com/cont/mall/mall08/mall0802/mall080206/1485061_131044.jsp", "press"),
    "bond": Source("법제처", "주택도시기금법 시행령 별표 부표 — 국민주택채권 매입", FL + "170789201", "law"),
    "registry": Source("법제처", "등기사항증명서 등 수수료규칙 제5조의2",
                       "https://law.go.kr/LSW/lsLinkCommonInfo.do?lspttninfSeq=112847", "law"),
}


@dataclass(frozen=True)
class Rule:
    id: str
    value: Any
    since: str
    src: tuple[str, ...]
    until: str | None = None
    # 끝난 뒤 며칠까지 '지난 값' 으로 계속 쓰나. 달마다 공시하는 금리만 둔다 — 하루 늦었다고 정책대출의 월 상환액이
    # 사라지는 것보다, 언제 공시인지 적고 보여 주는 편이 낫다. 규제 한도·지역에는 쓰지 않는다.
    grace: int = 0
    # 연장 없이 끝난 것을 **확인한** 규칙. 없으면 검진이 '끝났다' 고 계속 알린다.
    final: bool = False
    note: str = ""


# 경기 남부 17곳 가운데 규제지역(조정대상지역이면서 투기과열지구). 두 지정은 명단이 같다.
# 10·15 의 경기 12곳 중 우리 지역: 수원 장안·팔달·영통, 용인 수지, 안양 동안, 의왕, 과천
_FIRST = frozenset({"41111", "41115", "41117", "41465", "41173", "41430", "41290"})
_ADDED = frozenset({"41463", "41597"})  # 용인 기흥, 화성 동탄(구리는 우리 지역 밖)
_ALL_BUT_OSAN = frozenset({
    "41111", "41113", "41115", "41117", "41171", "41173", "41290", "41410", "41430",  # 과밀억제권역
    "41461", "41463", "41465", "41591", "41593", "41595", "41597",  # 용인·화성은 시행령이 따로 적는다
})

RULES: tuple[Rule, ...] = (
    # ──────────────────────────────────────────────────────
    # 지역
    # ──────────────────────────────────────────────────────
    Rule("zone.regulated", _FIRST, "2025-10-16", ("zone12", "zone_list"), until="2026-06-30"),
    Rule("zone.regulated", _FIRST | _ADDED, "2026-07-01", ("zone3", "zone_keep", "zone_list"),
         note="반기마다 유지할지 다시 본다. 2026-12-17 심의에서 유지됐다."),
    # 허가구역은 정한 곳이 둘이고 끝나는 날도 다르다. 한 표에 합치면 앞 묶음이 끝난 날 뒤 묶음까지 모르게 된다.
    Rule("zone.permit.molit", _FIRST, "2025-10-20", ("zone12",), until="2026-12-31"),
    Rule("zone.permit.molit", _FIRST, "2027-01-01", ("zone_keep",), until="2027-06-30"),
    Rule("zone.permit.gyeonggi", _ADDED, "2026-07-05", ("permit3", "zone_keep"), until="2027-12-31",
         note="아파트만이다."),
    Rule("permit.terms", {"acquire_months": 4, "live_years": 2, "other_home_months": 6}, "2025-10-20",
         ("permit_guide", "zone12"),
         note="4개월·6개월은 법의 숫자가 아니라 허가 관청이 쓰는 기준이다. 사정을 소명하면 늦출 수 있다."),
    Rule("permit.lease_defer",
         {"homeless_since": "2026-05-12", "lease_on": "2026-10-01", "apply_by": "2027-12-31", "renew_years": 2},
         "2026-10-01", ("lease_defer", "lease_decree"), until="2027-12-31",
         note="무주택자가 세입자 있는 집을 사면 임대차가 끝날 때까지 실거주를 미룬다."),
    # ──────────────────────────────────────────────────────
    # 은행 주택담보대출 (주택구입목적)
    # ──────────────────────────────────────────────────────
    Rule("ltv.regulated.homeless", 0.40, "2025-09-08", ("fsc_0907", "fsc_faq", "fsc_0813"),
         note="처분 조건을 단 1주택도 같다."),
    Rule("ltv.regulated.lowincome", 0.60, "2025-10-16", ("fsc_faq", "annex6")),
    Rule("ltv.regulated.first", 0.70, "2025-10-16", ("fsc_faq", "fsc_0627")),
    Rule("ltv.metro.homeless", 0.70, "2025-06-28", ("fsc_faq", "fsc_0627", "fsc_0813")),
    Rule("ltv.metro.first", 0.70, "2025-06-28", ("fsc_faq", "fsc_0627"),
         note="80% 는 지방에만 남았다."),
    Rule("ltv.owner", 0.0, "2025-06-28", ("fsc_0627", "fsc_0630"),
         note="집을 두고 더 사면 수도권 어디서나 구입목적 주담대가 없다."),
    Rule("lowincome.terms", {"income": 9000, "price": 80000, "price_law": 90000}, "2025-10-16",
         ("fsc_faq", "annex6"),
         note="감독규정은 투기과열지구를 9억으로 적고 금융위 FAQ 는 8억으로 적는다. 8억을 쓴다. 무주택세대주에는 "
              "세대주의 배우자가 든다(시행세칙 별표 18)."),
    # (집값이 이 값 이하면, 한도) — 끝 칸은 그 위 전부
    Rule("cap.price", ((150000, 60000), (250000, 40000), (None, 20000)), "2025-10-16",
         ("fsc_faq", "fsc_demand", "fsc_0813"),
         note="집값은 매매가가 아니라 시세(한국부동산원·KB 일반평균가)다. 규제지역만이 아니라 수도권 전체에 걸린다."),
    Rule("loan.max_years", 30, "2025-06-28", ("fsc_0627",)),
    Rule("loan.dispose", {"months": 6, "ban_years": 3}, "2025-06-28", ("fsc_0627",),
         note="대출 실행일부터 기존 집의 명의를 넘기는 날까지. 어기면 그 대출을 바로 갚고 주택 대출이 막힌다."),
    Rule("loan.movein_months", 6, "2025-06-28", ("fsc_0627",)),
    Rule("loan.movein_defer", {"extra_months": 1, "lease_on": "2026-04-01"}, "2026-04-17", ("movein_defer",),
         until="2026-12-31",
         note="무주택 세대가 2주택 이상 가진 사람의 집을 살 때, 그 집에 만기일시상환 주담대가 걸려 있고 세입자가 있으면 "
              "임대차가 끝나고 한 달 뒤까지 전입을 미룬다. 이날까지 계약한 것만. 연장됐다는 자료는 찾지 못했다."),
    Rule("loan.movein_waived_in_permit", True, "2026-05-12", ("movein_0512",),
         note="은행이 언제부터 약정에 반영했는지는 확인하지 못했다."),
    Rule("dsr.income_average", {"over": 20, "years": 2}, "2024-03-07", ("annex18",),
         note="두 해 소득이 이보다 크게 차이 나면 평균으로 본다. 시작일은 확인한 현행본의 개정일."),
    # floor 는 이 규제가 걸리기 시작하는 총대출액 — 이 이하면 DSR 을 보지 않는다.
    Rule("dsr.bank", {"ratio": 0.40, "floor": 10000}, "2022-07-01", ("annex6", "fsc_faq", "fsc_0813")),
    Rule("dsr.credit_years", 5, "2024-03-07", ("annex18",),
         note="신용대출(만기 일시상환)은 원금을 5년에 나눠 갚는 것으로 센다."),
    Rule("stress.metro", 3.0, "2025-10-16", ("kfb",), until="2026-12-31"),
    Rule("stress.metro", 3.0, "2027-01-01", ("kfb",), until="2027-06-30"),
    # (고정기간 ÷ 만기 가 이 값보다 작으면, 스트레스 금리의 몇 배) — 그 위는 0
    Rule("stress.share", {"variable": ((None, 1.0),),
                          "mixed": ((0.3, 0.8), (0.5, 0.6), (0.7, 0.4), (None, 0.0)),
                          "periodic": ((0.3, 0.4), (0.5, 0.3), (0.7, 0.2), (None, 0.0)),
                          "min_fixed_years": 5},
         "2025-10-16", ("kfb",), until="2027-06-30"),
    Rule("stress.credit", {"rate": 1.5, "over": 10000}, "2025-07-01", ("kfb",), until="2027-06-30",
         note="신용대출 잔액이 1억원을 넘을 때만."),
    Rule("credit.no_buy", {"over": 10000, "years": 1}, "2020-11-16", ("fsc_demand", "fsc_0630"),
         note="신용대출이 1억원을 넘으면 그 대출을 받고 1년 동안 규제지역 집을 살 수 없다."),
    Rule("jeonse.recall", 30000, "2025-10-16", ("fsc_faq", "fsc_0630"),
         note="전세대출이 있는 사람이 투기과열지구의 3억원 넘는 아파트를 사면 등기하는 날 전세대출을 갚는다. 산 집에 "
              "세입자가 있으면 그 임대차와 내 전세대출 가운데 먼저 끝나는 날까지 미룬다."),
    # 방공제 — 세입자가 없어도 방 하나 몫의 최우선변제 보증금을 담보에서 뺀다
    Rule("room.deduct", {"high": 4800, "low": 2500, "high_in": _ALL_BUT_OSAN, "cap": 0.5}, "2023-02-21",
         ("small_deposit", "capital_area", "annex18"),
         note="과밀억제권역(수원·안양·과천·군포·의왕)과 용인·화성은 4,800만원, 오산은 2,500만원. 세입자의 보증금이 "
              "이보다 적어도 이 금액을 뺀다(시행세칙 별표 18 제4호)."),
    # ──────────────────────────────────────────────────────
    # 정책대출
    # ──────────────────────────────────────────────────────
    Rule("didimdol.terms",
         {"income": 6000, "income_first": 7000, "income_newlywed": 8500,
          "price": 50000, "price_family": 60000, "area": 85,
          "limit": 20000, "limit_first": 24000, "limit_family": 32000,
          "single": {"age": 30, "price": 30000, "area": 60, "limit": 15000, "limit_first": 20000},
          "ltv": 0.70, "dti": 0.60, "years": (10, 15, 20, 30)},
         "2025-06-28", ("didimdol", "newlywed", "fsc_0627", "fsc_faq"),
         note="한도는 6·27 뒤 값이다. 소득·집값·면적 요건의 시행일은 기금 페이지에 없다."),
    Rule("single_earner", {"didimdol": 6000, "bogeumjari": 7000}, "2026-10-19", ("single_did", "single_hf"),
         note="신혼가구는 합산 소득이 기준을 넘어도 신청인 한 사람의 소득이 이 아래면 된다. DTI 도 그 사람의 소득과 빚으로 본다."),
    Rule("didimdol.live", {"movein_months": 1, "live_years": 2}, "2025-06-28", ("didimdol", "fsc_0627")),
    Rule("fund.asset", 51100, "2026-01-01", ("asset26",), until="2026-12-31"),
    Rule("fund.asset", 53900, "2027-01-01", ("asset27",), until="2027-12-31",
         note="공지에 끝나는 날은 없다. 해마다 1월 1일에 바뀌어 왔으므로 그해 끝으로 적는다."),
    # (연소득이 이 값 이하면, 10·15·20·30년 금리)
    Rule("didimdol.rate", ((2000, (2.85, 2.95, 3.05, 3.10)), (4000, (3.20, 3.30, 3.40, 3.45)),
                           (7000, (3.55, 3.65, 3.75, 3.80)), (8500, (3.90, 4.00, 4.10, 4.15))),
         "2025-03-24", ("myhome_did", "didimdol")),
    Rule("newlywed.rate", ((2000, (2.55, 2.65, 2.75, 2.80)), (4000, (2.90, 3.00, 3.10, 3.15)),
                           (7000, (3.25, 3.35, 3.45, 3.50)), (8500, (3.60, 3.70, 3.80, 3.85))),
         "2025-03-24", ("hana_did", "newlywed"),
         note="칸마다의 값은 은행 공시로, 양 끝(2.55·3.85%)은 기금 페이지로 확인했다."),
    Rule("newborn.terms",
         {"income": 13000, "income_dual": 20000, "income_dual_each": 13000, "price": 90000, "area": 85, "limit": 40000,
          "ltv": 0.70, "dti": 0.60, "years": (10, 15, 20, 30), "birth_years": 2, "special_years": 5},
         "2025-06-28", ("newborn", "fsc_0627", "fsc_faq"),
         note="맞벌이 2억원은 부부가 각자 1.3억원 이하일 때만. 한도는 6·27 뒤 값이고 소득·집값·면적의 시행일은 찾지 못했다."),
    Rule("newborn.rate", ((2000, (1.80, 1.90, 2.00, 2.05)), (4000, (2.15, 2.25, 2.35, 2.40)),
                          (6000, (2.40, 2.50, 2.60, 2.65)), (8500, (2.65, 2.75, 2.85, 2.90)),
                          (10000, (2.90, 3.00, 3.10, 3.20)), (13000, (3.20, 3.30, 3.40, 3.50)),
                          (15000, (3.50, 3.60, 3.70, 3.80)), (17000, (3.85, 3.95, 4.05, 4.15)),
                          (20000, (4.20, 4.30, 4.40, 4.50))),
         "2025-03-24", ("myhome_baby", "hana_did"),
         note="특례금리는 처음 5년이다. 그 뒤에는 오른다."),
    Rule("bogeumjari.terms",
         {"income": 7000, "income_newlywed": 8500, "income_one": 9000, "income_two": 10000,
          "price": 60000, "limit": 36000, "limit_two": 40000, "limit_first": 42000,
          "ltv": 0.70, "ltv_regulated": 0.60, "dti": 0.60, "dti_regulated": 0.50,
          "exempt_income": 7000, "years": (10, 15, 20, 30), "child_under": 19},
         "2025-10-16", ("hf_rule", "fsc_faq", "hana_hf"),
         note="한도·소득·집값의 시행일은 찾지 못했다. 면적 제한이 없다. 규제지역이라도 생애최초와 "
              "실수요자(무주택·합산 7천만원 이하)는 LTV 70%·DTI 60% 다."),
    Rule("bogeumjari.dispose", {"years": 3, "ban_years": 3}, "2026-07-31", ("hf_rule",),
         note="1주택자가 받으면 실행일부터 이 안에 지금 집을 처분한다. 시작일은 확인한 업무처리기준의 시행일."),
    Rule("bogeumjari.rate", (5.00, 5.10, 5.15, 5.20), "2026-11-09", ("hf_rate",), until="2026-12-31"),
    Rule("bogeumjari.rate", (5.00, 5.10, 5.15, 5.20), "2027-01-01", ("hf_rate_jan", "hf_rate"),
         until="2027-01-31", grace=60, note="아낌e 기준. 달마다 새로 공시한다."),
    Rule("bogeumjari.rate_regulated", 0.2, "2026-07-31", ("hf_rule", "hf_zone_rate"),
         note="생애최초·실수요자에게도 붙는다. 시행일은 언론으로 확인했다."),
    # ──────────────────────────────────────────────────────
    # 취득세와 부대비용
    # ──────────────────────────────────────────────────────
    Rule("acq.standard", {"low": 60000, "high": 90000, "low_rate": 0.01, "high_rate": 0.03}, "2026-07-01",
         ("acq", "easylaw_tax"),
         note="시작일은 확인한 현행본의 시행일이다. 6억~9억 사이는 (집값×2/3억−3)%, 소수 넷째 자리로 반올림."),
    Rule("acq.heavy", {"mid": 0.08, "top": 0.12}, "2020-08-12", ("acq_heavy", "easylaw_tax")),
    Rule("acq.temp_years", {"both_regulated": 2, "else": 3}, "2026-10-01", ("acq_temp", "easylaw_tax"),
         note="2026-08-26 까지 계약하고 계약금을 낸 집은 모두 3년이다."),
    Rule("edu.standard", 0.1, "2026-07-01", ("edu",), note="취득세율의 10분의 1. 시작일은 현행본의 시행일."),
    Rule("edu.heavy", 0.004, "2026-07-01", ("edu", "easylaw_tax"), note="시작일은 현행본의 시행일."),
    Rule("rural", {"over": 85, "standard": 0.002, "mid": 0.006, "top": 0.010, "on_relief": 0.20}, "2026-05-12",
         ("rural", "rural_free", "easylaw_tax"),
         note="전용 85㎡ 이하는 비과세. 중과 때의 0.6·1.0% 는 조문의 식으로 계산한 값이다. 시작일은 현행본의 시행일."),
    Rule("relief.first", {"price": 120000, "amount": 200, "keep_years": 3, "lease_months": 12}, "2026-01-01",
         ("first",), until="2028-12-31"),
    Rule("relief.birth",
         {"price": 120000, "amount": 500, "keep_years": 3, "lease_months": 12, "within_years": 5, "before_years": 1,
          "one_home_months": 3,
          "born_since": "2024-01-01", "born_until": "2028-12-31"}, "2026-06-02", ("birth", "birth_from", "one_relief"),
         note="기한은 취득이 아니라 출산에 걸린다 — born_until 까지 낳고 낳은 날부터 5년 안에 사면 된다. 입양은 조문에 없다. "
              "생애최초와 겹치면 큰 것 하나만. 시작일은 현행본의 시행일."),
    # (거래금액이 이 값 미만이면, 요율, 한도) — 끝 칸은 그 위 전부
    Rule("broker", ((5000, 0.006, 25), (20000, 0.005, 80), (90000, 0.004, None), (120000, 0.005, None),
                    (150000, 0.006, None), (None, 0.007, None)), "2022-03-04", ("broker",),
         note="상한이다. 중개사무소가 있는 시·도의 조례를 따르므로 서울 사무소면 서울 조례다."),
    Rule("vat", 0.10, "2026-01-02", ("vat", "broker"), note="간이과세 사무소면 더 적다. 시작일은 현행본의 시행일."),
    # (적힌 금액이 이 값 이하면, 세액)
    Rule("stamp.sale", ((10000, 0), (100000, 15), (None, 35)), "2026-01-02", ("stamp", "stamp_free"),
         note="주택은 1억원 이하면 비과세. 파는 사람과 나누는 비율은 법에 없다. 시작일은 현행본의 시행일."),
    Rule("stamp.loan", ((5000, 0), (10000, 7), (100000, 15), (None, 35)), "2026-01-02",
         ("stamp", "stamp_free", "stamp_half"), note="고객이 절반을 낸다는 것은 은행 안내로 확인했다."),
    Rule("stamp.loan_share", 0.5, "2026-01-02", ("stamp_half",),
         note="법에는 나누는 비율이 없다. 은행 상품 안내의 '고객과 은행이 절반씩' 을 따른다."),
    # (시가표준액이 이 값 미만이면, 매입률)
    Rule("bond", ((2000, 0.0), (5000, 0.013), (10000, 0.014), (16000, 0.016), (26000, 0.018), (60000, 0.021),
                  (None, 0.026)), "2025-08-26", ("bond",),
         note="매매가가 아니라 공시가격에 곱한다. 산 채권을 바로 팔 때의 할인율은 날마다 바뀌어 표에 두지 않는다."),
    Rule("registry.fee", 1.8, "2026-11-23", ("registry",), note="서면 신청 기준. 시작일은 현행본의 시행일."),
)


@dataclass(frozen=True)
class Pending:
    """발표됐지만 확정을 확인하지 못한 것. **계산에 쓰지 않는다.**"""

    what: str
    touches: tuple[str, ...]  # 바뀔 규칙
    watch: str  # 이날부터 검진이 '확인할 것' 으로 알린다
    url: str


PENDING: tuple[Pending, ...] = (
    Pending("40세 미만 생애최초의 취득세 감면 한도 200만 → 300만원. 2026-12-29 국회를 통과해 "
            "12-31 정부로 이송됐고 공포는 확인하지 못했다",
            ("relief.first",), "2027-01-05",
            "https://community.lawmaking.go.kr/gcom/nsmLmSts/out/2224184/detailRP"),
    Pending("지방세법 개정안(의안 2224180). 2026-12-31 국회를 통과해 정부로 이송됐고 공포는 확인하지 못했다. 요약의 "
            "다주택자 항목이 잘려 있어 중과율이 그대로인지 봐야 한다",
            ("acq.heavy",), "2027-01-05",
            "https://community.lawmaking.go.kr/gcom/nsmLmSts/out/2224180/detailRP"),
    Pending("DSR 연소득 산정 변경 — 두 해 소득이 30% 넘게 차이 나면 세 해를 본다(20% 초과 두 해 평균은 이미 시행 중). "
            "시행일이 자료마다 다르다(1월 1일·25일). 보금자리론도 같이 바뀐다는 보도가 있다",
            ("dsr.income_average", "bogeumjari.terms"), "2027-01-01", K + "148970085"),
    Pending("다주택자의 세 낀 집을 살 때 전입을 미뤄 주던 것이 2026-12-31 에 끝났다 — 연장됐는지",
            ("loan.movein_defer",), "2027-01-05", "https://www.fsc.go.kr/po020201/87058"),
    Pending("2027년 가계부채 관리방안 — 정부가 경제정책방향에서 2월에 내겠다고 했다. LTV·한도·DSR 이 바뀔 수 있다",
            ("ltv.regulated.homeless", "cap.price", "dsr.bank"), "2027-02-15",
            "https://www.ajunews.com/view/20261221213540440"),
)


class RuleGap(LookupError):
    """그날의 규칙을 모른다 — 끝났거나, 아직 시작하지 않았거나, 모은 적이 없다."""

    def __init__(self, rule_id: str, on: str):
        super().__init__(f"{on} 의 규칙을 모릅니다: {rule_id}")
        self.rule_id, self.on = rule_id, on


def _add(day: str, n: int) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=n)).isoformat()


def versions(rule_id: str) -> list[Rule]:
    found = sorted((r for r in RULES if r.id == rule_id), key=lambda r: r.since)
    if not found:
        raise KeyError(rule_id)  # 오타다. '모르는 날' 과 섞이면 안 된다
    return found


def get(rule_id: str, on: str) -> Rule:
    """`on`(YYYY-MM-DD) 에 유효한 규칙. 없으면 `RuleGap`."""
    if dt.date.fromisoformat(on).isoformat() != on:  # '20261231' 도 받는데, 문자열로 견주면 어느 날보다도 앞이거나 뒤다
        raise ValueError(f"날짜는 YYYY-MM-DD 로 적습니다: {on}")
    live = [r for r in versions(rule_id)
            if r.since <= on and (r.until is None or on <= _add(r.until, r.grace))]
    if not live:
        raise RuleGap(rule_id, on)
    return live[-1]


def attention(today: str) -> list[str]:
    """사람이 봐야 할 것 — 끝난 규칙, 곧 끝날 규칙, 확인한 지 오래된 표, 볼 날이 된 미확정 규칙. 검진이 찍는다."""
    out = []
    waiting = {t for p in PENDING for t in p.touches}  # 볼 날을 따로 잡아 둔 것은 아래에서 한 번만 알린다
    for rule_id in dict.fromkeys(r.id for r in RULES):
        last = versions(rule_id)[-1]
        if last.until is None or last.final or rule_id in waiting:
            continue
        if last.until < today:
            rest = f"지난 값을 {_add(last.until, last.grace)} 까지 씁니다" if today <= _add(last.until, last.grace) \
                else "그 뒤 값을 모릅니다"
            out.append(f"{rule_id} 이 {last.until} 에 끝났습니다 — {rest}")
        elif last.grace == 0 and last.until <= _add(today, SOON_DAYS):
            out.append(f"{rule_id} 이 {last.until} 에 끝납니다 — 연장·새 값을 확인합니다")
    age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(CHECKED)).days
    if age > CHECK_DAYS:
        out.append(f"규칙표를 원문과 맞춰 본 지 {age}일 됐습니다(한계 {CHECK_DAYS}일)")
    out += [f"확인할 것: {p.what}" for p in PENDING if p.watch <= today]
    return out
