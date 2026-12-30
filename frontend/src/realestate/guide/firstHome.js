/**
 * 생애최초 주택 구입 취득세 감면 판정 — 집 구하기 탭에서 정책 숫자를 코드에 두는 **유일한 곳**이다.
 *
 * 탭의 나머지는 대출 한도·세율·감면액을 적지 않는다(catalog.js 머리 주석). 여기만 예외인 것은 사용자가 '문구만 읽고 알아서
 * 하라' 대신 대상인지 **판정해** 달라고 해서다(2026-12-01 요청, 12-05 grill 에서 되살림). 판정하려면 선이 있어야 하니
 * 숫자를 `FIRST_HOME` 한 곳에만 두고, 화면에는 조문과 확인한 날을 같이 보인다. 적용 기한(`until`)이 지나면 '모름' 으로
 * 내린다 — 법이 연장됐는지 모르는 채 '대상' 이라고 말하지 않게.
 *
 * **기본값은 실거주·첫 집이다**(12-05 grill). 이 탭을 여는 사람 대부분이 그렇다. 그래서 판정 칸은 접혀 있고, 집값 하나만
 * 고르면 판정이 나온다. 아니면 펼쳐서 바꾼다.
 *
 * - 본인·배우자 이력만 본다. 부모·형제의 집은 따지지 않는다.
 * - 분양권·입주권만 가졌던 이력은 조문에 없어 판정하지 않고 확인하라고 적는다.
 * - 2026 개정에서 '취득 3개월 안 전입' 과 '3개월 안 추가 취득' 추징이 빠졌다. 인터넷에는 옛 안내가 많이 남아 있어 법제처
 *   원문으로 맞췄다.
 * - 300만 원 한도(아파트가 아닌 소형 공동주택·도시형 생활주택·인구감소지역)는 이 탭이 다루는 아파트에 해당하지 않아 뺐다.
 */
export const FIRST_HOME = {
  law: '지방세특례제한법 제36조의3',
  checked: '2026-12-05', // 법제처 원문(법률 제21738호, 2026-06-02 시행)을 본 날
  until: '2028-12-31', // 이날 취득분까지 감면
  priceCap: 12, // 억 원 — 취득 당시 가액
  limit: 200, // 만 원 — 산출세액에서 빼는 한도. 그보다 적으면 면제. 여럿이 함께 사도 집 하나에 이만큼
  keepYears: 3, // 취득일부터 이 안에 팔거나 증여하거나 세를 놓으면 추징
  leaseGrace: 1, // 세입자를 넘겨받고 남은 임대차가 이 안이면 그 만료일부터 keepYears 를 센다
}
const FH = FIRST_HOME

export const FH_DEFAULT = { live: 'yes', first: 'never' }

export const FH_QUESTIONS = [
  {
    k: 'live', q: '내가 들어가 살 집인가요?',
    options: [
      { v: 'yes', label: '실거주' },
      { v: 'no', label: '세를 놓는다', said: '세를 놓음' },
    ],
  },
  {
    k: 'first', q: '본인·배우자가 집을 가져 본 적이 있나요?',
    options: [
      { v: 'never', label: '없다', said: '첫 집' },
      { v: 'small', label: '작은 집·상속 지분뿐', sub: '무주택으로 쳐 주는 경우', said: '첫 집(무주택으로 쳐 줌)' },
      { v: 'before', label: '있다', said: '집을 가진 적 있음' },
    ],
  },
  {
    k: 'price', q: `살 집 값이 ${FH.priceCap}억 원 이하인가요?`,
    options: [
      { v: 'under', label: `${FH.priceCap}억 원 이하` },
      { v: 'over', label: `${FH.priceCap}억 원 넘는다` },
    ],
  },
]

/** '무주택으로 쳐 주는 경우' 의 펼침 — 조문 제3항을 아파트 사는 사람에게 해당할 만한 것만. */
export const FH_SMALL = [
  '전용 20㎡ 이하 주택 하나',
  '시가표준액 100만 원 이하 주택',
  '상속받은 주택 지분을 모두 처분했다',
  '전세사기피해주택',
  '그 밖의 예외(지방 노후 단독주택 등)는 조문에서 확인한다',
]

/**
 * 판정 — `{ state: 'yes'|'no'|'unknown', reasons, warns }`.
 * `fh` 는 답(`{ live, first, price }`, 빠지면 기본값), `horizon` 은 살 기간 `[짧은, 긴]` 해나 없음 — 매매 트리의
 * 갈림 질문 `stay` 의 답을 GuideView 의 `STAY` 가 옮긴 범위다. 사용자는 범위를 골랐으니 문구에는 고른 해 수가 아니라 추징 기간만 찍는다.
 */
export function firstHomeVerdict(fh, horizon, today = new Date()) {
  const a = { ...FH_DEFAULT, ...fh }
  const reasons = []
  if (a.first === 'before') reasons.push('본인·배우자가 집을 가진 적이 있다.')
  if (a.live === 'no') reasons.push('본인이 살 집이어야 한다 — 세를 놓을 집은 대상이 아니다.')
  if (a.price === 'over') reasons.push(`집값이 ${FH.priceCap}억 원을 넘는다.`)
  if (reasons.length) return { state: 'no', reasons, warns: [] }
  if (today > new Date(`${FH.until}T23:59:59`)) {
    return { state: 'unknown', reasons: [`감면 기한(${FH.until} 취득분까지)이 지났다 — 연장됐는지 위택스에서 확인한다.`], warns: [] }
  }
  if (!a.price) return { state: 'unknown', reasons: [`집값이 ${FH.priceCap}억 원 이하면 대상이다 — 집값을 고르면 판정한다.`], warns: [] }
  const warns = []
  if (horizon?.length === 2 && horizon[0] < FH.keepYears) {
    warns.push(`살 기간을 ${FH.keepYears}년보다 짧게 골랐다 — ${FH.keepYears}년 안에 팔거나 세를 놓으면 감면받은 취득세를 다시 낸다.`)
  }
  return { state: 'yes', reasons: [], warns }
}

/** 대상일 때 펼치는 혜택과 조건. */
export const FIRST_HOME_PERKS = [
  { t: `취득세에서 ${FH.limit}만 원까지 뺀다 — 그보다 적으면 내지 않는다. 부부가 함께 사도 집 하나에 한 번이다.` },
  { t: '취득세를 신고할 때 같이 신청해야 감면된다. 법무사에게 맡기면 생애최초라고 미리 알린다.' },
  {
    warn: true,
    t: `취득일부터 ${FH.keepYears}년 안에 팔거나 증여하거나 세를 놓으면 감면받은 세금을 다시 낸다. 배우자에게 지분을 넘기는 것은 괜찮다.`,
  },
  {
    warn: true,
    t: `세입자를 그대로 두고 사면 세를 놓은 것으로 본다 — 남은 임대차가 ${FH.leaseGrace}년 안일 때만 그 만료일부터 ${FH.keepYears}년을 센다.`,
  },
  { t: '분양권·입주권만 가졌던 적이 있으면 조문에 따로 없다 — 위택스나 시·군·구청 세무과에 확인한다.' },
]
