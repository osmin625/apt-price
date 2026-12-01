import { fmt } from '../../../shared/Charts'
import Hint from '../../../shared/Hint'
import { heatVars, zText } from '../../../shared/heat'
import { ymText } from './common'

/**
 * 요인 하나 — **콤팩트 카드.** 이름 · 값 · 평균에서 몇 배 · '그때는'. 변환 방식·지역·추정 여부는
 * 호버로. 예전에는 카드마다 미니 차트가 있었고 공급·시군구 가격에 집이 있는 요인은 따로 한 줄로
 * 빠져 있었다 — 그림이 없으니 그 구분도 필요 없다(데이터 하나에 **그림** 카드 하나).
 */
export function FactorTile({ f }) {
  return (
    <div className="stat-tile" style={heatVars(f.z)}>
      <div className="stat-tile-head">
        <strong>{f.label}</strong>
        <Hint
          notes={[
            `${f.transform_label} · ${f.region}`,
            zText(f.z),
            f.caveat,
          ]}
          tone={f.caveat ? 'warn' : 'info'}
        />
      </div>
      <div className="stat-tile-val">
        <b>{fmt(f.latest.value, f.unit === '호' ? 0 : f.unit === '%p' ? 2 : 1)}{f.unit}</b>
        <span className="heat-pos">{f.z > 0 ? '+' : ''}{fmt(f.z, 1)}배</span>
      </div>
      <div className="muted small">{ymText(f.latest.ym)} · {f.region}</div>
      <ThenLine t={f.then} />
    </div>
  )
}

const sgn = (v) => (v > 0 ? '+' : '')
const pctText = (v, d = 1) => (v == null ? '—' : `${sgn(v)}${fmt(v, d)}%`)
const periodText = (e) => (e.from === e.to ? ymText(e.from) : `${ymText(e.from)}~${ymText(e.to)}`)
// 시기가 이만큼 이하면 '사례 적음' 을 붙인다. 한두 번 있었던 일은 경향이 아니라 일화다.
const FEW = 2

/**
 * 요인 카드의 '그때는' 한 줄 — 지금과 비슷한 자리였던 **시기** 수, 그 뒤 1년 오른 시기 수, 기저율.
 * 시기마다 무엇이었는지는 호버로. 숫자는 응답(`factor_then`)이 센다.
 */
function ThenLine({ t }) {
  if (!t) return null
  const { episodes, up } = t.summary
  const base = t.base
  if (!episodes) {
    return <span className="rg-then">그때 없음 · 기저 {base.up_pct ?? '—'}%</span>
  }
  return (
    <span className="rg-then">
      그때 {episodes}번 · 1년 뒤 오름 {up}/{episodes}
      {episodes <= FEW && <span data-tone="warn"> · 적음</span>}
      {' '}· 기저 {base.up_pct}%
      <Hint
        notes={[
          ...t.episodes.map((e) => `${periodText(e)} (${e.months}개월) — 그 뒤 1년 ${pctText(e.fwd['12'])}`),
          `기저: ${ymText(base.from)}~${ymText(base.to)} 아무 달이나 골랐을 때 그 뒤 1년이 오른 비율 ${base.up_pct}% · 중위 ${pctText(base.median)}`,
        ]}
      />
    </span>
  )
}
