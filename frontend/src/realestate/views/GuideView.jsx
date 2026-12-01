import { Fragment, useEffect, useLayoutEffect, useRef, useState } from 'react'

import ChartLink from '../../shared/ChartLink'
import Hint from '../../shared/Hint'
import {
  ALL_ITEM_IDS,
  CLEANERS,
  DECISIONS,
  FIRST_HOME,
  FIRST_HOME_PERKS,
  PHASES,
  applies,
  calcResult,
  cleanInputs,
  firstHomeVerdict,
  isCalc,
  isChoice,
  isVerdict,
  withDerived,
} from '../lib/buyGuide'

/**
 * 집 구하기 — 사기 전 준비부터 입주 후까지 단계별 할 일 목록(2026-11-14 요청)과 그 안의 갈림길(11-15).
 *
 * 다른 탭은 데이터를 보여 주지만 이 탭은 **할 일**을 보여 준다. 그래서 서버를 부르지 않고, 목록은
 * `lib/buyGuide.js` 한 곳에 있다(무엇을 바탕으로 했고 무엇을 일부러 안 적었는지, 갈림길이 어떻게 흐름을
 * 바꾸는지도 거기). 서버가 없으니 정적 사이트에도 그대로 실린다.
 *
 * ## 갈림길 — 고른 답이 흐름을 바꾼다
 *
 * 정해야 하는 것(목적·지금 집·대출·매물 유형·세입자 …)은 목록 안에서 답을 고르는 칸이다. 고르면 그 답의
 * '알아 둘 것' 이 그 자리에 펼쳐지고, 그 답에 매인 항목·단계가 뒤에 나타난다. 고르지 않은 갈림길에 매인
 * 것은 감추고, 감춘 단계 자리에는 '무엇을 정하면 나타나는지' 를 남긴다 — 통째로 지우면 흐름에 무엇이
 * 빠졌는지 모른다. 머리의 '내 선택' 줄은 흐름 순서대로 갈림길을 늘어놓아 남은 결정으로 바로 간다.
 *
 * 진척은 **지금 답에 해당하는 것만** 센다. 해당 없는 항목까지 세면 끝까지 해도 100% 가 안 된다.
 * 갈림길도 할 일 하나로 센다 — 고르는 것이 그 단계의 일이다.
 *
 * ## 체크와 답은 이 브라우저에만 남긴다
 *
 * localStorage 에 둔다 — 한 사람이 자기 진척을 보는 용도라 서버에 쓸 까닭이 없고, 정적 사이트에는 쓸
 * 서버도 없다. 사생활 창·저장 차단에서는 읽기·쓰기가 예외를 던지므로 전부 try 로 감싸고, 실패하면
 * 새로고침까지만 살아 있을 뿐 화면은 그대로 돈다. 답을 바꿔 감춰진 항목의 체크는 지우지 않는다 — 답을
 * 되돌리면 그대로 돌아온다.
 *
 * ## 카드는 단계 하나에 하나
 *
 * 시기 하나를 카드 하나로 두면 '사기 전' 이 마흔 줄 가까워 한 칸이 화면 몇 장이 된다(conventions.md
 * '내용이 칸보다 크면 창으로'). 단계마다 카드를 두고 시기는 카드 묶음의 머리로만 둔다.
 *
 * ## 답한 것은 저절로 접는다 (2026-12-01 요청)
 *
 * 처음에는 '끝낸 것 접기' 를 켜야 답한 갈림길이 한 줄로 접혔다. 끄면 답한 갈림길마다 선택지 칸과 '알아 둘
 * 것' 이 그대로 펼쳐져 있어, 흐름을 따라 내려갈수록 이미 정한 것이 화면을 다 차지했다. 이제 **방금 만진
 * 갈림길 하나만 펼치고**(`openId`) 나머지 답한 것은 '질문 — 답' 한 줄로 접는다. 접힌 줄을 누르면 다시 펼친다.
 * 방금 답한 것을 바로 접지 않는 까닭은 그 답의 '알아 둘 것' 이 이 탭의 본문이라서다 — 다음 갈림길을 만질 때 접힌다.
 *
 * 접힌 줄에도 **주의(경고)는 남긴다.** 기간이 짧아 생애최초 감면을 다시 내야 하는 것처럼, 앞의 답과 뒤의 답이
 * 어긋나 생기는 경고는 뒤의 답을 고르는 순간 앞의 갈림길에 붙는다 — 접혀 있다고 감추면 아무도 못 본다.
 *
 * 위의 갈림길이 접히면 그 아래가 통째로 올라가, 방금 누른 선택지가 손 밑에서 달아난다. 그래서 펼침이 바뀔 때
 * 누른 갈림길의 화면 위치를 재 두었다가 그리고 난 뒤 그만큼 스크롤을 되돌린다(`anchor`).
 *
 * ## 받아서 계산하는 칸 (2026-12-01 요청)
 *
 * '조건을 나눈다'·'현금을 더한다' 처럼 읽고 알아서 하라는 항목은 입력 칸이다(`SortBlock`·`CalcBlock`). 받은 값은
 * 답과 같이 이 브라우저에만 두고, 결과는 그 자리에서 계산해 보인다 — 무엇을 왜 계산하나는 `buyGuide.js` 머리 주석.
 * 숫자 칸은 타이핑할 때마다 그 칸을 펼친 채로 둔다(`focus`). 다른 칸을 만지면 결과 한 줄로 접힌다.
 *
 * CSS 는 `buy-*` 다. `guide-*` 는 시군구 가격의 '읽는 법' 이 먼저 쓰고 있다.
 */

const STORE_KEY = 'buy-guide-checked-v1'
const CHOICE_KEY = 'buy-guide-choices-v1'
const INPUT_KEY = 'buy-guide-inputs-v1'

function load(key, fallback, clean) {
  try {
    const raw = window.localStorage.getItem(key)
    return raw ? clean(JSON.parse(raw)) : fallback
  } catch {
    return fallback
  }
}

function save(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // 저장이 막힌 브라우저 — 이번 방문 동안만 기억한다.
  }
}

// 목록에서 빠진 항목·답은 버린다 — 남겨 두면 진척 수가 항목 수를 넘는다.
const cleanChecked = (ids) => {
  const live = new Set(ALL_ITEM_IDS)
  return new Set(Array.isArray(ids) ? ids.filter((id) => live.has(id)) : [])
}
const cleanChoices = (obj) => {
  const out = {}
  for (const [k, vs] of Object.entries(obj || {})) {
    const clean = CLEANERS[k]
    const keep = clean && Array.isArray(vs) ? clean(vs) : []
    if (keep.length) out[k] = keep
  }
  return out
}

const isDecision = isChoice
const decisionOf = Object.fromEntries(DECISIONS.map((d) => [d.id, d]))

/** `when` 가운데 아직 안 고른 갈림길 — 감춘 자리에 '무엇을 정하면 나타나나' 를 적는 데 쓴다. */
const pending = (when, choices) => Object.keys(when || {}).filter((k) => !(choices[k] || []).length)

/** 고른 답을 사람이 읽는 말로 — 칩과 접은 줄이 쓴다. */
function answerText(d, picked) {
  if (!picked?.length) return ''
  if (d.kind === 'range') return rangeText(picked, d.max)
  if (d.kind === 'sort') {
    const [must, flex] = sorted(d, picked)
    return [must.length && `꼭 ${must.length}`, flex.length && `양보 ${flex.length}`].filter(Boolean).join(' · ')
  }
  return d.options.filter((o) => picked.includes(o.v)).map((o) => o.label).join(' · ')
}
const yearText = (x, max) => (x >= max ? `${max}년 넘게` : `${x}년`)
const rangeText = ([lo, hi], max) => (lo === hi ? yearText(lo, max) : `${lo}~${yearText(hi, max)}`)

/**
 * 기간 — 손잡이 둘의 범위 슬라이더(2026-11-30 요청).
 *
 * 브라우저에는 손잡이 둘짜리 range 입력이 없다. 같은 자리에 range 둘을 겹치고 트랙은 감춘 채 손잡이만 누를
 * 수 있게 한다(`pointer-events`). 두 손잡이가 엇갈리면 짧은 쪽이 긴 쪽을 넘지 못하게 막는다.
 * 키보드로는 손잡이마다 따로 Tab·화살표로 움직인다 — 입력이 둘이라 저절로 된다.
 *
 * 정하기 전에는 기본 위치(`start`)를 흐리게 보여 주고 고른 것으로 치지 않는다. 손잡이를 한 번 움직이거나
 * '이 범위로 정하기' 를 누르면 정해진다 — 안 정한 값이 정한 것처럼 흐름을 바꾸지 않게.
 */
function RangeBlock({ d, chosen, purpose, onSet, open, onOpen, onClose, choices }) {
  const set = chosen?.length === 2
  const [lo, hi] = set ? chosen : d.start
  const q = d.q[purpose] || d.q.live
  const [loName, hiName] = d.ends[purpose] || d.ends.live
  if (set && !open) {
    const warns = d.notes.filter((n) => n.tone === 'warn' && applies(n.when, choices)).map((n) => n.t)
    return <Compact id={d.id} q={q} answer={rangeText(chosen, d.max)} warns={warns} onOpen={onOpen} />
  }
  const pct = (x) => ((x - d.min) / (d.max - d.min)) * 100
  const move = (which, v) => {
    const x = Number(v)
    onSet(d, which === 'lo' ? [Math.min(x, hi), hi] : [lo, Math.max(x, lo)])
  }
  const notes = set ? d.notes.filter((n) => applies(n.when, choices)) : []
  const ticks = [1, 3, 5, 10, 15].filter((t) => t >= d.min && t <= d.max)
  return (
    <li className={`buy-decision${set ? ' is-answered' : ''}`} id={`buy-dec-${d.id}`}>
      <span className="buy-q-mark" aria-hidden="true">◆</span>
      <div className="buy-body">
        <div className="buy-q">
          {q}
          {d.hint && <Hint wide notes={d.hint} />}
          {set && <Fold onClose={onClose} />}
        </div>
        <div className={`buy-range${set ? '' : ' is-unset'}`}>
          <div className="buy-range-track">
            <i style={{ left: `${pct(lo)}%`, width: `${pct(hi) - pct(lo)}%` }} />
          </div>
          {/* 두 손잡이가 오른쪽 끝에서 겹치면 위에 놓인 긴 쪽만 잡혀 짧은 쪽을 못 움직인다 — 그때는 짧은 쪽을 위로. */}
          <input type="range" min={d.min} max={d.max} step={1} value={lo} aria-label={loName}
                 style={{ zIndex: lo === d.max ? 2 : 1 }}
                 onChange={(e) => move('lo', e.target.value)} />
          <input type="range" min={d.min} max={d.max} step={1} value={hi} aria-label={hiName}
                 onChange={(e) => move('hi', e.target.value)} />
          <div className="buy-range-ticks" aria-hidden="true">
            {ticks.map((t) => (
              <span key={t} style={{ left: `${pct(t)}%` }}>{t === d.max ? `${t}+` : t}</span>
            ))}
          </div>
        </div>
        <div className="buy-range-read">
          {set ? (
            <>
              {loName} <b>{yearText(lo, d.max)}</b> · {hiName} <b>{yearText(hi, d.max)}</b>
            </>
          ) : (
            <>
              아직 안 정했습니다{' '}
              <button type="button" className="linklike buy-range-ok" onClick={() => onSet(d, [lo, hi])}>
                이 범위({rangeText([lo, hi], d.max)})로 정하기
              </button>
            </>
          )}
          {set && (
            <button type="button" className="linklike buy-range-clear" onClick={() => onSet(d, [])}>
              지우기
            </button>
          )}
        </div>
        {notes.length > 0 && (
          <div className="buy-info">
            <div className="buy-info-title">이 기간이면 알아 둘 것</div>
            <ul>
              {notes.map((n, i) => (
                <li key={i} className={n.tone === 'warn' ? 'is-warn' : ''}>
                  {n.t}
                  {n.d && <Hint wide notes={n.d} />}
                  {n.go && (
                    <a className="buy-go" href={`#${n.go[0]}`}>
                      {n.go[1]} <span aria-hidden="true">→</span>
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </li>
  )
}

/** 답한 갈림길의 접힌 한 줄 — 질문·답·주의. 누르면 펼친다. */
function Compact({ id, q, answer, warns = [], onOpen, mark = '◆' }) {
  return (
    <li className="buy-decision is-compact" id={`buy-dec-${id}`}>
      <span className="buy-q-mark" aria-hidden="true">{mark}</span>
      <div className="buy-body">
        <button type="button" className="buy-compact" onClick={onOpen} aria-expanded="false">
          <span className="buy-q">{q}</span> <strong>{answer}</strong>
          <span className="buy-compact-more" aria-hidden="true">▾</span>
        </button>
        {warns.map((t, i) => (
          <div key={i} className="buy-compact-warn">{t}</div>
        ))}
      </div>
    </li>
  )
}

const Fold = ({ onClose }) => (
  <button type="button" className="linklike buy-fold" onClick={onClose} aria-expanded="true">
    접기 ▴
  </button>
)

function DecisionBlock({ d, chosen, onPick, open, onOpen, onClose, choices }) {
  const picked = chosen || []
  if (picked.length && !open) {
    const on = d.options.filter((o) => picked.includes(o.v))
    const warns = on.filter((o) => o.warn && applies(o.warn.when, choices)).map((o) => o.warn.t)
    return <Compact id={d.id} q={d.q} answer={on.map((o) => o.label).join(' · ')} warns={warns} onOpen={onOpen} />
  }
  const shown = d.options.filter((o) => picked.includes(o.v) && o.info?.length)
  return (
    <li className={`buy-decision${picked.length ? ' is-answered' : ''}`} id={`buy-dec-${d.id}`}>
      <span className="buy-q-mark" aria-hidden="true">◆</span>
      <div className="buy-body">
        <div className="buy-q">
          {d.q}
          {d.multi && <span className="buy-multi">여러 개</span>}
          {d.hint && <Hint wide notes={d.hint} />}
          {picked.length > 0 && <Fold onClose={onClose} />}
        </div>
        <div className="buy-options" role={d.multi ? 'group' : 'radiogroup'} aria-label={d.q}>
          {d.options.map((o) => {
            const on = picked.includes(o.v)
            return (
              <button
                key={o.v}
                type="button"
                role={d.multi ? 'checkbox' : 'radio'}
                aria-checked={on}
                className={`buy-option${on ? ' is-on' : ''}`}
                onClick={() => onPick(d, o.v)}
              >
                <span className="buy-option-label">{o.label}</span>
                {o.sub && <span className="buy-option-sub">{o.sub}</span>}
                {o.warn && applies(o.warn.when, choices) && <span className="buy-option-warn">{o.warn.t}</span>}
              </button>
            )
          })}
        </div>
        {shown.length > 0 && (
          <div className="buy-info">
            {shown.map((o) => (
              <div key={o.v}>
                <div className="buy-info-title">{shown.length > 1 ? `${o.label} — 알아 둘 것` : '알아 둘 것'}</div>
                <ul>
                  {o.info.map((x, i) => {
                    const line = typeof x === 'string' ? { t: x } : x
                    return (
                      <li key={i} className={line.tone === 'warn' ? 'is-warn' : ''}>
                        {line.t}
                        {line.d && <Hint wide notes={line.d} />}
                      </li>
                    )
                  })}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </li>
  )
}

const VERDICT_HEAD = {
  yes: '생애최초 감면 대상입니다',
  no: '생애최초 감면 대상이 아닙니다',
  unknown: '생애최초 감면 — 아직 판정할 수 없습니다',
}
const VERDICT_SHORT = { yes: '대상', no: '대상 아님', unknown: '모름' }

/**
 * 생애최초 판정 — 앞의 답(목적·첫 집·집값)에서 계산한다. 대상이면 절세 혜택과 조건을 펼치고, 기간·세입자처럼
 * 감면을 되돌리는 답이 있으면 경고를 붙인다. 경고는 접혀 있어도 보인다.
 */
function VerdictBlock({ id, v, open, onOpen, onClose, onJump }) {
  const warns = v.warns.map((w) => w.t)
  if (!open) {
    const answer = v.state === 'yes' ? `${VERDICT_SHORT.yes} · 취득세 ${FIRST_HOME.limit}만 원까지 감면` : VERDICT_SHORT[v.state]
    return <Compact id={id} q="생애최초 감면" answer={answer} warns={warns} onOpen={onOpen} mark="✦" />
  }
  return (
    <li className={`buy-decision buy-verdict is-${v.state}`} id={`buy-dec-${id}`}>
      <span className="buy-q-mark" aria-hidden="true">✦</span>
      <div className="buy-body">
        <div className="buy-q">
          {VERDICT_HEAD[v.state]}
          <Hint
            wide
            notes={[
              '목적·첫 집·집값 답으로 판정합니다. 답을 바꾸면 판정도 바뀝니다.',
              `기준은 ${FIRST_HOME.law} 입니다(${FIRST_HOME.checked} 확인). 법이 바뀌면 달라지니 잔금 전에 위택스나 시·군·구청 세무과에 한 번 더 확인하세요.`,
            ]}
          />
          <Fold onClose={onClose} />
        </div>
        {v.reasons.length > 0 && (
          <ul className="buy-verdict-why">
            {v.reasons.map((t, i) => <li key={i}>{t}</li>)}
          </ul>
        )}
        {v.need.length > 0 && (
          <p className="buy-verdict-why">
            먼저 정할 것:{' '}
            {v.need.map((k, i) => (
              <span key={k}>
                {i > 0 && ', '}
                <a href={`#buy-dec-${k}`} onClick={(e) => { e.preventDefault(); onJump(k) }}>{decisionOf[k]?.short}</a>
              </span>
            ))}
          </p>
        )}
        {(v.state === 'yes' || warns.length > 0) && (
          <div className="buy-info">
            {warns.length > 0 && (
              <ul className="buy-verdict-warns">
                {v.warns.map((w) => (
                  <li key={w.go} className="is-warn">
                    {w.t}
                    <a className="buy-go" href={`#buy-dec-${w.go}`} onClick={(e) => { e.preventDefault(); onJump(w.go) }}>
                      {decisionOf[w.go]?.short} 바꾸기 <span aria-hidden="true">→</span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
            {v.state === 'yes' && (
              <>
                <div className="buy-info-title">절세 혜택과 조건</div>
                <ul>
                  {FIRST_HOME_PERKS.map((p, i) => (
                    <li key={i} className={p.tone === 'warn' ? 'is-warn' : ''}>
                      {p.t}
                      {p.d && <Hint wide notes={p.d} />}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
      </div>
    </li>
  )
}

/** 나누기 답 → [꼭 이름들, 양보 이름들] — 보기 순서대로. */
function sorted(d, picked = []) {
  const state = (v) => (picked.includes(`${v}:must`) ? 'must' : picked.includes(`${v}:flex`) ? 'flex' : null)
  const pick = (st) => d.options.filter((o) => state(o.v) === st).map((o) => o.label)
  return [pick('must'), pick('flex')]
}
const SORT_NEXT = { null: 'must', must: 'flex', flex: null }
const SORT_LABEL = { must: '꼭', flex: '양보' }

/**
 * 꼭 지킬 조건과 양보할 조건 — 칩을 누를 때마다 꼭 → 양보 → 상관없음으로 돈다. 셋을 따로 고르는 칸을 두면
 * 조건 열다섯에 단추가 마흔다섯이라, 한 칩을 돌리게 했다.
 */
function SortBlock({ d, chosen, onSet, open, onOpen, onClose }) {
  const picked = chosen || []
  const [must, flex] = sorted(d, picked)
  const line = [must.length && `꼭: ${must.join('·')}`, flex.length && `양보: ${flex.join('·')}`].filter(Boolean).join('  /  ')
  if (picked.length && !open) return <Compact id={d.id} q={d.q} answer={line} onOpen={onOpen} />
  const cycle = (v) => {
    const cur = picked.includes(`${v}:must`) ? 'must' : picked.includes(`${v}:flex`) ? 'flex' : null
    const nx = SORT_NEXT[cur]
    onSet(d, [...picked.filter((x) => !x.startsWith(`${v}:`)), ...(nx ? [`${v}:${nx}`] : [])])
  }
  return (
    <li className={`buy-decision${picked.length ? ' is-answered' : ''}`} id={`buy-dec-${d.id}`}>
      <span className="buy-q-mark" aria-hidden="true">◆</span>
      <div className="buy-body">
        <div className="buy-q">
          {d.q}
          {d.hint && <Hint wide notes={d.hint} />}
          {picked.length > 0 && <Fold onClose={onClose} />}
        </div>
        <div className="buy-sort" role="group" aria-label={d.q}>
          {d.options.map((o) => {
            const st = picked.includes(`${o.v}:must`) ? 'must' : picked.includes(`${o.v}:flex`) ? 'flex' : null
            return (
              <button key={o.v} type="button" className={`buy-sort-chip${st ? ` is-${st}` : ''}`} onClick={() => cycle(o.v)}
                      aria-label={`${o.label} — ${st ? SORT_LABEL[st] : '상관없음'}`}>
                {st && <b>{SORT_LABEL[st]}</b>}
                {o.label}
              </button>
            )
          })}
        </div>
        {line && <div className="buy-sort-read">{line}</div>}
      </div>
    </li>
  )
}

/** 앞에서 나눈 조건을 매물 선정·임장에서 다시 보인다. 나눈 것이 없으면 그리지 않는다. */
function RecallBlock({ it, d, chosen, onJump }) {
  const [must, flex] = sorted(d, chosen)
  return (
    <li className="buy-decision is-compact buy-recall" id={`buy-dec-${it.id}`}>
      <span className="buy-q-mark" aria-hidden="true">✦</span>
      <div className="buy-body">
        <span className="buy-q">{it.title}</span>{' '}
        {must.length > 0 && <span>꼭 <strong>{must.join('·')}</strong></span>}
        {must.length > 0 && flex.length > 0 && ' · '}
        {flex.length > 0 && <span>양보 {flex.join('·')}</span>}
        <a className="buy-go" href={`#buy-dec-${d.id}`} onClick={(e) => { e.preventDefault(); onJump(d.id) }}>
          고치기 <span aria-hidden="true">→</span>
        </a>
      </div>
    </li>
  )
}

/** 숫자·날짜를 받아 그 자리에서 계산하는 칸. 지금 답에 안 맞는 입력 칸(보증금 — 전월세일 때만 등)은 감춘다. */
function CalcBlock({ d, values, result, choices, onInput, open, onOpen, onClose }) {
  if (result?.done && !open) {
    const warns = result.lines.filter((l) => l.tone === 'warn').map((l) => `${l.label} — ${l.value}`)
    return <Compact id={d.id} q={d.q} answer={result.summary} warns={warns} onOpen={onOpen} />
  }
  const fields = d.fields.filter((f) => applies(f.when, choices))
  return (
    <li className={`buy-decision${result?.done ? ' is-answered' : ''}`} id={`buy-dec-${d.id}`}>
      <span className="buy-q-mark" aria-hidden="true">◆</span>
      <div className="buy-body">
        <div className="buy-q">
          {d.q}
          {d.hint && <Hint wide notes={d.hint} />}
          {result?.done && <Fold onClose={onClose} />}
        </div>
        <div className="buy-calc">
          {fields.map((f) => (
            <label key={f.k} className="buy-calc-field">
              <span className="buy-calc-label">
                {f.label}
                {f.sub && <span className="buy-option-sub"> {f.sub}</span>}
              </span>
              <span className="buy-calc-input">
                <input
                  type={f.type === 'date' ? 'date' : 'number'}
                  inputMode={f.type === 'date' ? undefined : 'decimal'}
                  min={f.type === 'date' ? undefined : 0}
                  step="any"
                  value={values?.[f.k] ?? ''}
                  onChange={(e) => onInput(d, f, e.target.value)}
                />
                {f.unit && <span className="buy-calc-unit">{f.unit}</span>}
              </span>
            </label>
          ))}
        </div>
        {result && (
          <ul className="buy-calc-out">
            {result.lines.map((l, i) => (
              <li key={i} className={`${l.tone === 'warn' ? 'is-warn' : ''}${l.strong ? ' is-strong' : ''}`}>
                <span>{l.label}</span> <b>{l.value}</b>
                {l.note && <Hint wide notes={[l.note]} />}
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  )
}

function Waiting({ keys, label }) {
  return (
    <p className="buy-waiting">
      먼저 정할 것:{' '}
      {keys.map((k, i) => (
        <span key={k}>
          {i > 0 && ', '}
          <a href={`#buy-dec-${k}`} onClick={(e) => { e.preventDefault(); jumpTo(`buy-dec-${k}`) }}>
            {decisionOf[k]?.short}
          </a>
        </span>
      ))}
      {' — '}
      {label}
    </p>
  )
}

const jumpTo = (domId) => document.getElementById(domId)?.scrollIntoView({ behavior: 'smooth', block: 'center' })

export default function GuideView() {
  const [checked, setChecked] = useState(() => load(STORE_KEY, new Set(), cleanChecked))
  const [choices, setChoices] = useState(() => load(CHOICE_KEY, {}, cleanChoices))
  const [inputs, setInputs] = useState(() => load(INPUT_KEY, {}, cleanInputs))
  const [hideDone, setHideDone] = useState(false)
  // 펼쳐 둔 갈림길 하나. 답한 갈림길은 이것만 펼치고 나머지는 한 줄로 접는다(머리 주석 '답한 것은 저절로 접는다').
  const [openId, setOpenId] = useState(null)
  const anchor = useRef(null)

  useEffect(() => save(STORE_KEY, [...checked]), [checked])
  useEffect(() => save(CHOICE_KEY, choices), [choices])
  useEffect(() => save(INPUT_KEY, inputs), [inputs])

  // 펼침을 바꾸기 전 그 갈림길의 화면 위치를 재 둔다 — 그린 뒤 위가 접혀 줄어든 만큼 스크롤을 되돌린다.
  const focus = (id) => {
    const el = document.getElementById(`buy-dec-${id}`)
    anchor.current = el ? { id, top: el.getBoundingClientRect().top } : null
    setOpenId(id)
  }
  useLayoutEffect(() => {
    const a = anchor.current
    anchor.current = null
    const el = a && document.getElementById(`buy-dec-${a.id}`)
    if (!el) return
    const dy = el.getBoundingClientRect().top - a.top
    if (Math.abs(dy) > 1) window.scrollBy(0, dy)
  })
  // 칩·'먼저 정할 것' 링크로 갈 때는 펼친 뒤 가운데로 — 접힌 채로 가면 한 줄만 보인다.
  const goTo = (id) => {
    setOpenId(id)
    requestAnimationFrame(() => jumpTo(`buy-dec-${id}`))
  }

  const toggle = (id) =>
    setChecked((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  // 하나만 고르는 갈림길은 같은 답을 다시 누르면 고르기를 취소한다 — 잘못 누른 것을 되돌릴 길.
  const pick = (d, v) => {
    focus(d.id)
    setChoices((prev) => {
      const cur = prev[d.id] || []
      const only = new Set(d.options.filter((o) => o.only).map((o) => o.v))
      let next
      if (!d.multi) next = cur[0] === v ? [] : [v]
      else if (cur.includes(v)) next = cur.filter((x) => x !== v)
      else next = only.has(v) ? [v] : [...cur.filter((x) => !only.has(x)), v]
      const out = { ...prev }
      if (next.length) out[d.id] = next
      else delete out[d.id]
      return out
    })
  }

  const setRange = (d, v) => {
    focus(d.id)
    setChoices((prev) => {
      const out = { ...prev }
      if (v.length === 2) out[d.id] = v
      else delete out[d.id]
      return out
    })
  }

  // 나누기처럼 여러 값을 그대로 저장하는 답. 비면 지운다.
  const setList = (d, v) => {
    focus(d.id)
    setChoices((prev) => {
      const out = { ...prev }
      if (v.length) out[d.id] = v
      else delete out[d.id]
      return out
    })
  }

  // 빈 칸은 값을 지운다 — 0 과 '안 넣음' 은 다르다(현금 0 은 계산하지만 빈 칸은 안 넣은 것).
  const setInput = (d, f, raw) => {
    focus(d.id)
    setInputs((prev) => {
      const cur = { ...(prev[d.id] || {}) }
      const x = f.type === 'date' ? raw : raw === '' ? null : Number(raw)
      if (x === null || x === '' || (f.type !== 'date' && !Number.isFinite(x))) delete cur[f.k]
      else cur[f.k] = x
      const out = { ...prev }
      if (Object.keys(cur).length) out[d.id] = cur
      else delete out[d.id]
      return out
    })
  }

  const reset = () => {
    const any = checked.size || Object.keys(choices).length || Object.keys(inputs).length
    if (any && window.confirm('체크·고른 답·넣은 값을 모두 지울까요?')) {
      setChecked(new Set())
      setChoices({})
      setInputs({})
    }
  }

  // 판정(생애최초)을 섞은 답 — 보이고 감추는 것은 전부 이것으로 본다. 저장하는 것은 고른 답(`choices`)뿐이다.
  const ctx = withDerived(choices)
  const verdict = firstHomeVerdict(choices)
  // 판정은 그 입력 갈림길을 만지는 동안 같이 펼친다 — 첫 집·집값을 고르며 바로 결과를 본다.
  const verdictOpen = ['first', 'first-price', 'first-verdict'].includes(openId)

  // 지금 답에 해당하는 것만 — 시기·단계·항목의 when 을 모두 통과한 것.
  const live = (p, s, it) => applies(p.when, ctx) && applies(s.when, ctx) && applies(it.when, ctx)
  const tally = (list) => {
    let n = 0
    let total = 0
    for (const [p, s, it] of list) {
      if (!live(p, s, it) || isVerdict(it)) continue
      total += 1
      const done = isCalc(it)
        ? calcResult(it.id, inputs, ctx)?.done
        : isDecision(it) ? (choices[it.id] || []).length : checked.has(it.id)
      if (done) n += 1
    }
    return [n, total]
  }
  const triples = (p, steps = p.steps) => steps.flatMap((s) => s.items.map((it) => [p, s, it]))
  const [done, total] = tally(PHASES.flatMap((p) => triples(p)))

  const liveDecisions = DECISIONS.filter(
    (d) => applies(d.phaseWhen, ctx) && applies(d.stepWhen, ctx) && applies(d.when, ctx),
  )
  const lastFirstInput = liveDecisions.filter((d) => d.id === 'first' || d.id === 'first-price').at(-1)?.id
  const anything = checked.size > 0 || Object.keys(choices).length > 0 || Object.keys(inputs).length > 0
  // 판정은 판정이 있을 때만, 다시 보기는 나눈 것이 있을 때만 그린다.
  const drawable = (it) =>
    it.kind === 'verdict' ? !!verdict : it.kind === 'recall' ? (choices[it.of] || []).length > 0 : true
  let stepNo = 0

  return (
    <>
      <div className="card buy-head">
        <h2>
          집 구하기
          <Hint
            notes={[
              '아파트를 사기 전 준비부터 계약·잔금·이사·입주 후까지 할 일을 순서대로 모았습니다.',
              '◆ 는 정해야 하는 갈림길입니다. 답을 고르면 그 답에서 알아 둘 것이 펼쳐지고, 그 답에 맞는 할 일이 뒤 단계에 나타납니다.',
              '답한 갈림길은 다음 갈림길을 고르면 한 줄로 접힙니다. 누르면 다시 펼쳐지고, 주의할 것은 접혀도 보입니다.',
              '✦ 는 앞의 답으로 계산한 판정입니다(생애최초 감면).',
              '진척은 지금 고른 답에 해당하는 것만 셉니다.',
              '체크와 답은 이 브라우저에만 저장됩니다. 다른 기기나 사생활 창에서는 보이지 않습니다.',
              '대출 한도·세율·규제 지역처럼 정책으로 바뀌는 숫자는 적지 않았습니다. 생애최초 판정의 선만 예외로, 판정 옆 ⓘ 에 조문과 확인한 날을 적었습니다. 기한(30일·60일·14일)도 법이 바뀌면 달라지니 은행·관할 관청·법무사에게 확인하세요.',
            ]}
          />
          <ChartLink id="overview" />
        </h2>
        <div className="buy-progress" aria-label="전체 진척">
          <div className="buy-bar">
            <i style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
          </div>
          <span className="buy-count">
            {done} / {total}
          </span>
        </div>
        <div className="buy-choices" aria-label="내 선택">
          <span className="buy-choices-label">내 선택</span>
          {liveDecisions.map((d) => {
            const text = answerText(d, choices[d.id])
            // 판정 칩은 그 입력(첫 집·집값) 바로 뒤에 — 끝에 두면 대출·등기 칩 사이에서 못 찾는다.
            const afterThis = verdict && d.id === lastFirstInput
            return (
              <Fragment key={d.id}>
                <button
                  type="button"
                  className={`buy-chip${text ? '' : ' is-open'}`}
                  onClick={() => goTo(d.id)}
                >
                  {d.short} <b>{text ? text.replaceAll(' · ', '·') : '?'}</b>
                </button>
                {afterThis && (
                  <button
                    type="button"
                    className={`buy-chip buy-chip-verdict${verdict.warns.length ? ' is-warn' : ''}`}
                    onClick={() => goTo('first-verdict')}
                    title={verdict.warns.map((w) => w.t).join('\n') || undefined}
                  >
                    생애최초 <b>{VERDICT_SHORT[verdict.state]}{verdict.warns.length ? ' ⚠' : ''}</b>
                  </button>
                )}
              </Fragment>
            )
          })}
        </div>
        <ol className="buy-phases">
          {PHASES.map((p, i) => {
            const [n, t] = tally(triples(p))
            const off = !applies(p.when, ctx)
            return (
              <li key={p.id}>
                <button
                  type="button"
                  className={`buy-phase${t && n === t ? ' is-done' : ''}${off ? ' is-off' : ''}`}
                  onClick={() => jumpTo(`buy-phase-${p.id}`)}
                >
                  <span className="buy-phase-no">{i + 1}</span>
                  {p.title}
                  <span className="buy-phase-count">{off ? '—' : `${n}/${t}`}</span>
                </button>
              </li>
            )
          })}
        </ol>
        <div className="buy-tools">
          <label className="buy-toggle">
            <input type="checkbox" checked={hideDone} onChange={(e) => setHideDone(e.target.checked)} />
            체크한 것 숨기기
          </label>
          <button type="button" className="ghost" onClick={reset} disabled={!anything}>
            모두 지우기
          </button>
        </div>
      </div>

      {PHASES.map((p, pi) => {
        const phaseOn = applies(p.when, ctx)
        const phaseWait = pending(p.when, ctx)
        return (
          <section key={p.id} className="buy-section" id={`buy-phase-${p.id}`}>
            <h3 className="buy-section-title">
              <span className="buy-phase-no">{pi + 1}</span>
              {p.title}
            </h3>
            {!phaseOn ? (
              phaseWait.length ? (
                <Waiting keys={phaseWait} label="정하면 이 시기의 할 일이 나타납니다." />
              ) : (
                <p className="buy-waiting">고른 답에서는 이 시기에 할 일이 없습니다.</p>
              )
            ) : (
              <div className="buy-grid">
                {p.steps.map((s) => {
                  if (!applies(s.when, ctx)) {
                    const wait = pending(s.when, ctx)
                    // 답이 정해졌는데 해당 없는 단계는 자리도 남기지 않는다. 아직 모를 때만 무엇을 정하면 되는지 적는다.
                    if (!wait.length) return null
                    return (
                      <div key={s.id} className="card buy-step is-waiting">
                        <h2>{s.title}</h2>
                        <Waiting keys={wait} label="정하면 나타납니다." />
                      </div>
                    )
                  }
                  stepNo += 1
                  const [n, t] = tally(triples(p, [s]))
                  const items = s.items.filter((it) => applies(it.when, ctx) && drawable(it))
                  const shown = hideDone
                    ? items.filter((it) => isDecision(it) || isVerdict(it) || isCalc(it) || !checked.has(it.id))
                    : items
                  return (
                    <div key={s.id} className={`card buy-step${n === t ? ' is-done' : ''}`}>
                      <h2>
                        <span className="buy-step-no">{stepNo}.</span> {s.title}
                        {s.hint && <Hint notes={s.hint} />}
                        <ChartLink id={s.id} />
                        <span className="buy-step-count">
                          {n}/{t}
                        </span>
                      </h2>
                      <ul className="buy-items">
                        {shown.map((it) =>
                          it.kind === 'recall' ? (
                            <RecallBlock key={it.id} it={it} d={decisionOf[it.of]} chosen={choices[it.of]} onJump={goTo} />
                          ) : it.kind === 'sort' ? (
                            <SortBlock
                              key={it.id}
                              d={it}
                              chosen={choices[it.id]}
                              onSet={setList}
                              open={openId === it.id}
                              onOpen={() => focus(it.id)}
                              onClose={() => setOpenId(null)}
                            />
                          ) : isCalc(it) ? (
                            <CalcBlock
                              key={it.id}
                              d={it}
                              values={inputs[it.id]}
                              result={calcResult(it.id, inputs, ctx)}
                              choices={ctx}
                              onInput={setInput}
                              open={openId === it.id}
                              onOpen={() => focus(it.id)}
                              onClose={() => setOpenId(null)}
                            />
                          ) : isVerdict(it) ? (
                            <VerdictBlock
                              key={it.id}
                              id={it.id}
                              v={verdict}
                              open={verdictOpen}
                              onOpen={() => focus(it.id)}
                              onClose={() => setOpenId(null)}
                              onJump={goTo}
                            />
                          ) : it.kind === 'range' ? (
                            <RangeBlock
                              key={it.id}
                              d={it}
                              chosen={choices[it.id]}
                              purpose={(choices.purpose || [])[0]}
                              onSet={setRange}
                              open={openId === it.id}
                              onOpen={() => focus(it.id)}
                              onClose={() => setOpenId(null)}
                              choices={ctx}
                            />
                          ) : isDecision(it) ? (
                            <DecisionBlock
                              key={it.id}
                              d={it}
                              chosen={choices[it.id]}
                              onPick={pick}
                              open={openId === it.id}
                              onOpen={() => focus(it.id)}
                              onClose={() => setOpenId(null)}
                              choices={ctx}
                            />
                          ) : (
                            // 배지·ⓘ·탭 링크는 label 밖에 둔다 — 안에 두면 ⓘ 를 누를 때 체크까지 바뀐다.
                            <li key={it.id} className={checked.has(it.id) ? 'is-checked' : ''}>
                              <input
                                id={`buy-${it.id}`}
                                type="checkbox"
                                checked={checked.has(it.id)}
                                onChange={() => toggle(it.id)}
                              />
                              <span className="buy-body">
                                <label htmlFor={`buy-${it.id}`} className="buy-text">
                                  {it.t}
                                </label>
                                {it.d && <Hint wide notes={it.d} />}
                                {it.go && (
                                  <a className="buy-go" href={`#${it.go[0]}`}>
                                    {it.go[1]} <span aria-hidden="true">→</span>
                                  </a>
                                )}
                              </span>
                            </li>
                          ),
                        )}
                      </ul>
                      {shown.length === 0 && <p className="muted small buy-all-done">이 단계는 모두 끝냈습니다.</p>}
                    </div>
                  )
                })}
              </div>
            )}
          </section>
        )
      })}
    </>
  )
}
