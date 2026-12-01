import { fmt } from '../../../shared/Charts'
import Hint from '../../../shared/Hint'
import QuadrantScatter from '../../components/QuadrantScatter'

export function GapChart({ ins, compact }) {
  return (
    <QuadrantScatter
      items={ins.model_gap.items}
      x={(d) => d.rank_reb}
      y={(d) => d.rank_coef}
      xLabel={ins.model_gap.x_label}
      yLabel={ins.model_gap.y_label}
      xOrigin={null}
      yOrigin={null}
      invertX
      invertY
      diagonal
      xDecimals={0}
      yDecimals={0}
      compact={compact}
      height={compact ? 150 : 340}
      tip={(d) => (
        <>
          <div className="t-title">{d.name}</div>
          <div className="t-row">
            부동산원 {d.rank_reb}위 · 평당 {fmt(d.reb, 0)}만원
          </div>
          <div className="t-row">
            모델 {d.rank_coef}위 · 구 계수 {d.coef_pct > 0 ? '+' : ''}
            {fmt(d.coef_pct, 1)}%{d.is_base ? ' (기준구)' : ''}
          </div>
          <div className="t-row">
            순위 차 {d.rank_gap > 0 ? '+' : ''}
            {d.rank_gap}
          </div>
        </>
      )}
    />
  )
}

export function GapTable({ gap }) {
  const top = [...gap.items]
    .sort((a, b) => Math.abs(b.rank_gap) - Math.abs(a.rank_gap))
    .slice(0, 5)
  return (
    <>
      <div className="table-wrap" style={{ marginTop: 10 }}>
        <table>
          <thead>
            <tr>
              <th>시군구</th>
              <th className="num">부동산원</th>
              <th className="num">모델</th>
              <th className="num">순위 차</th>
            </tr>
          </thead>
          <tbody>
            {top.map((d) => (
              <tr key={d.sgg_cd}>
                <td>{d.name}</td>
                <td className="num">
                  {d.rank_reb}위 <span className="muted small">{fmt(d.reb, 0)}만원/평</span>
                </td>
                <td className="num">
                  {d.rank_coef}위{' '}
                  <span className="muted small">
                    {d.coef_pct > 0 ? '+' : ''}
                    {fmt(d.coef_pct, 1)}%
                  </span>
                </td>
                <td className={`num ${d.rank_gap > 0 ? 'tone-pos' : d.rank_gap < 0 ? 'tone-neg' : ''}`}>
                  {d.rank_gap > 0 ? '+' : ''}
                  {d.rank_gap}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small" style={{ marginTop: 6 }}><Hint pill wide label="설명">
        가장 많이 벌어진 다섯 곳입니다. 어느 쪽이 맞는지는 이 표가 말해 주지 않습니다 —
        그 지역의 평형·연식 구성이 특이해 단순 평균이 끌려갔거나, 모델이 뭔가를
        놓쳤거나입니다. <b>어디를 들여다볼지</b>만 알려 줍니다.
      </Hint></p>
    </>
  )
}
