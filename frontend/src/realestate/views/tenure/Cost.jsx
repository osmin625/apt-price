import { useMemo, useState } from 'react'

import { fmt } from '../../../shared/Charts'
import Hint from '../../../shared/Hint'
import TimeLines from '../../../shared/TimeLines'
import ChartLink from '../../../shared/ChartLink'
import { TiltRow } from './Tilt'
import { C, ymText } from './common'

/**
 * 삼성전자 임직원 — 사내 주거지원 대출(`tenure.EMPLOYEE_LOAN`)로 매매·전세를 견준다(2026-10-22 요청).
 *
 * 실효 금리 = 본인 부담 + 회사 지원 × 세율(회사 지원분이 근로소득으로 과세된다). 대출 중 가격의
 * `ltv`·`cap` 까지가 사내대출이고 넘는 몫은 시중 금리(매매는 주담대, 전세는 전세대출)다. 월세는 그대로다.
 * 사내 금리 이력이 없어 임직원 선은 가정이고 점선으로 둔다.
 *
 * ## 사내 금리는 기준금리를 따라 움직인다고 본다(2026-10-22 요청)
 *
 * 처음에는 지금 조건(본인 부담 1.5%)을 모든 달에 그었다. 그러면 금리 인상기에도 사내 금리가 그대로라
 * '인상이 임직원에게 안 닿는다' 가 가정에서 바로 나온다. 요청대로 본인 부담이 **마지막 달 기준금리와의
 * 차이를 유지한 채 같은 폭으로** 움직인다고 본다 — 본인 부담(t) = 지금 본인 부담 + 기준금리(t) − 지금 기준금리.
 * 회사 지원분(과세되는 몫)은 그대로 둔다. 기준금리가 지금보다 크게 낮던 달(2020~21 의 0.5% 등)은 이 식이
 * 0 아래로 가므로 **0% 에서 멈춘다** — 금리가 음수일 수는 없다.
 */
const empOwn = (E, r) => (r && r.base != null && E.baseNow != null
  ? Math.max(0, E.rate + r.base - E.baseNow) : E.rate)
export const empRate = (E, tax, r) => empOwn(E, r) + E.support * tax
// kind: 'buy'(매매가·주담대) | 'jeonse'(전세가·전세대출)
export function empCost(r, kind, ltvShare, E, tax) {
  const price = kind === 'buy' ? r.sale : r.jeonse
  const market = kind === 'buy' ? r.mortgage : r.jeonse_loan
  const lim = E[kind]
  const loan = ltvShare * price
  const inHouse = Math.min(loan, lim.ltv * price, lim.cap)
  return (inHouse * empRate(E, tax, r) + (loan - inHouse) * market + (price - loan) * r.deposit) / 1200
}
export const genCost = (r, kind, ltvShare) => (kind === 'buy'
  ? r.sale * (ltvShare * r.mortgage + (1 - ltvShare) * r.deposit)
  : r.jeonse * (ltvShare * r.jeonse_loan + (1 - ltvShare) * r.deposit)) / 1200
export const EMP_DASH = '6 3'

/**
 * 매물 가격 — 구 평균 대신 고른 값의 집으로 본다(2026-10-22 요청). 고른 값을 마지막 달 매매가로 놓고
 * 모든 달의 매매가·전세가를 같은 비율로 늘이거나 줄인다 — 지수 흐름과 평균 전세가율은 그대로다.
 * 금리끼리 견주는 그림(②·③)은 집값과 무관하고, 바뀌는 것은 월 비용(①)과 그 증가율(④)이다. 비용이 집값에
 * 비례하지 않게 되는 것은 사내대출 상한(5억·3억) 때문이다 — 비싼 집일수록 상한을 넘는 몫이 시중 금리다.
 */
export function scaleRows(rows, price) {
  if (!price) return rows
  const k = price / rows[rows.length - 1].sale
  return rows.map((r) => ({ ...r, sale: r.sale * k, jeonse: r.jeonse * k }))
}

export function PriceBar({ avg, price, setPrice }) {
  const [text, setText] = useState(price ? String(price / 10000) : '')
  const apply = (v) => {
    setText(v)
    const n = Number(v)
    setPrice(v.trim() && n > 0 ? Math.round(n * 10000) : null)
  }
  return (
    <label>
      매물 매매가
      <input className="tn-price" type="number" min="0.5" max="50" step="0.1" inputMode="decimal"
             placeholder={fmt(avg / 10000, 2)} value={text} onChange={(e) => apply(e.target.value)} />
      억 원
      {price
        ? <button type="button" className="link-btn" onClick={() => apply('')}>평균으로</button>
        : <span className="muted small">(비우면 구 평균)</span>}
    </label>
  )
}

export function EmpBar({ E, emp, setEmp, tax, setTax }) {
  return (
    <>
      <label>
        <input type="checkbox" checked={emp} onChange={(e) => setEmp(e.target.checked)} />
        {E.label} — {E.loan} 기준으로도 보기
      </label>
      {emp && (
        <>
          <label>
            회사 지원 이자 과세
            <select value={tax} onChange={(e) => setTax(Number(e.target.value))}>
              {E.tax.map((t) => <option key={t} value={t}>{fmt(t * 100, 1)}%</option>)}
            </select>
          </label>
          <span className="muted small">지금 실효 금리 {fmt(empRate(E, tax), 2)}%</span>
          <Hint
            wide
            notes={[
              `${E.loan}: 매매는 매매가의 ${Math.round(E.buy.ltv * 100)}%·${fmt(E.buy.cap / 10000)}억 원까지, 전세는 보증금의 ${Math.round(E.jeonse.ltv * 100)}%·${fmt(E.jeonse.cap / 10000)}억 원까지. 본인 부담 연 ${E.rate}% · 회사 지원 연 ${E.support}%(근로소득으로 과세 — 소득세 구간 + 지방소득세 10%). 실효 금리 = ${E.rate} + ${E.support} × 세율.`,
              '바뀌는 것은 매매와 전세입니다. 월세에는 사내 지원이 없어 그대로입니다. 대상은 무주택 임직원입니다.',
              '전세에서 회사가 내는 보증보험료도 소득으로 잡히지만 금액을 알 수 없어 세지 않았습니다.',
              '사내 금리 이력이 없어, 본인 부담 금리가 지금 기준금리와의 차이를 유지한 채 기준금리와 같은 폭으로 움직였다고 가정합니다. 0% 아래로는 내려가지 않게 했습니다(기준금리가 크게 낮던 달). 그래서 임직원 선은 점선입니다.',
              '거치·상환 방식은 세지 않습니다. 이 탭은 이자만 견줍니다.',
            ]}
          />
        </>
      )}
    </>
  )
}

/** ① 같은 집 월 주거비 — 매매·전세는 이자(대출 + 자기 돈의 예금 이자), 월세는 전세가 × 전환율. */
export function Cost({ data, ltv, setLtv, bands, region, E, picked }) {
  const series = useMemo(() => {
    const pts = (f) => data.rows.map((r) => ({ ym: r.ym, value: Math.round(f(r)) }))
    const emp = E ? [
      { key: 'saleEmp', label: `매매 · ${E.label}`, color: C.sale, dash: EMP_DASH, width: 2,
        points: pts((r) => empCost(r, 'buy', ltv.buy, E, E.taxRate)) },
      { key: 'jeonseEmp', label: `전세 · ${E.label}`, color: C.jeonse, dash: EMP_DASH, width: 2,
        points: pts((r) => empCost(r, 'jeonse', ltv.jeonse, E, E.taxRate)) },
    ] : []
    return [
      ...emp,
      { key: 'sale', label: '매매', color: C.sale, width: 2.4,
        points: pts((r) => (r.sale * (ltv.buy * r.mortgage + (1 - ltv.buy) * r.deposit)) / 1200) },
      { key: 'jeonse', label: '전세', color: C.jeonse,
        points: pts((r) => (r.jeonse * (ltv.jeonse * r.jeonse_loan + (1 - ltv.jeonse) * r.deposit)) / 1200) },
      { key: 'rent', label: '월세', color: C.rent,
        points: pts((r) => (r.jeonse * r.conv) / 1200) },
    ]
  }, [data, ltv, E])
  const last = data.rows[data.rows.length - 1]
  const now = Object.fromEntries(series.map((s) => [s.key, s.points[s.points.length - 1].value]))
  const cheapest = series.reduce((a, s) => (now[s.key] < now[a.key] ? s : a))

  return (
    <section className="card">
      <h2>
        같은 집, 매달 드는 돈
        <Hint
          wide
          notes={[
            '같은 집을 세 방법으로 살 때의 한 달 비용(만원)입니다.',
            '매매 = 매매가 × (대출 비율 × 주택담보대출 금리 + 나머지 × 정기예금 금리) ÷ 12. 전세 = 전세가 × (대출 비율 × 전세자금대출 금리 + 나머지 × 정기예금 금리) ÷ 12. 대출 아닌 몫은 그 돈을 예금에 넣었으면 받았을 이자로 셉니다.',
            '월세 = 전세가 × 전월세 전환율 ÷ 12 — 같은 집의 전세 보증금을 전부 월세로 바꾼 값입니다. 실제 평균 월세는 소형 위주라 집 크기가 달라 쓰지 않습니다.',
            '세지 않는 것: 집값이 오르내려 생기는 차익·손실, 취득세·보유세, 관리비, 원금 상환. 이자만 견주는 계산입니다.',
            picked ? '매물 매매가를 고르면 그 값을 지금 매매가로 놓고, 과거 매매가·전세가를 구 평균과 같은 비율로 늘이거나 줄입니다 — 지수 흐름과 평균 전세가율은 그대로입니다.' : null,
            '금리는 한국은행 예금은행 신규취급액 기준(전국), 가격·전세가율·전환율은 한국부동산원입니다.',
            E ? `매매·전세 · ${E.label}(점선) = 대출 중 사내 한도(매매가 ${Math.round(E.buy.ltv * 100)}%·${fmt(E.buy.cap / 10000)}억, 보증금 ${Math.round(E.jeonse.ltv * 100)}%·${fmt(E.jeonse.cap / 10000)}억)까지 사내대출 실효 금리(지금 ${fmt(empRate(E, E.taxRate), 2)}%, 기준금리를 따라 움직인다고 가정), 넘는 몫은 시중 주담대·전세대출 금리, 나머지는 예금 이자로 셉니다.` : null,
          ]}
        />
        {region}
        <ChartLink id="cost" />
      </h2>
      <div className="tn-ctrl">
        <label>
          매매 대출 비율 <b>{Math.round(ltv.buy * 100)}%</b>
          <input type="range" min="0" max="0.8" step="0.1" value={ltv.buy}
                 onChange={(e) => setLtv({ ...ltv, buy: Number(e.target.value) })} />
        </label>
        <label>
          전세 대출 비율 <b>{Math.round(ltv.jeonse * 100)}%</b>
          <input type="range" min="0" max="0.9" step="0.1" value={ltv.jeonse}
                 onChange={(e) => setLtv({ ...ltv, jeonse: Number(e.target.value) })} />
        </label>
      </div>
      <div className="tn-now">
        {series.map((s) => (
          <span key={s.key} className={s.key === cheapest.key ? 'is-min' : ''}>
            <span className={`swatch${s.dash ? ' is-dash' : ''}`} style={s.dash ? { color: s.color } : { background: s.color }} />
            {s.label} <b>{fmt(now[s.key])}</b>만원
          </span>
        ))}
        <span className="muted small">
          {ymText(last.ym)} · {picked ? '고른 집' : '같은 집(구 평균)'} 매매가 {fmt(last.sale)} · 전세가 {fmt(last.jeonse)}만원
        </span>
      </div>
      <TimeLines series={series} unit="만원" bands={bands} height={300}
                 ariaLabel="매매·전세·월세의 같은 집 월 비용 추이" />
    </section>
  )
}

/**
 * 매매 vs 전세 — 같은 집의 월 비용 차이(전세 − 매매, 만원). 2026-10-22 요청(임직원 매매 vs 임직원 전세).
 *
 * 금리끼리 견주면(③) 사내 금리가 매매·전세 같아 차이가 0 이다. 둘을 가르는 것은 **금액** — 매매가가
 * 전세가보다 크고, 사내 한도(매매 70%·5억, 전세 80%·3억)와 시중 금리(주담대·전세대출)가 다르다. 그래서
 * 맨 위 그림의 두 선을 빼서 한 줄로 둔다. 0 위면 매매가 덜 들고(파랑), 아래면 전세가 덜 든다(청록).
 * 일반(시중 대출) 줄을 늘 두고, 임직원을 켜면 그 아래 한 줄을 더한다. 대출 비율·매물 가격은 맨 위 그림과 같다.
 */
export function BuyVsJeonse({ data, ltv, bands, region, E }) {
  const [hover, setHover] = useState(null)
  const months = data.rows.map((r) => r.ym)
  const rows = useMemo(() => {
    const up = { k: 'sale', label: '매매 유리' }
    const down = { k: 'jeonse', label: '전세 유리' }
    const out = [{ key: 'bvj-gen', who: '일반', title: '매매 vs 전세', sub: '전세 월 비용 − 매매 월 비용', unit: '만원',
                   up, down, vals: data.rows.map((r) => genCost(r, 'jeonse', ltv.jeonse) - genCost(r, 'buy', ltv.buy)) }]
    if (E) {
      out.push({ key: 'bvj-emp', who: E.label, title: '매매 vs 전세', sub: '사내대출 기준', unit: '만원', up, down,
                 vals: data.rows.map((r) => empCost(r, 'jeonse', ltv.jeonse, E, E.taxRate)
                   - empCost(r, 'buy', ltv.buy, E, E.taxRate)) })
    }
    return out
  }, [data, ltv, E])
  const all = rows.flatMap((g) => g.vals)
  const span = Math.max(...all) - Math.min(...all)
  // 0 아래·위를 모두 조금씩 남긴다 — 한쪽만 있던 기간에도 반대편이 있다는 것이 보이게.
  const dom = [Math.min(-span * 0.15, Math.min(...all) - span * 0.06), Math.max(span * 0.15, Math.max(...all) + span * 0.06)]
  const hi = hover == null ? null : hover.i
  return (
    <section className="card">
      <h2>
        매매 vs 전세 — 매달 드는 돈의 차이
        <Hint
          wide
          notes={[
            '같은 집을 사는 것과 전세로 사는 것의 한 달 비용 차이(만원)입니다 — 맨 위 그림의 전세 선에서 매매 선을 뺀 값. 0 위면 매매가 덜 들고, 0 아래면 전세가 덜 듭니다.',
            '대출 비율과 매물 가격은 맨 위 그림과 같습니다. 집값의 오르내림·세금은 세지 않습니다 — 이자만 견줍니다.',
            E ? `${E.label} 줄은 사내대출(매매 ${Math.round(E.buy.ltv * 100)}%·${fmt(E.buy.cap / 10000)}억, 전세 ${Math.round(E.jeonse.ltv * 100)}%·${fmt(E.jeonse.cap / 10000)}억까지)로 센 차이입니다. 사내 금리가 매매·전세 같아도, 한도와 넘는 몫의 시중 금리가 달라 차이가 납니다.` : '탭 맨 위에서 임직원을 켜면 사내대출 기준 줄이 더해집니다.',
          ]}
        />
        {region}
        <ChartLink id="buy-vs-jeonse" />
      </h2>
      <div className="tilt" onMouseLeave={() => setHover(null)}>
        <p className="muted small">{ymText(months[hi ?? months.length - 1])}</p>
        {rows.map((g, gi) => (
          <TiltRow key={g.key} g={g} months={months} dom={dom} bands={bands} hi={hi}
                   last={gi === rows.length - 1} onHover={setHover} />
        ))}
      </div>
    </section>
  )
}
