/**
 * 집 구하기 탭의 목록 — 집을 살 때의 굵직한 결정마다, 그 결정을 설명하는 글로 잇는다(2026-12-02 grill,
 * docs/screens/design.md '집 구하기는 링크 목록이다').
 *
 * **결정 하나 = 블로그 글 하나.** 글은 사용자의 블로그(osmin625.github.io)에 쓰고 이 탭은 링크만 건다. 블로그 글이 아직
 * 없는 결정은 `post` 가 비어 있고, 그동안 **임시 바깥 자료** `links` 를 보인다. 글이 나오면 `post` 에 주소 한 줄만 채운다
 * — 바깥 자료는 그 글의 출처로 옮겨 가고 여기서는 지워도 된다.
 *
 * **바깥 자료는 공신력 순으로 골랐다.** 공공기관(국토교통부·주택도시기금·주택금융공사·생활법령·지자체)의 제도 설명과
 * 조회 서비스가 먼저, 그다음 이름 있는 매체·금융사(KBS·한국경제·KB국민은행·NH농협은행·한국금융연수원), 개인 채널은
 * 누구인지 밝힐 수 있는 전문가(변호사·행정사)만. 영상은 채널 이름을 oEmbed 로 확인해 `by` 에 적었다.
 *
 * **숫자는 적지 않는다.** 대출 한도·세율·감면액·중개보수 요율·규제 지역은 정책으로 바뀐다 — 한 줄(`one`)과 고른 까닭
 * (`why`)에는 무엇을 다루는지만 적고 값은 원문에서 본다(루트 CLAUDE.md '화면 문구에는 시간이 지나도 맞는 것만'). 기사·영상은
 * 그때의 제도를 말하므로 `when`(YYYY-MM)을 붙여 화면이 날짜를 보인다.
 *
 * 주소는 기억이 아니라 열어 보고 넣었다(2026-12-02). 링크가 살아 있는지는 `scripts/probe_guide_links.py`, 목록이
 * 온전한지(묶음·종류·https·이어 보기 탭)는 `scripts/verify_guide.py` 가 본다.
 *
 * 한 결정의 꼴:
 *   id · group        id 는 탭 안에서 하나 — 카드 링크(`#buy-guide/<id>`)가 된다
 *   title · one       결정(질문 꼴) · 무엇을 정하는지 한 줄
 *   post              블로그 글 주소. 없으면 null — 화면이 '글 준비 중' 과 임시 자료를 보인다
 *   see               이 앱의 탭으로 이어지면 [{ href: '#탭' 또는 '#탭/그림', label }]
 *   links             [{ kind: official|post|video, title, by, url, why, when? }] — 임시 바깥 자료 3~5개
 */
export const BLOG = 'https://osmin625.github.io/'

export const GROUPS = [
  { id: 'budget', label: '예산·대출' },
  { id: 'type', label: '매물 유형·입지' },
  { id: 'timing', label: '사는 시점' },
  { id: 'contract', label: '계약·잔금 위험' },
]

export const KINDS = { official: '공식', post: '글', video: '영상' }

export const DECISIONS = [
  // ── 예산·대출 ───────────────────────────────────────────
  {
    id: 'afford', group: 'budget',
    title: '얼마까지 살 수 있나',
    one: '집값 상한은 내 돈과 빌릴 수 있는 돈의 합이다. 은행은 집값 대비 비율(LTV)과 소득 대비 한 해 상환액(DSR)을 함께 보고 작은 쪽까지 빌려준다.',
    post: null,
    see: [{ href: '#tenure', label: '매매·전세·월세 — 같은 집의 월 비용' }],
    links: [
      {
        kind: 'post', title: 'LTV, DTI, DSR 계산, 주택담보대출 기본 용어 짚고가기', by: 'KB국민은행 · KB의 생각',
        url: 'https://kbthink.com/loan-guide/ltv-dti-dsr.html',
        why: '세 비율이 각각 무엇을 막는지와 계산식.',
      },
      {
        kind: 'video', title: '스트레스 DSR ‘완전체’ 확정…대출 얼마나 줄어드나?', by: 'KBS News', when: '2025-05',
        url: 'https://www.youtube.com/watch?v=WTX5LjF6f3E',
        why: '금리가 오른다고 가정해 한도를 줄이는 스트레스 DSR 의 원리.',
      },
      {
        kind: 'video', title: '[3분부동산] LTV 70% 시대의 내집마련 시나리오', by: '집코노미 (한국경제)',
        url: 'https://www.youtube.com/watch?v=FRB5JPJCwrA',
        why: 'LTV 와 DSR 가운데 어느 쪽이 실제로 한도를 막는지 예시로.',
      },
    ],
  },
  {
    id: 'loan', group: 'budget',
    title: '어떤 대출을 쓰나',
    one: '조건이 맞으면 정책 대출(디딤돌·보금자리론)이 먼저고, 아니면 은행 주택담보대출이다. 고정·변동 금리와 갚는 방식도 이때 정한다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '기금e든든 — 디딤돌 대출 조건·신청', by: '국토교통부 주택도시기금',
        url: 'https://enhuf.molit.go.kr',
        why: '정책 대출의 소득·집값·한도 조건과 금리를 원문으로.',
      },
      {
        kind: 'official', title: '보금자리론 상품 안내', by: '한국주택금융공사',
        url: 'https://hf.go.kr/ko/sub01/sub01_01_02.do',
        why: '장기 고정금리 정책 대출의 대상·한도·종류.',
      },
      {
        kind: 'official', title: '주택 구입자금 대출 안내', by: '경기도 경기주거복지포털',
        url: 'https://housing.gg.go.kr/html/24208.do',
        why: '디딤돌·보금자리론을 한 쪽에 견준 경기도 안내.',
      },
    ],
  },
  {
    id: 'cost', group: 'budget',
    title: '사는 데 드는 돈',
    one: '집값 말고도 취득세·중개보수·등기 비용·이사비가 든다. 생애 처음 사는 집이면 취득세 감면을 받을 수 있다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '위택스 — 취득세 미리 계산', by: '행정안전부',
        url: 'https://www.wetax.go.kr',
        why: '취득세를 신고 전에 계산해 보고 납부까지 한다.',
      },
      {
        kind: 'official', title: '생애 첫 주택, 나이·결혼여부 관계없이 취득세 감면', by: '대한민국 정책브리핑', when: '2022-06',
        url: 'https://www.korea.kr/news/policyNewsView.do?newsId=148875807',
        why: '생애최초 감면이 생긴 때의 정부 설명 — 한도·기한은 그 뒤 바뀌었을 수 있다.',
      },
      {
        kind: 'post', title: '생애최초 취득세 감면 — 오피스텔 먼저 사면 아파트는?', by: 'KB국민은행 · KB의 생각',
        url: 'https://kbthink.com/realestate/basics/first-home-acquisition-tax.html',
        why: '감면을 못 받게 되는 흔한 경우(먼저 산 오피스텔·분양권).',
      },
      {
        kind: 'official', title: '경기도 부동산 중개보수 요율표', by: '수원시',
        url: 'https://www.suwon.go.kr/sw-www/deptHome/dep_city/city03/city03_04.jsp',
        why: '경기도 조례의 상한 요율 — 상한이지 정해진 값이 아니다.',
      },
    ],
  },

  // ── 매물 유형·입지 ──────────────────────────────────────
  {
    id: 'new-old', group: 'type',
    title: '신축·구축·분양권 가운데 무엇을',
    one: '지어진 집을 사면 바로 들어가고, 분양권·입주권은 몇 년 뒤의 새 집을 지금 값으로 산다. 세금과 대출이 다르게 붙는다.',
    post: null,
    see: [{ href: '#micro', label: '단지 요인 — 연식이 값에 얼마나' }],
    links: [
      {
        kind: 'official', title: '청약홈', by: '한국부동산원',
        url: 'https://www.applyhome.co.kr',
        why: '새 아파트 분양 공고·청약 자격 확인과 신청.',
      },
      {
        kind: 'video', title: '신축 아파트 투자 방법, 분양권과 입주권 차이', by: '집변호사 해결사쪼변 (부동산 전문 변호사)',
        url: 'https://www.youtube.com/watch?v=mYNfaBpoy7s',
        why: '분양권(청약 당첨)과 입주권(조합원)이 법적으로 어떻게 다른가.',
      },
      {
        kind: 'official', title: '부동산 매매 — 찾기 쉬운 생활법령', by: '법제처',
        url: 'https://www.easylaw.go.kr/CSP/CsmMain.laf?csmSeq=649',
        why: '지어진 집을 살 때의 절차 전체를 법령 기준으로.',
      },
    ],
  },
  {
    id: 'rebuild', group: 'type',
    title: '재건축 아파트를 살까',
    one: '낡은 아파트를 소유자들이 조합을 만들어 허물고 다시 짓는다. 몇 단계 인가를 거치는 동안 시간·분담금·조합원 자격이 위험이다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '주택 재건축 — 정책정보', by: '국토교통부',
        url: 'https://www.molit.go.kr/USR/policyData/m_34681/dtl.jsp?id=544',
        why: '사업의 목적·대상·절차를 법 기준으로 한 쪽에.',
      },
      {
        kind: 'official', title: '재건축사업이란?', by: '서울시 정비사업 정보몽땅',
        url: 'https://cleanup.seoul.go.kr/cleanup/view/rebuild.do',
        why: '안전진단부터 입주까지 단계별 설명. 서울 기준이지만 절차는 같은 법이다.',
      },
      {
        kind: 'video', title: '재건축 / 재개발 / 지역주택조합 확실히 구분하는 법!', by: 'KB부동산TV',
        url: 'https://www.youtube.com/watch?v=yttmifYOVA4',
        why: '이름이 비슷한 세 사업이 누가·무엇을 하는지.',
      },
      {
        kind: 'post', title: '재건축·재개발의 위험…새 아파트 무조건 받는 것 아냐', by: '한국경제', when: '2026-08',
        url: 'https://www.hankyung.com/article/2026081407976',
        why: '사도 조합원 지위가 안 따라오는 경우를 변호사가 짚는다.',
      },
    ],
  },
  {
    id: 'redevelop', group: 'type',
    title: '재개발 구역의 집을 살까',
    one: '낡은 주택가를 도로·상하수도까지 새로 깔아 아파트 단지로 바꾼다. 재건축보다 공공성이 커 절차가 길고, 무엇을 사야 새 집을 받는지가 까다롭다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '주택 재개발 — 정책정보', by: '국토교통부',
        url: 'https://www.molit.go.kr/USR/policyData/m_34681/dtl.jsp?id=543',
        why: '사업의 목적과 기본계획부터 관리처분까지의 절차.',
      },
      {
        kind: 'official', title: '재개발사업이란?', by: '서울시 정비사업 정보몽땅',
        url: 'https://cleanup.seoul.go.kr/cleanup/view/redevelop.do',
        why: '재개발의 법적 정의와 단계별 설명.',
      },
      {
        kind: 'video', title: '부캐스트 EP.6 — 재건축·재개발 권리와 세금 완전 정복', by: 'NH농협은행 (변호사·세무사 출연)',
        url: 'https://www.youtube.com/watch?v=Lq6gYDHHu3E',
        why: '입주권·현금청산·세금 — 무엇을 사야 권리가 생기는가.',
      },
      {
        kind: 'video', title: '재개발과 재건축의 차이점과 절차?', by: '다올행정사 박유봉 (행정사)',
        url: 'https://www.youtube.com/watch?v=U93ULz0XFzg',
        why: '두 사업의 대상·절차가 어디서 갈리는지.',
      },
    ],
  },
  {
    id: 'remodel', group: 'type',
    title: '리모델링 단지를 살까',
    one: '허물지 않고 뼈대를 남긴 채 늘리거나 고친다. 재건축보다 연한·동의 문턱이 낮지만 늘릴 수 있는 세대가 적어 사업성이 다르다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '공동주택 리모델링이란?', by: '서울시 정비사업 정보몽땅',
        url: 'https://cleanup.seoul.go.kr/cleanup/view/remodeling.do',
        why: '주택법의 리모델링 정의, 수직·수평 증축, 허가 절차.',
      },
      {
        kind: 'video', title: '[이달의 KBI Tube] 아파트 리모델링과 재건축의 차이', by: '한국금융연수원',
        url: 'https://www.youtube.com/watch?v=6ZJfj9zY1JA',
        why: '용적률·공사 기간·진단 절차가 재건축과 어떻게 다른지.',
      },
      {
        kind: 'video', title: '[3분부동산] 리모델링 할까 재건축 할까', by: '집코노미 (한국경제)',
        url: 'https://www.youtube.com/watch?v=AfDI2EAR9Rk',
        why: '같은 단지가 두 길 가운데 무엇을 고르는지와 그 셈법.',
      },
    ],
  },
  {
    id: 'location', group: 'type',
    title: '입지를 무엇으로 저울질하나',
    one: '출퇴근·교통·학군·생활 편의 가운데 나에게 무엇이 먼저인지 정하고, 그 기준으로 후보 지역을 좁힌다.',
    post: null,
    see: [{ href: '#micro', label: '단지 요인 — 역·강남 접근이 값에' }],
    links: [
      {
        kind: 'official', title: '토지이음 — 용도지역·도시계획 열람', by: '국토교통부',
        url: 'https://www.eum.go.kr',
        why: '주변 땅이 무엇으로 쓰이게 정해졌는지(개발 계획·규제).',
      },
      {
        kind: 'official', title: '학교알리미', by: '교육부',
        url: 'https://www.schoolinfo.go.kr',
        why: '배정될 학교의 학생 수·학급당 인원 같은 공시 정보.',
      },
      {
        kind: 'official', title: 'KB부동산 데이터허브', by: 'KB국민은행',
        url: 'https://data.kbland.kr',
        why: '지역별 시세·인구·입주 물량을 한곳에서 견준다.',
      },
    ],
  },
  {
    id: 'unit', group: 'type',
    title: '단지·평형·층·향을 고르고 임장하기',
    one: '같은 지역 안에서 단지 규모·관리 상태·평면·층·향이 값과 살기 편함을 가른다. 서류로 걸러 두고 현장에서 확인한다.',
    post: null,
    see: [{ href: '#model', label: '분해 모델 — 층·면적이 값에' }],
    links: [
      {
        kind: 'official', title: '공동주택관리정보시스템(K-apt)', by: '국토교통부·한국부동산원',
        url: 'https://www.k-apt.go.kr',
        why: '단지의 관리비·장기수선충당금·세대수·준공일.',
      },
      {
        kind: 'official', title: '세움터 — 건축물대장 열람', by: '국토교통부',
        url: 'https://cloud.eais.go.kr',
        why: '전용면적·층수·위반건축물 여부를 서류로.',
      },
      {
        kind: 'video', title: '부동산에 집 보러 갈 때 반드시 확인해야 할 2가지', by: '내집마련코치 시경인',
        url: 'https://www.youtube.com/watch?v=uU-xjNWs4zI',
        why: '집을 보러 갔을 때 놓치기 쉬운 확인 항목.',
      },
    ],
  },

  // ── 사는 시점 ───────────────────────────────────────────
  {
    id: 'when', group: 'timing',
    title: '지금 살까 기다릴까',
    one: '금리·입주 물량·거래량 같은 흐름이 지금 어디쯤인지 본다. 시점을 맞히기보다, 그 흐름이 내 대출과 입주 시기에 무엇을 뜻하는지를 본다.',
    post: null,
    see: [
      { href: '#regime', label: '거시 — 요인과 매매지수 한 그림' },
      { href: '#supply', label: '공급 — 입주 물량·미분양' },
    ],
    links: [
      {
        kind: 'official', title: '부동산통계정보시스템(R-ONE)', by: '한국부동산원',
        url: 'https://www.reb.or.kr/r-one',
        why: '공표 매매·전세 가격지수, 미분양, 거래량의 원천.',
      },
      {
        kind: 'official', title: '한국은행 기준금리 추이', by: '한국은행',
        url: 'https://www.bok.or.kr/portal/singl/baseRate/list.do?dataSeCd=01&menuNo=200643',
        why: '기준금리가 언제 얼마나 바뀌었나와 다음 결정 회의 일정.',
      },
      {
        kind: 'official', title: 'KB부동산 데이터허브', by: 'KB국민은행',
        url: 'https://data.kbland.kr',
        why: '매수 심리·전세가율 같은 민간 시장 지표.',
      },
    ],
  },
  {
    id: 'price', group: 'timing',
    title: '이 값이 적정한가',
    one: '같은 단지·같은 평형의 최근 실거래와 견주고, 층·향·시점을 맞춰 본다. 호가는 파는 사람의 희망이지 시세가 아니다.',
    post: null,
    see: [
      { href: '#macro', label: '시군구 가격' },
      { href: '#ranking', label: '호가 분석 — 매물마다 적정가와 견주기' },
    ],
    links: [
      {
        kind: 'official', title: '실거래가 공개시스템', by: '국토교통부',
        url: 'https://rt.molit.go.kr',
        why: '신고된 실제 거래 가격 — 이 앱도 이것을 받는다.',
      },
      {
        kind: 'official', title: '부동산공시가격 알리미', by: '국토교통부·한국부동산원',
        url: 'https://www.realtyprice.kr',
        why: '공동주택 공시가격 — 세금의 기준이고 시세의 아래쪽 눈금.',
      },
      {
        kind: 'official', title: 'KB부동산 데이터허브', by: 'KB국민은행',
        url: 'https://data.kbland.kr',
        why: '은행이 대출 한도에 쓰는 KB 시세.',
      },
    ],
  },

  // ── 계약·잔금 위험 ──────────────────────────────────────
  {
    id: 'precheck', group: 'contract',
    title: '계약 전에 무엇을 확인하나',
    one: '등기부로 진짜 주인·근저당·가압류를, 건축물대장으로 면적·위반 여부를, 토지거래허가구역인지를 계약금 넣기 전에 본다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '인터넷등기소 — 등기사항증명서 열람', by: '대법원',
        url: 'https://www.iros.go.kr',
        why: '소유자·근저당·압류를 계약 직전과 잔금 직전에 한 번씩.',
      },
      {
        kind: 'official', title: '부동산 매매 — 찾기 쉬운 생활법령', by: '법제처',
        url: 'https://www.easylaw.go.kr/CSP/CsmMain.laf?csmSeq=649',
        why: '계약 전 준비·허가·계약 체결·신고를 법령 순서대로.',
      },
      {
        kind: 'official', title: '토지이음 — 토지거래허가구역 확인', by: '국토교통부',
        url: 'https://www.eum.go.kr',
        why: '허가구역이면 허가 없이 맺은 계약은 효력이 없다.',
      },
      {
        kind: 'video', title: '등기부 등본 보는 법, 이 영상 하나로 제발 끝내세요!', by: '차순희 낙찰노트',
        url: 'https://www.youtube.com/watch?v=Lu6O2-qmWho',
        why: '갑구·을구를 실제 등기부로 읽는 법.',
      },
    ],
  },
  {
    id: 'tenant', group: 'contract',
    title: '세입자가 있는 집과 계약서 특약',
    one: '세입자가 있으면 보증금과 임대인 지위가 같이 넘어오고, 갱신요구권 때문에 들어갈 날이 밀릴 수 있다. 약속은 특약으로 적는다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '주택임대차 — 찾기 쉬운 생활법령', by: '법제처',
        url: 'https://easylaw.go.kr/CSP/CsmMain.laf?csmSeq=629',
        why: '대항력·갱신요구·임대인 지위 승계의 법 기준.',
      },
      {
        kind: 'post', title: '전세 낀 집 샀다가 입주 2년 밀릴 수도…계약 전 따져볼 날짜들', by: '한국경제', when: '2026-09',
        url: 'https://www.hankyung.com/article/202609033136i',
        why: '만료일·잔금일·갱신요구 기간을 어떻게 맞추나.',
      },
      {
        kind: 'official', title: '부동산거래 전자계약시스템', by: '국토교통부',
        url: 'https://irts.molit.go.kr',
        why: '표준 계약서 양식과 전자 계약 — 거래 신고가 함께 된다.',
      },
    ],
  },
  {
    id: 'closing', group: 'contract',
    title: '잔금·등기·입주',
    one: '잔금날 대출이 실행되고 소유권 이전 등기를 낸다. 거래 신고와 전입 신고에는 기한이 있다.',
    post: null,
    see: [],
    links: [
      {
        kind: 'official', title: '부동산거래관리시스템 — 거래 신고', by: '국토교통부',
        url: 'https://rtms.molit.go.kr',
        why: '매매 계약 신고를 기한 안에(중개 거래면 중개사가 한다).',
      },
      {
        kind: 'official', title: '인터넷등기소 — 전자 등기 신청', by: '대법원',
        url: 'https://www.iros.go.kr',
        why: '소유권 이전 등기를 직접 낼 때.',
      },
      {
        kind: 'official', title: '정부24 — 전입 신고', by: '행정안전부',
        url: 'https://www.gov.kr',
        why: '이사한 날부터 기한 안에 — 대출 실거주 요건의 증빙이기도 하다.',
      },
    ],
  },
]

/** 검색 — 결정 이름·한 줄·자료 제목·낸 곳에서 찾는다. 띄어쓰기·대소문자·점은 무시한다. */
export function search(q) {
  const norm = (s) => s.toLowerCase().replace(/[\s·().,'"’‘—–\-?!]/g, '')
  const k = norm(q)
  if (!k) return DECISIONS
  return DECISIONS.filter((d) => norm(`${d.title}${d.one}${d.links.map((l) => l.title + l.by).join('')}`).includes(k))
}
