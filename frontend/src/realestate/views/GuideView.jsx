import { useEffect, useMemo, useState } from 'react'

import Card from '../../shared/Card'
import ChartLink, { chartDomId } from '../../shared/ChartLink'
import Hint from '../../shared/Hint'
import { BLOG, DECISIONS, GROUPS, HORIZON, KINDS, TYPES, search, visible } from '../guide/catalog'
import { FH_DEFAULT, FH_QUESTIONS, FH_SMALL, FIRST_HOME, FIRST_HOME_PERKS, firstHomeVerdict } from '../guide/firstHome'

/**
 * 집 구하기 — 집을 살 때의 굵직한 결정을 체크리스트로 두고, 결정을 펼치면 확인 질문과 참조 링크가 나온다
 * (2026-12-05 grill, docs/screens/design.md '집 구하기는 결정 체크리스트다').
 *
 * 경위: 할 일 체크리스트 + 갈림길 설문(2026-11-14~12-01) → 결정별 링크 목록(12-02, PR #112) → 지금. 링크 목록은 '무엇을
 * 정했나' 를 남기지 못했고, 옛 체크리스트는 할 일 120여 줄이라 결정이 묻혔다. 그래서 **체크는 결정에만**(15개) 두고 옛 할
 * 일은 결정 안의 읽는 질문으로 옮겼다.
 *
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
  '집을 살 때 정해야 하는 굵직한 것들을 순서대로 모았습니다. 정한 결정은 체크하세요 — 이 브라우저에만 저장됩니다.',
  '결정을 누르면 따져 볼 질문과 참고할 글이 펼쳐집니다. 블로그 글이 아직 없는 결정은 바깥 자료를 붙였습니다 — 공공기관의 제도 설명·조회 서비스를 먼저, 그다음 매체·금융사·전문가의 글과 영상입니다.',
  "'내 상황' 에 답하면 맞지 않는 결정과 질문이 사라집니다. 답하지 않으면 전부 보입니다.",
  '대출 한도·세율·중개보수 요율은 정책으로 바뀌어 적지 않습니다. 원문에서 보세요. 생애최초 감면 판정만 예외로 법 조문의 선을 씁니다.',
]

const DONE_KEY = 'buy-guide-done-v2'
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
const cleanDone = (v) => (Array.isArray(v) ? v.filter((id) => IDS.has(id)) : [])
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

/** 주소가 `#buy-guide/<결정 id>` 면 그 결정을 펼쳐 둔다 — 링크로 나눈 사람이 그 내용을 바로 보게. */
function openFromHash() {
  const id = window.location.hash.split('/')[1]
  return IDS.has(id) ? [id] : []
}

export default function GuideView() {
  const [q, setQ] = useState('')
  const [done, setDone] = useStored(DONE_KEY, cleanDone)
  const [my, setMy] = useStored(MY_KEY, cleanMy)
  const [fh, setFh] = useStored(FH_KEY, cleanFh)
  const [open, setOpen] = useState(openFromHash)

  const shown = useMemo(() => visible(my), [my])
  const found = useMemo(() => search(shown, q), [shown, q])
  const doneSet = new Set(done)
  const nDone = shown.filter((d) => doneSet.has(d.id)).length
  const posted = DECISIONS.filter((d) => d.post).length
  const hidden = DECISIONS.length - shown.length

  const toggleDone = (id) => setDone(doneSet.has(id) ? done.filter((x) => x !== id) : [...done, id])
  const toggleOpen = (id) => setOpen(open.includes(id) ? open.filter((x) => x !== id) : [...open, id])
  const allOpen = found.length > 0 && found.every((d) => open.includes(d.id))

  return (
    <>
      <Card title="집 구하기 — 결정 체크리스트" hint={NOTES} hintWide>
        <div className="gd-progress">
          <div className="gd-bar" aria-hidden="true"><i style={{ width: `${shown.length ? (nDone / shown.length) * 100 : 0}%` }} /></div>
          <span>
            정한 결정 <b>{nDone}</b> / {shown.length}
            {hidden > 0 && <span className="muted"> · 내 상황에 맞지 않아 {hidden}개 감춤</span>}
          </span>
          {done.length > 0 && (
            <button type="button" className="linklike" onClick={() => setDone([])}>체크 모두 지우기</button>
          )}
        </div>
        <MySituation my={my} setMy={setMy} />
        <div className="gd-tools">
          <input
            className="gd-search"
            type="search"
            placeholder="찾기 — 대출, 재건축, 등기부, 세입자 …"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="결정·질문·자료 이름으로 찾기"
          />
          <button type="button" className="linklike" onClick={() => setOpen(allOpen ? [] : found.map((d) => d.id))}>
            {allOpen ? '모두 접기' : '모두 펼치기'}
          </button>
        </div>
        <div className="gd-jump">
          {GROUPS.filter((g) => found.some((d) => d.group === g.id)).map((g) => (
            <a key={g.id} className="chip" href={`#buy-guide/${g.id}`}
               onClick={(e) => {
                 e.preventDefault()
                 document.getElementById(chartDomId(g.id))?.scrollIntoView({ behavior: 'smooth', block: 'start' })
               }}>
              {g.label}
            </a>
          ))}
        </div>
        <p className="muted small">
          블로그 글 {posted}편 · <a href={BLOG} target="_blank" rel="noopener noreferrer">블로그</a>
          {q && ` · 찾은 결정 ${found.length}개`}
        </p>
      </Card>
      {GROUPS.filter((g) => found.some((d) => d.group === g.id)).map((g) => {
        const rows = found.filter((d) => d.group === g.id)
        const n = rows.filter((d) => doneSet.has(d.id)).length
        return (
          <Card key={g.id} title={`${g.label} · ${n}/${rows.length}`} linkId={g.id} className="gd-group">
            {rows.map((d) => (
              <Decision key={d.id} d={d} done={doneSet.has(d.id)} onDone={() => toggleDone(d.id)}
                        open={open.includes(d.id)} onOpen={() => toggleOpen(d.id)}
                        fh={fh} setFh={setFh} horizon={my.horizon} />
            ))}
          </Card>
        )
      })}
      {!found.length && <Card title="찾기"><p className="empty">'{q}' 에 맞는 결정이 없습니다</p></Card>}
    </>
  )
}

