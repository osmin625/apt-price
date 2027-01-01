import Card from '../../../shared/Card'
import Hint from '../../../shared/Hint'
import { ymText } from './common'

/**
 * 규제지역으로 묶였을 때 거래량이 안 묶인 구와 얼마나 벌어졌나 — 전례이지 효과가 아니다.
 *
 * 벌어진 폭만 크게 적으면 '규제로 거래가 41% 줄었다' 로 읽힌다. 그래서 셋을 ⓘ 에 숨기지 않고 펼쳐 둔다
 * (2027-01-01 에 정했다): 규제가 안 바뀐 달에도 벌어지는 폭, 허가구역까지 걸린 때가 몇 시기뿐인가, 같은 때 나온
 * 대책이 섞여 있다는 것. 집 구하기 탭에서 조건을 호버에만 두었다가 읽는 사람이 틀린 적이 있다.
 *
 * 숫자와 '평소 폭 밖' 은 전부 응답(`precedent.card`)이 센다. 가격은 싣지 않는다 — 까닭은 docs/analysis/precedents.md.
 */
const pct = (v) => `${v > 0 && Math.round(v) ? '+' : ''}${Math.round(v) || 0}%`
const tone = (v) => (Math.round(v) ? (v > 0 ? 'tone-pos' : 'tone-neg') : '')

export function Precedents({ p }) {
  if (!p?.available) {
    return (
      <Card title="규제지역 지정 전후 거래량" linkId="designations">
        <p className="empty">구별 거래량 통계가 아직 없습니다.</p>
      </Card>
    )
  }
  // 자는 왼쪽 끝이 −100%(거래가 사라진 것)다. 오른쪽은 대개 +100% 로 대칭이고, 더 벌어진 값이 있으면 늘린다.
  const top = Math.max(100, ...p.rows.filter((r) => !r.why).flatMap((r) => [r.value, r.usual?.high ?? 0]))
  const at = (v) => `${((v + 100) / (top + 100)) * 100}%`
  return (
    <Card
      title="규제지역 지정 전후 거래량"
      hintWide
      hint={[
        `벌어진 폭 = 묶인 구의 거래량 변화 ÷ 안 묶인 구의 거래량 변화 − 1. 변화는 지정된 달을 뺀 그 뒤 ${p.months}달을 전년 같은 달과 견준 것입니다.`,
        '평소 폭은 같은 두 묶음을 규제가 안 바뀐 달마다 견준 값의 가운데 80%입니다. 그 안이면 규제가 없을 때도 흔한 크기입니다.',
        '묶인 구의 거래가 그만큼 줄었다는 뜻이 아닙니다. 살 사람이 옆 구로 가면 안 묶인 쪽이 늘어서도 벌어집니다.',
        `'지정 전 벌어진 폭' 은 지정 앞 ${p.months}달에 이미 벌어져 있던 폭입니다. 몰리던 곳을 골라 묶으므로, 몰렸던 거래가 되돌아온 몫이 섞일 수 있습니다.`,
        '허가구역은 허가를 받아야 계약할 수 있어 계약이 밀린 몫도 섞입니다. 거래량은 한국부동산원이 신고한 달로 센 것입니다.',
        '12개월 안에 이어진 지정은 한 시기로 셉니다.',
        '가격은 싣지 않습니다. 묶인 곳은 지정 전부터 다르게 움직여, 지정 때문에 달라졌는지 이 자료로 가를 수 없습니다.',
      ]}
      linkId="designations"
    >
      <p className="rg-zn-note">지정만의 영향이 아닙니다 — 같은 때 나온 대출·세금 대책이 섞여 있습니다.</p>
      <p className="rg-zn-note">
        잰 지정 {p.measured}번({p.episodes}시기) 가운데 평소 폭 밖 {p.outside}번
        {p.permit_measured > 0 && (
          <> · 토지거래허가구역까지 걸린 것은 {p.permit_episodes}시기{p.permit_few && <b data-tone="warn"> (사례 적음)</b>}</>
        )}
      </p>
      <div className="legend rg-zn-legend">
        <span className="key"><span className="swatch rg-zn-sw-usual" />평소 폭(규제가 안 바뀐 달)</span>
        <span className="key"><span className="swatch dot rg-zn-sw-dot" />지정 뒤 {p.months}달에 벌어진 폭</span>
        <span>거래량 {ymText(p.last)}까지</span>
      </div>
      <ol className="rg-zn">
        {p.rows.map((r) => <Row key={r.ym} r={r} at={at} months={p.months} />)}
      </ol>
    </Card>
  )
}

function Row({ r, at, months }) {
  const s = r.similar
  // 뺀 구는 호버가 아니라 이름 옆에 적는다 — 두 구가 묶였는데 한 구로만 쟀으면 숫자의 주인이 다르다.
  const counted = r.why ? r.sggs : r.sggs.filter((x) => !r.dropped.includes(x))
  return (
    <li>
      <div className="rg-zn-who">
        <strong>{r.day.replaceAll('-', '.')}</strong>
        {r.permit.length > 0 && (
          <span className="badge">{r.permit.length === r.sggs.length ? '허가구역도' : `허가구역도(${r.permit.join('·')})`}</span>
        )}
        {!r.why && (
          <Hint
            notes={[
              `견준 구: ${r.control.join('·')}`,
              r.dropped.length > 0 && '뺀 구는 자료가 짧거나 그 사이 규제가 또 바뀐 곳입니다.',
              r.usual && `평소 폭은 ${r.usual.months}달로 냈습니다. 창이 겹치지 않게 세면 ${r.usual.apart}번입니다.`,
              s && `지정 전만큼 벌어져 있던 다른 ${s.months}달(${s.episodes}시기)의 그 뒤 ${months}달: 가운데 ${pct(s.median)}, ${pct(s.min)} ~ ${pct(s.max)}`,
            ]}
          />
        )}
        <div className="muted small">
          {counted.join('·')}
          {counted.length < r.sggs.length && ` (뺀 구: ${r.dropped.join('·')})`}
        </div>
      </div>
      {r.why ? (
        <div className="rg-zn-none muted small">견주지 못함 — {r.why}</div>
      ) : (
        <>
          <div className="rg-zn-mid">
            <div className="rg-zn-track" aria-hidden="true">
              {r.usual && (
                <span className="rg-zn-usual" style={{ left: at(r.usual.low), width: `calc(${at(r.usual.high)} - ${at(r.usual.low)})` }} />
              )}
              <span className="rg-zn-zero" style={{ left: at(0) }} />
              <span className={`rg-zn-dot ${r.outside ? 'is-out' : ''}`} style={{ left: at(r.value) }} />
            </div>
            <div className="rg-zn-each muted small">
              <span>묶인 구 {pct(r.treated_change)}</span>
              <span>안 묶인 구 {pct(r.control_change)}</span>
              <span>지정 전 벌어진 폭 {pct(r.before)}</span>
            </div>
          </div>
          <div className="rg-zn-val">
            <span className="muted small">벌어진 폭 </span>
            <b className={tone(r.value)}>{pct(r.value)}</b>
            <div className="muted small">
              {r.usual ? `평소 ${pct(r.usual.low)} ~ ${pct(r.usual.high)}` : '평소 폭을 낼 달이 모자람'}
            </div>
          </div>
        </>
      )}
    </li>
  )
}
