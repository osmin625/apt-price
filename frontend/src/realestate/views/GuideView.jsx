import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import Card from '../../shared/Card'
import ChartLink, { chartDomId } from '../../shared/ChartLink'
import Hint from '../../shared/Hint'
import Modal from '../../shared/Modal'
import { BLOG, KINDS, TREES, WHO, answered, effective, hungOf, listOf, treeOf, visible, withShown } from '../guide/catalog'
import { FH_DEFAULT, FH_QUESTIONS, firstHomeBasis, firstHomePerks, firstHomeVerdict } from '../guide/firstHome'

/**
 * 집 구하기 — 거래 유형(월세·전세·매매)을 고르면 세 갈래(나 · 중개사 · 은행·기관)의 결정 트리가 나온다. 칸에는 짧은 이름만
 * 있고, 칸을 누르면 참고 패널이 열린다(docs/screens/design.md '집 구하기는 결정 트리다').
 *
 * 경위: 할 일 체크리스트 + 갈림길 설문(2026-11-14~12-01) → 결정별 링크 목록(12-02, PR #112) → 결정 체크리스트(12-05) →
 * 단계 타임라인 + 주체별 챙길 것(12-30 오전) → 지금(12-30). 타임라인은 내용은 맞았지만 **한눈에 들어오지 않았다** — 카드
 * 여덟 장에 문장 일흔 줄이 펼쳐져 있었다. 그래서 문장을 패널로 내리고 칸에는 이름만 남겼다.
 *
 * - **갈림 질문이 가지를 가른다.** 답하기 전에는 가지가 꼬리표('대출을 쓰면')와 함께 다 보이고, 답하면 맞지 않는 가지가
 *   사라지고 맞는 가지는 줄기에 붙는다. 모르는 사람에게 감추지 않는다(`catalog.applies`).
 * - **갈래는 시작점이 다르다.** 중개사는 집을 보러 다닐 때부터, 은행은 대출 상담부터다. 그 전 단계에는 노선이 없다.
 * - **만나는 날은 환승역으로.** 단계에 `meet` 가 있으면 그 단계에 칸이 있는 노선끼리 가로로 잇는다 — 계약일, 잔금·입주일.
 * - **참고 패널의 순서는 어느 칸이든 같다** — 한 줄 요약 → 이럴 땐 이렇게 → 따져 볼 것 → 서류 → 더 읽기. 넓은 화면에서는
 *   오른쪽에 붙어 트리가 계속 보이고, 좁으면 창(`shared/Modal`)으로 뜬다. 칸 안에서 펼치지 않는다 — 세 갈래가 나란히라
 *   한 칸이 길어지면 옆 갈래와 높이가 어긋난다.
 * - **좁은 화면에서는 갈래를 하나씩.** 375px 에 세 칸을 나란히 두면 한 칸이 110px 라 이름이 두 줄로 꺾인다.
 * - 체크·답·고른 거래 유형은 이 브라우저에만 둔다(localStorage). 체크 열쇠는 옛 것(`-v2`)을 그대로 쓴다 — 매매의 결정 칸 id 가
 *   옛 결정 id 그대로다(챙길 것은 일부를 합치거나 뺐다 — 없는 id 는 읽을 때 버린다).
 *
 * CSS 는 `gd-*` 다. 서버를 부르지 않는다. 노선도로 그린다 — 갈래가 노선, 칸이 역, 갈림 질문이 마름모,
 * 답하지 않은 가지가 점선 지선, 만나는 날이 환승역. 모양은 다른 탭과 같다(모서리 없이 선, 강조색 하나).
 */
const NOTES = [
  '월세·전세·매매 가운데 하나를 고르면, 집을 구하는 동안 나·중개사·은행·기관이 각각 무엇을 하는지가 위에서 아래로 나옵니다.',
  '마름모는 갈림 질문입니다. 아래로 갈라진 가지 가운데 내 경우를 누르면 그 가지에 딸린 칸이 나오고, 맞지 않는 칸은 사라집니다. 고르지 않으면 가지에 딸린 칸만 빼고 전부 보입니다.',
  "칸을 누르면 참고할 내용이 열립니다. 동그라미를 누르면 체크됩니다 — 중개사·은행 칸은 그쪽에서 해 주거나 서류를 받았을 때 체크하세요. 안 해 주면 요구하세요.",
  '체크와 답은 이 브라우저에만 저장됩니다.',
  '대출 한도·세율·신고 기한 같은 숫자는 정책으로 바뀌어 적지 않았습니다. 원문에서 보세요. 거래마다 순서와 서류가 조금씩 다르니 은행·법무사·중개사가 알려 주는 목록이 먼저입니다.',
]

const DONE_KEY = 'buy-guide-done-v2'
const DEAL_KEY = 'buy-guide-deal-v1'
const ANS_KEY = 'buy-guide-ans-v1'
const FH_KEY = 'buy-guide-first-v2'

function load(key, clean) {
  try {
    const raw = window.localStorage.getItem(key)
    return clean(raw ? JSON.parse(raw) : null)
  } catch {
    return clean(null)
  }
}
function save(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // 저장이 막힌 브라우저 — 이번 방문 동안만 기억한다.
  }
}

// 목록에서 빠진 칸·답은 버린다 — 남겨 두면 진척 수가 칸 수를 넘고, 사라진 선택지가 가지를 감춘다.
const NODE = Object.fromEntries(TREES.flatMap((t) => t.nodes.map((n) => [n.id, n])))
const IDS = new Set(Object.keys(NODE))
const cleanDone = (v) => (Array.isArray(v) ? v.filter((id) => IDS.has(id)) : [])
const cleanDeal = (v) => (TREES.some((t) => t.id === v) ? v : null)
function cleanAns(v) {
  const out = {}
  for (const t of TREES) {
    const got = v?.[t.id]
    const mine = {}
    for (const n of t.nodes) {
      if (!n.ask) continue
      const vs = new Set(n.ask.options.map((o) => o.v))
      const a = got?.[n.ask.key]
      if (n.ask.multi) {
        const kept = listOf(a).filter((x) => vs.has(x))
        if (kept.length) mine[n.ask.key] = kept
      } else if (vs.has(a)) mine[n.ask.key] = a
    }
    out[t.id] = mine
  }
  return out
}
function cleanFh(v) {
  const out = {}
  for (const q of FH_QUESTIONS) {
    if (q.options.some((o) => o.v === v?.[q.k])) out[q.k] = v[q.k]
  }
  return out
}

function useStored(key, clean) {
  const [v, setV] = useState(() => load(key, clean))
  useEffect(() => save(key, v), [key, v])
  return [v, setV]
}

function useMedia(query) {
  const [on, setOn] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const mq = window.matchMedia(query)
    const f = () => setOn(mq.matches)
    mq.addEventListener('change', f)
    return () => mq.removeEventListener('change', f)
  }, [query])
  return on
}

// 생애최초 판정은 살 기간을 [짧은, 긴] 해로 받는다. 매매 트리의 '몇 년 살 건가요?' 답을 그 범위로 옮긴다 —
// 선택지 이름(1~2년·3~9년·10년 이상)이 이 경계다. 고치면 buy.json 의 이름도 같이 고친다. short 만 추징 기간에 걸린다.
const STAY = { short: [1, 2], mid: [3, 9], long: [10, 15] }

const VERDICT = { yes: ['대상', 'is-yes'], no: ['대상 아님', 'is-no'], unknown: ['판정 전', 'is-unknown'] }

function FirstHome({ fh, setFh, horizon }) {
  const [open, setOpen] = useState(false)
  const v = firstHomeVerdict(fh, horizon)
  const a = { ...FH_DEFAULT, ...fh }
  const said = FH_QUESTIONS.map((q) => {
    const o = q.options.find((x) => x.v === a[q.k])
    return o ? o.said || o.label : q.unset
  }).join(' · ')
  // 기본값이 없는 물음(집값·나이)은 접힌 채로도 보인다 — 집값은 판정을, 나이는 한도를 가른다. 이미 대상이 아니면 안 고른 것은
  // 더 묻지 않는다. 고른 물음은 접었다 펴거나 칸을 다시 열 때까지 그 자리에 남긴다 — 바로 걷으면 다음 물음이 같은 자리로
  // 올라와 연달아 누른 것이 그 답이 되고, 방금 누른 단추가 사라져 포커스가 body 로 떨어진다.
  const unanswered = () => FH_QUESTIONS.filter((q) => q.unset && !a[q.k]).map((q) => q.k)
  const [asked, setAsked] = useState(unanswered)
  const folded = FH_QUESTIONS.filter((q) => asked.includes(q.k) && (a[q.k] || v.state !== 'no'))
  return (
    <div className="gd-fh">
      <div className="gd-fh-head">
        생애최초 취득세 감면
        <span className={`badge gd-verdict ${VERDICT[v.state][1]}`}>{VERDICT[v.state][0]}</span>
        <Hint notes={[
          `${firstHomeBasis()} 한도·집값 상한은 법이 바뀌면 달라지니 위택스에서 다시 보세요.`,
          '본인이 대한민국 국민인 성년일 때의 판정입니다. 실거주이고 집도 오피스텔도 가진 적 없는 것을 기본으로 두었어요. 아니면 펼쳐서 바꾸세요.',
        ]} />
      </div>
      <div className="gd-fh-said small">
        {said}
        <button type="button" className="linklike" aria-expanded={open}
                onClick={() => { setOpen(!open); setAsked(unanswered()) }}>
          {open ? '접기' : '내 경우로 바꾸기'}
        </button>
      </div>
      {(open || folded.length > 0) && (
        <div className="gd-fh-qs">
          {(open ? FH_QUESTIONS : folded).map((q) => (
            <div key={q.k} className="gd-my-row">
              <span className="gd-my-q">{q.q}</span>
              <div className="gd-chips">
                {q.options.map((o) => (
                  <button key={o.v} type="button" className={`chip${a[q.k] === o.v ? ' on' : ''}`}
                          aria-pressed={a[q.k] === o.v}
                          onClick={() => setFh({ ...fh, [q.k]: o.v })}>
                    {o.label}
                  </button>
                ))}
                {q.notes && <Hint notes={q.notes} />}
              </div>
            </div>
          ))}
        </div>
      )}
      {v.reasons.length > 0 && <ul className="gd-fh-lines">{v.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
      {v.warns.length > 0 && <ul className="gd-fh-lines">{v.warns.map((r) => <li key={r} className="is-warn">{r}</li>)}</ul>}
      {v.state === 'yes' && (
        <ul className="gd-fh-lines">
          {firstHomePerks(a).map((p) => <li key={p.t} className={p.warn ? 'is-warn' : undefined}>{p.t}</li>)}
        </ul>
      )}
    </div>
  )
}

function LinkRow({ l }) {
  return (
    <li className={`gd-link is-${l.kind}`}>
      <span className="badge is-muted">{KINDS[l.kind]}</span>
      <div>
        <a href={l.url} target="_blank" rel="noopener noreferrer">{l.title} ↗</a>
        <div className="muted small">{l.by}{l.when ? ` · ${l.when.replace('-', '.')}` : ''} — {l.why}</div>
      </div>
    </li>
  )
}

const whoLabel = (tree, w) => (w.id === 'me' ? tree.me : w.label)

/**
 * 갈림 질문 — 선 위의 마름모와, 선택지마다 하나씩 한 지점에서 나란히 갈라지는 가지. **가지가 선택지다** — 가지 머리(이름)를
 * 누르면 고른다. 선택지 표를 따로 두지 않는다: 같은 것을 표와 그림으로 두 번 보이면 그림이 장식이 된다. 그 선택지에만
 * 매인 칸(`branches`)은 그 가지에 매달린다. 고르면 고른 가지 하나가 실선 줄기로 남고, 선택지 이름은 그 머리에 한 줄로 남는다 — 답을 바꿀 수 있게.
 * 고르면 무엇이 달라지는지(hint)는 가지 머리의 title 과 참고 패널에 있다.
 * 고르기 전의 가지에는 이름만 둔다 — 가지에 매인 칸까지 나란히 달면 좁은 화면에서 칸 이름이 글자마다 꺾인다.
 * 물음 안의 물음은 **앞 물음을 고른 뒤에야 나온다**(Lane 의 draw). 접어서 제목만 보여 줬더니 신축·구축을 고르려다 그 제목을 눌렀다.
 */
function Ask({ n, value, sel, branches, draw, onAnswer, onOpen }) {
  const on = (v) => (n.ask.multi ? (value || []).includes(v) : value === v)
  const any = n.ask.multi ? (value || []).length > 0 : value != null
  // 처음 고르거나 마지막 답을 풀면 가지의 모양이 바뀌어(나란한 가지 ↔ 한 줄기) 방금 누른 단추가 새로 만들어진다 — 포커스가
  // body 로 떨어져 키보드로 이어 고를 수 없고 화면 낭독기가 자리를 놓친다. 같은 자리의 선택지로 돌려준다.
  // 물음 안의 물음도 .gd-opt 를 가지므로 제 가지 바로 아래만 순번으로 찾는다. 다음 그림(requestAnimationFrame)이 아니라
  // 타이머로 미룬다 — 그림은 가려진 창에서 아예 돌지 않는다(재 보니 45초 동안 한 번도). 타이머는 다시 그린 뒤에 돈다.
  const pick = (i) => {
    onAnswer(n.ask, n.ask.options[i].v)
    window.setTimeout(() => {
      if (document.activeElement !== document.body) return
      document.getElementById(chartDomId(n.id))?.querySelector('.gd-fork')
        ?.querySelectorAll(':scope > .gd-br > .gd-opt, :scope > .gd-br > .gd-picks > .gd-opt')[i]?.focus({ preventScroll: true })
    }, 0)
  }
  return (
    <div className={`gd-ask${sel ? ' is-sel' : ''}`} id={chartDomId(n.id)}>
      <button type="button" className="gd-ask-q" onClick={onOpen} aria-expanded={sel}>
        <span className="gd-dia" aria-hidden="true" />
        <span className="gd-ask-label">{n.label}</span>
        <span className="gd-go" aria-hidden="true">›</span>
      </button>
      {any ? (
        // 고른 뒤 — 선택지는 한 줄로 남기고(답을 바꿀 수 있게) 고른 가지의 내용은 그 아래 한 줄기로 잇는다. 가지를 나란히 둔 채
        // 안으로 들어가면 갈림마다 옆 가지 폭만큼 밀려 오른쪽이 좁아진다 — 깊이마다 같은 폭만 들여 쓴다.
        <div className="gd-fork is-picked" role="group" aria-label={n.label}>
          <div className="gd-br on">
            <div className="gd-picks">
              {n.ask.options.map((o, i) => (
                <button key={o.v} type="button" className={`gd-opt${on(o.v) ? ' on' : ' off'}`} aria-pressed={on(o.v)} title={o.hint}
                        onClick={() => pick(i)}>{o.label}</button>
              ))}
            </div>
            {n.ask.options.filter((o) => on(o.v)).flatMap((o) => branches[o.v] || []).map(draw)}
          </div>
        </div>
      ) : (
        <div className="gd-fork is-few" role="group" aria-label={n.label}>
          {n.ask.options.map((o, i) => (
            <div key={o.v} className="gd-br">
              <button type="button" className="gd-opt" aria-pressed={false} title={o.hint} onClick={() => pick(i)}>
                {o.label}
              </button>
            </div>
          ))}
        </div>
      )}
      {n.ask.multi && <div className="gd-ask-multi">여럿 고를 수 있어요</div>}
    </div>
  )
}

/** 칸 — 노선 위의 역. 역(동그라미)을 누르면 체크되고, 이름을 누르면 참고 패널이 열린다. */
function Node({ n, done, sel, dim, doneWord, onDone, onOpen }) {
  return (
    <div className={`gd-n${done ? ' is-done' : ''}${sel ? ' is-sel' : ''}${dim ? ' is-dim' : ''}`} id={chartDomId(n.id)}>
      <input type="checkbox" className="gd-ck" checked={done} onChange={onDone} aria-label={`${n.label} — ${doneWord}`} />
      <button type="button" className="gd-n-open" onClick={onOpen} aria-expanded={sel}>
        <span className="gd-n-text">
          <span className="gd-n-label">{n.label}</span>
          {n.by && <span className="gd-n-by">{n.by}</span>}
        </span>
        {n.doc && <span className="gd-pill">서류</span>}
        <span className="gd-go" aria-hidden="true">›</span>
      </button>
    </div>
  )
}

/**
 * 한 단계의 한 갈래 — 노선 한 토막. 시작 전(`before`)에는 선이 없고, 시작한 뒤에는 칸이 없는 단계에도 선이 지나간다.
 * 답하지 않은 물음에 매인 칸은 지선(점선)으로 빼고 꼬리표를 붙인다 — 같은 꼬리표가 이어지면 한 지선이다.
 * 답하고 나면 지선이 아니라 본선이다.
 */
function Lane({ who, nodes, hungTo, state, ans, sel, doneSet, docOnly, doneWord, onDone, onOpen, onAnswer }) {
  if (!nodes.length) return <div className={`gd-col is-${who}${state === 'before' ? '' : ' is-rail'}`} />
  // 가지에 매달리는 칸(catalog.hungOf)은 줄기에서 빼고 그 물음의 선택지별로 모은다.
  const hung = new Map()
  const taken = new Set()
  for (const m of nodes) {
    const a = hungTo.get(m.id)
    if (!a) continue
    taken.add(m.id)
    const by = hung.get(a.id) || {}
    ;(by[m.when[a.ask.key][0]] ||= []).push(m)
    hung.set(a.id, by)
  }
  const groups = []
  for (const n of nodes) {
    if (taken.has(n.id)) continue
    const tag = n.when && !answered(n.when, ans) ? n.tag : null
    const last = groups[groups.length - 1]
    if (tag && last && last.tag === tag) last.nodes.push(n)
    else groups.push({ tag, ask: tag ? Object.keys(n.when).sort().join() : null, nodes: [n] })
  }
  // 같은 물음에서 나온 지선이 이어지면 한 지점에서 나란히 갈라진다 — 재건축·재개발·리모델링은 순서가 아니라 갈래다.
  // 위아래로 쌓으면 재건축 다음에 재개발이 오는 것처럼 읽힌다.
  const rows = []
  for (const g of groups) {
    const last = rows[rows.length - 1]
    if (g.tag && last?.ask === g.ask) last.branches.push(g)
    else rows.push(g.tag ? { ask: g.ask, branches: [g] } : g)
  }
  const draw = (n) => (n.ask
    ? answered(n.when, ans) && <Ask key={n.id} n={n} value={ans[n.ask.key]} sel={sel === n.id}
           branches={hung.get(n.id) || {}} draw={(m) => draw(m)}
           onAnswer={onAnswer} onOpen={() => onOpen(n.id)} />
    : <Node key={n.id} n={n} done={doneSet.has(n.id)} sel={sel === n.id} dim={docOnly && !n.doc} doneWord={doneWord}
            onDone={() => onDone(n.id)} onOpen={() => onOpen(n.id)} />)
  return (
    <div className={`gd-col is-rail is-${who}${state === 'start' ? ' is-start' : ''}`}>
      {rows.map((r) => (r.branches
        ? (
          <div key={r.branches[0].nodes[0].id} className="gd-fork" style={{ '--gd-n': Math.min(r.branches.length, 3) }}>
            {r.branches.map((g) => (
              <div key={g.nodes[0].id} className="gd-br"><span className="gd-tag">{g.tag}</span>{g.nodes.map(draw)}</div>
            ))}
          </div>
        )
        : r.nodes.map(draw)))}
    </div>
  )
}

/** 참고 패널 — 어느 칸이든 같은 순서: 한 줄 요약 → 이럴 땐 이렇게 → 따져 볼 것 → 서류 → 더 읽기. */
function Panel({ n, tree, done, onDone, fh, setFh, horizon }) {
  const w = WHO.find((x) => x.id === n.who)
  return (
    <div className="gd-panel-body">
      <div className="gd-p-who">
        {whoLabel(tree, w)}{n.by ? ` · ${n.by}` : ''}
        {n.doc && <span className="gd-pill">서류</span>}
        <ChartLink id={n.id} attach={false} />
      </div>
      <p className="gd-p-one">{n.one}</p>
      {n.guide?.length > 0 && (
        <>
          <div className="gd-sec">이럴 땐 이렇게</div>
          <dl className="gd-guide">
            {n.guide.map(([when, then]) => (
              <div key={when}><dt>{when}</dt><dd>{then}</dd></div>
            ))}
          </dl>
        </>
      )}
      {n.shown.length > 0 && (
        <>
          <div className="gd-sec">따져 볼 것</div>
          <ul className="gd-checks">{n.shown.map((c) => <li key={c.t}>{c.t}</li>)}</ul>
        </>
      )}
      {n.id === 'cost' && <FirstHome fh={fh} setFh={setFh} horizon={horizon} />}
      {n.docs?.length > 0 && (
        <>
          <div className="gd-sec">서류</div>
          <ul className="gd-docs">
            {n.docs.map((d) => <li key={d.name}><b>{d.name}</b><span>{d.where}</span></li>)}
          </ul>
        </>
      )}
      {(n.post || n.links?.length > 0 || n.see?.length > 0) && <div className="gd-sec">더 읽기</div>}
      {n.post && <a className="badge rp-out gd-post" href={n.post} target="_blank" rel="noopener noreferrer">블로그 글 읽기 ↗</a>}
      {n.links?.length > 0 && <ul className="gd-links">{n.links.map((l) => <LinkRow key={l.url + l.title} l={l} />)}</ul>}
      {n.see?.length > 0 && (
        <div className="gd-see small">
          이 앱에서 —{' '}
          {n.see.map((s, i) => (
            <span key={s.href}>
              {i > 0 && ' · '}
              <a href={s.href}>{s.label}</a>
            </span>
          ))}
        </div>
      )}
      {!n.ask && (
        <button type="button" className={`gd-cta${done ? ' is-done' : ''}`} onClick={onDone} aria-pressed={done}>
          {done ? `${w.done} ✓` : w.done}
        </button>
      )}
    </div>
  )
}

/** 주소가 `#buy-guide/<칸 id>` 면 그 칸의 거래 유형을 열고 패널을 띄운다. `#buy-guide/<거래 유형>` 이면 그 트리만 연다. */
function fromHash() {
  const id = window.location.hash.split('/')[1]
  const tree = id ? treeOf(id) : null
  return tree ? { deal: tree.id, sel: IDS.has(id) ? id : null } : null
}

export default function GuideView() {
  const [storedDeal, setDeal] = useStored(DEAL_KEY, cleanDeal)
  const [allAns, setAllAns] = useStored(ANS_KEY, cleanAns)
  const [done, setDone] = useStored(DONE_KEY, cleanDone)
  const [fh, setFh] = useStored(FH_KEY, cleanFh)
  const [linked] = useState(fromHash)
  const [sel, setSel] = useState(linked?.sel || null)
  // 좁은 화면은 갈래를 하나만 그린다 — 링크의 칸이 중개사·은행 갈래면 그 갈래로 연다. 아니면 창을 닫은 뒤 그 칸이 판에 없다.
  const [lane, setLane] = useState(() => NODE[linked?.sel]?.who || 'me')
  const asideRef = useRef(null)
  const [docOnly, setDocOnly] = useState(false)
  const wide = useMedia('(min-width: 1180px)')
  const narrow = useMedia('(max-width: 720px)')

  // 링크로 들어왔으면 그 거래 유형이 먼저다 — 저장해 둔 것과 달라도.
  useEffect(() => { if (linked) setDeal(linked.deal) }, [linked, setDeal])
  // 이 탭을 보는 동안 주소가 다른 칸으로 바뀌면(붙여넣기·뒤로 가기) 따라간다 — App 은 같은 탭이면 다시 마운트하지 않는다.
  useEffect(() => {
    const f = () => {
      const h = fromHash()
      if (!h) return
      setDeal(h.deal)
      setSel(h.sel)
      if (h.sel) setLane(NODE[h.sel].who)
    }
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [setDeal])
  const deal = storedDeal
  const tree = TREES.find((t) => t.id === deal)
  const saved = (tree && allAns[tree.id]) || {}
  // 감춰진 물음의 답은 '해당 없음' — 물음 안의 물음 때문이다(catalog.effective).
  const ans = useMemo(() => (tree ? effective(tree, saved) : {}), [tree, saved])
  const nodes = useMemo(() => (tree ? visible(tree, ans) : []), [tree, ans])
  const doneSet = new Set(done)
  const tasks = nodes.filter((n) => !n.ask)
  const nDone = tasks.filter((n) => doneSet.has(n.id)).length
  // 패널의 칸은 걸러지기 전 목록에서 찾는다 — 저장된 답이 감춘 칸의 링크로 들어와도 내용은 열린다.
  const raw = tree?.nodes.find((n) => n.id === sel)
  const picked = raw && withShown(raw, ans)

  // 주소에 칸 id 를 남기지 않는다 — 남으면 새로고침할 때 방금 고른 거래 유형이 링크의 것으로 되돌아가고 닫은 패널이 다시 뜬다.
  const dropHash = () => {
    if (window.location.hash.includes('/')) window.history.replaceState(null, '', '#buy-guide')
  }
  // 고정한 함수여야 한다 — Modal 의 효과가 onClose 에 묶여 있어, 그릴 때마다 새 함수면 패널 안 단추를 누를 때마다 포커스가 튄다.
  const close = useCallback(() => {
    setSel((cur) => {
      if (cur) window.requestAnimationFrame(() => document.getElementById(`chart-${cur}`)?.querySelector('button')?.focus())
      return null
    })
    if (window.location.hash.includes('/')) window.history.replaceState(null, '', '#buy-guide')
  }, [])
  // 넓은 화면의 패널은 DOM 에서 판 뒤에 온다 — 열리면 포커스를 옮겨야 키보드로 남은 칸을 다 지나지 않는다.
  useEffect(() => { if (sel && wide) asideRef.current?.focus() }, [sel, wide])

  const pick = (id) => { setDeal(id); setSel(null); dropHash() }
  const toggleDone = (id) => setDone(doneSet.has(id) ? done.filter((x) => x !== id) : [...done, id])
  const answer = (ask, v) => {
    const cur = saved[ask.key]
    // 여럿 고르는 물음의 '혼자만' 선택지(안 써요, 등기부상 소유자)는 다른 답과 함께 설 수 없다 — 고르면 나머지를 비우고,
    // 다른 것을 고르면 저것이 빠진다. 없으면 '안 써요 + 은행 대출' 이 같이 서서 은행 갈래가 남는다.
    const only = new Set(ask.options.filter((o) => o.only).map((o) => o.v))
    const had = Array.isArray(cur) ? cur : []
    const next = ask.multi
      ? (had.includes(v) ? had.filter((x) => x !== v) : only.has(v) ? [v] : [...had.filter((x) => !only.has(x)), v])
      : (cur === v ? null : v)
    setAllAns({ ...allAns, [tree.id]: { ...saved, [ask.key]: next } })
  }
  const reset = () => {
    const mine = new Set(tree.nodes.map((n) => n.id))
    setDone(done.filter((id) => !mine.has(id)))
    setAllAns({ ...allAns, [tree.id]: {} })
  }

  const head = (
    <Card title="집 구하기" hint={NOTES} hintWide>
      <div className="gd-ask-deal">어떤 집을 구하나요?</div>
      <div className="gd-seg" role="group" aria-label="거래 유형">
        {TREES.map((t) => (
          <button key={t.id} type="button" className={deal === t.id ? 'on' : undefined} aria-pressed={deal === t.id}
                  onClick={() => pick(t.id)}>
            {t.label}
          </button>
        ))}
      </div>
      {tree && (
        <div className="gd-progress">
          <div className="gd-bar" aria-hidden="true"><i style={{ width: `${tasks.length ? (nDone / tasks.length) * 100 : 0}%` }} /></div>
          <span><b>{nDone}</b> / {tasks.length}</span>
          <button type="button" className={`chip${docOnly ? ' on' : ''}`} aria-pressed={docOnly} onClick={() => setDocOnly(!docOnly)}>
            서류만
          </button>
          {(nDone > 0 || Object.values(saved).some((a) => (Array.isArray(a) ? a.length : a))) && (
            <button type="button" className="linklike" onClick={reset}>처음부터</button>
          )}
          <a className="linklike" href={BLOG} target="_blank" rel="noopener noreferrer">블로그 ↗</a>
        </div>
      )}
    </Card>
  )
  if (!tree) return head

  // 갈래마다 처음 칸이 나오는 단계 — 그 앞에는 노선이 없고, 그 단계에서 노선이 시작한다.
  const first = Object.fromEntries(WHO.map((w) => [w.id, tree.stages.findIndex((s) => nodes.some((n) => n.stage === s.id && n.who === w.id))]))
  const lanes = narrow ? WHO.filter((w) => w.id === lane) : WHO
  const count = (w) => {
    const mine = tasks.filter((n) => n.who === w.id)
    return `${mine.filter((n) => doneSet.has(n.id)).length}/${mine.length}`
  }
  const panel = picked && (
    <Panel n={picked} tree={tree} done={doneSet.has(picked.id)} onDone={() => toggleDone(picked.id)}
           fh={fh} setFh={setFh} horizon={STAY[ans.stay]} />
  )

  return (
    <>
      {head}
      <div className={`gd-wrap${wide && picked ? ' has-panel' : ''}`}>
        <div className="gd-board" style={{ '--gd-lanes': lanes.length }}>
          {narrow ? (
            <div className="gd-lanetabs" role="group" aria-label="갈래">
              {WHO.map((w) => (
                <button key={w.id} type="button" className={lane === w.id ? 'on' : undefined} aria-pressed={lane === w.id}
                        onClick={() => setLane(w.id)}>
                  {whoLabel(tree, w)} <small>{count(w)}</small>
                </button>
              ))}
            </div>
          ) : (
            <div className="gd-grid gd-heads">
              {WHO.map((w) => <div key={w.id} className="gd-hd">{whoLabel(tree, w)} <small>{count(w)}</small></div>)}
            </div>
          )}
          {tree.stages.map((s, i) => (
            <section key={s.id} className="gd-stage" aria-label={s.label}>
              {/* 단계 이름은 첫 갈래 칸에 둔다 — 노선이 단계 사이에서 끊기지 않게. 만나는 날에는 달리는 노선끼리 가로로 잇는다(환승역). */}
              <div className={`gd-grid gd-band${s.meet ? ' is-meet' : ''}`}>
                {lanes.map((w, k) => {
                  const run = first[w.id] >= 0 && i > first[w.id]
                  // 환승역은 그 단계에 칸이 있는 노선만 — '나와 중개사가 만나요' 인 날에 은행 노선까지 잇지 않는다.
                  const has = (x) => nodes.some((n) => n.stage === s.id && n.who === x.id)
                  const stop = s.meet && has(w)
                  const link = s.meet && lanes.slice(k + 1).some(has)
                  return (
                    <div key={w.id} className={`gd-rail is-${w.id}${run ? ' is-run' : ''}${stop ? ' is-stop' : ''}${link ? ' is-link' : ''}`}>
                      {/* 만나는 날의 '누가 만나나' 는 가로선이 말한다 — 글로 다시 적지 않는다(읽어 주는 쪽에는 title 로 남긴다). */}
                      {k === 0 && <span className="gd-band-text" title={s.meet || undefined}><b>{i + 1} · {s.label}</b>{!s.meet && <span> {s.when}</span>}</span>}
                    </div>
                  )
                })}
              </div>
              <div className="gd-grid">
                {lanes.map((w) => (
                  <Lane key={w.id} who={w.id} nodes={nodes.filter((n) => n.stage === s.id && n.who === w.id)} hungTo={hungOf(tree)}
                        state={first[w.id] < 0 || i < first[w.id] ? 'before' : i === first[w.id] ? 'start' : 'on'}
                        ans={ans} sel={sel} doneSet={doneSet} docOnly={docOnly} doneWord={w.done}
                        onDone={toggleDone} onOpen={(id) => setSel(sel === id ? null : id)} onAnswer={answer} />
                ))}
              </div>
            </section>
          ))}
        </div>
        {wide && picked && (
          <aside className="gd-panel" aria-label={picked.label} ref={asideRef} tabIndex={-1}
                 onKeyDown={(e) => { if (e.key === 'Escape') close() }}>
            <div className="gd-panel-head">
              <strong>{picked.label}</strong>
              <button type="button" className="ghost" onClick={close} aria-label="닫기">닫기</button>
            </div>
            {panel}
          </aside>
        )}
      </div>
      {!wide && picked && <Modal title={picked.label} onClose={close}>{panel}</Modal>}
    </>
  )
}
