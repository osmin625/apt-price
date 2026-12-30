/**
 * 보고서 탭의 목록 — 시장이 자주 인용하는 경제·투자 보고서를 한곳에 모았다(2026-11-29 요청 — "미란보고서, KPMG 경제
 * 보고서 등의 유명한 보고서들을 총집합", docs/stock/reports.md).
 *
 * **이 파일은 링크 목록이지 내용 요약이 아니다**(최신 판의 내용은 digest.js 가 판 날짜와 함께 따로 든다). 보고서의 결론(성장률 몇 %, 목표치 얼마)은 판마다 바뀐다 — 화면에 적으면 그날에
 * 멈춘다(루트 CLAUDE.md '화면 문구에는 시간이 지나도 맞는 것만'). 그래서 한 줄에는 **무엇을 다루는 보고서인지**,
 * 읽을 점에는 **어떻게 읽나**만 적고 결론은 원문에서 본다. 단발 보고서(미란 보고서 같은)는 내용이 고정이라 주장의 뼈대를
 * 적어도 된다.
 *
 * **주소는 정기 보고서면 그 시리즈의 목록 페이지**로 둔다 — 판 하나를 걸면 다음 판이 나오는 순간 낡는다. 목록이 따로 없는
 * 곳(BIS·IEA·WEF·딜로이트·UBS)만 판 하나를 걸고 `link` 에 몇 년 판인지 적는다. 그런 줄은 해가 바뀌면 손봐야 한다 —
 * `scripts/probe_report_links.py` 가 판 링크를 따로 찍는다.
 *
 * 주소는 기억이 아니라 열어 보고 넣었다(2026-11-29, docs/stock/reports.md '링크 확인'). 처음 떠올린 주소 가운데
 * 열 곳 남짓이 404 이거나 엉뚱한 곳으로 갔다(BIS·UBS·모건스탠리·ISM·KDI 월간 동향 등). 스크립트 요청을 막는 곳
 * (OECD·CBO·S&P·IEA 등 — 403)은 검색 색인에 그 주소가 있는 것으로 확인했다.
 *
 * 한 줄의 꼴:
 *   id · group · region       id 는 탭 전체에서 하나. region 순서(미국 → 세계 → 유럽 → 일본 → 한국)는 묶음 안의 화면 순서다
 *                             — 주식은 미국을 먼저 보여 준다(backend/app/stock/CLAUDE.md '미국이 먼저다'). verify_reports 가 본다
 *   name · en · by            화면 이름 · 원래 이름 · 낸 곳(사람이면 그때 소속)
 *   kind · when               'regular'(정기 — when 은 주기) | 'once'(단발 — when 은 'YYYY-MM' 또는 'YYYY')
 *   one · read                카드 한 줄 · 읽는 법(줄 몇 개)
 *   url · link                공식 주소 · 단추 글자(없으면 정기는 '목록', 단발은 '원문')
 *   see                       이 앱의 다른 탭과 이어지면 { href: '#탭', label }
 */
export const REGIONS = [
  { id: 'us', label: '미국' },
  { id: 'world', label: '세계' },
  { id: 'eu', label: '유럽' },
  { id: 'jp', label: '일본' },
  { id: 'kr', label: '한국' },
]

export const GROUPS = [
  { id: 'outlook', label: '경제 전망' },
  { id: 'central', label: '중앙은행' },
  { id: 'policy', label: '정책·재정·통상' },
  { id: 'house', label: '운용사·투자은행' },
  { id: 'classic', label: '투자자 서한·고전' },
  { id: 'survey', label: '설문·스코어카드·실시간 추정' },
  { id: 'industry', label: '기술·에너지·위험' },
]

export const ITEMS = [
  // ── 경제 전망 ───────────────────────────────────────────
  {
    id: 'kpmg-us', group: 'outlook', region: 'us',
    name: 'KPMG 미국 경제 전망', en: 'KPMG Economics — Economic Compass', by: 'KPMG 미국 (수석 이코노미스트 다이앤 스웡크 팀)',
    kind: 'regular', when: '매달',
    one: '미국의 성장·고용·물가·연준 금리를 KPMG 미국 이코노미스트들이 매달 내다본다.',
    read: [
      '같은 팀이 중앙은행 일정 정리(Central Bank Scanner)와 세계 경제 요약(Global Navigator)도 낸다 — 목록 페이지에 함께 있다.',
      '전망 숫자보다 전망을 바꾼 이유(관세·이민·재정)를 적은 부분이 읽을거리다.',
    ],
    url: 'https://kpmg.com/us/en/articles/kpmg-economics.html',
  },
  {
    id: 'imf-weo', group: 'outlook', region: 'world',
    name: 'IMF 세계경제전망', en: 'World Economic Outlook', by: '국제통화기금(IMF)',
    kind: 'regular', when: '연 2회(4·10월) + 1·7월 수정',
    one: '나라별 성장률·물가 전망을 같은 가정으로 맞춰 내는, 가장 많이 인용되는 세계 전망.',
    read: [
      '"IMF 가 성장률을 내렸다" 는 기사의 출처다. 뉴스가 되는 것은 수준보다 이전 판과의 차이(수정 폭)다.',
      '부록 통계(WEO 데이터베이스)는 1980년부터 나라별 계열을 내려받을 수 있다.',
    ],
    url: 'https://www.imf.org/en/Publications/WEO',
  },
  {
    id: 'imf-gfsr', group: 'outlook', region: 'world',
    name: 'IMF 국제금융안정보고서', en: 'Global Financial Stability Report', by: '국제통화기금(IMF)',
    kind: 'regular', when: '연 2회(4·10월)',
    one: '세계경제전망의 금융 쪽 짝 — 자산 고평가·레버리지·자금 경색 위험을 짚는다.',
    read: [
      '세계경제전망과 같은 주에 나온다. 둘을 함께 보면 "경기" 와 "금융 여건" 을 나눠 읽을 수 있다.',
      '지수 분석 탭의 금융여건지수·신용 스프레드가 이 보고서가 다루는 위험의 시장 쪽 눈금이다.',
    ],
    url: 'https://www.imf.org/en/Publications/GFSR',
    see: { href: '#index-analysis', label: '지수 분석 — 위험·여건 지표' },
  },
  {
    id: 'oecd-eo', group: 'outlook', region: 'world',
    name: 'OECD 경제전망', en: 'OECD Economic Outlook', by: '경제협력개발기구(OECD)',
    kind: 'regular', when: '연 2회(6·11월 무렵) + 3·9월 중간 전망',
    one: '회원국을 나라별 장으로 하나씩 다루는 전망 — 올해·내년, 11월 판은 내후년까지.',
    read: [
      '한국 장이 따로 있어 국내 기관 전망과 나란히 견주기 좋다.',
      '중간 전망(Interim)은 주요국 숫자만 고친다.',
    ],
    url: 'https://www.oecd.org/en/publications/serials/oecd-economic-outlook_g1ghgh13.html',
  },
  {
    id: 'wb-gep', group: 'outlook', region: 'world',
    name: '세계은행 세계경제전망', en: 'Global Economic Prospects', by: '세계은행',
    kind: 'regular', when: '연 2회(1·6월)',
    one: '신흥·개발도상국에 무게를 둔 세계 전망.',
    read: ['IMF 와 이름이 비슷하지만 다른 보고서다. 원자재 수출국·저소득국 장이 두껍다.'],
    url: 'https://www.worldbank.org/en/publication/global-economic-prospects',
  },
  {
    id: 'bis-aer', group: 'outlook', region: 'world',
    name: 'BIS 연차경제보고서', en: 'Annual Economic Report', by: '국제결제은행(BIS)',
    kind: 'regular', when: '해마다 6월 말',
    one: '"중앙은행들의 은행" 이 한 해의 통화·금융 정책 과제를 정리한다.',
    read: [
      '중앙은행가들이 서로에게 하는 말에 가깝다 — 인플레이션·부채·금융 안정을 길게 본다.',
      '분기마다 내는 BIS 계간 리뷰(Quarterly Review)는 국제 자금 흐름 통계를 함께 싣는다.',
    ],
    url: 'https://www.bis.org/publ/arpdf/ar2026e.htm', link: '2026년 판',
  },
  {
    id: 'kpmg-geo', group: 'outlook', region: 'world',
    name: 'KPMG 세계 경제·지정학 전망', en: 'Global Economic and Geopolitical Outlook', by: 'KPMG 인터내셔널 (지역 수석 이코노미스트들)',
    kind: 'regular', when: '정기 웹캐스트 + 요약본',
    one: '미주·아시아태평양·유럽 수석 이코노미스트가 지역별 전망과 지정학 위험을 함께 다룬다.',
    read: [
      '예전에는 연 2회 보고서(Global Economic Outlook)로 냈고, 지금은 정기 웹캐스트와 요약본(recap)으로 낸다.',
      'IMF·OECD 같은 기관 전망과 달리 경영자 눈높이다 — 공급망·비용·투자 판단에 무엇이 걸리나를 묻는다.',
    ],
    url: 'https://kpmg.com/xx/en/what-we-do/industries/global-economic-outlook.html', link: '안내',
  },
  {
    id: 'deloitte-geo', group: 'outlook', region: 'world',
    name: '딜로이트 세계 경제 전망', en: 'Global Economic Outlook', by: '딜로이트 인사이트',
    kind: 'regular', when: '해마다',
    one: '딜로이트 이코노미스트들의 나라·지역별 전망 묶음.',
    read: ['KPMG 와 같은 회계·컨설팅 법인의 전망이다 — 기업 고객이 읽는 것을 전제로 업종 이야기가 많다.'],
    url: 'https://www.deloitte.com/global/en/insights/topics/economy/global-economic-outlook-2026.html', link: '2026년 판',
  },
  {
    id: 'kdi-outlook', group: 'outlook', region: 'kr',
    name: 'KDI 경제전망', en: 'KDI Economic Outlook', by: '한국개발연구원(KDI)',
    kind: 'regular', when: '연 2회(상·하반기)',
    one: '국책 연구원이 내는 한국 성장·물가·고용 전망.',
    read: ['한국은행 경제전망보고서와 시점이 엇갈린다 — 둘의 차이가 곧 전망의 불확실성이다.'],
    url: 'https://www.kdi.re.kr/research/economy',
  },
  {
    id: 'samjong-kpmg', group: 'outlook', region: 'kr',
    name: '삼정KPMG 인사이트', en: 'Samjong KPMG Insights', by: '삼정KPMG 경제연구원',
    kind: 'regular', when: '수시',
    one: 'KPMG 한국 회원사의 산업·경제 보고서 — 한국 기업 눈높이로 본 업종 전망.',
    read: ['세계 전망은 KPMG 인터내셔널 것을 옮기고, 업종·규제 보고서는 한국에서 따로 쓴다.'],
    url: 'https://kpmg.com/kr/ko/insights.html',
  },

  // ── 중앙은행 ───────────────────────────────────────────
  {
    id: 'fed-sep', group: 'central', region: 'us',
    name: 'FOMC 경제전망 요약 (점도표)', en: 'Summary of Economic Projections', by: '연방공개시장위원회(FOMC)',
    kind: 'regular', when: '연 4회(3·6·9·12월 회의)',
    one: '위원 각자가 본 성장·실업·물가와 적정 금리 — 점도표가 여기서 나온다.',
    read: [
      '점 하나는 위원 한 명의 생각이지 약속이 아니다. 시장은 중앙값이 지난번보다 어디로 움직였나를 본다.',
      '회의 일정 페이지에서 회의마다 성명·의사록·전망(해당 회의)을 연다.',
    ],
    url: 'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm', link: '회의 일정',
  },
  {
    id: 'fed-mpr', group: 'central', region: 'us',
    name: '연준 통화정책보고서', en: 'Monetary Policy Report', by: '연준 이사회',
    kind: 'regular', when: '연 2회(의장 의회 증언 때)',
    one: '연준이 의회에 내는 정책 설명서 — 왜 금리를 그렇게 정했나.',
    read: ['본문 뒤 상자(box) 글이 그때 연준이 고민한 주제를 따로 푼다.'],
    url: 'https://www.federalreserve.gov/monetarypolicy/publications/mpr_default.htm',
  },
  {
    id: 'beige-book', group: 'central', region: 'us',
    name: '베이지북', en: 'Beige Book', by: '연준 (12개 지역 연은)',
    kind: 'regular', when: '연 8회(FOMC 2주 전)',
    one: '12개 연은이 관할 지역 기업·은행에서 들은 경기 이야기를 모은 정성 보고서.',
    read: ['숫자가 없다. "완만한(modest)" "약간(slight)" 같은 표현이 지난번과 어떻게 바뀌었나를 읽는다.'],
    url: 'https://www.federalreserve.gov/monetarypolicy/publications/beige-book-default.htm',
  },
  {
    id: 'fed-fsr', group: 'central', region: 'us',
    name: '연준 금융안정보고서', en: 'Financial Stability Report', by: '연준 이사회',
    kind: 'regular', when: '연 2회(봄·가을)',
    one: '자산 가치·가계와 기업 부채·금융회사 레버리지·자금 조달 네 갈래로 금융 취약성을 점검한다.',
    read: ['시장 참가자 설문으로 "지금 가장 걱정하는 위험" 순위를 함께 싣는다.'],
    url: 'https://www.federalreserve.gov/publications/financial-stability-report.htm',
  },
  {
    id: 'sloos', group: 'central', region: 'us',
    name: '은행 대출 담당자 설문 (SLOOS)', en: 'Senior Loan Officer Opinion Survey', by: '연준 이사회',
    kind: 'regular', when: '연 4회',
    one: '은행이 대출 기준을 죄었나 풀었나 — 신용이 마르는지를 은행 쪽에서 본다.',
    read: ['"죄었다" 는 응답 비율에서 "풀었다" 를 뺀 값(순비율)을 본다. 수요(대출 신청이 늘었나)도 따로 묻는다.'],
    url: 'https://www.federalreserve.gov/data/sloos.htm',
  },
  {
    id: 'ecb-eb', group: 'central', region: 'eu',
    name: 'ECB 경제 보고', en: 'Economic Bulletin', by: '유럽중앙은행(ECB)',
    kind: 'regular', when: '연 8회(통화정책 회의 2주 뒤)',
    one: '정책 결정의 근거가 된 경제·금융 분석을 푼다 — 3·6·9·12월 호에 직원 전망.',
    read: ['유로존 물가·임금 분석이 두껍다. 결정 당일의 성명보다 근거를 길게 적는다.'],
    url: 'https://www.ecb.europa.eu/press/economic-bulletin/html/index.en.html',
  },
  {
    id: 'boj-outlook', group: 'central', region: 'jp',
    name: '일본은행 전망 리포트', en: 'Outlook for Economic Activity and Prices', by: '일본은행',
    kind: 'regular', when: '연 4회(1·4·7·10월 회의)',
    one: '정책위원들의 성장·물가 전망과 위험 평가.',
    read: ['엔화와 세계 금리(엔 캐리)에 걸려 있어 일본 밖 시장도 이 발표를 본다.'],
    url: 'https://www.boj.or.jp/en/mopo/outlook/index.htm',
  },
  {
    id: 'bok-mpr', group: 'central', region: 'kr',
    name: '한국은행 통화신용정책보고서', en: 'Monetary Policy Report', by: '한국은행',
    kind: 'regular', when: '연 2회',
    one: '한국은행이 국회에 내는 통화정책 설명서 — 금리 결정의 배경과 앞으로의 방향.',
    read: ['연준 통화정책보고서와 같은 자리다. 부동산·가계부채를 다루는 상자 글이 자주 붙는다.'],
    url: 'https://www.bok.or.kr/portal/bbs/B0000156/list.do?menuNo=200067',
  },
  {
    id: 'bok-outlook', group: 'central', region: 'kr',
    name: '한국은행 경제전망보고서', en: 'Economic Outlook', by: '한국은행',
    kind: 'regular', when: '연 4회(2·5·8·11월)',
    one: '성장률·물가 전망 — 금통위 회의와 같은 날 나온다.',
    read: ['기준 전망과 함께 위험 시나리오(낙관·비관)를 낸다 — 기준 숫자 하나보다 범위를 본다.'],
    url: 'https://www.bok.or.kr/portal/bbs/P0000528/list.do?menuNo=200066',
  },
  {
    id: 'bok-fsr', group: 'central', region: 'kr',
    name: '한국은행 금융안정보고서', en: 'Financial Stability Report', by: '한국은행',
    kind: 'regular', when: '연 2회(6·12월)',
    one: '가계·기업 부채와 금융기관 건전성을 점검한다.',
    read: ['부동산 PF·자영업자 대출처럼 한국에만 있는 위험을 따로 다룬다.'],
    url: 'https://www.bok.or.kr/portal/bbs/P0000593/list.do?menuNo=200068',
  },

  // ── 정책·재정·통상 ──────────────────────────────────────
  {
    id: 'miran', group: 'policy', region: 'us',
    name: '미란 보고서', en: 'A User’s Guide to Restructuring the Global Trading System', by: '스티븐 미란 (당시 허드슨베이캐피털 선임 전략가)',
    kind: 'once', when: '2024-11',
    one: '달러 고평가를 무역 불균형의 뿌리로 보고, 관세와 통화 협정(이른바 "마러라고 합의")으로 고치는 수단과 그 대가를 정리한 글.',
    read: [
      '뼈대 — 기축통화 수요 때문에 달러가 늘 비싸고, 그래서 미국 제조업이 밀린다. 관세는 협상 지렛대이고, 달러를 낮추는 길과 동맹국에 지우는 부담을 함께 늘어놓는다.',
      '저자가 2025년 백악관 경제자문위원회(CEA) 위원장이 되면서 관세 정책을 읽는 지도로 널리 읽혔다.',
      '저자는 정책 제안이 아니라 "바뀌면 시장이 어떻게 반응하나" 를 본 글이라고 적었다 — 실제 정책과 같다고 읽지 않는다.',
    ],
    url: 'https://www.hudsonbaycapital.com/documents/FG/hudsonbay/research/638199_A_Users_Guide_to_Restructuring_the_Global_Trading_System.pdf',
    link: '원문 PDF',
  },
  {
    id: 'ustr-nte', group: 'policy', region: 'us',
    name: 'USTR 무역장벽보고서', en: 'National Trade Estimate Report on Foreign Trade Barriers', by: '미 무역대표부(USTR)',
    kind: 'regular', when: '해마다 3월 말',
    one: '교역국마다 미국 수출을 막는 관세·비관세 장벽을 정리한다.',
    read: ['상호 관세 논의 때 나라별 "장벽" 의 근거로 쓰였다. 나라마다 장이 나뉘어 있어 한국 장만 따로 읽을 수 있다.'],
    url: 'https://ustr.gov/about-us/policy-offices/press-office/reports-and-publications', link: '보고서 목록',
  },
  {
    id: 'ust-fx', group: 'policy', region: 'us',
    name: '미 재무부 환율보고서', en: 'Macroeconomic and Foreign Exchange Policies of Major Trading Partners', by: '미 재무부',
    kind: 'regular', when: '연 2회',
    one: '주요 교역국의 환율 정책을 평가해 관찰 대상국을 정한다.',
    read: ['대미 무역 흑자·경상 흑자·외환 개입 세 기준으로 본다. 한국이 명단에 드는지가 국내 뉴스가 된다.'],
    url: 'https://home.treasury.gov/policy-issues/international/macroeconomic-and-foreign-exchange-policies-of-major-trading-partners-of-the-united-states',
  },
  {
    id: 'cbo-beo', group: 'policy', region: 'us',
    name: 'CBO 예산·경제 전망', en: 'The Budget and Economic Outlook', by: '미 의회예산처(CBO)',
    kind: 'regular', when: '해마다 1·2월 + 여름 갱신',
    one: '지금 법이 그대로라면 10년 동안 적자·국가부채·금리가 어떻게 되나.',
    read: ['"현행법 기준" 이라 아직 통과하지 않은 정책은 넣지 않는다 — 정책 전망이 아니라 기준선이다. 국채 발행·장기 금리를 볼 때 출발점으로 쓴다.'],
    url: 'https://www.cbo.gov/topics/budget-and-economic-outlook',
  },
  {
    id: 'erp', group: 'policy', region: 'us',
    name: '대통령 경제보고서', en: 'Economic Report of the President', by: '백악관 경제자문위원회(CEA)',
    kind: 'regular', when: '해마다',
    one: '행정부가 보는 미국 경제와 정책 논리.',
    read: ['본문은 그 행정부의 주장이다. 뒤의 통계 부록은 오래된 거시 계열을 한곳에 모아 둔 자료로 쓸모가 있다.'],
    url: 'https://www.govinfo.gov/app/collection/erp',
  },

  // ── 운용사·투자은행 ────────────────────────────────────
  {
    id: 'jpm-gtm', group: 'house', region: 'us',
    name: 'J.P. 모건 마켓 가이드', en: 'Guide to the Markets', by: 'J.P. 모건 자산운용',
    kind: 'regular', when: '분기마다',
    one: '주식·채권·경제 그림 수십 장을 한 권에 — 밸류에이션·이익·금리를 길게 본 차트집.',
    read: ['주장보다 그림이다. "지금 PER 은 역사에서 어디쯤" 같은 질문의 답을 찾을 때 연다.'],
    url: 'https://am.jpmorgan.com/us/en/asset-management/adv/insights/market-insights/guide-to-the-markets/',
  },
  {
    id: 'jpm-ltcma', group: 'house', region: 'us',
    name: 'J.P. 모건 장기 자본시장 가정', en: 'Long-Term Capital Market Assumptions', by: 'J.P. 모건 자산운용',
    kind: 'regular', when: '해마다(가을)',
    one: '자산군마다 10~15년 기대수익률·변동성·상관을 추정한다.',
    read: ['기대수익률은 밸류에이션에서 나온다 — 비쌀수록 낮게 나온다. 장기 투자 탭의 CAPE 와 같은 생각이다.'],
    url: 'https://am.jpmorgan.com/us/en/asset-management/adv/insights/portfolio-insights/ltcma/',
    see: { href: '#long-term', label: '장기 투자 — 실러 CAPE' },
  },
  {
    id: 'blackrock', group: 'house', region: 'us',
    name: '블랙록 투자 전망', en: 'Global Investment Outlook', by: '블랙록 투자연구소(BII)',
    kind: 'regular', when: '해마다 + 분기 갱신',
    one: '세계 최대 운용사의 자산 배분 견해 — 어느 자산을 더 담고 덜 담나.',
    read: ['"비중 확대·축소" 는 기준 배분에 견준 기울기다. 몇 개월~몇 년 지평이 따로 적혀 있다.'],
    url: 'https://www.blackrock.com/corporate/insights/blackrock-investment-institute/outlook',
  },
  {
    id: 'vanguard', group: 'house', region: 'us',
    name: '뱅가드 자본시장 모형 전망', en: 'Vanguard Capital Markets Model forecasts', by: '뱅가드',
    kind: 'regular', when: '정기 갱신',
    one: '자산군의 10년 기대수익률을 점 하나가 아니라 범위로 낸다.',
    read: ['범위가 넓다는 것 자체가 메시지다 — 10년 수익률도 확신할 수 없다.'],
    url: 'https://corporate.vanguard.com/content/corporatesite/us/en/corp/vemo/vemo-return-forecasts.html',
  },
  {
    id: 'goldman', group: 'house', region: 'us',
    name: '골드만삭스 전망', en: 'Outlooks', by: '골드만삭스 리서치',
    kind: 'regular', when: '해마다(연말) + 수시',
    one: '이듬해 경제·시장 전망과 S&P 500 목표치 — 연말 "월가 전망" 기사의 단골 출처.',
    read: ['목표치는 맞히는 숫자라기보다 가정의 묶음이다 — 이익 성장과 PER 을 각각 얼마로 봤는지를 읽는다.'],
    url: 'https://www.goldmansachs.com/insights/outlooks',
  },
  {
    id: 'morgan-stanley', group: 'house', region: 'us',
    name: '모건스탠리 인사이트', en: 'Insights', by: '모건스탠리 리서치',
    kind: 'regular', when: '해마다(연말) + 수시',
    one: '연말 전망과 주제별 리서치 — 골드만삭스와 함께 월가 전망의 양대 출처.',
    read: ['두 은행의 목표치가 엇갈리면 어느 가정이 갈렸나(이익·금리)를 견준다.'],
    url: 'https://www.morganstanley.com/insights',
  },
  {
    id: 'bridgewater', group: 'house', region: 'us',
    name: '브리지워터 리서치', en: 'Research & Insights', by: '브리지워터 어소시에이츠',
    kind: 'regular', when: '수시',
    one: '세계 최대 헤지펀드의 거시 리서치 — 부채 주기·정책 여력을 보는 틀.',
    read: ['같은 틀을 책으로 푼 것이 아래 "대형 부채 위기" 다.'],
    url: 'https://www.bridgewater.com/research-and-insights',
  },

  // ── 투자자 서한·고전 ───────────────────────────────────
  {
    id: 'berkshire', group: 'classic', region: 'us',
    name: '버크셔 해서웨이 주주 서한', en: 'Shareholder Letters', by: '버크셔 해서웨이 (워런 버핏이 써 온 서한)',
    kind: 'regular', when: '해마다(2월 말 무렵)',
    one: '1977년부터의 서한이 모두 공개돼 있다 — 가치투자·자본 배분의 교과서.',
    read: [
      '그해 숫자보다 판단의 이유 — 왜 샀고 왜 안 샀나 — 를 읽는다.',
      '장기 투자 탭의 오너 어닝(1986년 서한)·경제적 해자가 여기서 나왔다.',
    ],
    url: 'https://www.berkshirehathaway.com/letters/letters.html',
    see: { href: '#long-term', label: '장기 투자 — 버핏의 기법' },
  },
  {
    id: 'marks', group: 'classic', region: 'us',
    name: '하워드 막스 메모', en: 'Oaktree Memos', by: '하워드 막스 (오크트리캐피털)',
    kind: 'regular', when: '수시(해마다 몇 편)',
    one: '시장 주기·위험·투자 심리를 다루는 메모 — 1990년부터 이어진다.',
    read: ['예측을 하지 않는다는 것이 주제다. "지금 시장의 온도" 를 가늠하는 질문 목록으로 읽는다.'],
    url: 'https://www.oaktreecapital.com/insights/memos',
  },
  {
    id: 'dalio-debt', group: 'classic', region: 'us',
    name: '대형 부채 위기', en: 'Principles for Navigating Big Debt Crises', by: '레이 달리오 (브리지워터 창업자)',
    kind: 'once', when: '2018',
    one: '역사 속 부채 위기들을 견주어 거품 → 붕괴 → 디레버리징의 공통 경과를 정리한 책 — PDF 를 무료로 푼다.',
    read: ['"아름다운 디레버리징" — 긴축·채무 조정·돈 풀기·재분배를 섞어 충격을 나눈다는 틀이 핵심이다.'],
    url: 'https://www.economicprinciples.org/', link: '공식 사이트',
  },
  {
    id: 'brics', group: 'classic', region: 'world',
    name: 'BRICs 보고서', en: 'Building Better Global Economic BRICs', by: '짐 오닐 (골드만삭스)',
    kind: 'once', when: '2001-11',
    one: '브라질·러시아·인도·중국의 세계 경제 비중이 커진다는 전망 — "BRICs" 라는 말을 만든 글.',
    read: ['신흥국 펀드 붐의 출발점이다. 전망과 그 뒤 20년의 실제를 견주면 장기 전망이 무엇을 맞히고 놓치는지 보인다.'],
    url: 'https://www.goldmansachs.com/our-firm/history/moments/2001-brics', link: '소개',
  },
  {
    id: 'dms-yearbook', group: 'classic', region: 'world',
    name: '글로벌 투자수익률 연감', en: 'Global Investment Returns Yearbook', by: '딤슨·마시·스턴턴 (UBS 후원)',
    kind: 'regular', when: '해마다(봄)',
    one: '1900년부터 여러 나라의 주식·채권·단기채·물가 수익률 — 주식 위험 프리미엄의 장기 근거.',
    read: ['미국만 보면 주식이 늘 이긴 것 같지만 나라를 넓히면 다르다 — 생존 편향을 보는 데 쓴다. 전체판은 유료, 요약판은 무료.'],
    url: 'https://www.ubs.com/global/en/investment-bank/insights-and-data/articles/global-investment-returns-yearbook-2026.html',
    link: '2026년 판',
  },

  // ── 설문·스코어카드·실시간 추정 ────────────────────────
  {
    id: 'spiva', group: 'survey', region: 'us',
    name: 'SPIVA 스코어카드', en: 'SPIVA', by: 'S&P 다우존스 지수',
    kind: 'regular', when: '연 2회(연말·반기)',
    one: '액티브 펀드가 기준 지수를 이긴 비율 — 기간을 늘리면 어떻게 되나.',
    read: ['사라진 펀드(청산·합병)까지 세는 것이 핵심이다. 빼면 남은 펀드만 보게 돼 액티브가 좋아 보인다.'],
    url: 'https://www.spglobal.com/spdji/en/research-insights/spiva/',
  },
  {
    id: 'factset', group: 'survey', region: 'us',
    name: '팩트셋 실적 인사이트', en: 'Earnings Insight', by: 'FactSet',
    kind: 'regular', when: '매주',
    one: 'S&P 500 이익 추정·예상을 넘은 회사 비율·12개월 선행 PER 을 매주 정리한다.',
    read: ['실적 시즌에는 "예상을 넘은 비율" 을 5년·10년 평균과 함께 적는다 — 평균에 견줘 읽는다.'],
    url: 'https://insight.factset.com/topic/earnings',
  },
  {
    id: 'aaii', group: 'survey', region: 'us',
    name: 'AAII 투자자 심리 조사', en: 'AAII Sentiment Survey', by: '미국개인투자자협회(AAII)',
    kind: 'regular', when: '매주(목요일)',
    one: '개인 투자자에게 앞으로 6개월 강세·약세·중립을 묻는다.',
    read: ['역발상 지표로 자주 인용되지만 한 주 값은 흔들림이 크다 — 몇 주 평균과 긴 평균에 견준다.'],
    url: 'https://www.aaii.com/sentimentsurvey',
  },
  {
    id: 'umich', group: 'survey', region: 'us',
    name: '미시간대 소비자 조사', en: 'Surveys of Consumers', by: '미시간대',
    kind: 'regular', when: '매달(속보·확정)',
    one: '소비자 심리와 기대 인플레이션(1년·5~10년).',
    read: ['연준이 기대 인플레이션을 볼 때 쓰는 자료 가운데 하나다. 속보치는 표본이 작아 확정치에서 고쳐진다.'],
    url: 'https://www.sca.isr.umich.edu/',
  },
  {
    id: 'lei', group: 'survey', region: 'us',
    name: '콘퍼런스보드 경기선행지수', en: 'Leading Economic Index', by: '콘퍼런스보드',
    kind: 'regular', when: '매달',
    one: '주가·신규 수주·실업수당 청구·장단기 금리차 등 선행 지표 열 개를 합친 지수.',
    read: ['구성 지표에 주가가 들어 있다 — 주가를 예측하는 데 쓰면 같은 것을 두 번 세는 셈이다.'],
    url: 'https://www.conference-board.org/topics/us-leading-indicators',
  },
  {
    id: 'spf', group: 'survey', region: 'us',
    name: '전문가 예측 조사 (SPF)', en: 'Survey of Professional Forecasters', by: '필라델피아 연은',
    kind: 'regular', when: '분기마다',
    one: '1968년부터 이어진 미국 거시 전망 설문 — 가장 오래된 전망가 합의.',
    read: ['전망 평균만이 아니라 전망가 사이의 엇갈림(불일치)도 낸다 — 불확실성의 눈금이다.'],
    url: 'https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters',
  },
  {
    id: 'gdpnow', group: 'survey', region: 'us',
    name: 'GDP나우', en: 'GDPNow', by: '애틀랜타 연은',
    kind: 'regular', when: '지표 발표 때마다',
    one: '이번 분기 GDP 를 나오는 지표로 그때그때 추정한다 — 공식 발표 전의 잠정 눈금.',
    read: ['분기 초에는 자료가 적어 크게 흔들린다. 연은의 공식 전망이 아니라 모형의 기계적 출력이다.'],
    url: 'https://www.atlantafed.org/research-and-data/data/gdpnow',
  },
  {
    id: 'nyfed-yc', group: 'survey', region: 'us',
    name: '수익률곡선 경기침체 확률', en: 'The Yield Curve as a Leading Indicator', by: '뉴욕 연은',
    kind: 'regular', when: '매달',
    one: '10년 − 3개월 금리차로 12개월 뒤 경기침체 확률을 낸다.',
    read: ['지수 분석 탭의 장단기 금리차와 같은 신호다. 역전과 실제 침체 사이의 시차가 길고 들쭉날쭉하다.'],
    url: 'https://www.newyorkfed.org/research/capital_markets/ycfaq',
    see: { href: '#index-analysis', label: '지수 분석 — 장단기 금리차' },
  },

  // ── 기술·에너지·위험 ───────────────────────────────────
  {
    id: 'bond-ai', group: 'industry', region: 'us',
    name: '메리 미커 AI 트렌드', en: 'Trends – Artificial Intelligence', by: '메리 미커 (BOND)',
    kind: 'once', when: '2025-05',
    one: '인터넷 트렌드 보고서로 이름난 미커가 6년 만에 낸 AI 보고서 — 사용자·비용·투자 그림 수백 장.',
    read: ['요지는 채택 속도와 비용 하락이다. 그림의 출처가 쪽마다 적혀 있어 원자료를 따라가기 좋다.'],
    url: 'https://www.bondcap.com/reports/tai',
  },
  {
    id: 'bond-it19', group: 'industry', region: 'us',
    name: '인터넷 트렌드 2019', en: 'Internet Trends 2019', by: '메리 미커 (BOND)',
    kind: 'once', when: '2019-06',
    one: '오랫동안 해마다 나온 인터넷 산업 보고서의 마지막 판.',
    read: ['닷컴 시기부터 이어진 시리즈다 — 위의 AI 보고서와 견주면 한 산업의 확산 곡선이 겹쳐 보인다.'],
    url: 'https://www.bondcap.com/reports/it19/',
  },
  {
    id: 'ai-index', group: 'industry', region: 'us',
    name: '스탠퍼드 AI 인덱스', en: 'AI Index Report', by: '스탠퍼드 인간중심AI연구소(HAI)',
    kind: 'regular', when: '해마다(봄)',
    one: 'AI 연구·성능·투자·정책 지표를 모은 연간 통계집.',
    read: ['기업 보고서가 아니라 대학 통계집이다 — 투자 규모·모델 비용 같은 숫자의 중립 출처로 쓴다.'],
    url: 'https://hai.stanford.edu/ai-index',
  },
  {
    id: 'situational', group: 'industry', region: 'us',
    name: '상황 인식', en: 'Situational Awareness: The Decade Ahead', by: '레오폴드 아셴브레너',
    kind: 'once', when: '2024-06',
    one: '연산·전력 투자가 이대로 늘면 2020년대 후반에 범용 AI 에 닿는다는 주장 — AI 인프라 투자 논리로 널리 읽혔다.',
    read: ['예측이라기보다 한쪽 주장이다. 데이터센터·전력·반도체 수요를 얼마나 크게 보나의 위쪽 끝으로 읽는다.'],
    url: 'https://situational-awareness.ai/',
  },
  {
    id: 'eia-steo', group: 'industry', region: 'us',
    name: 'EIA 단기 에너지 전망', en: 'Short-Term Energy Outlook', by: '미 에너지정보청(EIA)',
    kind: 'regular', when: '매달',
    one: '유가·천연가스·전력 수급을 1~2년 내다본다.',
    read: ['유가 전망은 선물 가격에 크게 기댄다 — 독자적인 예측이라기보다 수급 장부로 읽는다.'],
    url: 'https://www.eia.gov/outlooks/steo/',
  },
  {
    id: 'iea-weo', group: 'industry', region: 'world',
    name: 'IEA 세계에너지전망', en: 'World Energy Outlook', by: '국제에너지기구(IEA)',
    kind: 'regular', when: '해마다(가을)',
    one: '정책 시나리오마다 수십 년 뒤까지의 에너지 수요·공급을 그린다.',
    read: ['IEA 스스로 "어느 시나리오도 예측이 아니다" 라고 적는다 — 가정이 바뀌면 길이 어떻게 갈리나를 보는 보고서다.'],
    url: 'https://www.iea.org/reports/world-energy-outlook-2026', link: '2026년 판',
  },
  {
    id: 'wef-grr', group: 'industry', region: 'world',
    name: 'WEF 글로벌 리스크 보고서', en: 'Global Risks Report', by: '세계경제포럼(WEF)',
    kind: 'regular', when: '해마다(1월, 다보스 회의 직전)',
    one: '전문가 설문으로 단기·장기 세계 위험의 순위를 낸다.',
    read: ['확률이 아니라 응답자들의 걱정 순위다 — 그해 무엇이 화제인지를 보여 준다.'],
    url: 'https://www.weforum.org/publications/global-risks-report-2026/', link: '2026년 판',
  },
]

/** 단추 글자 — 따로 적지 않았으면 정기는 '목록', 단발은 '원문'. */
export const linkLabel = (x) => x.link || (x.kind === 'once' ? '원문' : '목록')

/** 검색 — 이름·원래 이름·낸 곳·한 줄에서 찾는다. 띄어쓰기·대소문자·점은 무시('kpmg' 도 'KPMG' 를, '미란보고서' 도 '미란 보고서' 를 찾는다). */
export function search(q) {
  const norm = (s) => s.toLowerCase().replace(/[\s·().,'"’—–-]/g, '')
  const k = norm(q)
  if (!k) return ITEMS
  return ITEMS.filter((x) => norm(`${x.name}${x.en}${x.by}${x.one}`).includes(k))
}
