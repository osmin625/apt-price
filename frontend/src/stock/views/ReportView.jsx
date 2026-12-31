import { useMemo, useState } from 'react'

import ChartLink from '../../shared/ChartLink'
import Hint from '../../shared/Hint'
import Modal from '../../shared/Modal'
import ReportDigest from '../components/ReportDigest'
import { GROUPS, ITEMS, REGIONS, linkLabel, search } from '../reports/catalog.js'
import { useSym } from '../pick'

/**
 * 보고서 탭 — 시장이 자주 인용하는 경제·투자 보고서의 공식 링크 모음(2026-11-29 요청, docs/stock/reports.md).
 *
 * 꼴은 차트 탭(ChartView)을 따랐다 — 묶음마다 카드, 그 안에 보고서마다 작은 카드, 이름으로 찾는 칸, 누르면 창.
 * 원문 링크는 작은 카드에도 둔다 — 이 탭의 쓰임은 대부분 "그 보고서 어디 있더라" 라 창을 거치게 하면 한 번 더 누른다.
 *
 * 목록에는 결론(성장률·목표치)을 적지 않는다 — 판마다 바뀌어 화면 문구가 그날에 멈춘다(catalog.js 머리 주석).
 * 결론은 맨 위 '주제별 종합'(ReportDigest)이 판 날짜와 함께 따로 든다(2026-12-30 요청). 목록이 그 아래인 것은
 * 요청이 그랬다 — "단순 링크로 표현하는 건 하단에 남겨두고".
 */
const NOTES = [
  '시장이 자주 인용하는 경제 전망·중앙은행·정책·운용사 보고서와 투자 고전의 공식 링크를 모았습니다. 카드를 누르면 무엇을 다루는지와 읽는 법이 나옵니다.',
  '정기 보고서는 시리즈 목록 페이지로 잇습니다 — 새 판이 나오면 그 자리에 올라옵니다. 목록이 따로 없는 곳만 판 하나로 잇고 단추에 몇 년 판인지 적었습니다.',
  '보고서의 결론(성장률·목표치)은 판마다 바뀌어 목록에는 적지 않습니다. 지금 판의 내용은 위의 주제별 종합에 판 날짜와 함께 있습니다.',
  '몇몇 사이트는 무료 등록을 요구하거나 요약판만 무료입니다.',
]

const REGION = Object.fromEntries(REGIONS.map((r) => [r.id, r.label]))

function Out({ x }) {
  return (
    <a className="badge rp-out" href={x.url} target="_blank" rel="noopener noreferrer"
       onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
      {linkLabel(x)} ↗
    </a>
  )
}

function ReportModal({ x, onClose }) {
  return (
    <Modal title={x.name} onClose={onClose}>
      <p className="muted small">{x.en} · {x.by}</p>
      <p className="tq-summary">{x.one}</p>
      <p className="muted small">
        {REGION[x.region]} · {x.kind === 'once' ? `${x.when} 한 번` : x.when}
      </p>
      <h3>읽는 법</h3>
      <ul className="tq-list">{x.read.map((r) => <li key={r}>{r}</li>)}</ul>
      <p><Out x={x} /></p>
      {x.see && <p className="muted small">이어 보기 — <a href={x.see.href} onClick={onClose}>{x.see.label}</a></p>}
    </Modal>
  )
}

export default function ReportView() {
  const [q, setQ] = useState('')
  const [pick, setPick] = useState(null)
  const [sym] = useSym()
  const found = useMemo(() => search(q), [q])
  const ids = new Set(found.map((x) => x.id))
  const x = pick && ITEMS.find((i) => i.id === pick)
  const once = ITEMS.filter((i) => i.kind === 'once').length

  return (
    <>
      <ReportDigest onPick={setPick} />
      <section className="card">
        <h2>
          보고서 — 경제·투자 보고서 모음
          <Hint wide notes={NOTES} />
        </h2>
        <p className="muted small">
          {ITEMS.length}개 · 정기 {ITEMS.length - once} · 단발 {once} · 카드를 누르면 읽는 법
        </p>
        <input
          className="ch-search"
          type="search"
          placeholder="이름·낸 곳으로 찾기 — 미란, KPMG, IMF, 연준 …"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="보고서 이름으로 찾기"
        />
        <div className="tq-jump">
          {GROUPS.map((g) => (
            <a key={g.id} className="chip" href={`#chart-${g.id}`}
               onClick={(e) => {
                 e.preventDefault()
                 document.getElementById(`chart-${g.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
               }}>
              {g.label}
            </a>
          ))}
        </div>
        {q && <p className="muted small">찾은 것 {found.length}개</p>}
        {sym && <p className="muted small">고른 종목과 상관없는 탭입니다 · 보고서는 시장 전체를 다룹니다</p>}
      </section>
      {GROUPS.filter((g) => found.some((i) => i.group === g.id)).map((g) => (
        <section className="card" key={g.id}>
          <h2>
            {g.label}
            <ChartLink id={g.id} />
          </h2>
          <div className="stat-tiles tq-tiles">
            {ITEMS.filter((i) => i.group === g.id && ids.has(i.id)).map((i) => (
              <div
                key={i.id}
                className="stat-tile tq-tile"
                role="button"
                tabIndex={0}
                onClick={() => setPick(i.id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    setPick(i.id)
                  }
                }}
              >
                <div className="stat-tile-head"><strong>{i.name}</strong></div>
                <div className="muted small">{i.by}</div>
                <p className="tq-one">{i.one}</p>
                <div className="tq-badges">
                  <span className="badge is-muted">{REGION[i.region]}</span>
                  <span className="badge is-muted">{i.kind === 'once' ? `단발 ${i.when}` : '정기'}</span>
                  <Out x={i} />
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}
      {!found.length && <section className="card"><p className="empty">'{q}' 에 맞는 보고서가 없습니다</p></section>}
      {x && <ReportModal x={x} onClose={() => setPick(null)} />}
    </>
  )
}
