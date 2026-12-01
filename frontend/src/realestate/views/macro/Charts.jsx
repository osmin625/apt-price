import { fmt } from '../../../shared/Charts'
import MacroBars from '../../components/MacroBars'
import { heatColor, zText } from '../../../shared/heat'
import QuadrantScatter from '../../components/QuadrantScatter'

/* 안내 문구에 넣는 예시는 **응답에서 그 자리에서 뽑는다.** 예전에는 '과천 월 33건,
   동탄 월 1,137건' · '영통구 +25%' 를 문구에 적어 두었는데, 데이터가 바뀌면 문구만
   그날에 멈춘다. 숫자가 예시로 꼭 필요한 곳만 이렇게 계산하고, 나머지는 숫자 없이
   읽는 법만 적는다. */
export function depthSpan(depth) {
  const xs = (depth?.items || []).filter((d) => d.per_month > 0)
  if (xs.length < 2) return ''
  const lo = xs.reduce((a, b) => (b.per_month < a.per_month ? b : a))
  const hi = xs.reduce((a, b) => (b.per_month > a.per_month ? b : a))
  const k = Math.round(hi.per_month / lo.per_month)
  // 지역 이름 뒤에 조사를 붙이지 않는다 — 받침이 이름마다 달라 '과천시은' 이 된다.
  return `지금 거래가 가장 적은 곳은 ${lo.name}(월 ${fmt(lo.per_month, 0)}건), 가장 많은 곳은 ${hi.name}(월 ${fmt(hi.per_month, 0)}건)으로 ${k}배 차이라 `
}

export function spreadEdge(spread, which) {
  const xs = spread?.items || []
  if (!xs.length) return ''
  const pick = xs.reduce((a, b) =>
    which === 'max' ? (b.spread_pct > a.spread_pct ? b : a) : (b.spread_pct < a.spread_pct ? b : a),
  )
  if (which === 'max' ? pick.spread_pct <= 0 : pick.spread_pct >= 0) return ''
  return ` 지금 가장 ${which === 'max' ? '높은' : '낮은'} 곳: ${pick.name}(${pick.spread_pct > 0 ? '+' : ''}${fmt(pick.spread_pct, 1)}%).`
}

/* ── 카드 ──────────────────────────────────────────────────────────────
   시장 분석의 요인 카드와 같은 규격(.mini-card)을 쓴다. 매크로 탭이 처음에는 전부
   전폭이라 그림 하나 보려고 한참 스크롤해야 했다.

   카드 안에는 **모양만** 둔다. 300px 폭에 이름표 17개를 적으면 읽을 수가 없고,
   읽히지도 않는 글자를 그려 놓는 것은 자리만 먹는다. 자세한 것은 눌러서 띄운다. */
export function CycleChart({ ins, compact }) {
  return (
    <QuadrantScatter
      items={ins.cycle.items}
      color={(d) => heatColor(d.hist_z)}
      x={(d) => d.from_peak}
      y={(d) => d.m3}
      xLabel={ins.cycle.x_label}
      yLabel={ins.cycle.y_label}
      quadrants={['신고가 경신 중', '바닥에서 반등', '전고점 아래 · 정체/하락', '고점 부근에서 꺾임']}
      xDecimals={0}
      compact={compact}
      height={compact ? 150 : 340}
      tip={(d) => (
        <>
          <div className="t-title">{d.name}</div>
          <div className="t-row">
            전고점({d.peak_ym}) 대비 {d.from_peak > 0 ? '+' : ''}
            {fmt(d.from_peak, 1)}%
          </div>
          <div className="t-row">
            저점({d.trough_ym})에서 +{fmt(d.from_trough, 1)}%
          </div>
          <div className="t-row">
            3개월 {d.m3 > 0 ? '+' : ''}
            {fmt(d.m3, 2)}% · 12개월 {d.m12 > 0 ? '+' : ''}
            {fmt(d.m12, 2)}%
          </div>
          {d.hist_z != null && (
            <div className="t-row">{zText(d.hist_z)}</div>
          )}
          {d.accel != null && (
            <div className="t-row">
              직전 3개월 대비 {d.accel > 0 ? '가속' : '감속'} {fmt(Math.abs(d.accel), 2)}%p
            </div>
          )}
          {/* 이 점의 무게. 월 33건에서 나온 -5% 와 월 1,137건에서 나온 -5% 는 다르다. */}
          {d.vol_pm != null && (
            <div className="t-row">이 구의 거래 월평균 {fmt(d.vol_pm, 0)}건</div>
          )}
        </>
      )}
    />
  )
}

export function RallyChart({ ins, compact }) {
  return (
    <QuadrantScatter
      items={ins.rally.items}
      x={(d) => d.sale_12m}
      y={(d) => d.ratio_12m}
      xLabel={ins.rally.x_label}
      yLabel={ins.rally.y_label}
      quadrants={['오르고 전세도 붙음', '안 올랐는데 전세는 붙음', '안 오르고 전세도 빠짐', '매매만 간 상승']}
      xDecimals={0}
      compact={compact}
      height={compact ? 150 : 340}
      tip={(d) => (
        <>
          <div className="t-title">{d.name}</div>
          <div className="t-row">
            12개월 매매 {d.sale_12m > 0 ? '+' : ''}
            {fmt(d.sale_12m, 1)}%
          </div>
          <div className="t-row">
            전세가율 {fmt(d.ratio_now, 1)}% ({d.ratio_12m > 0 ? '+' : ''}
            {fmt(d.ratio_12m, 1)}%p)
          </div>
        </>
      )}
    />
  )
}

export function VolumeChart({ ins, compact }) {
  return (
    <QuadrantScatter
      items={ins.volume.items}
      x={(d) => d.sale_12m}
      y={(d) => d.vol_pct}
      xLabel={ins.volume.x_label}
      yLabel={ins.volume.y_label}
      quadrants={[
        '거래가 받쳐 준 상승',
        '거래는 되는데 안 오름',
        '거래도 가격도 조용함',
        '거래 없이 오른 상승',
      ]}
      xDecimals={0}
      yDecimals={0}
      compact={compact}
      height={compact ? 150 : 340}
      tip={(d) => (
        <>
          <div className="t-title">{d.name}</div>
          <div className="t-row">
            12개월 매매 {d.sale_12m > 0 ? '+' : ''}
            {fmt(d.sale_12m, 1)}%
          </div>
          <div className="t-row">
            거래 {fmt(d.vol_12m, 0)}건 · 5년 평균 {fmt(d.vol_base, 0)}건 대비{' '}
            {d.vol_pct > 0 ? '+' : ''}
            {fmt(d.vol_pct, 0)}%
          </div>
          <div className="t-row">월평균 {fmt(d.vol_pm, 0)}건 · 최신 {d.latest_ym}</div>
        </>
      )}
    />
  )
}

/* 카드 축소판. 이름표가 없으면 '어디가 얇은가' 는 못 읽지만 **분포의 모양**은
   읽힌다 — 맨 아래 한두 개가 유독 짧은 것이 과천이고, 그게 이 카드의 요점이다. */
export function DepthBars({ ins, compact }) {
  return (
    <MacroBars
      items={ins.depth.items}
      value={(d) => d.per_month}
      decimals={0}
      suffix="건"
      mark={(d) => d.thin}
      markLabel="얇다"
      compact={compact}
    />
  )
}

export function SpreadBars({ ins, compact }) {
  return (
    <MacroBars
      items={ins.spread.items}
      value={(d) => d.spread_pct}
      diverging
      suffix="%"
      compact={compact}
    />
  )
}
