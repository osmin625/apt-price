import { fmt, useMeasure } from '../../../shared/Charts'
import { histZ, zText } from '../../../shared/heat'
import { fmtYm } from './Adequacy'

/**
 * 지금 미분양(호)이 이 지역의 자기 평균에서 표준편차 몇 배인가(z). 카드 색이 된다.
 *
 * 탭 공통의 자(`heat.js` 의 `histZ`)다. 예전에는 '역대 최저~최고 사이', 그다음 백분위로
 * 칠했다 — 자가 탭마다 다르면 같은 경기 미분양이 두 숫자로 나온다. 표의 '최고 대비' 는
 * 최근 ÷ 최고라 0 이 '미분양 0호' 인 다른 값이다.
 */
export function unsoldPos(u) {
  const vs = (u.series || []).map((d) => d.value)
  return vs.length ? histZ(vs, u.latest.value) : null
}

export function unsoldSub(u) {
  const y = u.yoy == null ? '' : ` · 전년비 ${u.yoy > 0 ? '+' : ''}${u.yoy}%`
  const pos = unsoldPos(u)
  return (
    <>
      {fmtYm(u.latest.ym)} {fmt(u.latest.value)}호{y}
      {pos != null && (
        <> · <span className="heat-pos">{zText(pos)}</span></>
      )}
    </>
  )
}

/** 한 지역의 미분양 추이. 최고점을 같이 찍어 지금이 어느 수준인지 보이게 한다. */
export function UnsoldLine({ u }) {
  const [ref, width] = useMeasure()
  const s = u.series
  if (!s.length) return <p className="empty">값이 없습니다</p>
  const H = 110
  const W = Math.max(width, 240)
  const hi = Math.max(...s.map((d) => d.value)) * 1.08 || 1
  const x = (i) => (i / Math.max(s.length - 1, 1)) * W
  const y = (v) => H - (v / hi) * (H - 10) - 4
  const d = s.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ')
  const pi = s.findIndex((p) => p.ym === u.peak.ym)
  return (
    <div ref={ref}>
      <svg width="100%" height={H} viewBox={`0 0 ${W} ${H}`} role="img"
           aria-label={`${u.region} 미분양 추이`}>
        <path d={`${d} L${x(s.length - 1)},${H} L0,${H} Z`} fill="var(--series-1)" opacity="0.1" />
        <path d={d} fill="none" stroke="var(--series-1)" strokeWidth="1.8" />
        {pi >= 0 && <circle cx={x(pi)} cy={y(u.peak.value)} r="3" fill="var(--text-primary)" />}
        <circle cx={x(s.length - 1)} cy={y(s[s.length - 1].value)} r="3" fill="var(--series-1)" />
      </svg>
      <div className="muted small">
        최고 {fmtYm(u.peak.ym)} {fmt(u.peak.value)}호
      </div>
    </div>
  )
}
