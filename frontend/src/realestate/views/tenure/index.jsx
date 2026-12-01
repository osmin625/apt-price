import { useEffect, useState } from 'react'

import { api } from '../../../api'
import Hint from '../../../shared/Hint'
import Card from '../../../shared/Card'
import ErrorState from '../../../shared/ErrorState'
import useApi from '../../../shared/useApi'
import { BuyVsJeonse, Cost, EmpBar, PriceBar, scaleRows } from './Cost'
import { Order } from './Order'
import { Prices } from './Prices'
import { RentTilt } from './Tilt'

/**
 * 매매 · 전세 · 월세 — 같은 집을 세 방법으로 살 때 매달 얼마가 드는지, 금리가 오를 때 세 가격이
 * 어떤 순서로 움직였는지(2026-10-19 요청).
 *
 * 보려는 연쇄: 금리 인상 → 매매·전세 이자가 무거워져 그쪽 수요가 빠짐 → 월세로 몰려 월세·전환율
 * 상승 → 월세 지출이 이자와 맞붙으면 매매·전세로 돌아감. 그림 넷이 한 단계씩 맡는다 — 비용(①),
 * 금리와 세 가격의 1년 변화(②), 월세 쏠림(③), 인상 시작 달 기준의 순서(④).
 *
 * ## 계산은 화면이 한다
 *
 * 월 비용은 대출 비율에 따라 달라진다. 비율마다 응답을 내보내면 정적 사이트 파일이 비율 수만큼
 * 늘어나므로, 백엔드는 재료(가격·전환율·금리)만 보내고 곱셈은 여기서 한다(`realestate/services/tenure.py`).
 *
 * ## 증명이 아니라 지켜보기
 *
 * 월세 통계가 2015년부터라 큰 인상기는 한 번뿐이고 그 뒤 인하와 겹친다. 그림이 연쇄와 맞아도
 * 다른 까닭(대출 규제·전세 사기·입주 물량)이 같이 움직였을 수 있다 — 호버에 적는다.
 */
export default function TenureView() {
  const { data, error, retry } = useApi(() => api.tenureOverview())
  const [ltv, setLtv] = useState(null)
  const [emp, setEmp] = useState(false)
  const [tax, setTax] = useState(null)
  const [price, setPrice] = useState(null)

  // 대출 비율·세율의 처음 값은 응답이 정한다. 사용자가 바꾼 뒤에는 다시 받아도 덮지 않는다.
  useEffect(() => {
    if (!data || ltv != null) return
    setLtv(data.ltv)
    setTax(data.employee?.tax?.[0] ?? 0)
  }, [data])

  if (error) {
    return (
      <Card title="매매·전세·월세">
        <ErrorState error={error} onRetry={retry} />
      </Card>
    )
  }
  if (data && !data.available) {
    return (
      <Card title="매매·전세·월세">
        <p className="empty">{data.note}</p>
      </Card>
    )
  }
  if (!data || !ltv) {
    return (
      <Card title="매매·전세·월세">
        <p className="empty">불러오는 중…</p>
      </Card>
    )
  }

  const bands = data.hikes.map((h) => ({ from: h.from, to: h.to }))
  const region = (
    <Hint
      notes={[
        `${data.region} 평균입니다 — 모든 달에 값이 있는 구만 씁니다: ${data.used.join(', ')}.`,
        data.dropped.length
          ? `빠진 구: ${data.dropped.map((d) => d.name).join(', ')} — ${data.dropped[0].why}. 섞으면 구성이 바뀌는 달에 평균이 튑니다.`
          : null,
        '옅은 띠는 기준금리 인상기입니다(첫 인상~마지막 인상, 1년 안에 이어진 인상은 한 번으로 묶음).',
      ]}
    />
  )

  // 임직원 보기는 네 그림이 같이 쓴다 — 켜면 매매에 사내대출 선이 더해진다.
  // baseNow — 사내 금리를 기준금리에 잇는 기준점(마지막 달 기준금리).
  const baseNow = [...data.rows].reverse().find((r) => r.base != null)?.base ?? null
  const E = emp && data.employee ? { ...data.employee, taxRate: tax, baseNow } : null
  // 고른 매물 가격으로 늘이거나 줄인 행 — 월 비용(①)과 그 증가율(④)이 쓴다.
  const priced = price ? { ...data, rows: scaleRows(data.rows, price) } : data
  return (
    <>
      <div className="tn-emp">
        <PriceBar avg={data.rows[data.rows.length - 1].sale} price={price} setPrice={setPrice} />
        {data.employee && <EmpBar E={data.employee} emp={emp} setEmp={setEmp} tax={tax} setTax={setTax} />}
      </div>
      <Cost data={priced} ltv={ltv} setLtv={setLtv} bands={bands} region={region} E={E} picked={!!price} />
      <BuyVsJeonse data={priced} ltv={ltv} bands={bands} region={region} E={E} />
      <Prices data={data} bands={bands} region={region} E={E} />
      <RentTilt data={data} bands={bands} region={region} E={E} />
      {data.events.length > 0 && <Order data={priced} region={region} E={E} ltv={ltv} />}
    </>
  )
}
