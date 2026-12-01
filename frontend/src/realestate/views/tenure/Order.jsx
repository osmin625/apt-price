import { useState } from 'react'

import { fmt, niceTicks, useMeasure } from '../../../shared/Charts'
import Hint from '../../../shared/Hint'
import TimeLines from '../../../shared/TimeLines'
import ChartLink from '../../../shared/ChartLink'
import { empCost, genCost } from './Cost'
import { signed } from './Tilt'
import { C, ymText } from './common'

/**
 * ④ 순서 확인 — 인상 시작 달을 100 으로 놓고 세 지수가 그 앞뒤로 어떻게 갔나.
 *
 * 연쇄의 '순서' 는 달력이 아니라 **인상 뒤 몇 달째** 로 봐야 인상기끼리 견줄 수 있다. 저점은
 * 시작 뒤 가장 낮았던 달이다 — 그 달이 시작 달이면 '내리지 않음' 이다(월세처럼 계속 오른 선).
 */
export function Order({ data, region, E, ltv }) {
  const [pick, setPick] = useState(() => {
    const full = data.events.filter((e) => e.paths.rent_index.length > 24)
    return (full[full.length - 1] || data.events[data.events.length - 1]).start
  })
  const ev = data.events.find((e) => e.start === pick) || data.events[0]
  const lines = [
    { key: 'sale_index', label: '매매지수', color: C.sale, width: 2.4 },
    { key: 'jeonse_index', label: '전세지수', color: C.jeonse },
    { key: 'rent_index', label: '월세지수', color: C.rent },
  ].map((l) => {
    const pts = ev.paths[l.key]
    const after = pts.filter((p) => p.k >= 0)
    const low = after.reduce((a, p) => (p.v < a.v ? p : a), after[0])
    const lastK = pts[pts.length - 1].k
    return { ...l, pts, low: low && low.k > 0 && low.k < lastK ? low : null, lastK }
  })
  const endK = gapMonths(ev.start, ev.end)
  // 임직원 — 그림은 가격지수라 대출 조건과 무관하다. 대신 인상 시작 달 → 마지막 인상 달 사이 같은 집
  // 매매 월 비용이 일반 대출과 사내대출에서 각각 얼마나 늘었나를 적는다(인상이 누구에게 닿았나).
  const rowAt = (ym) => data.rows.find((r) => r.ym === ym)
  const a = rowAt(ev.start)
  const b = rowAt(ev.end)
  const grow = (f) => (f(b) / f(a) - 1) * 100
  const empGrow = E && a && b && ev.end !== ev.start ? [['buy', '매매'], ['jeonse', '전세']].map(([k, label]) => ({
    k, label,
    gen: grow((r) => genCost(r, k, ltv[k])),
    emp: grow((r) => empCost(r, k, ltv[k], E, E.taxRate)),
  })) : null

  return (
    <section className="card">
      <h2>
        순서 확인 — 인상 뒤 몇 달째에
        <Hint
          wide
          notes={[
            '기준금리 인상 시작 달을 100 으로 놓고, 그 12개월 전부터 48개월 뒤까지 세 지수가 어떻게 갔는지입니다.',
            '세로 실선은 인상 시작, 점선은 마지막 인상 달입니다. 점은 시작 뒤 가장 낮았던 달(저점)입니다.',
            '연쇄대로라면 매매·전세가 먼저 꺾여 저점을 찍고, 월세는 그동안 버티거나 오르며, 시차를 두고 매매·전세가 다시 오릅니다.',
            '인상기가 몇 번 안 됩니다 — 한 번의 경로를 법칙으로 읽지 마세요. 인상 뒤에 인하가 이어지면 반등은 인하 몫과 섞입니다.',
            E ? `그림은 가격지수라 ${E.label} 여부와 무관합니다. 아래 줄은 인상 시작 달에서 마지막 인상 달까지 같은 집 매매·전세 월 비용(맨 위 그림, 같은 대출 비율)이 일반 대출과 사내대출에서 각각 얼마나 늘었는지입니다 — 사내 금리는 기준금리를 따라 움직인다고 본 가정입니다.` : null,
          ]}
        />
        {region}
        <ChartLink id="order" />
      </h2>
      <div className="seg" role="tablist" aria-label="인상기 고르기">
        {data.events.map((e) => (
          <button key={e.start} role="tab" aria-selected={e.start === ev.start} onClick={() => setPick(e.start)}>
            {ymText(e.start)} (+{fmt(e.rise, 2)}%p)
          </button>
        ))}
      </div>
      <EventChart lines={lines} span={data.event_span} endK={endK} />
      <div className="tn-lows">
        {lines.map((l) => (
          <span key={l.key}>
            <span className="swatch" style={{ background: l.color }} />
            {l.label}{' '}
            {l.low
              ? <>저점 <b>{l.low.k}개월째</b> ({fmt(l.low.v - 100, 1)}%)</>
              : l.lastK < 24 ? <span className="muted">진행 중</span> : <span className="muted">시작 뒤 내리지 않음</span>}
          </span>
        ))}
      </div>
      {empGrow && empGrow.map((g) => (
        <div className="tn-lows" key={g.k}>
          <span>
            {g.label} 월 비용, 인상 시작 → 마지막 인상({ymText(ev.end)}) ·
            일반 대출 <b>{signed(g.gen, 1)}%</b>
          </span>
          <span>
            <span className="swatch is-dash" style={{ color: g.k === 'buy' ? C.sale : C.jeonse }} />
            {E.label} <b>{signed(g.emp, 1)}%</b>
          </span>
        </div>
      ))}
    </section>
  )
}

function gapMonths(a, b) {
  return (Number(b.slice(0, 4)) - Number(a.slice(0, 4))) * 12 + Number(b.slice(4)) - Number(a.slice(4))
}

/** 상대 달(k) 축의 선 그래프. TimeLines 는 달력 축(ym)이라 따로 둔다. */
function EventChart({ lines, span, endK }) {
  const [ref, width] = useMeasure()
  const [hover, setHover] = useState(null)
  const W = Math.max(width || 640, 280)
  const H = 280
  const P = { t: 12, r: 14, b: 26, l: 48 }
  const iw = W - P.l - P.r
  const ih = H - P.t - P.b
  const vals = lines.flatMap((l) => l.pts.map((p) => p.v))
  let lo = Math.min(100, ...vals)
  let hi = Math.max(100, ...vals)
  const pad = (hi - lo) * 0.06 || 1
  lo -= pad
  hi += pad
  const x = (k) => P.l + ((k - span[0]) / (span[1] - span[0])) * iw
  const y = (v) => P.t + ih - ((v - lo) / (hi - lo)) * ih
  const ticks = niceTicks(lo, hi, 5).filter((t) => t >= lo && t <= hi)
  const kTicks = []
  for (let k = span[0]; k <= span[1]; k += 12) kTicks.push(k)

  const onMove = (e) => {
    const box = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - box.left) / box.width) * W
    const k = Math.round(span[0] + ((px - P.l) / iw) * (span[1] - span[0]))
    setHover({ k: Math.min(Math.max(k, span[0]), span[1]), cx: e.clientX, cy: e.clientY })
  }

  return (
    <div className="macro-chart" ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="인상 시작 달 기준 세 지수 경로"
           onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        <rect x={x(0)} y={P.t} width={Math.max(x(endK) - x(0), 2)} height={ih} fill="var(--band)" />
        {ticks.map((t) => (
          <g key={t}>
            <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke="var(--grid)"
                  strokeDasharray={t === 100 ? undefined : '2 3'} />
            <text x={P.l - 6} y={y(t) + 3} textAnchor="end" fontSize="10.5" fill="var(--text-muted)">{fmt(t)}</text>
          </g>
        ))}
        {kTicks.map((k, i) => (
          <text key={k} x={x(k)} y={H - 8} textAnchor={i === kTicks.length - 1 ? 'end' : 'middle'} fontSize="10.5" fill="var(--text-muted)">
            {k > 0 ? `+${k}` : k}개월
          </text>
        ))}
        <line x1={x(0)} x2={x(0)} y1={P.t} y2={P.t + ih} stroke="var(--text-secondary)" />
        <line x1={x(endK)} x2={x(endK)} y1={P.t} y2={P.t + ih} stroke="var(--text-secondary)" strokeDasharray="4 3" />
        {lines.map((l) => (
          <path key={l.key} fill="none" stroke={l.color} strokeWidth={l.width ?? 1.9} strokeLinejoin="round"
                d={l.pts.map((p, i) => `${i ? 'L' : 'M'}${x(p.k).toFixed(1)},${y(p.v).toFixed(1)}`).join(' ')} />
        ))}
        {lines.map((l) => l.low && (
          <circle key={l.key} cx={x(l.low.k)} cy={y(l.low.v)} r="4" fill={l.color} stroke="var(--surface-1)" />
        ))}
        {hover && (
          <line x1={x(hover.k)} x2={x(hover.k)} y1={P.t} y2={P.t + ih} stroke="var(--text-muted)"
                strokeDasharray="3 3" pointerEvents="none" />
        )}
        <rect x={P.l} y={P.t} width={iw} height={ih} fill="transparent" />
      </svg>
      <div className="legend">
        {lines.map((l) => (
          <span className="key" key={l.key}><span className="swatch" style={{ background: l.color }} />{l.label}</span>
        ))}
      </div>
      {hover && (
        <div className="chart-tooltip"
             style={{ left: Math.min(hover.cx + 14, window.innerWidth - 220), top: Math.max(hover.cy - 12, 8) }}>
          <div className="t-title">인상 시작 {hover.k > 0 ? `${hover.k}개월 뒤` : hover.k < 0 ? `${-hover.k}개월 전` : '달'}</div>
          {lines.map((l) => {
            const p = l.pts.find((q) => q.k === hover.k)
            return <div className="t-row" key={l.key}>{l.label} {p ? fmt(p.v, 1) : '—'}</div>
          })}
        </div>
      )}
    </div>
  )
}
