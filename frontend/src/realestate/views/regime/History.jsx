import { useState } from 'react'

import { fmt, useTooltip } from '../../../shared/Charts'
import HeatLegend from '../../../shared/HeatLegend'
import Hint from '../../../shared/Hint'
import { heatVars, zText } from '../../../shared/heat'
import { campFill } from '../../../shared/party'
import { ymText } from './common'

const dotDate = (d) => d.replaceAll('-', '.')

export function PolicyList({ rows, governments = [], source }) {
  const byLabel = Object.fromEntries(governments.map((g) => [g.label, g]))
  return (
    <ol className="rg-timeline">
      {rows.flatMap((r, i) => {
        // 최신이 위라 정권도 거꾸로 내려간다. 정권이 바뀌는 줄마다 머리를 한 번 둔다.
        const g = r.gov && r.gov !== rows[i - 1]?.gov ? byLabel[r.gov] : null
        const head = g ? (
          <li key={`gov-${g.start}`} className="rg-tl-gov" style={{ background: campFill(g.camp) }}>
            <strong>{g.label}</strong>
            <span className="muted small">{dotDate(g.start)} ~ {g.end ? dotDate(g.end) : ''}</span>
            <Hint notes={[g.note, source ? `임기: ${source}` : null]} />
          </li>
        ) : null
        return [head, (
        <li key={r.date}>
          <div className="rg-tl-head">
            <span className={`rg-kind is-${kindTone(r.kind)}`}>{r.kind}</span>
            <strong>{r.name}</strong>
            <span className="muted small">{r.date}</span>
            {r.fwd12 != null && (
              <span className={`rg-tl-after ${r.fwd12 >= 0 ? 'tone-pos' : 'tone-neg'}`}>
                그 뒤 12개월 {r.fwd12 >= 0 ? '+' : ''}
                {r.fwd12}%
              </span>
            )}
          </div>
          {/* 원문(부처 보도자료)을 앞에, 처음 요약을 확인한 기사는 '참고' 로 뒤에(2026-10-22 요청). */}
          <div className="rg-tl-foot">
            <Hint notes={[
              r.summary, r.note,
              ...(r.official || []).map((o) => `${o.org} ${o.date.replaceAll('-', '.')} 「${o.title}」`),
            ]} />
            {(r.official || []).map((o) => (
              <a key={o.url} className="rg-src" href={o.url} target="_blank" rel="noopener noreferrer">
                원문 · {o.org} ↗
              </a>
            ))}
            <a className="muted small" href={r.source} target="_blank" rel="noopener noreferrer">
              참고 기사 ↗
            </a>
          </div>
        </li>
        )].filter(Boolean)
      })}
    </ol>
  )
}

const kindTone = (k) => (k.endsWith('강화') ? 'tight' : k === '공급확대' ? 'supply' : 'loose')

/** 축소판: 가격이 오른 구간과 내린 구간만 색으로. */
export function HistoryTable({ h, factors }) {
  // 기본은 분기(3·6·9·12월). 달마다 펴면 스무 해가 260줄이 넘는다 — 월은 고를 수 있게 둔다.
  const [step, setStep] = useState('q')
  const tip = useTooltip()
  const keys = factors.map((f) => f.key)
  const labels = Object.fromEntries(factors.map((f) => [f.key, f.label]))
  const rows = [...h.rows].reverse().filter((r) => step === 'm' || ['03', '06', '09', '12'].includes(r.ym.slice(4)))
  return (
    <>
      <div className="seg" role="tablist" aria-label="얼마나 촘촘히">
        {[['q', '분기'], ['m', '월']].map(([k, label]) => (
          <button key={k} role="tab" aria-selected={step === k} onClick={() => setStep(k)}>
            {label}
          </button>
        ))}
      </div>
      <span className="muted small"> {rows.length}행</span>
      <HeatLegend>
        칸의 숫자와 색은 자기 평균에서 평소 폭(표준편차)의 몇 배입니다. 색은 끊지 않고 이어집니다.
      </HeatLegend>
      <div className="table-wrap rg-hist-wrap">
        <table className="rg-hist">
          <thead>
            <tr>
              <th>시점</th>
              <th>그 뒤 12개월</th>
              {keys.map((k) => (
                <th key={k}>{labels[k]}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.ym}>
                <td>{ymText(r.ym)}</td>
                {/* 그 뒤를 앞에 둔다 — 요인 열이 아홉이라 뒤에 두면 가로로 밀어야 보였다. */}
                <td className={r.fwd12 == null ? 'muted' : r.fwd12 >= 0 ? 'tone-pos' : 'tone-neg'}>
                  {r.fwd12 == null ? '—' : `${r.fwd12 >= 0 ? '+' : ''}${r.fwd12}%`}
                </td>
                {keys.map((k) => {
                  const c = r.states[k]
                  return (
                    <td key={k}>
                      {c ? (
                        // '낮음·매우 낮음' 같은 글자를 적었었다(±0.5·±1.5 에서 끊겨 0.49 와 0.51 이
                        // 다른 말이 됐다). 이제 배수만 적는다 — 색도 숫자도 이어진다.
                        <span
                          className="rg-state"
                          style={heatVars(c.z)}
                          onMouseMove={(e) =>
                            tip.show(e, (
                              <>
                                <div className="t-title">{labels[k]} · {ymText(r.ym)}</div>
                                <div className="t-row">값 {c.v}</div>
                                <div className="t-row">{zText(c.z)}</div>
                              </>
                            ))
                          }
                          onMouseLeave={tip.hide}
                        >
                          {c.z > 0 ? '+' : ''}{fmt(c.z, 1)}
                        </span>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {tip.node}
    </>
  )
}
