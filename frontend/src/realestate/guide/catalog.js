/**
 * 집 구하기 탭의 목록 — **거래 유형(월세·전세·매매)마다 결정 트리 하나**(docs/screens/design.md '집 구하기는 결정 트리다').
 *
 * 내용은 `trees/*.json` 에 있다. 이 파일은 그것을 모으고, 갈림 질문의 답으로 칸을 거르는 법만 둔다.
 *
 * **왜 JSON 인가.** 2026-12-30 까지는 이 파일 안에 JS 객체로 적었고, `scripts/verify_guide.py` 가 정규식으로 읽었다. CI 의
 * 백엔드 칸에는 node 가 없어서다. 그런데 정규식은 한 줄에 객체 둘, 큰따옴표, 줄바꿈한 `when` 을 조용히 건너뛰었다 —
 * 검토에서 구멍이 아홉 군데 나왔다. JSON 이면 파이썬이 **있는 그대로** 읽으니 읽는 쪽의 구멍이 없다. 대신 주석을 못 달므로
 * 까닭은 여기와 설계 문서에 적는다.
 *
 * ## 트리 하나의 꼴 (`trees/<id>.json`)
 *
 *   id · label · me       거래 유형(buy·jeonse·rent), 화면 이름, 첫 갈래의 이름(매수인·임차인)
 *   stages                겪는 순서의 단계 `{ id, label, when, meet }`. `when` 은 언제인지 말로(달 수는 사람마다 다르다).
 *                         `meet` 가 있으면 갈래가 만나는 날이다 — 세 갈래를 가로지르는 띠로 그린다
 *   nodes                 칸. 적힌 순서가 화면 순서다
 *
 * ## 칸 하나의 꼴
 *
 *   id · stage · who      id 는 **세 트리를 통틀어 하나**다(체크 저장 열쇠이고 `#buy-guide/<id>` 링크다). who 는 WHO 의 id
 *   by                    기관·은행 갈래에서 어디인지(은행·법무사·주민센터 …)
 *   label                 칸에 보이는 **유일한 글자** — 짧게. 나머지는 전부 참고 패널에 있다
 *   one                   패널 맨 위 한두 문장
 *   doc                   서류를 떼거나 받는 칸
 *   ask                   갈림 질문 `{ key, multi, options: [{ v, label, hint, only }] }`(only 는 여럿 고르는 물음에서 혼자만 서는 답) — 답이 아래 칸들의 `when` 을 가른다
 *   when · tag            `{ <ask.key>: [값…] }` 과 답하기 전에 가지에 붙는 꼬리표. **답하지 않은 물음은 아무것도 감추지
 *                         않는다** — 모르면 감추지 않는다(가지에 매달린 칸 `hungOf` 만 고른 뒤에 나온다). 꼬리표가 조건을 말한다
 *   guide                 '이럴 땐 이렇게' — [내 상황, 이렇게 한다]. 결정 칸과 갈림 질문에만
 *   checks                따져 볼 것. 문자열이거나 `{ t, when }`
 *   docs · links · see · post   서류(이름·어디서), 바깥 자료, 이 앱의 탭, 블로그 글 주소
 *
 * **숫자는 적지 않는다.** 대출 한도·세율·감면액·요율·신고 기한의 일 수는 정책으로 바뀐다 — 무엇을 다루는지만 적고 값은
 * 원문에서 본다(루트 CLAUDE.md '화면 문구에는 시간이 지나도 맞는 것만'). 예외는 `firstHome.js` 한 곳이다.
 *
 * 목록이 온전한지는 `scripts/verify_guide.py`, 링크가 살아 있는지는 `scripts/probe_guide_links.py` 가 본다.
 */
import buy from './trees/buy.json'
import jeonse from './trees/jeonse.json'
import rent from './trees/rent.json'

export const BLOG = 'https://osmin625.github.io/'

// 고르는 순서 — 가벼운 거래부터. 월세가 가장 짧고 매매가 가장 길다.
export const TREES = [rent, jeonse, buy]

// 갈래. 첫 갈래의 이름은 트리마다 다르다(`tree.me`). 법무사·주민센터·보증기관은 일의 성격(등기·신고·보증)이 기관 쪽이라
// inst 에 두고 칸마다 `by` 로 어디인지 적는다. 매도인·집주인 쪽 서류는 중개사가 챙기게 하는 것이라 agent 에 둔다.
// `done` 은 체크의 뜻이다 — 내 칸은 했다, 남의 칸은 받았다·확인했다.
export const WHO = [
  { id: 'me', done: '했어요' },
  { id: 'agent', label: '중개사', done: '받았어요' },
  { id: 'inst', label: '은행·기관', done: '확인했어요' },
]

export const KINDS = { official: '공식', post: '글', video: '영상' }

const has = (got) => (Array.isArray(got) ? got.length > 0 : got != null && got !== '')

/** `when` 의 물음에 다 답했나 — 답했으면 가지의 꼬리표를 떼고 줄기에 붙인다. */
export const answered = (when, ans) => !when || Object.keys(when).every((k) => has(ans[k]))

/** `when` 이 답과 맞나. **답하지 않은 물음은 맞는 것으로 본다.** 여럿 고르는 물음은 하나라도 걸치면 맞다. */
export function applies(when, ans) {
  if (!when) return true
  return Object.entries(when).every(([k, allowed]) => {
    const got = ans[k]
    if (!has(got)) return true
    return Array.isArray(got) ? got.some((v) => allowed.includes(v)) : allowed.includes(got)
  })
}

/** 따져 볼 것 하나를 `{ t, when? }` 로. 문자열은 조건 없는 질문이다. */
export const checkOf = (c) => (typeof c === 'string' ? { t: c } : c)

/** 지금 답에서 보일 칸 — 칸마다 보일 질문(`shown`)을 붙인다. */
/**
 * 화면에 쓰는 답 — 저장된 답에서, **감춰진 물음의 답은 '해당 없음' 으로** 바꾼 것. 물음 안의 물음(신축 → 다 지어진 집인가)이
 * 있어서다. 구축을 고르면 신축 쪽 물음은 사라지는데, 그 답을 '안 고름' 으로 두면 분양권 칸이 다시 다 보이고(안 고른 물음의
 * 칸은 감추지 않는다), 예전 답을 그대로 두면 보이지 않는 답이 칸을 감춘다. 물음은 nodes 의 순서대로 본다 — 앞 물음이 먼저다.
 */
export const RULED_OUT = '\u0000'
export function effective(tree, ans) {
  const eff = {}
  for (const n of tree.nodes) {
    if (!n.ask) continue
    // 선택지에 없는 답은 버린다 — 물음을 고치면(여럿 고르기 → 하나, 선택지 이름 변경) 저장된 옛 답이 칸을 통째로 감춘다.
    const vs = n.ask.options.map((o) => o.v)
    const got = ans[n.ask.key]
    const ok = n.ask.multi ? listOf(got).filter((v) => vs.includes(v)) : (vs.includes(got) ? got : undefined)
    // 앞 물음을 안 골랐으면(골랐다가 다시 눌러 푼 것도) 안쪽 답은 '안 고름' 이다 — 그리지 않는 물음의 저장된 답이 칸을 가르면
    // 화면은 아무것도 안 고른 모양인데 칸이 말없이 사라지고, 그릴 곳 없는 칸이 진행 수에 들어 다 해도 수가 안 찬다.
    // 저장된 답은 남는다 — 앞 물음을 다시 고르면 되살아난다.
    eff[n.ask.key] = !applies(n.when, eff) ? RULED_OUT : answered(n.when, eff) ? ok : undefined
  }
  return eff
}

/**
 * 여럿 고르는 물음의 답을 목록으로. 하나 고르던 물음을 여럿 고르기로 바꾸면 저장된 옛 답은 글자 하나다 — 버리지 않고
 * 한 칸 목록으로 올린다(버리면 '안 써요' 로 감췄던 갈래가 말없이 다시 나온다).
 */
export const listOf = (got) => (Array.isArray(got) ? got : typeof got === 'string' ? [got] : [])

/**
 * 가지에 매달리는 칸 — 갈림 질문 바로 뒤에(같은 갈래·같은 단계) 오는, 그 물음의 선택지 **하나**에만 매인 칸. 칸 id → 그 물음.
 * 물음 안의 물음도 여기 든다. 화면은 이 칸을 그 선택지의 가지에 그리고, 그 물음을 고르기 전에는 그리지 않는다.
 * 트리에서 한 번만 센다(답과 무관) — 보이는 칸에서 다시 세면 사이의 칸이 답으로 사라질 때 매달리는 칸이 달라진다.
 * `verify_guide` 의 hung 과 같은 규칙이다.
 */
const HUNG = new Map()
export function hungOf(tree) {
  if (!HUNG.has(tree.id)) {
    const m = new Map()
    for (const w of WHO) {
      const lane = tree.nodes.filter((n) => n.who === w.id)
      lane.forEach((n, i) => {
        if (!n.ask) return
        for (let j = i + 1; j < lane.length; j += 1) {
          const x = lane[j]
          const ks = x.when ? Object.keys(x.when) : []
          if (x.stage !== n.stage || ks.length !== 1 || ks[0] !== n.ask.key || x.when[ks[0]].length !== 1) break
          m.set(x.id, n)
        }
      })
    }
    HUNG.set(tree.id, m)
  }
  return HUNG.get(tree.id)
}

/**
 * 지금 답으로 보이는 칸. 가지에 매달린 칸은 그 물음을 고른 뒤에야 든다 — 그리지 않는 칸을 진행 수에 세면 보이는 칸을
 * 다 해도 수가 차지 않는다.
 */
export function visible(tree, ans) {
  const hung = hungOf(tree)
  return tree.nodes
    .filter((n) => applies(n.when, ans) && (!hung.has(n.id) || answered(n.when, ans)))
    .map((n) => withShown(n, ans))
}

/** 칸에 지금 답으로 보일 따져 볼 것(`shown`)을 붙인다 — 답으로 감춰진 칸도 링크로 들어오면 패널은 연다. */
export const withShown = (n, ans) => ({
  ...n,
  shown: (n.checks || []).map(checkOf).filter((c) => applies(c.when, ans)),
})

/** 칸 id 가 어느 트리에 있나 — 나눈 링크(`#buy-guide/<id>`)로 들어왔을 때 그 거래 유형을 연다. */
export const treeOf = (id) => TREES.find((t) => t.id === id || t.nodes.some((n) => n.id === id))
