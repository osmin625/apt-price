import { useEffect, useMemo, useState } from 'react'

import Card from '../../shared/Card'
import ChartLink, { chartDomId } from '../../shared/ChartLink'
import Hint from '../../shared/Hint'
import { BLOG, DECISIONS, HORIZON, KINDS, STAGES, TASKS, TYPES, WHO, search, searchTasks, visible, visibleTasks } from '../guide/catalog'
import { FH_DEFAULT, FH_QUESTIONS, FH_SMALL, FIRST_HOME, FIRST_HOME_PERKS, firstHomeVerdict } from '../guide/firstHome'

/**
 * 집 구하기 — 집을 사는 과정을 단계(타임라인)로 두고, 단계마다 '배우고 정할 것'(결정 — 펼치면 확인 질문과 참조 링크)과
 * '챙길 것'(내가·중개사가·기관·은행이, 서류 표시)을 보인다(docs/screens/design.md '집 구하기는 타임라인이다').
 *
 * 경위: 할 일 체크리스트 + 갈림길 설문(2026-11-14~12-01) → 결정별 링크 목록(12-02, PR #112) → 결정 체크리스트(12-05) →
 * 지금(12-30). 결정 체크리스트는 '무엇을 정하나' 는 남겼지만 **언제 누가 무엇을 해야 하나**가 없었다 — 중개사·은행·법무사가
 * 해 줘야 하는 일과 그때 필요한 서류가 결정 안의 질문에 흩어져 있었다. 그래서 묶음 넷을 단계 여덟으로 바꾸고 챙길 것을
 * 주체별로 더했다. 옛 120줄로 돌아가지 않게 챙길 것은 행동·서류 한 줄씩만 두고 따져 볼 것은 결정 안에 남긴다.
 *
 * - **주체로 거른다.** '내가'·'중개사가'·'기관·은행이'·'서류만' — 거르면 결정은 감추고 그 갈래만 보인다. 중개사무소에
 *   앉아서는 '중개사가', 서류를 떼러 갈 때는 '서류만' 을 본다.
 * - **펼치기는 그 자리에서.** 팝업은 한 번에 하나만 보이고 휴대폰에서 스크롤이 끊긴다. 여럿 펼쳐 둘 수 있다.
 * - **'내 상황' 은 거르기만 한다.** 답하지 않으면 전부 보이고, 감춘 결정은 진척 수에서 빠진다(`catalog.applies`).
 * - **생애최초 판정은 '사고팔 때 드는 돈' 안에 접어 둔다.** 기본값이 실거주·첫 집이라 집값 하나만 고르면 된다.
 * - 체크·'내 상황'·판정 답은 이 브라우저에만 둔다(localStorage). 한 사람이 자기 진척을 보는 용도라 서버로 보낼 까닭이
 *   없고, 정적 사이트에는 쓸 서버도 없다. 키에 `-v2` 를 붙였다 — 옛 체크리스트의 `-v1` 은 항목 id 가 달라 읽지 않는다.
 * - 결정마다 `#buy-guide/<결정 id>` 링크가 있다. 그 주소로 들어오면 그 결정을 펼쳐 둔다.
 *
 * CSS 는 `gd-*` 다. 서버를 부르지 않는다.
 */
const NOTES = [
  '집을 사는 과정을 겪는 순서대로 나눴습니다. 단계마다 배우고 정할 것과 챙길 것이 있습니다. 체크는 이 브라우저에만 저장됩니다.',
  "챙길 것은 누가 하는지로 나눴습니다. '내가' 는 내가 하면 체크하고, '중개사가'·'기관·은행이' 는 그쪽에서 해 주거나 서류를 받으면 체크합니다 — 안 해 주면 요구하세요.",
  "'서류' 배지는 떼거나 받아 둘 서류입니다. 위의 '서류만' 으로 모아 볼 수 있습니다.",
  '결정을 누르면 따져 볼 질문과 참고할 글이 펼쳐집니다. 블로그 글이 아직 없는 결정은 바깥 자료를 붙였습니다 — 공공기관의 제도 설명·조회 서비스를 먼저, 그다음 매체·금융사·전문가의 글과 영상입니다.',
  '거래마다 순서와 서류가 조금씩 다릅니다. 은행·법무사·중개사가 알려 주는 목록이 먼저입니다.',
  "'내 상황' 에 답하면 맞지 않는 결정과 질문이 사라집니다. 답하지 않으면 전부 보입니다.",
  '대출 한도·세율·중개보수 요율은 정책으로 바뀌어 적지 않습니다. 원문에서 보세요. 생애최초 감면 판정만 예외로 법 조문의 선을 씁니다.',
]

const DONE_KEY = 'buy-guide-done-v2'
// 챙길 것의 체크는 결정과 같은 열쇠에 둔다 — id 가 서로 겹치지 않고(`verify_guide`), '체크 모두 지우기' 가 하나면 된다.
const MY_KEY = 'buy-guide-my-v2'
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

// 목록에서 빠진 결정·답은 버린다 — 남겨 두면 진척 수가 결정 수를 넘는다.
const IDS = new Set(DECISIONS.map((d) => d.id))
const CHECK_IDS = new Set([...IDS, ...TASKS.map((t) => t.id)])
const cleanDone = (v) => (Array.isArray(v) ? v.filter((id) => CHECK_IDS.has(id)) : [])
const TYPE_VS = new Set(TYPES.map((t) => t.v))
function cleanMy(v) {
  const out = {}
  const type = Array.isArray(v?.type) ? v.type.filter((t) => TYPE_VS.has(t)) : []
  if (type.length) out.type = type
  const h = v?.horizon
  if (Array.isArray(h) && h.length === 2 && h.every((x) => Number.isInteger(x) && x >= HORIZON.min && x <= HORIZON.max) && h[0] <= h[1]) {
    out.horizon = h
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

const yearText = (x) => (x >= HORIZON.max ? `${HORIZON.max}년 넘게` : `${x}년`)
const rangeText = ([lo, hi]) => (lo === hi ? yearText(lo) : `${lo}~${yearText(hi)}`)

/**
 * 살 기간 — 손잡이 둘의 범위(옛 체크리스트의 것을 옮겼다). 브라우저에는 손잡이 둘짜리 range 입력이 없어, range 둘을
 * 겹치고 손잡이만 누를 수 있게 한다(`pointer-events`). 정하기 전에는 기본 위치를 흐리게 보이고 고른 것으로 치지 않는다 —
 * 안 정한 값이 질문을 감추지 않게.
 */
function Range({ value, onSet }) {
  const set = value?.length === 2
  const [lo, hi] = set ? value : HORIZON.start
  const { min, max } = HORIZON
  const pct = (x) => ((x - min) / (max - min)) * 100
  const move = (which, v) => {
    const x = Number(v)
    onSet(which === 'lo' ? [Math.min(x, hi), hi] : [lo, Math.max(x, lo)])
  }
  return (
    <div className="gd-my-row">
      <span className="gd-my-q">살 기간</span>
      <div className="gd-range-wrap">
        <div className={`gd-range${set ? '' : ' is-unset'}`}>
          <div className="gd-range-track">
            <i style={{ left: `${pct(lo)}%`, width: `${pct(hi) - pct(lo)}%` }} />
          </div>
          {/* 두 손잡이가 오른쪽 끝에서 겹치면 위에 놓인 긴 쪽만 잡혀 짧은 쪽을 못 움직인다 — 그때는 짧은 쪽을 위로. */}
          <input type="range" min={min} max={max} step={1} value={lo} aria-label="짧으면"
                 style={{ zIndex: lo === max ? 2 : 1 }} onChange={(e) => move('lo', e.target.value)} />
          <input type="range" min={min} max={max} step={1} value={hi} aria-label="길면"
                 onChange={(e) => move('hi', e.target.value)} />
          <div className="gd-range-ticks" aria-hidden="true">
            {[1, 3, 5, 10, 15].map((t) => (
              <span key={t} style={{ left: `${pct(t)}%` }}>{t === max ? `${t}+` : t}</span>
            ))}
          </div>
        </div>
        <div className="gd-range-read">
          {set ? (
            <>
              <b>{rangeText(value)}</b>
              <button type="button" className="linklike" onClick={() => onSet([])}>지우기</button>
            </>
          ) : (
            <>
              아직 안 정했습니다
              <button type="button" className="linklike" onClick={() => onSet([lo, hi])}>이 범위({rangeText([lo, hi])})로 정하기</button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function MySituation({ my, setMy }) {
  const types = my.type || []
  const toggle = (v) => {
    const next = types.includes(v) ? types.filter((t) => t !== v) : [...types, v]
    setMy({ ...my, type: next })
  }
  return (
    <div className="gd-my">
      <div className="gd-my-head">
        내 상황
        <Hint notes={[
          '답하면 맞지 않는 결정·질문이 사라집니다. 답하지 않으면 전부 보입니다.',
          '매물 유형은 여럿 고를 수 있습니다 — 고르지 않은 재건축·재개발·리모델링 결정은 사라집니다.',
          "살 기간의 짧은 쪽은 '일찍 팔게 될 때 무엇이 걸리나'(양도세·중도상환수수료·감면 추징), 긴 쪽은 '그때까지 무엇을 기다릴 수 있나'(재건축·장기보유공제)를 가릅니다. 15년은 15년 넘게로 봅니다.",
        ]} />
      </div>
      <div className="gd-my-row">
        <span className="gd-my-q">매물 유형</span>
        <div className="gd-chips">
          {TYPES.map((t) => (
            <button key={t.v} type="button" className={`chip${types.includes(t.v) ? ' on' : ''}`}
                    aria-pressed={types.includes(t.v)} onClick={() => toggle(t.v)}>
              {t.label}
            </button>
          ))}
        </div>
      </div>
      <Range value={my.horizon} onSet={(h) => setMy({ ...my, horizon: h })} />
    </div>
  )
}

const VERDICT = { yes: ['대상', 'is-yes'], no: ['대상 아님', 'is-no'], unknown: ['판정 전', 'is-unknown'] }

function FirstHome({ fh, setFh, horizon }) {
  const [open, setOpen] = useState(false)
  const v = firstHomeVerdict(fh, horizon)
  const a = { ...FH_DEFAULT, ...fh }
  const said = FH_QUESTIONS.map((q) => {
    const o = q.options.find((x) => x.v === a[q.k])
    return o ? o.said || o.label : '집값 미정'
  }).join(' · ')
  return (
    <div className="gd-fh">
      <div className="gd-fh-head">
        생애최초 취득세 감면
        <span className={`badge gd-verdict ${VERDICT[v.state][1]}`}>{VERDICT[v.state][0]}</span>
        <Hint notes={[
          `${FIRST_HOME.law}. ${FIRST_HOME.until} 취득분까지이고, ${FIRST_HOME.checked} 에 법제처 원문으로 확인했습니다. 한도·집값 상한은 법이 바뀌면 달라지니 위택스에서 다시 보세요.`,
          '실거주·첫 집을 기본으로 두었습니다. 아니면 펼쳐서 바꾸세요.',
        ]} />
      </div>
      <div className="gd-fh-said small">
        {said}
        <button type="button" className="linklike" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? '접기' : '내 경우로 바꾸기'}
        </button>
      </div>
      {(open || !a.price) && (
        <div className="gd-fh-qs">
          {FH_QUESTIONS.filter((q) => open || q.k === 'price').map((q) => (
            <div key={q.k} className="gd-my-row">
              <span className="gd-my-q">{q.q}</span>
              <div className="gd-chips">
                {q.options.map((o) => (
                  <button key={o.v} type="button" className={`chip${a[q.k] === o.v ? ' on' : ''}`}
                          aria-pressed={a[q.k] === o.v} title={o.sub}
                          onClick={() => setFh({ ...fh, [q.k]: o.v })}>
                    {o.label}
                  </button>
                ))}
                {q.k === 'first' && <Hint notes={['아래 가운데 하나뿐이면 집을 가진 적 없는 것으로 봅니다.', ...FH_SMALL]} />}
              </div>
            </div>
          ))}
        </div>
      )}
      {v.reasons.length > 0 && <ul className="gd-fh-lines">{v.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
      {v.warns.length > 0 && <ul className="gd-fh-lines">{v.warns.map((r) => <li key={r} className="is-warn">{r}</li>)}</ul>}
      {v.state === 'yes' && (
        <ul className="gd-fh-lines">
          {FIRST_HOME_PERKS.map((p) => <li key={p.t} className={p.warn ? 'is-warn' : undefined}>{p.t}</li>)}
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

function Decision({ d, done, onDone, open, onOpen, fh, setFh, horizon }) {
  return (
    <div className={`gd-row${done ? ' is-done' : ''}${open ? ' is-open' : ''}`} id={chartDomId(d.id)}>
      <div className="gd-row-head">
        <input type="checkbox" checked={done} onChange={onDone} aria-label={`${d.title} — 정했다`} />
        <button type="button" className="gd-toggle" onClick={onOpen} aria-expanded={open}>
          <span className="gd-title">{d.title}</span>
          <span className="gd-meta">질문 {d.shown.length} · {d.post ? '블로그 글' : `자료 ${d.links.length}`}</span>
          <span className="gd-caret" aria-hidden="true">{open ? '▾' : '▸'}</span>
        </button>
        <ChartLink id={d.id} attach={false} />
      </div>
      {open && (
        <div className="gd-body">
          <p className="gd-one">{d.one}</p>
          {d.shown.length > 0 && (
            <>
              <div className="gd-sub">따져 볼 것</div>
              <ul className="gd-checks">{d.shown.map((c) => <li key={c.t}>{c.t}</li>)}</ul>
            </>
          )}
          {d.id === 'cost' && <FirstHome fh={fh} setFh={setFh} horizon={horizon} />}
          <div className="gd-sub">참고할 글</div>
          {d.post ? (
            <a className="badge rp-out gd-post" href={d.post} target="_blank" rel="noopener noreferrer">블로그 글 읽기 ↗</a>
          ) : (
            <>
              <div className="gd-pending">블로그 글 준비 중 · 그동안 볼 자료</div>
              <ul className="gd-links">{d.links.map((l) => <LinkRow key={l.url + l.title} l={l} />)}</ul>
            </>
          )}
          {d.see.length > 0 && (
            <div className="gd-see small">
              이 앱에서 —{' '}
              {d.see.map((s, i) => (
                <span key={s.href}>
                  {i > 0 && ' · '}
                  <a href={s.href}>{s.label}</a>
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

/** 한 단계의 '챙길 것' — 주체마다 한 갈래. 넓은 화면에서는 나란히, 좁으면 아래로 쌓인다. 빈 갈래는 그리지 않는다. */
function Lanes({ tasks, doneSet, onDone }) {
  const lanes = WHO.map((w) => ({ ...w, rows: tasks.filter((t) => t.who === w.id) })).filter((w) => w.rows.length)
  if (!lanes.length) return null
  return (
    <div className="gd-lanes">
      {lanes.map((w) => (
        <div key={w.id} className={`gd-lane is-${w.id}`}>
          <div className="gd-lane-head">
            {w.label} <span className="gd-lane-n">{w.rows.filter((t) => doneSet.has(t.id)).length}/{w.rows.length}</span>
          </div>
          <ul>
            {w.rows.map((t) => (
              <li key={t.id} className={doneSet.has(t.id) ? 'is-done' : undefined}>
                <label>
                  <input type="checkbox" checked={doneSet.has(t.id)} onChange={() => onDone(t.id)} />
                  <span>
                    {t.by && <b className="gd-by">{t.by}</b>}
                    {t.doc && <span className="badge is-muted gd-doc">서류</span>}
                    {t.t}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  )
}

const VIEWS = [{ id: 'all', label: '전체' }, ...WHO.map((w) => ({ id: w.id, label: w.label })), { id: 'doc', label: '서류만' }]

/** 주소가 `#buy-guide/<결정 id>` 면 그 결정을 펼쳐 둔다 — 링크로 나눈 사람이 그 내용을 바로 보게. */
function openFromHash() {
  const id = window.location.hash.split('/')[1]
  return IDS.has(id) ? [id] : []
}

export default function GuideView() {
  const [q, setQ] = useState('')
  const [view, setView] = useState('all')
  const [done, setDone] = useStored(DONE_KEY, cleanDone)
  const [my, setMy] = useStored(MY_KEY, cleanMy)
  const [fh, setFh] = useStored(FH_KEY, cleanFh)
  const [open, setOpen] = useState(openFromHash)

  const shown = useMemo(() => visible(my), [my])
  const shownTasks = useMemo(() => visibleTasks(my), [my])
  // 주체·서류로 거르면 결정은 감춘다 — 거른 사람은 그 갈래의 할 일만 보려는 것이다.
  const found = useMemo(() => (view === 'all' ? search(shown, q) : []), [shown, q, view])
  const foundTasks = useMemo(
    () => searchTasks(shownTasks, q).filter((t) => view === 'all' || (view === 'doc' ? t.doc : t.who === view)),
    [shownTasks, q, view],
  )
  const doneSet = new Set(done)
  const total = shown.length + shownTasks.length
  const nDone = shown.filter((d) => doneSet.has(d.id)).length + shownTasks.filter((t) => doneSet.has(t.id)).length
  const posted = DECISIONS.filter((d) => d.post).length
  const hidden = DECISIONS.length - shown.length

  const toggleDone = (id) => setDone(doneSet.has(id) ? done.filter((x) => x !== id) : [...done, id])
  const toggleOpen = (id) => setOpen(open.includes(id) ? open.filter((x) => x !== id) : [...open, id])
  const allOpen = found.length > 0 && found.every((d) => open.includes(d.id))

  // 단계마다 — 번호는 걸러도 바뀌지 않게 전체 순서에서 매긴다.
  const stages = STAGES.map((s, i) => {
    const rows = found.filter((d) => d.stage === s.id)
    const tasks = foundTasks.filter((t) => t.stage === s.id)
    const every = [...shown.filter((d) => d.stage === s.id), ...shownTasks.filter((t) => t.stage === s.id)]
    return { ...s, no: i + 1, rows, tasks, n: every.filter((x) => doneSet.has(x.id)).length, of: every.length }
  }).filter((s) => s.rows.length || s.tasks.length)

  return (
    <>
      <Card title="집 구하기 — 단계별 체크리스트" hint={NOTES} hintWide>
        <div className="gd-progress">
          <div className="gd-bar" aria-hidden="true"><i style={{ width: `${total ? (nDone / total) * 100 : 0}%` }} /></div>
          <span>
            챙긴 것 <b>{nDone}</b> / {total}
            {hidden > 0 && <span className="muted"> · 내 상황에 맞지 않아 결정 {hidden}개 감춤</span>}
          </span>
          {done.length > 0 && (
            <button type="button" className="linklike" onClick={() => setDone([])}>체크 모두 지우기</button>
          )}
        </div>
        <MySituation my={my} setMy={setMy} />
        <div className="gd-tools">
          <div className="gd-chips" role="group" aria-label="누가 챙기는 것을 볼지">
            {VIEWS.map((v) => (
              <button key={v.id} type="button" className={`chip${view === v.id ? ' on' : ''}`}
                      aria-pressed={view === v.id} onClick={() => setView(v.id)}>
                {v.label}
              </button>
            ))}
          </div>
          <input
            className="gd-search"
            type="search"
            placeholder="찾기 — 대출, 등기부, 법무사, 세입자 …"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="결정·질문·챙길 것·자료 이름으로 찾기"
          />
          {view === 'all' && (
            <button type="button" className="linklike" onClick={() => setOpen(allOpen ? [] : found.map((d) => d.id))}>
              {allOpen ? '결정 모두 접기' : '결정 모두 펼치기'}
            </button>
          )}
        </div>
        <ol className="gd-steps">
          {stages.map((s) => (
            <li key={s.id} className={s.of > 0 && s.n === s.of ? 'is-done' : undefined}>
              <a href={`#buy-guide/${s.id}`}
                 onClick={(e) => {
                   e.preventDefault()
                   document.getElementById(chartDomId(s.id))?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                 }}>
                <span className="gd-step-no">{s.no}</span>
                <span className="gd-step-label">{s.label}</span>
                <span className="gd-step-n">{s.n}/{s.of}</span>
              </a>
            </li>
          ))}
        </ol>
        <p className="muted small">
          블로그 글 {posted}편 · <a href={BLOG} target="_blank" rel="noopener noreferrer">블로그</a>
          {q && ` · 찾은 결정 ${found.length}개 · 챙길 것 ${foundTasks.length}개`}
        </p>
      </Card>
      {stages.map((s) => (
        <Card key={s.id} linkId={s.id} className="gd-group"
              title={<>{s.no}. {s.label} <span className="gd-when">{s.when} · {s.n}/{s.of}</span></>}>
          {s.rows.length > 0 && (
            <>
              <div className="gd-sec">배우고 정할 것</div>
              {s.rows.map((d) => (
                <Decision key={d.id} d={d} done={doneSet.has(d.id)} onDone={() => toggleDone(d.id)}
                          open={open.includes(d.id)} onOpen={() => toggleOpen(d.id)}
                          fh={fh} setFh={setFh} horizon={my.horizon} />
              ))}
            </>
          )}
          {s.tasks.length > 0 && (
            <>
              <div className="gd-sec">챙길 것</div>
              <Lanes tasks={s.tasks} doneSet={doneSet} onDone={toggleDone} />
            </>
          )}
        </Card>
      ))}
      {!stages.length && (
        <Card title="찾기"><p className="empty">{q ? `'${q}' 에 맞는 것이 없습니다` : '이 갈래에는 챙길 것이 없습니다'}</p></Card>
      )}
    </>
  )
}
