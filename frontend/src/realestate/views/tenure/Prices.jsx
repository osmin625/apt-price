import { useMemo } from 'react'

import Hint from '../../../shared/Hint'
import TimeLines from '../../../shared/TimeLines'
import ChartLink from '../../../shared/ChartLink'
import { EMP_DASH, empRate } from './Cost'
import { C } from './common'

/** ② 금리와 세 가격 — 지수 1년 변화(왼쪽)와 금리(오른쪽). */
export function Prices({ data, bands, region, E }) {
  const series = useMemo(() => {
    const y = (k) => data.yoy[k].map((p) => ({ ym: p.ym, value: p.v }))
    const r = (k) => data.rates[k].map((p) => ({ ym: p.ym, value: p.v }))
    return [
      { key: 'sale', label: '매매지수', color: C.sale, width: 2.4, points: y('sale_index') },
      { key: 'jeonse', label: '전세지수', color: C.jeonse, points: y('jeonse_index') },
      { key: 'rent', label: '월세지수', color: C.rent, points: y('rent_index') },
      { key: 'base', label: '기준금리', color: C.rate, axis: 'right', dash: true, points: r('base_rate') },
      { key: 'mort', label: '주택담보대출 금리', color: C.rate, axis: 'right', dash: '1 3', points: r('mortgage_rate') },
      ...(E ? [{ key: 'emp', label: `사내대출 실효 금리(매매·전세 · ${E.label})`, color: C.sale, axis: 'right', dash: EMP_DASH,
                 width: 2, points: data.rows.map((r) => ({ ym: r.ym, value: empRate(E, E.taxRate, r) })) }]
         : []),
    ]
  }, [data, E])
  const months = data.yoy.rent_index.map((p) => p.ym)
  return (
    <section className="card">
      <h2>
        금리와 세 가격
        <Hint
          wide
          notes={[
            '왼쪽 축은 매매·전세·월세 가격지수의 1년 변화율(%), 오른쪽 축은 금리(연%)입니다.',
            '연쇄대로라면 인상기(띠)에 매매·전세 선은 내려가고 월세 선은 버티거나 오릅니다.',
            '같이 움직였다고 원인은 아닙니다 — 같은 시기 대출 규제·입주 물량·전세 사기 같은 일도 겹쳤습니다.',
            E ? `사내대출 실효 금리(점선)는 본인 부담이 지금 기준금리와의 차이를 유지하며 기준금리와 같은 폭으로 움직인다고 본 가정입니다(0% 아래로는 안 감). 시중 주담대와의 간격이 곧 사내대출의 이점입니다.` : null,
          ]}
        />
        {region}
        <ChartLink id="rates" />
      </h2>
      <TimeLines series={series} unit="%" decimals={1} zero rightUnit="%" rightDecimals={1}
                 months={months} bands={bands} height={300}
                 ariaLabel="매매·전세·월세 지수 1년 변화와 금리" />
    </section>
  )
}
