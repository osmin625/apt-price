import { useState } from 'react'

import TimeLines from '../../../shared/TimeLines'

// 그룹마다 색 하나, 그룹 안에서는 선 모양으로 가른다. 열 줄을 색 열 개로 가르면 비슷한 색끼리
// 헷갈린다 — 같은 그룹(금리 둘, 통화 둘)이 같은 색이면 '어느 쪽 이야기인가' 가 먼저 읽힌다.
const GROUP_COLOR = {
  공급: 'var(--series-1)', 수요: 'var(--series-2)', 통화량: 'var(--series-3)', 금리: 'var(--series-4)',
}
const DASHES = [null, '6 3', '2 3']

/** 모든 요인(z)과 매매지수 1년 변화율(z)을 한 그림에. 그룹 단추로 켜고 끈다. */
/** 정권 띠 — 시작 달이 다음 정부 시작 달 앞까지. 파면 달처럼 한 달에 둘이 걸치면 새로 들어선 쪽이 갖는다. */
const prevYm = (ym) => {
  const y = Number(ym.slice(0, 4))
  const m = Number(ym.slice(4))
  return m === 1 ? `${y - 1}12` : `${y}${String(m - 1).padStart(2, '0')}`
}
/** 이어지는 구간 목록 → 띠. 끝 달은 다음 구간 시작 앞 달이다(한 달에 둘이 걸치면 새로 들어선 쪽). */
const spans = (list) => (list || []).map((x, i, all) => ({
  ...x, to: all[i + 1] ? prevYm(all[i + 1].from) : '999912',
}))
export const campFill = (camp, strong) => `var(--camp-${camp || 'none'}${strong ? '-strong' : ''})`

/**
 * 정권 띠 — 바탕은 정부(대통령 진영), 이름 줄 아래 얇은 띠는 국회 과반 정당(2026-10-22 요청: 민주당 연한
 * 파랑, 보수 연한 빨강). 띠와 바탕이 같은 색이면 여대야소, 다르면(과반 없음 회색 포함) 여소야대다.
 *
 * 위·아래 절반으로 나눠 칠하는 안도 있었다. 그러면 z 그림의 0 선 위·아래와 겹쳐 '위 절반이 빨강 = 높다'
 * 처럼 읽힐 수 있어, 국회는 그림 밖 띠로 뺐다. 여대야소인지는 툴팁 제목에도 글로 붙인다.
 */
function partyBands(govs, asms) {
  const G = spans(govs)
  const A = spans(asms)
  const at = (list, ym) => list.find((x) => x.from <= ym && ym <= x.to)
  // 정부·국회 경계를 합쳐 구간마다 여대야소인지 판정한다.
  const cuts = [...new Set([...G, ...A].map((x) => x.from))].sort()
  const status = cuts.map((from, i) => {
    const g = at(G, from)
    const a = at(A, from)
    const tip = !g || !g.camp ? '권한대행' : a && a.camp === g.camp ? '여대야소' : '여소야대'
    return { from, to: cuts[i + 1] ? prevYm(cuts[i + 1]) : '999912', tip, fill: 'none' }
  })
  return [
    ...G.map((g) => ({ from: g.from, to: g.to, label: g.name, tip: g.label, edge: true, fill: campFill(g.camp) })),
    ...status,
    ...A.map((a) => ({ from: a.from, to: a.to, row: 'strip', fill: campFill(a.camp, true),
                       tip: `국회 ${a.label.replace(' · ', ' ')}` })),
  ]
}

function PartyLegend() {
  return (
    <div className="legend rg-party">
      <span className="key"><span className="swatch" style={{ background: 'var(--camp-dem-strong)' }} />민주당 계열</span>
      <span className="key"><span className="swatch" style={{ background: 'var(--camp-con-strong)' }} />보수 정당</span>
      <span className="key"><span className="swatch" style={{ background: 'var(--camp-none-strong)' }} />과반 없음·권한대행</span>
      <span className="key muted">바탕 = 정부 · 위 띠 = 국회 과반</span>
    </div>
  )
}

export function Overlay({ factors, price, governments, assemblies }) {
  const groups = [...new Set(factors.map((f) => f.group))]
  const [on, setOn] = useState(() => new Set(groups))
  const toggle = (g) => setOn((prev) => {
    const next = new Set(prev)
    if (next.has(g)) next.delete(g)
    else next.add(g)
    return next
  })
  const seen = {}
  const series = [
    { key: 'price', label: `매매지수 1년 변화(${price.region})`, color: 'var(--text-primary)', width: 3,
      points: (price.yoy_series || []).map((p) => ({ ym: p.ym, value: p.z })) },
    ...factors.filter((f) => on.has(f.group)).map((f) => {
      const n = (seen[f.group] = (seen[f.group] ?? -1) + 1)
      return {
        key: f.key, label: f.label, color: GROUP_COLOR[f.group] || 'var(--text-muted)',
        dash: DASHES[n % DASHES.length], width: 1.5,
        points: f.series.map((p) => ({ ym: p.ym, value: p.z })),
      }
    }),
  ]
  // **매매지수 1년 변화가 시작하는 달부터** 그린다. 처음에는 가장 이른 요인(가계대출 금리,
  // 1997년~)부터 그렸더니 견줄 매매지수가 없는 앞 8년이 그림의 3분의 1을 차지했다. 늦게
  // 시작하는 요인은 그 달부터 나타난다.
  const start = series[0].points[0]?.ym ?? '000000'
  const months = [...new Set(series.flatMap((s) => s.points.map((p) => p.ym)))]
    .filter((ym) => ym >= start).sort()
  return (
    <>
      <div className="seg" role="group" aria-label="그룹 켜고 끄기">
        {groups.map((g) => (
          <button key={g} aria-pressed={on.has(g)} onClick={() => toggle(g)}>
            <span className="swatch" style={{ background: GROUP_COLOR[g] }} /> {g}
          </button>
        ))}
      </div>
      <TimeLines
        series={series}
        unit="배"
        decimals={1}
        zero
        height={340}
        months={months}
        bands={partyBands(governments, assemblies)}
        rowLabels={{ label: '정부', strip: '국회' }}
        ariaLabel="모든 요인과 매매지수 1년 변화를 평균 대비 배수로 겹친 그림 — 바탕은 정부 진영, 위 띠는 국회 과반"
      />
      <PartyLegend />
    </>
  )
}
