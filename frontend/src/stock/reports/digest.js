/**
 * 보고서 탭 머리의 '주제별 종합' — 보고서들의 최신 판이 지금 무엇이라고 하는지를 주제로 묶었다(2026-12-30 요청 —
 * "보고서들의 내용을 통합해서 … 탭 내에서 더 쉽게", docs/stock/reports.md '주제별 종합').
 *
 * **이 파일만은 그때 읽은 값을 적는다.** 목록(catalog.js)은 결론을 적지 않는다 — 판마다 바뀌어서다. 여기는 그 결론이
 * 내용이라 적되, 낡는 것을 숨기지 않는 장치를 붙였다.
 *
 *   edition   읽은 판('YYYY-MM' — 낸 달). 화면이 줄마다 보여 준다
 *   every     다음 판이 나올 때까지의 달 수. 판 뒤로 every + 1 달이 지나면 화면이 '새 판이 나왔을 수 있음' 을 띄우고
 *             검진이 `[!]` 로 알린다(`isStale`, scripts/verify_reports.py 의 `stale_points` — 둘이 같은 답을 내는지
 *             verify_reports 가 본다). +1 은 발표가 몇 주 밀리는 몫이다
 *   src       그 값을 읽은 주소. 낸 곳의 페이지가 원칙이다
 *   also      값의 일부를 다른 페이지에서 읽었으면 그 주소(같은 판의 요약 PDF·성명 등). 처음에는 src 하나만 적었다가
 *             줄마다 출처를 다시 열어 보니 열 줄 남짓이 '숫자는 맞는데 그 주소에는 없는' 꼴이었다
 *   via       낸 곳의 페이지를 못 읽어(403·로그인) 다른 곳에서 읽었으면 어디서 읽었는지(src·also 가 그 주소다). 화면이 '원문 밖에서 확인' 을
 *             붙인다 — 추정을 사실처럼 보여 주지 않는다(루트 CLAUDE.md)
 *   says      그 판이 말하는 것. 숫자는 src 에서 읽은 것만 적는다 — 기억으로 채우지 않는다
 *
 * **매주·그때그때 바뀌는 것은 싣지 않는다**(팩트셋 실적 인사이트·AAII·GDP나우). 실으면 늘 낡아 있고, 그 값은 원문이
 * 한 번 누르면 나온다. 단발 보고서(미란 등)도 싣지 않는다 — 내용이 고정이라 목록의 읽는 법에 이미 있다.
 *
 * `gist` 는 이 앱이 보고서들을 견주어 적은 것이다. **아래 points 에 있는 값만** 쓴다 — 여기에만 있는 숫자는 어느 판에서
 * 왔는지 따라갈 수 없다.
 *
 * 주제 안의 순서는 목록과 같다(미국 → 세계 → 유럽 → 일본 → 한국, backend/app/stock/CLAUDE.md '미국이 먼저다').
 *
 * 고치는 법 — 검진이 낡았다고 알리면 그 보고서의 새 판을 열어 읽고 edition·says·src 를 함께 바꾼 뒤 CHECKED 를 그날로
 * 바꾼다. 화면 문구에 얼린 값을 잡는 검사(verify_sync)는 .jsx 만 보므로 이 파일은 걸리지 않는다 — 일부러 그렇다.
 */
export const CHECKED = '2026-12-30'

export const THEMES = [
  {
    id: 'growth', label: '성장', ask: '세계와 미국·한국 경제는 얼마나 자라나',
    gist: [
      '2026년 세계 성장률은 IMF 3.1%, OECD 3.2%로 비슷하게 본다. 가장 오래된 판인 세계은행 전망(2.5%)이 가장 낮다.',
      '미국의 2026년은 IMF 2.3%, 전문가 예측 조사 2.4%, OECD 2.5%다. KPMG 는 2027년을 2.6%로 본다.',
      '한국은 KDI 3.8%, OECD 3.8%, 한국은행 3.9%로 세 곳이 비슷하다(2026년).',
      'IMF 와 KDI 가 함께 꼽는 위험은 에너지 차질과 AI 다 — IMF 는 AI 기대의 재평가를, KDI 는 미국 데이터센터 투자 축소를 든다.',
    ],
    points: [
      { report: 'kpmg-us', edition: '2026-12', every: 1,
        src: 'https://kpmg.com/us/en/articles/2026/december-2026-economic-compass.html',
        says: '기본 시나리오(확률 70%)는 2027년 실질 성장률 2.6%, 실업률 4.0% 근처다. 연준이 12월부터 세 번 이상 더 올리고 2028년까지 내리지 않는다고 본다. 나머지 30%는 AI 투자를 빚으로 댄 데서 시작하는 주가 급락과 완만한 침체다.' },
      { report: 'spf', edition: '2026-11', every: 3,
        src: 'https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/spf-q4-2026',
        says: '전망가 32명의 중앙값 — 실질 GDP 성장률 2026년 2.4%(직전 조사 2.1%), 2027년 2.3%. 실업률은 2026년 4.2%, 2027년 4.3%.' },
      { report: 'imf-weo', edition: '2026-10', every: 3,
        src: 'https://www.imf.org/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026',
        also: 'https://www.imf.org/-/media/files/publications/weo/2026/october/english/ch1.pdf.md',
        says: '세계 성장률 2026년 3.1%, 2027년 3.4%. 미국은 두 해 모두 2.3%. 내려갈 위험으로 중동·우크라이나 분쟁에 따른 에너지 차질, AI 기대의 재평가, 무역 갈등 재발, 높은 공공부채를 든다.' },
      { report: 'oecd-eo', edition: '2026-12', every: 3,
        src: 'https://www.nationthailand.com/business/economy/40074292',
        also: 'https://www.koreatimes.co.kr/economy/20261204/oecd-revises-up-koreas-economic-growth-outlook-for-2026-to-38',
        via: '네이션·코리아타임스 보도',
        says: '세계 성장률 2026년 3.2%, 2027년 3.3%. 미국은 2026년 2.5%. 한국은 2026년 3.8%, 2027년 3.1%, 2028년 2.8%. 세계 전망은 AI 투자와 공공 지출로 올렸지만 가계 저축·에너지 재고·재정 같은 완충이 얇아졌다는 것이 요지다.' },
      { report: 'wb-gep', edition: '2026-06', every: 7,
        src: 'https://www.worldbank.org/en/news/press-release/2026/06/11/global-economic-prospects-june-2026-press-release',
        says: '세계 성장률 2026년 2.5%, 2027년 2.8%. 개발도상국은 2026년 3.6%. 중동 분쟁이 에너지 가격·물가·차입 비용을 올려 성장을 늦춘다고 보고, 경제 셋 가운데 둘의 전망을 내렸다.' },
      { report: 'kdi-outlook', edition: '2026-11', every: 6,
        src: 'https://www.kdi.re.kr/research/reportView?pub_no=19321',
        says: '한국 성장률 2026년 3.8%, 2027년 3.9%. 소비자물가 2026년 2.7%, 2027년 2.4%. 위험으로 미국 AI 데이터센터 투자 축소와 중동 에너지 차질을 든다.' },
      { report: 'bok-outlook', edition: '2026-11', every: 3,
        src: 'https://www.bok.or.kr/portal/bbs/B0000502/view.do?menuNo=201263&nttId=11067101',
        says: '한국 성장률 2026년 3.9%, 2027년 4.1%, 2028년 3.0%. 소비자물가 2026년 2.7%, 2027년 2.4%.' },
    ],
  },
  {
    id: 'rates', label: '물가·금리', ask: '물가는 잡히고 있나, 금리는 어디로 가나',
    gist: [
      '연준과 ECB 가 12월에 함께 금리를 올렸다(연준 4~4.25%, ECB 예금금리 2.75%).',
      '연준 위원들의 2027년 말 금리 중앙값은 4.6%로, 9월 전망(4.1%)보다 높아졌다.',
      '미국의 물가 전망은 2026년 3.7%에서 2027년 2.4%로 낮아진다(PCE). 유로존은 2027년에도 3.1%로 같고, 일본은 2.5%에서 2.6%로 높아진다.',
      '미국 소비자의 1년 기대 인플레이션은 3.5%다.',
    ],
    points: [
      { report: 'fed-sep', edition: '2026-12', every: 3,
        src: 'https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm',
        also: 'https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm',
        says: '12월 회의에서 기준금리를 4~4.25%로 0.25%p 올렸다. 금리 중앙값은 2027년 말 4.6%(9월 전망 4.1%), 2028년 말 4.1%, 장기 3.4%. PCE 물가는 2026년 3.7%, 2027년 2.4%, 성장률은 2026년 2.9%, 2027년 2.5%.' },
      { report: 'fed-mpr', edition: '2026-07', every: 7,
        src: 'https://www.federalreserve.gov/monetarypolicy/2026-07-mpr-summary.htm',
        says: '물가가 올해 올랐고 여전히 높다고 적었다 — 5월까지 12개월 PCE 물가 4.1%, 근원 3.4%. 노동시장은 대체로 안정(6월 실업률 4.2%). 이때 기준금리는 3.5~3.75%였다.' },
      { report: 'beige-book', edition: '2026-11', every: 2,
        src: 'https://www.federalreserve.gov/monetarypolicy/beigebook202611-summary.htm',
        says: '12개 지구 가운데 8곳이 소폭~완만한 성장, 4곳이 변화 없음. 고용은 소폭 늘었고 임금은 완만하게 올랐다. 물가는 완만하게 올랐고, 투입 비용이 판매가보다 빨리 올랐다.' },
      { report: 'umich', edition: '2026-12', every: 1,
        src: 'https://www.sca.isr.umich.edu/',
        says: '12월 확정 소비자심리지수 56.4. 기대 인플레이션은 1년 3.5%, 장기 3.2%.' },
      { report: 'ecb-eb', edition: '2026-12', every: 3,
        src: 'https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261217~97b834c192.en.html',
        says: '12월 17일 결정문 기준(이를 푸는 경제 보고는 그 뒤에 나온다) — 세 정책금리를 0.25%p 올렸다(예금금리 2.75%). 유로시스템 직원 전망은 물가 2026년 3.1%, 2027년 3.1%, 2028년 2.3%, 성장률 2026년 1.1%, 2027년 1.4%. 금리 경로를 미리 정하지 않는다고 적었다.' },
      { report: 'boj-outlook', edition: '2026-10', every: 3,
        src: 'https://www.boj.or.jp/en/mopo/outlook/highlight/ten202610.htm',
        says: '정책위원 전망 — 실질 GDP 2026 회계연도 +0.7%, 2027 회계연도 +0.7%. 신선식품을 뺀 소비자물가는 2026 회계연도 +2.5%, 2027 회계연도 +2.6%, 2028 회계연도 +2.0%.' },
    ],
  },
  {
    id: 'risk', label: '금융 안정·침체', ask: '어디가 약한가, 침체 신호는 켜졌나',
    gist: [
      'AI 가 IMF·연준 설문·BIS 세 곳에 함께 오른 위험이다.',
      '헤지펀드도 세 곳이 짚는다 — IMF 는 규모를, 연준과 BIS 는 레버리지를. 연준 집계로는 2013년 집계 이래 가장 높다.',
      '금리차로 본 침체 확률은 15.7%이고 금리차는 역전이 아니다(뉴욕 연은). 경기선행지수는 10월에 이어 11월에도 내렸다.',
      '미국 은행은 상업용 부동산 대출 기준을 전 부문에서 죄었다.',
    ],
    points: [
      { report: 'fed-fsr', edition: '2026-11', every: 6,
        src: 'https://www.federalreserve.gov/publications/2026-november-financial-stability-report-overview.htm',
        says: '네 갈래 평가 — 자산 가치 부담은 계속 높음(S&P 500 PER 이 역사 중앙값을 크게 웃돈다), 가계·기업 부채는 보통, 금융권 레버리지는 눈에 띔(헤지펀드 레버리지가 2013년 집계 이래 최고), 자금 조달 위험은 보통. 시장 참가자 설문에서 가장 많이 꼽힌 위험은 AI 다.' },
      { report: 'sloos', edition: '2026-11', every: 3,
        src: 'https://www.federalreserve.gov/data/sloos/sloos-202610.htm',
        says: '10월 조사(11월 초 공표) — 기업대출 기준은 대·중견기업에 변화 없음, 소기업에 강화. 상업용 부동산 대출은 전 부문에서 기준을 죄었다. 수요는 기업대출·상업용 부동산 모두 약해졌다. 소비자 대출 기준은 변화 없음.' },
      { report: 'lei', edition: '2026-12', every: 1,
        src: 'https://conference-board.org/topics/us-leading-indicators/press/us-lei-december-2026',
        says: '11월 선행지수는 0.5% 내린 98.8(10월 −0.2%). 6개월 변화는 −0.6%. 2027년 성장률을 2.4%로 본다.' },
      { report: 'nyfed-yc', edition: '2026-12', every: 1,
        src: 'https://www.newyorkfed.org/medialibrary/media/research/capital_markets/Prob_Rec.pdf',
        says: '11월 금리차(10년 − 3개월)는 +0.75%p 로 역전이 아니다. 여기서 나온 12개월 뒤(2027년 11월) 침체 확률은 15.7%.' },
      { report: 'imf-gfsr', edition: '2026-10', every: 6,
        src: 'https://www.imf.org/en/publications/gfsr/issues/2026/10/13/global-financial-stability-report-october-2026',
        says: '시장은 버텼지만 금융 안정 위험은 여전히 높다고 본다. 시장 혼란을 부를 수 있는 것으로 AI 관련 조정, 물가 재상승·재정 우려에 따른 국채 금리 급등, 사이버 위협을 든다. 헤지펀드 자산은 약 13조 달러로 2013년의 세 배를 넘는다.' },
      { report: 'bis-aer', edition: '2026-06', every: 12,
        src: 'https://bis.org/press/p260628.htm',
        says: '세계 경제의 압력점으로 AI 붐의 지속 가능성, 금융 취약성, 빠듯한 재정, 물가의 복귀를 든다. 사상 최대 공공부채와 고레버리지 헤지펀드의 맞물림이 새 위험이라고 적었다.' },
      { report: 'wef-grr', edition: '2026-01', every: 12,
        src: 'https://www.euronews.com/2026/01/14/economic-confrontation-biggest-threat-to-global-stability-in-2026-world-economic-forum-rep',
        also: 'https://www.dawn.com/news/1966932',
        via: '유로뉴스·돈 보도',
        says: '2년 안 위험 1위는 지경학적 대립, 2위 허위 정보, 3위 사회 양극화. 10년 위험 1위는 극한 기상, 2위 생물다양성 손실, 3위 지구 시스템의 중대한 변화.' },
      { report: 'bok-fsr', edition: '2026-12', every: 6,
        src: 'https://www.mt.co.kr/economy/2026/12/23/2026122310485042572',
        also: 'https://www.ajunews.com/view/20261223091501374',
        via: '머니투데이·아주경제 보도',
        says: '금융시스템은 대체로 안정적이나 가계대출 재확대와 수도권 집값 상승 기대에 따른 금융불균형에 유의하라고 적었다. 11월 금융불안지수 19.7(주의 단계). 3분기 말 가계신용 2,030.5조 원, 부동산 PF 익스포저 168.8조 원(6월 말).' },
    ],
  },
  {
    id: 'equity', label: '주식 — 값과 기대수익률', ask: '주식은 비싼가, 앞으로 얼마를 기대하나',
    gist: [
      '골드만삭스와 모건스탠리의 2027년 말 S&P 500 목표가 8,700 으로 같다. 모건스탠리의 나쁜 경우는 6,000 이다.',
      '10년 이상 지평의 기대수익률은 한 자릿수다 — J.P. 모건 미국 대형주 연 7.5%, 뱅가드 미국 주식 5~7%.',
      '9월 말 실러 CAPE 는 40.9배로 30년 평균 28.9배보다 높다(J.P. 모건).',
      '1900년부터의 기록에서 미국 주식의 실질 수익률은 연 6.6%다. 20년으로 보면 대형주 액티브 펀드의 92.6%가 지수에 뒤졌다.',
    ],
    points: [
      { report: 'jpm-gtm', edition: '2026-10', every: 3,
        src: 'https://cdn.jpmorganfunds.com/content/dam/jpm-am-aem/global/en/insights/market-insights/guide-to-the-markets/mi-guide-to-the-markets-us.pdf',
        says: '9월 말 기준 — S&P 500 선행 PER 19.0배(30년 평균 17.2배), 실러 CAPE 40.9배(30년 평균 28.9배), 배당수익률 1.4%(평균 2.0%).' },
      { report: 'jpm-ltcma', edition: '2026-10', every: 12,
        src: 'https://am.jpmorgan.com/us/en/asset-management/institutional/about-us/media/press-releases/jp-morgan-releases-2027-long-term-capital-market-assumptions/',
        says: '10~15년 기대수익률(달러) — 미국 대형주 연 7.5%(지난해 판 6.7%), 주식 60·채권 40 포트폴리오 7.0%, 신흥국 주식 7.1%.' },
      { report: 'blackrock', edition: '2026-12', every: 3,
        src: 'https://www.blackrock.com/corporate/insights/blackrock-investment-institute/publications/outlook',
        also: 'https://www.blackrock.com/br/literature/whitepaper/bii-global-outlook-2027-latam.pdf',
        says: '2027년 전망의 주제 셋 — AI 를 도입하는 쪽 찾기, 채권 다시 보기, 포트폴리오 폭 넓히기. 6~12개월 지평에서 미국 주식을 비중 확대로 돌렸고 신흥국 주식·단기 미 국채도 확대. 유로존 국채·일본 국채는 축소.' },
      { report: 'vanguard', edition: '2026-12', every: 3,
        src: 'https://corporate.vanguard.com/content/corporatesite/us/en/corp/vemo/vemo-return-forecasts.html',
        via: '검색 결과 발췌',
        says: '10년 기대수익률 범위(10월 말 모의실험) — 미국 주식 연 5~7%, 미국 종합채권 4.8~5.8%.' },
      { report: 'goldman', edition: '2026-12', every: 6,
        src: 'https://investinglive.com/stocks/goldman-sees-s-p-500-at-8-700-by-end-2027-as-defensive-rally-hinges-on-earnings-not-p-es/',
        via: 'investingLive 보도',
        says: '2027년 말 S&P 500 목표 8,700. 이익 성장률을 2027년·2028년 각각 11%로 본다.' },
      { report: 'morgan-stanley', edition: '2026-11', every: 6,
        src: 'https://www.familywealthreport.com/article.php/Morgan-Stanley-Takes-Maximum-%22Overweight%22-Stance-On-Global-Stocks-For-2027',
        also: 'https://www.zerohedge.com/markets/embracing-risk-morgan-stanley-goes-max-overweight-stocks-sees-sp-8700-2027-bear-case-6000',
        via: 'Family Wealth Report·ZeroHedge 보도',
        says: '2027년 말 S&P 500 기본 전망 8,700, 나쁜 경우 6,000. 세계 주식을 최대 비중 확대로 두고 미국·일본·유럽을 좋게 본다. 미 국채 10년 금리 전망 5%.' },
      { report: 'spiva', edition: '2026-09', every: 6,
        src: 'https://www.fool.com/investing/2026/12/14/large-cap-fund-managers-trailed-the-s-and-p-500-over-20-years/',
        via: '모틀리풀 보도',
        says: '2026년 상반기에 미국 대형주 액티브 펀드의 67.2%가 S&P 500 에 뒤졌다. 10년으로는 83.3%, 20년으로는 92.6%. 20년을 살아남은 펀드는 36.5%.' },
      { report: 'dms-yearbook', edition: '2026-03', every: 12,
        src: 'https://www.ubs.com/global/en/media/display-page-ndp/en-20260303-global-investment-returns-yearbook-2026.html',
        also: 'https://www.ubs.com/content/dam/assets/wm/static/cio/documents/giry2026-summary-public.pdf',
        says: '1900~2025년 미국의 실질 수익률 — 주식 연 6.6%, 채권 1.6%, 단기채 0.5%. 미국이 세계 주식 시가총액의 62%다.' },
    ],
  },
  {
    id: 'policy', label: '통상·재정', ask: '미국의 통상 압박과 나랏빚은 어디까지 왔나',
    gist: [
      '한국은 미 재무부 환율 관찰 대상 10개국에 남아 있다. 환율 조작국으로 지정된 나라는 없다.',
      '무역장벽보고서의 한국 장에는 망 사용료 법안·데이터 반출 제한 같은 디지털 규제와 AI 연산 자원 조달이 올라 있다.',
      'CBO 기준선에서 미국 국가채무(민간 보유 연방부채)는 2026년 GDP 의 101%에서 2036년 120%로 간다.',
    ],
    points: [
      { report: 'ustr-nte', edition: '2026-03', every: 12,
        src: 'https://ustr.gov/sites/default/files/files/Press/Releases/2026/National%20Trade%20Estimate%20Report%202026.pdf',
        says: '한국 장에서 짚은 것 — AI 연산 자원 조달을 국내 입찰자에게만 연 것, 해외 콘텐츠 사업자에 망 사용료를 물리는 법안, 위치 기반 데이터 반출 제한, 강제노동 생산품 수입 금지가 없는 점, 방산 절충교역.' },
      { report: 'ust-fx', edition: '2026-07', every: 6,
        src: 'https://home.treasury.gov/news/press-releases/sb0574',
        says: '환율 조작국 지정은 없다. 관찰 대상은 10개국 — 중국·일본·한국·대만·태국·싱가포르·베트남·독일·아일랜드·스위스. 중국은 지정하지 않았지만 환율 정책의 투명성 부족을 지적했다.' },
      { report: 'cbo-beo', edition: '2026-02', every: 12,
        src: 'https://www.crfb.org/papers/cbos-february-2026-budget-and-economic-outlook',
        also: 'https://budget.house.gov/imo/media/doc/cbo_baseline_february_2026.pdf',
        via: 'CRFB·하원 예산위 요약',
        says: '현행법 기준선 — 재정적자는 2026 회계연도 1.9조 달러(GDP 의 5.8%)에서 2036년 3.1조 달러(6.7%)로, 국가채무(민간 보유 연방부채)는 2026년 GDP 의 101%에서 2036년 120%로 늘어난다. 순이자 지출은 GDP 의 3.3%에서 4.6%로.' },
      { report: 'erp', edition: '2026-04', every: 12,
        src: 'https://www.whitehouse.gov/releases/2026/04/2026-economic-report-of-the-president-released/',
        says: '14개 장. 앞쪽 장은 감세법(One Big Beautiful Bill Act)의 효과, 규제 개혁, 통상 정책, 에너지, AI, 주택 부족, 공급망, 방위산업 기반 순이다.' },
    ],
  },
  {
    id: 'industry', label: '기술·에너지', ask: 'AI 투자는 얼마나 크고, 에너지는 어떻게 되나',
    gist: [
      '2025년 세계 기업 AI 투자는 5,817억 달러였다(스탠퍼드 AI 인덱스).',
      'IEA 는 데이터센터 전력 사용이 2030년까지 두 배가 된다고 본다 — AI 투자가 에너지 전망 안에 들어와 있다.',
      'EIA 의 브렌트유 연평균 전망은 2026년 96달러, 2027년 85달러다.',
    ],
    points: [
      { report: 'ai-index', edition: '2026-04', every: 12,
        src: 'https://hai.stanford.edu/news/inside-the-ai-index-12-takeaways-from-the-2026-report',
        also: 'https://hai.stanford.edu/ai-index/2026-ai-index-report',
        says: '2025년 세계 기업 AI 투자 5,817억 달러(전년보다 130% 증가). 미국 민간 AI 투자는 2,859억 달러로 중국의 23배를 넘는다. AI 를 쓰는 조직은 88%.' },
      { report: 'eia-steo', edition: '2026-12', every: 1,
        src: 'https://www.eia.gov/outlooks/steo/',
        says: '브렌트유 연평균 — 2026년 96달러, 2027년 85달러(2025년 69달러). 미국 원유 생산은 2026년 하루 1,390만 배럴, 2027년 1,430만 배럴. 헨리허브 천연가스는 2027년 2.91달러.' },
      { report: 'iea-weo', edition: '2026-11', every: 12,
        src: 'https://www.iea.org/reports/world-energy-outlook-2026/overview-and-key-findings',
        also: 'https://www.iea.org/reports/world-energy-outlook-2026/executive-summary',
        says: '2026년 호르무즈 해협 차질을 역대 최대의 에너지 공급 충격으로 적었다. 공표 정책 시나리오(STEPS)에서 석유 수요는 2030년께 하루 약 1억 300만 배럴에서 평탄해지고, 데이터센터 전력 사용은 2030년까지 약 1,000TWh 로 두 배가 된다.' },
    ],
  },
]

/** 판 주기가 지났나 — 판을 낸 달에서 every + 1 달이 넘게 지났으면 새 판이 나왔을 수 있다. */
export function isStale(p, today = new Date()) {
  const [y, m] = p.edition.split('-').map(Number)
  return (today.getFullYear() - y) * 12 + (today.getMonth() + 1 - m) > p.every + 1
}
