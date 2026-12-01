import { fmt, useTooltip } from '../../../shared/Charts'
import Hint from '../../../shared/Hint'

export function southSub(d) {
  const done = d.years.filter((y) => y.year < d.partial_from)
  const last = done[done.length - 1]
  if (!last) return `단지 ${fmt(d.coverage.units)}곳`
  const g = last.household_growth
  return (
    `${last.year}년 ${fmt(last.households)}세대 입주`
    + (g != null ? ` · 가구 ${g > 0 ? '+' : ''}${fmt(g)}` : '')
  )
}

/**
 * 연도별 입주 세대수. **최근 두 해는 흐리게** 그린다.
 *
 * 사용승인이 안 난 단지는 K-apt 에 안 들어온다. 그 해 막대가 짧은 것은 공급이
 * 준 것이 아니라 아직 안 들어온 것인데, 똑같이 그리면 '최근 급감' 으로 읽힌다.
 */
export function SouthBars({ d }) {
  const tip = useTooltip()
  const list = d.years
  if (!list.length) return <p className="empty">아직 적재되지 않았습니다</p>
  const max = Math.max(...list.map((y) => y.households)) || 1
  return (
    <div className="pbar">
      {list.slice(-16).map((y) => {
        const partial = d.partial_from && y.year >= d.partial_from
        return (
          <div
            className="pbar-row"
            key={y.year}
            onMouseMove={(e) =>
              tip.show(
                e,
                <>
                  <div className="t-title">{y.year}년</div>
                  <div className="t-row">{fmt(y.households)}세대 · 단지 {y.complexes}곳</div>
                  {partial && <div className="t-row">아직 덜 찬 값입니다</div>}
                </>,
              )
            }
            onMouseLeave={tip.hide}
          >
            <div className="pbar-label">{y.year.slice(2)}</div>
            <div className="pbar-track">
              <div
                className="pbar-fill plain"
                style={{
                  left: 0,
                  width: `${(y.households / max) * 100}%`,
                  opacity: partial ? 0.35 : 1,
                }}
              />
            </div>
          </div>
        )
      })}
      {tip.node}
    </div>
  )
}

export function SouthTable({ d }) {
  const c = d.coverage
  const x = d.cross_check
  return (
    <>
      <p className="sub">{d.note}</p>
      {x && (
        <p className="muted small"><Hint pill wide label="설명">
          <b>다른 자료와 맞춰 봤습니다.</b> {x.from}~{x.to}년 아파트 재고가{' '}
          {fmt(x.housing_stock_delta)}호 늘었고(주택총조사), 같은 기간 입주 물량 합은{' '}
          {fmt(x.kapt_sum)}세대입니다(K-apt). 차이 {x.gap_pct}% — 기관도 방식도 다른 두
          자료라, 남는 차이에는 멸실분과 연말 기준 시차가 들어 있습니다.
        </Hint></p>
      )}
      <p className="muted small"><Hint pill wide label="설명">
        전수 {fmt(c.units)}곳 가운데 세대수가 있는 단지 {fmt(c.with_households)}곳,
        사용승인 연도가 있는 단지 {fmt(c.with_year)}곳입니다. 가구 증가는 시군구 값이
        있는 2021년부터만 냅니다 — 2015~2020 은 공표 자료에 시군구가 비어 있고,
        2021년에 주택수 출처가 바뀌어 그 앞과 이어지지 않습니다.
      </Hint></p>
      <div className="table-wrap">
        <table className="coef">
          <thead>
            <tr>
              <th>연도</th>
              <th className="num">단지</th>
              <th className="num">입주 세대</th>
              <th className="num">가구 증가</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {[...d.years].reverse().map((y) => (
              <tr key={y.year}>
                <td>{y.year}</td>
                <td className="num">{y.complexes}</td>
                <td className="num">{fmt(y.households)}</td>
                <td className="num muted">
                  {y.household_growth == null
                    ? '—'
                    : `${y.household_growth > 0 ? '+' : ''}${fmt(y.household_growth)}`}
                </td>
                <td className="muted">
                  {d.partial_from && y.year >= d.partial_from ? '덜 찬 값' : ''}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
