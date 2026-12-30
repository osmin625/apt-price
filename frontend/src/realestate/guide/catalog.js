/**
 * 집 구하기 탭의 목록 — 집을 사는 과정을 **단계(타임라인)**로 두고, 단계마다 '배우고 정할 것'(결정)과 '챙길 것'(누가
 * 챙기나로 나눈 할 일·서류)을 단다(2026-12-02·12-05 grill, 12-30 타임라인, docs/screens/design.md '집 구하기는 타임라인이다').
 *
 * **단계가 뼈대다.** 결정(`DECISIONS`)과 챙길 것(`TASKS`)은 둘 다 `stage` 로 단계에 매인다. 결정은 배우고 따져서 정하는
 * 것(확인 질문·글), 챙길 것은 그 단계에 실제로 하거나 받아야 하는 것이다. 챙길 것은 **누가**(`who`: 나·중개사·기관·은행)로
 * 가른다 — 중개사와 기관이 해 줘야 하는 일을 모르면 안 해 줘도 모르고 지나간다. 서류는 따로 목록을 두지 않고 `doc: true`
 * 로 표시한다 — 서류는 '누가 언제 떼나' 가 전부라 단계·주체에 붙어 있어야 읽힌다.
 *
 * **챙길 것은 짧게, 결정의 질문과 겹치지 않게.** 처음(2026-11)의 할 일 120여 줄은 결정을 묻었다. 그래서 따져 볼 것은
 * 결정의 `checks` 에 두고, 여기에는 행동과 서류만 한 줄씩 둔다. 단계·주체마다 여섯 줄을 넘기지 않는다(`verify_guide`).
 *
 * **체크는 결정에, 질문은 읽기만.** 확인 질문(`checks`)은 '이 결정을 내렸다면 이것들을 따져 봤어야 한다' 는 목록이다 —
 * 질문마다 체크하게 하면 120줄짜리 옛 할 일 목록으로 돌아간다. 질문은 옛 할 일(PR #112 이전의 git 기록, 사용자의 매수
 * 준비 노트에서 온 순서와 교훈)에서 골라 질문 꼴로 바꿨다.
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
 *   id · stage        id 는 탭 안에서 하나 — 카드 링크(`#buy-guide/<id>`)가 된다. 단계 안의 순서는 적힌 순서다
 *   title · one       결정(질문 꼴) · 무엇을 정하는지 한 줄
 *   when              '내 상황' 에 매인 결정이면 { type: [..] } — 답하지 않았으면 보인다(아래 `applies`)
 *   checks            확인 질문 3~6개. 문자열, 또는 '내 상황' 에 매인 것은 { t, when }
 *   post              블로그 글 주소. 없으면 null — 화면이 '글 준비 중' 과 임시 자료를 보인다
 *   see               이 앱의 탭으로 이어지면 [{ href: '#탭' 또는 '#탭/그림', label }]
 *   links             [{ kind: official|post|video, title, by, url, why, when? }] — 임시 바깥 자료 3~5개
 *
 * 챙길 것 하나의 꼴(한 줄에 하나 — `verify_guide` 가 줄 단위로 읽는다):
 *   id · stage · who  id 는 결정 id 와도 겹치지 않는다(체크 저장 열쇠). who 는 WHO 가운데 하나
 *   t                 한 줄. 나의 것은 '~한다', 중개사·기관의 것은 그쪽이 해 주는 일('~해 준다')
 *   doc               서류면 true — 화면이 '서류' 배지를 붙이고 '서류만' 으로 거른다
 *   by                기관·은행 가운데 어디인지(은행·법무사·지자체 …). who 가 inst 면 반드시 적는다
 *   when              '내 상황' 에 매인 것이면 결정과 같은 꼴
 */
export const BLOG = 'https://osmin625.github.io/'

// 단계 — 겪는 순서대로. `when` 은 그 단계가 언제인지 한 마디(달 수 같은 숫자는 적지 않는다 — 사람마다 다르다).
export const STAGES = [
  { id: 'prep', label: '예산 세우기', when: '집을 보러 다니기 전' },
  { id: 'criteria', label: '무엇을 살지 정하기', when: '지역과 유형을 좁힐 때' },
  { id: 'visit', label: '매물 보기', when: '중개사무소를 다닐 때' },
  { id: 'precheck', label: '계약 전 확인', when: '가계약금을 보내기 전' },
  { id: 'contract', label: '계약', when: '계약서를 쓰는 날과 그 직후' },
  { id: 'between', label: '대출·잔금 준비', when: '계약 뒤부터 잔금 전까지' },
  { id: 'closing', label: '잔금·등기', when: '잔금을 치르는 날' },
  { id: 'move', label: '입주', when: '잔금 뒤' },
]

// 누가 챙기나. 법무사는 은행이 붙여 주거나 내가 고르지만 일의 성격(등기·세금 신고 대행)이 기관 쪽이라 inst 에 둔다.
// 매도인 쪽 서류는 중개사가 챙기게 하는 것이라 agent 에 둔다.
export const WHO = [
  { id: 'me', label: '내가', done: '했다' },
  { id: 'agent', label: '중개사가', done: '받았다' },
  { id: 'inst', label: '기관·은행이', done: '받았다' },
]

export const KINDS = { official: '공식', post: '글', video: '영상' }

export const DECISIONS = [
  {
    id: 'afford', stage: 'prep',
    title: '얼마까지 살 수 있나',
    one: '집값 상한은 내 돈과 빌릴 수 있는 돈의 합이다. 은행은 집값 대비 비율(LTV)과 소득 대비 한 해 상환액(DSR)을 함께 보고 작은 쪽까지 빌려준다.',
    post: null,
    checks: [
      '쓸 수 있는 현금이 계약금·중도금·잔금 날짜에 맞춰 손에 들어오나',
      '매달 갚을 상한을 소득에서 생활비·저축을 빼고 정했나 — 은행 한도가 아니라 내 상한이다',
      '계약금을 넣기 전에 은행 사전 심사로 실제 한도를 봤나 — 계약 뒤 한도가 모자라면 계약금을 잃을 수 있다',
      '취득세·중개보수·이사비·수리비를 빼고 남는 돈으로 상한을 잡았나',
      { t: '짧게 살 거라면 같은 집에 전세로 사는 비용과 견줬나 — 사고팔 때 드는 돈을 짧은 기간에 나눠 낸다', when: { horizon: { lo: { lt: 2 } } } },
    ],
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
    id: 'loan', stage: 'prep',
    title: '어떤 대출을 쓰나',
    one: '조건이 맞으면 정책 대출(디딤돌·보금자리론)이 먼저고, 아니면 은행 주택담보대출이다. 고정·변동 금리와 갚는 방식도 이때 정한다.',
    post: null,
    checks: [
      '정책 대출의 소득·자산·집값·면적 요건에 맞는지 신청 직전에 다시 봤나 — 자주 바뀐다',
      '고정·혼합·변동 가운데 무엇으로 — 금리가 오른 경우의 월 상환으로도 감당되나',
      '거치 기간이 끝난 뒤의 월 상환을 계산했나 — 회사 지원 대출이면 지원 이자의 과세와 퇴사 때 상환까지',
      '신청 기한이 잔금일보다 앞서는 상품인지 봤나 — 놓치면 그 대출은 못 쓴다',
      { t: '일찍 팔 수 있다면 중도상환수수료가 붙는 기간이 짧은 상품인가', when: { horizon: { lo: { lte: 3 } } } },
      { t: '혼합형이면 고정 기간이 끝난 뒤의 금리로도 감당되나', when: { horizon: { hi: { gt: 5 } } } },
    ],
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
    id: 'cost', stage: 'prep',
    title: '사는 데 드는 돈',
    one: '집값 말고도 취득세·중개보수·등기 비용·이사비가 든다. 생애 처음 사는 집이면 취득세 감면을 받을 수 있다.',
    post: null,
    checks: [
      '취득세를 위택스에서 미리 계산했나 — 주택 수·가격·면적에 따라 세율이 다르다',
      '중개보수를 상한 요율 안에서 정하고, 계약 때와 잔금 때 가운데 언제 주는지도 정했나',
      '법무사 보수·국민주택채권·인지세 견적을 항목별로 받았나',
      '선수관리비·이사비·수리비를 예산에 넣었나',
      { t: '2년 안에 팔 수도 있다면 양도세와 1주택 비과세 요건을 확인했나', when: { horizon: { lo: { lt: 2 } } } },
      { t: '오래 가질수록 양도세의 장기보유특별공제가 커진다 — 보유와 거주 기간을 따로 센다', when: { horizon: { hi: { gte: 10 } } } },
    ],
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

  {
    id: 'new-old', stage: 'criteria',
    title: '신축·구축·분양권 가운데 무엇을',
    one: '지어진 집을 사면 바로 들어가고, 분양권·입주권은 몇 년 뒤의 새 집을 지금 값으로 산다. 세금과 대출이 다르게 붙는다.',
    post: null,
    checks: [
      '언제 들어가야 하나 — 분양권·입주권은 준공까지 기다린다',
      { t: '신축이면 — 하자 보수 기간이 남았나, 공용부 하자 소송·세대 하자 접수 이력은', when: { type: ['new'] } },
      { t: '신축이면 — 새 아파트 값이 가격에 들어 있다. 몇 년 지나면 그 몫이 준다', when: { type: ['new'] } },
      { t: '분양권이면 — 전매 제한이 풀렸나, 중도금 대출을 넘겨받고 잔금 대출을 어떻게 낼지 계획했나', when: { type: ['presale'] } },
      { t: '분양권이면 — 준공을 기다리는 동안이 살 기간을 먹지 않나', when: { type: ['presale'], horizon: { hi: { lt: 5 } } } },
      { t: '구축이면 — 수리비를 가격에 넣었나. 배관 녹물·주차·엘리베이터·단열', when: { type: ['old'] } },
    ],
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
    id: 'rebuild', stage: 'criteria',
    title: '재건축 아파트를 살까',
    one: '낡은 아파트를 소유자들이 조합을 만들어 허물고 다시 짓는다. 몇 단계 인가를 거치는 동안 시간·분담금·조합원 자격이 위험이다.',
    post: null,
    when: { type: ['rebuild'] },
    checks: [
      '사업이 지금 어느 단계인가 — 사업시행인가(감정평가)와 관리처분인가(분담금 확정)가 큰 고비다',
      '사업성을 봤나 — 대지지분·용적률·조합원 수. 소형 평형이 많으면 분담금이 커진다',
      '동의율을 전체·토지면적·동별 세 기준으로 봤나 — 한 동이 모자라면 막힌다',
      '사도 조합원 지위가 넘어오나 — 투기과열지구의 양도 제한과 그 예외를 조합·구청에 확인',
      '재건축초과이익환수 부담금과 이주 기간에 지낼 곳을 계산에 넣었나',
      { t: '살 기간 안에 사업이 끝나지 않을 수 있다 — 그 기다림을 감당하나', when: { horizon: { hi: { lt: 10 } } } },
    ],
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
    id: 'redevelop', stage: 'criteria',
    title: '재개발 구역의 집을 살까',
    one: '낡은 주택가를 도로·상하수도까지 새로 깔아 아파트 단지로 바꾼다. 재건축보다 공공성이 커 절차가 길고, 무엇을 사야 새 집을 받는지가 까다롭다.',
    post: null,
    when: { type: ['redevelop'] },
    checks: [
      '무엇을 사야 입주권이 나오나 — 권리산정기준일 뒤의 지분 쪼개기는 현금청산이 될 수 있다',
      '사업이 지금 어느 단계인가 — 정비구역 지정·조합 설립·사업시행인가·관리처분인가',
      '내 집 감정평가액이 낮으면 분담금이 커진다 — 비슷한 집의 감정가를 들어 봤나',
      '이주·철거 기간에 지낼 곳과 이주비 대출을 계획했나',
      { t: '살 기간 안에 사업이 끝나지 않을 수 있다 — 그 기다림을 감당하나', when: { horizon: { hi: { lt: 10 } } } },
    ],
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
    id: 'remodel', stage: 'criteria',
    title: '리모델링 단지를 살까',
    one: '허물지 않고 뼈대를 남긴 채 늘리거나 고친다. 재건축보다 연한·동의 문턱이 낮지만 늘릴 수 있는 세대가 적어 사업성이 다르다.',
    post: null,
    when: { type: ['remodel'] },
    checks: [
      '수직·수평·별동 증축 가운데 무엇인가 — 별동은 구조가 좋아 새로 들어오는 사람이 더 좋은 집을 가져가기도 한다',
      '기존 구조(베이 수·층고·동 배치)를 거의 그대로 둔다 — 지금 평면이 괜찮나',
      '사업 단계와 동의율을 확인했나',
      '늘릴 수 있는 세대가 적어 분담금이 크다 — 그 셈을 해 봤나',
      { t: '살 기간 안에 사업이 끝나지 않을 수 있다 — 그 기다림을 감당하나', when: { horizon: { hi: { lt: 10 } } } },
    ],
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
    id: 'location', stage: 'criteria',
    title: '입지를 무엇으로 저울질하나',
    one: '출퇴근·교통·학군·생활 편의 가운데 나에게 무엇이 먼저인지 정하고, 그 기준으로 후보 지역을 좁힌다.',
    post: null,
    checks: [
      '변하지 않는 것을 먼저 봤나 — 역, 강·공원, 직장까지 거리',
      '개발 호재는 \'계획\' 과 \'착공\' 을 구분했나 — 계획만 있는 노선은 늦어지거나 바뀐다',
      '주변 입주 물량을 같은 생활권으로 넓게 봤나',
      '출퇴근 시간을 문 앞에서 문 앞까지 쟀나',
      { t: '오래 살 거라면 아이가 다닐 학교를 한 단계 앞을 보고 골랐나', when: { horizon: { hi: { gte: 5 } } } },
    ],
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
    id: 'unit', stage: 'visit',
    title: '단지·평형·층·향을 고르고 임장하기',
    one: '같은 지역 안에서 단지 규모·관리 상태·평면·층·향이 값과 살기 편함을 가른다. 서류로 걸러 두고 현장에서 확인한다.',
    post: null,
    checks: [
      '세대수가 큰 단지인가 — 거래가 잦아 시세가 분명하고 팔기 쉽다',
      '평일·주말, 낮·밤에 두 번 이상 가 봤나 — 교통·소음·주차는 한 번으로 안 보인다',
      '누수·결로·곰팡이, 녹물·수압, 샷시·보일러를 봤나',
      '중개사무소 여러 곳에서 급매가 있는지, 매도인이 왜 파는지 들었나',
      '본 매물을 한 표로 적었나 — 동·호, 평형, 가격, 수리 상태, 입주 가능일',
      { t: '오래 살 거라면 방 수를 가족 계획에 맞췄나', when: { horizon: { hi: { gte: 5 } } } },
    ],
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

  {
    id: 'when', stage: 'criteria',
    title: '지금 살까 기다릴까',
    one: '금리·입주 물량·거래량 같은 흐름이 지금 어디쯤인지 본다. 시점을 맞히기보다, 그 흐름이 내 대출과 입주 시기에 무엇을 뜻하는지를 본다.',
    post: null,
    checks: [
      '금리 흐름이 내 대출에 무엇을 뜻하나 — 변동 금리면 특히',
      '주변 입주가 몰리는 때인가 — 입주장에는 전세·급매가 쏟아져 사는 쪽이 유리하다',
      '시점보다 내 일정이 먼저다 — 지금 집 만기·보증금 돌려받을 날과 맞나',
      '기다리는 동안 내는 전세·월세도 비용으로 셌나',
    ],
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
    id: 'price', stage: 'visit',
    title: '이 값이 적정한가',
    one: '같은 단지·같은 평형의 최근 실거래와 견주고, 층·향·시점을 맞춰 본다. 호가는 파는 사람의 희망이지 시세가 아니다.',
    post: null,
    checks: [
      '같은 단지·평형의 최근 실거래와 층·향·시점을 맞춰 견줬나',
      '호가와 실거래 사이가 얼마나 벌어졌나 — 급매가 있나',
      '은행이 쓰는 시세로 대출 한도가 어떻게 나오나',
      '수리 상태를 인테리어 견적으로 가격에 바꿨나',
    ],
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

  {
    id: 'precheck', stage: 'precheck',
    title: '계약 전에 무엇을 확인하나',
    one: '등기부로 진짜 주인·근저당·가압류를, 건축물대장으로 면적·위반 여부를, 토지거래허가구역인지를 계약금 넣기 전에 본다.',
    post: null,
    checks: [
      '등기부 갑구 — 소유자가 계약 상대와 같나, 압류·가압류·가처분·가등기가 있나',
      '등기부 을구 — 근저당이 있으면 잔금으로 갚고 말소한다는 것을 특약에 적었나',
      '매도인 신분증을 등기부와 대조했나 — 대리인이면 위임장·인감증명서를 받고 소유자와 직접 통화',
      '건축물대장의 위반건축물·면적, 매도인의 세금 체납(완납증명서)을 봤나',
      '토지거래허가구역인가 — 그렇다면 허가 → 계약서 → 거래신고 순서다',
    ],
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
    id: 'tenant', stage: 'contract',
    title: '세입자가 있는 집과 계약서 특약',
    one: '세입자가 있으면 보증금과 임대인 지위가 같이 넘어오고, 갱신요구권 때문에 들어갈 날이 밀릴 수 있다. 약속은 특약으로 적는다.',
    post: null,
    checks: [
      '세입자의 만기·갱신요구권 사용 여부·퇴거 의사를 세입자에게 직접 확인했나',
      '내보낸다면 퇴거 날짜와 보증금 정산을, 그대로 둔다면 넘겨받는 보증금을 계약서에 적었나',
      '특약 — 잔금일까지 권리 상태 유지, 숨은 하자 보수, 대출이 안 될 때의 처리',
      '가계약금 전에 핵심 조건을 문자로 남기고, 계약금은 등기부 소유자 명의 계좌로만 보내나',
      '세입자를 그대로 두면 생애최초 감면이 추징될 수 있다 — \'사는 데 드는 돈\' 의 판정',
    ],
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
    id: 'closing', stage: 'closing',
    title: '잔금·등기·입주',
    one: '잔금날 대출이 실행되고 소유권 이전 등기를 낸다. 거래 신고와 전입 신고에는 기한이 있다.',
    post: null,
    checks: [
      '대출 실행일을 잔금일에 맞췄나 — 심사에 몇 주 걸린다',
      '은행 이체 한도를 잔금보다 크게 늘렸나',
      '잔금 당일 등기부를 다시 떼 새 압류·근저당이 없는지 봤나',
      '취득세 신고와 이전 등기를 기한 안에 — 생애최초 감면은 신고 때 같이 신청해야 된다',
      '관리비·공과금·선수관리비를 잔금일 기준으로 정산했나',
    ],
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
  {
    id: 'move', stage: 'move',
    title: '이사·입주 준비',
    one: '잔금 뒤에도 기한이 붙은 일이 있다. 놓치면 과태료나 감면 추징으로 이어지는 것을 먼저 챙긴다.',
    post: null,
    checks: [
      '전입신고를 이사한 날부터 기한 안에 했나 — 주소 일괄 변경도 그때 같이 신청한다',
      '이사업체 견적을 두세 곳 받고, 계약서에 인원·차량·추가 비용·배상 보험을 적었나',
      '도시가스 설치, 전기·수도 명의 변경, 관리사무소 입주자·차량 등록을 했나',
      '대출·허가가 정한 실거주 의무 기간과 생애최초 감면의 추징 기간이 끝나는 날을 달력에 적었나',
      '등기필정보와 취득 서류·수리 영수증을 모아 두었나 — 취득세·중개보수와 샷시·보일러 같은 큰 수리는 팔 때 양도세의 필요경비가 된다(도배·장판은 아니다)',
    ],
    see: [],
    links: [
      {
        kind: 'official', title: '정부24 — 전입신고', by: '행정안전부',
        url: 'https://www.gov.kr/mw/AA020InfoCappView.do?CappBizCD=13100000016',
        why: '기한·준비물·온라인 신청. 전출은 따로 신고하지 않아도 같이 처리된다.',
      },
      {
        kind: 'official', title: '우체국 주거이전 서비스', by: '우정사업본부',
        url: 'https://service.epost.go.kr/front.RetrieveAddressMoveInfo.postal',
        why: '옛 주소로 오는 우편물을 새 주소로 옮겨 받는다.',
      },
      {
        kind: 'official', title: '폐가전 무상 방문수거', by: 'E-순환거버넌스',
        url: 'https://www.15990903.or.kr',
        why: '버릴 가전을 이사 전에 무료로 가져가게 예약한다.',
      },
    ],
  },
]

export const TASKS = [
  // ── 예산 세우기 ──
  { id: 'p-cash', stage: 'prep', who: 'me', t: '쓸 수 있는 현금과 그 돈이 손에 들어오는 날짜를 적는다 — 예금 만기, 지금 집 보증금' },
  { id: 'p-income', stage: 'prep', who: 'me', doc: true, t: '소득·재직 증빙을 뗀다 — 원천징수영수증이나 소득금액증명원, 재직증명서. 대출 상담에 쓴다' },
  { id: 'p-history', stage: 'prep', who: 'me', t: '나와 가족이 집을 가진 적이 있는지 정리하고 누구 명의로 살지 계약 전에 정한다 — 정책 대출·감면 자격이 여기서 갈리고, 등기 뒤에 명의를 바꾸면 세금이 다시 붙는다' },
  { id: 'p-family', stage: 'prep', who: 'me', doc: true, t: '가족에게 받는 돈이 있으면 증여인지 빌리는 것인지 정한다 — 증여는 신고 기한이 있고, 빌리면 차용증과 이자 이체 기록을 남긴다' },
  { id: 'p-jeonse', stage: 'prep', who: 'me', t: '지금 전세대출이 있으면 집을 산 뒤에도 유지·연장되는지 은행에 묻는다 — 회수되면 그 돈도 잔금 계획에 넣는다' },
  { id: 'p-bank', stage: 'prep', who: 'inst', by: '은행', t: '상담에서 예상 한도와 금리를 알려 준다 — 나는 두세 곳에서 받아 견준다' },
  { id: 'p-policy', stage: 'prep', who: 'inst', by: '주택도시기금·주택금융공사', t: '누리집에서 정책 대출 자격을 미리 조회할 수 있다' },
  // ── 무엇을 살지 정하기 ──
  { id: 'c-priority', stage: 'criteria', who: 'me', t: '출퇴근·학군·예산 가운데 무엇이 먼저인지 같이 살 사람과 맞춘다' },
  { id: 'c-short', stage: 'criteria', who: 'me', t: '후보 지역과 단지를 몇 곳으로 좁혀 적는다' },
  { id: 'c-stage', stage: 'criteria', who: 'inst', by: '구청·조합', t: '정비사업이면 — 지금 단계와 조합원 자격을 답해 준다. 중개사 말만 듣지 말고 여기에 직접 묻는다', when: { type: ['rebuild', 'redevelop', 'remodel'] } },
  // ── 매물 보기 ──
  { id: 'v-office', stage: 'visit', who: 'me', t: '중개사무소가 등록된 곳인지, 설명하는 사람이 공인중개사 본인인지 확인한다' },
  { id: 'v-note', stage: 'visit', who: 'me', t: '집을 볼 때 사진을 찍고 하자를 적는다 — 누수·결로·수압·샷시' },
  { id: 'v-mgmt', stage: 'visit', who: 'me', t: '관리사무소에서 관리비·주차·장기수선 계획을 묻는다' },
  { id: 'v-papers', stage: 'visit', who: 'agent', doc: true, t: '보여 주는 매물의 등기부와 건축물대장을 먼저 떼어 보여 준다' },
  { id: 'v-seller', stage: 'visit', who: 'agent', t: '매도 사유·입주 가능일·세입자 유무를 매도인에게 확인해 알려 준다' },
  { id: 'v-comps', stage: 'visit', who: 'agent', t: '같은 단지의 최근 실거래와, 지금 나와 있는 다른 매물을 함께 견줘 준다' },
  // ── 계약 전 확인 ──
  { id: 'k-reg', stage: 'precheck', who: 'me', doc: true, t: '등기사항증명서를 내가 직접 다시 뗀다 — 중개사가 준 것과 발급 날짜·내용을 대조한다' },
  { id: 'k-bldg', stage: 'precheck', who: 'me', doc: true, t: '건축물대장과 토지이용계획을 열람한다' },
  { id: 'k-loan', stage: 'precheck', who: 'me', t: '은행에 이 집 주소로 대출이 되는지, 한도가 얼마인지 다시 묻는다' },
  { id: 'k-terms', stage: 'precheck', who: 'me', t: '값·계약금·잔금일·특약, 그리고 물릴 때 누가 얼마를 포기하는지를 문자로 합의하고 나서 가계약금을 보낸다' },
  { id: 'k-date', stage: 'precheck', who: 'me', t: '잔금일은 은행과 등기소가 여는 날로 잡는다 — 재산세 과세기준일의 앞인지 뒤인지에 따라 그 해 재산세를 누가 내는지도 갈린다' },
  { id: 'k-permit-apply', stage: 'precheck', who: 'me', doc: true, t: '허가구역이면 — 매도인과 함께 토지거래허가를 신청한다. 허가신청서, 토지이용계획서, 토지취득자금 조달계획서' },
  { id: 'k-explain', stage: 'precheck', who: 'agent', doc: true, t: '중개대상물 확인·설명서 초안을 계약일 전에 보내 준다 — 권리관계·시설 상태·관리비' },
  { id: 'k-id', stage: 'precheck', who: 'agent', t: '매도인이 등기부 소유자 본인인지 신분증으로 확인한다 — 대리인이면 위임장과 인감증명서' },
  { id: 'k-resident', stage: 'precheck', who: 'agent', doc: true, t: '전입세대확인서를 매도인에게 받아 준다 — 등기부에 안 나오는 세입자·전입자가 있는지는 이것으로 본다' },
  { id: 'k-tenant', stage: 'precheck', who: 'agent', t: '세입자가 있으면 — 임대차 계약서, 보증금과 만기, 갱신요구권을 이미 썼는지를 확인해 준다' },
  { id: 'k-permit', stage: 'precheck', who: 'agent', t: '토지거래허가구역인지 알려 주고, 구역이면 허가·계약·신고 순서를 알려 준다' },
  { id: 'k-value', stage: 'precheck', who: 'inst', by: '은행', t: '대출에 쓰는 시세와 그 집으로 빌릴 수 있는 금액을 알려 준다' },
  { id: 'k-gov', stage: 'precheck', who: 'inst', by: '지자체', t: '허가구역이면 — 신청을 심사해 허가를 내준다. 허가가 나야 계약서를 쓸 수 있고, 허가받은 목적대로 써야 하는 의무가 붙는다' },
  { id: 'k-presale', stage: 'precheck', who: 'inst', by: '시행사·중도금 은행', doc: true, t: '분양권이면 — 분양계약서의 명의·납부 내역과, 중도금 대출을 넘겨받을 수 있는지를 확인해 준다', when: { type: ['presale'] } },
  // ── 계약 ──
  { id: 't-bring', stage: 'contract', who: 'me', doc: true, t: '신분증·도장을 챙기고 계약금을 보낼 이체 한도를 늘려 둔다' },
  { id: 't-match', stage: 'contract', who: 'me', t: '계약서의 주소·면적·금액·날짜를 등기부·건축물대장과 한 줄씩 대조한다' },
  { id: 't-special', stage: 'contract', who: 'me', t: '특약을 소리 내어 읽는다 — 근저당 말소, 잔금일까지 권리 유지, 하자, 대출이 안 될 때' },
  { id: 't-account', stage: 'contract', who: 'me', t: '계약금은 등기부 소유자 이름의 계좌로만 보낸다' },
  { id: 't-keep', stage: 'contract', who: 'me', doc: true, t: '계약서 원본과 계약금 영수증을 받는다' },
  { id: 't-fund', stage: 'contract', who: 'me', doc: true, t: '자금조달계획서를 내야 하는 거래면 — 계획서와 증빙을 준비한다' },
  { id: 't-explain', stage: 'contract', who: 'agent', doc: true, t: '중개대상물 확인·설명서를 설명하고 서명해 한 부를 준다' },
  { id: 't-bond', stage: 'contract', who: 'agent', doc: true, t: '공제증서(손해배상 보증) 사본을 준다' },
  { id: 't-reg', stage: 'contract', who: 'agent', t: '계약 직전에 등기부를 새로 떼어 보여 준다' },
  { id: 't-report', stage: 'contract', who: 'agent', doc: true, t: '거래 신고를 기한 안에 하고 신고필증을 준다' },
  { id: 't-gov', stage: 'contract', who: 'inst', by: '지자체', doc: true, t: '계약 뒤 거래 신고를 받아 신고필증을 내준다 — 등기할 때 쓴다' },
  // ── 대출·잔금 준비 ──
  { id: 'b-apply', stage: 'between', who: 'me', t: '대출을 정식으로 신청한다 — 심사 기간을 은행에 묻고 잔금일에서 거꾸로 센다. 실행될 때까지 새 대출·카드 할부·이직은 미룬다' },
  { id: 'b-docs', stage: 'between', who: 'me', doc: true, t: '대출 서류를 은행이 준 목록대로 낸다 — 매매계약서, 계약금 영수증, 주민등록등본·초본, 가족관계증명서, 소득·재직 증빙' },
  { id: 'b-lawyer', stage: 'between', who: 'me', t: '소유권 이전 등기를 맡길 법무사를 정하고 견적을 항목별로 받는다' },
  { id: 'b-mid', stage: 'between', who: 'me', t: '중도금이 있으면 날짜를 지킨다 — 중도금이 건너가면 계약금만 포기하고 물릴 수 없다' },
  { id: 'b-limit', stage: 'between', who: 'me', t: '잔금일 이체 한도를 잔금보다 크게 늘린다' },
  { id: 'b-old', stage: 'between', who: 'me', t: '지금 사는 집 주인에게 나갈 날을 문자나 서면으로 알리고 보증금 받을 날을 잔금일에 맞춘다 — 만기·갱신 상태에 따라 통보가 효력을 내기까지 기간이 있다' },
  { id: 'b-day', stage: 'between', who: 'agent', t: '잔금일의 시간·장소를 매도인·법무사와 맞춘다' },
  { id: 'b-clear', stage: 'between', who: 'agent', t: '매도인이 근저당을 갚고 지울 준비, 세입자가 나갈 날을 확인한다' },
  { id: 'b-review', stage: 'between', who: 'inst', by: '은행', t: '심사하고 승인 여부와 금액을 알려 준다 — 실행일은 잔금일로 잡아 달라고 한다' },
  { id: 'b-quote', stage: 'between', who: 'inst', by: '법무사', t: '필요한 서류와 등기 비용 견적을 알려 준다' },
  // ── 잔금·등기 ──
  { id: 'z-bring', stage: 'closing', who: 'me', doc: true, t: '법무사가 알려 준 서류를 챙긴다 — 신분증, 도장, 주민등록등본·초본, 매매계약서 원본' },
  { id: 'z-reg', stage: 'closing', who: 'me', doc: true, t: '잔금을 보내기 직전에 등기부를 다시 뗀다 — 새 압류·근저당이 없어야 한다' },
  { id: 'z-house', stage: 'closing', who: 'me', t: '집을 마지막으로 본다 — 약속한 수리, 남은 짐, 두고 가기로 한 것' },
  { id: 'z-pay', stage: 'closing', who: 'me', t: '잔금을 보내고 영수증·열쇠·비밀번호를 받는다' },
  { id: 'z-fee', stage: 'closing', who: 'me', doc: true, t: '중개보수를 주기로 한 때에 주고 현금영수증을 받는다' },
  { id: 'z-settle', stage: 'closing', who: 'agent', doc: true, t: '관리비·공과금·선수관리비를 잔금일 기준으로 정산한 표를 준다' },
  { id: 'z-seller', stage: 'closing', who: 'agent', doc: true, t: '매도인의 등기 서류(등기필정보·매도용 인감증명서)가 법무사에게 넘어가는지 본다' },
  { id: 'z-run', stage: 'closing', who: 'inst', by: '은행', t: '대출을 실행한다 — 돈이 어느 계좌로 가는지는 내가 미리 물어 둔다' },
  { id: 'z-erase', stage: 'closing', who: 'inst', by: '은행·법무사', t: '매도인의 근저당을 잔금으로 갚고 말소한다' },
  { id: 'z-file', stage: 'closing', who: 'inst', by: '법무사', doc: true, t: '취득세를 신고·납부하고 소유권 이전 등기를 접수한다 — 감면은 취득세를 신고할 때 같이 신청해 달라고 하고 접수증을 받아 둔다' },
  // ── 입주 ──
  { id: 'm-movein', stage: 'move', who: 'me', t: '전입신고를 기한 안에 한다' },
  { id: 'm-reg', stage: 'move', who: 'me', doc: true, t: '등기가 끝나면 등기부를 떼어 내 이름과 근저당 금액을 확인한다' },
  { id: 'm-util', stage: 'move', who: 'me', t: '관리사무소에 입주 등록을 하고 가스·전기·수도 명의를 바꾼다' },
  { id: 'm-keep', stage: 'move', who: 'me', doc: true, t: '등기필정보와 취득세·중개보수·수리 영수증을 한곳에 모아 둔다 — 팔 때 쓴다' },
  { id: 'm-cal', stage: 'move', who: 'me', t: '실거주 의무와 감면 추징 기간이 끝나는 날을 달력에 적는다' },
  { id: 'm-defect', stage: 'move', who: 'me', t: '숨은 하자가 나오면 사진을 남기고 매도인에게 바로 글로 알린다 — 특약이 없어도 책임을 물을 수 있지만 안 날부터 기한이 있다' },
  { id: 'm-relay', stage: 'move', who: 'agent', t: '매도인과 연락이 안 되면 이어 달라고 한다 — 해 줄 의무는 없다' },
  { id: 'm-deed', stage: 'move', who: 'inst', by: '법무사', doc: true, t: '등기필정보와 비용 정산서를 보내 준다' },
  { id: 'm-check', stage: 'move', who: 'inst', by: '은행', t: '실거주 조건이 붙은 대출이면 전입했는지 확인한다' },
]

/**
 * '내 상황' — 답하면 맞지 않는 결정·질문을 감춘다(2026-12-05 grill). 답하지 않은 물음은 아무것도 감추지 않는다 — 처음 온
 * 사람에게는 전부 보인다. 옛 갈림길 설문(목적·지금 집·대출 …)은 걷고 둘만 남겼다: 매물 유형은 재건축·재개발·리모델링처럼
 * 통째로 남의 일인 결정을 가르고, 살 기간은 양도세·중도상환수수료·감면 추징처럼 기간에 걸린 질문을 가른다.
 *
 * 매물 유형은 여럿 고른다 — 아직 견주는 중인 사람이 많다. 살 기간은 손잡이 둘의 범위(년)다. 짧은 쪽은 '일찍 팔게 될 때
 * 무엇이 걸리나', 긴 쪽은 '그때까지 무엇을 기다릴 수 있나' 를 정한다. 경계(2·3·5·10년)는 양도세 보유 기간, 흔한
 * 중도상환수수료 기간, 혼합형 고정 기간, 장기보유공제가 커지는 기간에서 왔다 — 법·상품이 바뀌면 고친다.
 */
export const TYPES = [
  { v: 'new', label: '신축' },
  { v: 'old', label: '구축' },
  { v: 'presale', label: '분양권·입주권' },
  { v: 'rebuild', label: '재건축' },
  { v: 'redevelop', label: '재개발' },
  { v: 'remodel', label: '리모델링' },
]
export const HORIZON = { min: 1, max: 15, start: [3, 6] }

// 기간 조건 하나 — `{ lt, lte, gt, gte }` 를 모두 만족하나.
const within = (x, t) =>
  (t.lt === undefined || x < t.lt) && (t.lte === undefined || x <= t.lte) &&
  (t.gt === undefined || x > t.gt) && (t.gte === undefined || x >= t.gte)

/**
 * `when` 이 '내 상황'(`{ type: [..], horizon: [짧은, 긴] }`)과 맞나. **답하지 않은 물음은 맞는 것으로 본다** — 모르면
 * 감추지 않는다. 그래서 '내 상황' 에 매인 질문은 답하지 않은 사람에게도 읽히게 조건을 앞에 적는다('신축이면 —',
 * '짧게 살 거라면').
 */
export function applies(when, my) {
  if (!when) return true
  return Object.entries(when).every(([k, cond]) => {
    const got = my[k]
    if (!got?.length) return true
    if (Array.isArray(cond)) return got.some((v) => cond.includes(v))
    return (!cond.lo || within(got[0], cond.lo)) && (!cond.hi || within(got[1], cond.hi))
  })
}

/** 확인 질문 하나를 `{ t, when? }` 로. 문자열은 조건 없는 질문이다. */
export const checkOf = (c) => (typeof c === 'string' ? { t: c } : c)

/** 지금 '내 상황' 에서 보일 결정과, 결정마다 보일 질문. */
export function visible(my) {
  return DECISIONS.filter((d) => applies(d.when, my)).map((d) => ({
    ...d,
    shown: d.checks.map(checkOf).filter((c) => applies(c.when, my)),
  }))
}

/** 지금 '내 상황' 에서 보일 챙길 것. */
export const visibleTasks = (my) => TASKS.filter((t) => applies(t.when, my))

const norm = (s) => s.toLowerCase().replace(/[\s·().,'"’‘—–\-?!]/g, '')

/** 챙길 것 검색 — 한 줄과 어디(by)에서 찾는다. */
export function searchTasks(list, q) {
  const k = norm(q)
  return k ? list.filter((t) => norm(`${t.t}${t.by || ''}`).includes(k)) : list
}

/** 검색 — 결정 이름·한 줄·확인 질문·자료 제목·낸 곳에서 찾는다. 띄어쓰기·대소문자·점은 무시한다. */
export function search(list, q) {
  const k = norm(q)
  if (!k) return list
  return list.filter((d) =>
    norm(`${d.title}${d.one}${d.checks.map((c) => checkOf(c).t).join('')}${d.links.map((l) => l.title + l.by).join('')}`).includes(k))
}
