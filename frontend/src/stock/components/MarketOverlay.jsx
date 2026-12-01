import { useMemo, useState } from 'react'

import TimeLines from '../../shared/TimeLines'
import { PartyLegend, at, campFill, cutBands, spans } from '../../shared/party'

/**
 * 경제지표와 S&P 500 — 한 그림에(2026-12-02 요청). 부동산 거시 탭의 '요인과 매매지수 — 한 그림에' 와 같은 꼴이다:
 * 모두 z(자기 평균에서 평소 폭의 몇 배)로 한 축에, S&P 500 은 1년 변화율로 굵게, 바탕은 정권. 계산은
 * backend/app/stock/overlay.py, 정권 표는 politics.py.
 *
 * ## 그룹마다 색 하나
 *
 * 지표 묶음(`indicators.group`)은 다섯인데 그래프 색은 넷이다. 물가와 통화량은 한 색으로 묶는다 — 둘 다 '돈의 값'
 * 이야기라 같은 색이어도 '어느 쪽 이야기인가' 가 헷갈리지 않는다. 금리·통화량의 색은 부동산 거시 탭과 같다.
 *
 * ## 기간
 *
 * 전체(1953~)는 지표 아홉 가운데 셋(금리차 1982~, VIX 1990~, 금융여건지수 1971~)이 중간부터 나타난다. 그래서
 * 처음에는 아홉이 다 있는 1990년부터 보인다. 기간을 바꿔도 z 는 그대로다 — 평균·폭은 늘 1953년부터 잰 것이다.
 *
 * ## 정권 — 바탕은 대통령, 띠 둘은 하원·상원
 *
 * 한국은 국회가 하나라 띠가 하나지만 미국은 두 원의 다수당이 따로 바뀐다. 띠 둘이 바탕과 같은 색이면 대통령
 * 정당이 두 원을 다 가진 때(여대야소), 하나라도 다르면 여소야대(미국 말로 분점 정부)다. 툴팁에 어느 원인지 적는다.
 */
const GROUPS = [
  { id: '금리', match: ['금리'], color: 'var(--series-4)' },
  { id: '물가·통화량', match: ['물가', '통화량'], color: 'var(--series-3)' },
  { id: '경기', match: ['환율·경기'], color: 'var(--series-1)' },
  { id: '위험·여건', match: ['위험·여건'], color: 'var(--series-2)' },
]
const groupOf = (g) => GROUPS.find((x) => x.match.includes(g)) || GROUPS[0]
const DASHES = [null, '6 3', '2 3']
const PARTY = { dem: '민주당', con: '공화당' }

const nextYm = (ym) => {
  const y = Number(ym.slice(0, 4))
  const m = Number(ym.slice(4))
  return m === 12 ? `${y + 1}01` : `${y}${String(m + 1).padStart(2, '0')}`
}
/** {from, z: [..]} → [{ym, value}] */
const unpack = ({ from, z }) => {
  let ym = from
  return z.map((v) => {
    const p = { ym, value: v }
    ym = nextYm(ym)
    return p
  })
}

function usBands(presidents, house, senate) {
  const P = spans(presidents)
  const H = spans(house)
  const S = spans(senate)
  const status = cutBands([P, H, S], (ym) => {
    const p = at(P, ym)
    if (!p) return null
    const lost = [['하원', at(H, ym)], ['상원', at(S, ym)]].filter(([, c]) => !c || c.camp !== p.camp)
    if (!lost.length) return '여대야소'
    return `여소야대(${lost.length === 2 ? '양원' : lost[0][0]})`
  })
  const chamber = (name, list, row) => list.map((c) => ({
    from: c.from, to: c.to, row, fill: campFill(c.camp, true),
    tip: `${name} ${PARTY[c.camp]} 다수(${c.label})`,
  }))
  return [
    ...P.map((p) => ({ from: p.from, to: p.to, label: p.name, edge: true, fill: campFill(p.camp),
                       tip: `${p.name} ${PARTY[p.camp]}${p.note ? `(${p.note.replace(/\.$/, '')})` : ''}` })),
    ...status,
    ...chamber('하원', H, 'strip'),
    ...chamber('상원', S, 'strip2'),
  ]
}

export default function MarketOverlay({ data }) {
  const ranges = useMemo(() => {
    const last = data.price.from ? unpack(data.price).slice(-1)[0]?.ym : null
    const tenAgo = last ? `${Number(last.slice(0, 4)) - 10}${last.slice(4)}` : data.start
    return [
      { id: 'ten', label: '최근 10년', from: tenAgo },
      { id: '1990', label: '1990~', from: '199001' },
      { id: 'all', label: `전체(${data.start.slice(0, 4)}~)`, from: data.start },
    ]
  }, [data])
  const [range, setRange] = useState('1990')
  const [on, setOn] = useState(() => new Set(GROUPS.map((g) => g.id)))
  const toggle = (g) => setOn((prev) => {
    const next = new Set(prev)
    if (next.has(g)) next.delete(g)
    else next.add(g)
    return next
  })
  const from = ranges.find((r) => r.id === range).from
  const seen = {}
  const series = [
    { key: 'spx', label: data.price.label, color: 'var(--text-primary)', width: 3, points: unpack(data.price) },
    ...data.indicators.filter((r) => on.has(groupOf(r.group).id)).map((r) => {
      const g = groupOf(r.group)
      const n = (seen[g.id] = (seen[g.id] ?? -1) + 1)
      return { key: r.id, label: r.label, color: g.color, dash: DASHES[n % DASHES.length], width: 1.5,
               points: unpack(r) }
    }),
  ]
  const months = [...new Set(series.flatMap((s) => s.points.map((p) => p.ym)))].filter((ym) => ym >= from).sort()
  const bands = useMemo(() => usBands(data.presidents, data.house, data.senate), [data])

  return (
    <>
      <div className="overlay-bar">
        <div className="seg" role="tablist" aria-label="기간">
          {ranges.map((r) => (
            <button key={r.id} role="tab" aria-selected={r.id === range} onClick={() => setRange(r.id)}>
              {r.label}
            </button>
          ))}
        </div>
        <div className="seg" role="group" aria-label="그룹 켜고 끄기">
          {GROUPS.map((g) => (
            <button key={g.id} aria-pressed={on.has(g.id)} onClick={() => toggle(g.id)}>
              <span className="swatch" style={{ background: g.color }} /> {g.id}
            </button>
          ))}
        </div>
      </div>
      <TimeLines
        series={series}
        unit="배"
        decimals={1}
        zero
        height={360}
        months={months}
        bands={bands}
        rowLabels={{ label: '대통령', strip: '하원', strip2: '상원' }}
        ariaLabel="미국 경제지표와 S&P 500 1년 변화를 평균 대비 배수로 겹친 그림 — 바탕은 대통령 정당, 위 띠 둘은 하원·상원 다수당"
      />
      <PartyLegend names={{ dem: '민주당', con: '공화당' }} note="바탕 = 대통령 · 위 띠 = 하원·상원 다수당" />
    </>
  )
}
