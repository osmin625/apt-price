/**
 * 정권 띠의 공통 조각 — 부동산 거시 탭(한국 정부·국회)과 주식 지수 분석(미국 대통령·하원·상원)이 같이 쓴다
 * (2026-12-02 에 부동산 `regime/Overlay.jsx` 에서 뽑았다). 진영 이름은 둘 다 'dem'·'con'·null 이고, 색은
 * `--camp-*` 토큰 한 벌이다 — 민주 파랑, 보수·공화 빨강, 과반 없음·권한대행 회색.
 */

/** 앞 달(YYYYMM). */
const prevYm = (ym) => {
  const y = Number(ym.slice(0, 4))
  const m = Number(ym.slice(4))
  return m === 1 ? `${y - 1}12` : `${y}${String(m - 1).padStart(2, '0')}`
}

/** 이어지는 구간 목록 → 띠. 끝 달은 다음 구간 시작 앞 달이다(한 달에 둘이 걸치면 새로 들어선 쪽이 그 달을 갖는다). */
export const spans = (list) => (list || []).map((x, i, all) => ({
  ...x, to: all[i + 1] ? prevYm(all[i + 1].from) : '999912',
}))

/** 여러 띠의 경계를 합친 구간마다 `judge(달)` 의 글을 툴팁 이름으로만 단다(칠하지 않는다). */
export function cutBands(lists, judge) {
  const cuts = [...new Set(lists.flat().map((x) => x.from))].sort()
  return cuts.map((from, i) => ({
    from, to: cuts[i + 1] ? prevYm(cuts[i + 1]) : '999912', tip: judge(from), fill: 'none',
  }))
}

/** 그 달에 걸친 구간. */
export const at = (list, ym) => list.find((x) => x.from <= ym && ym <= x.to)

export const campFill = (camp, strong) => `var(--camp-${camp || 'none'}${strong ? '-strong' : ''})`

/** 범례 — `names`: { dem, con, none } 진영의 이름, `note`: 바탕·띠가 무엇인지. */
export function PartyLegend({ names, note }) {
  return (
    <div className="legend party-legend">
      {['dem', 'con', 'none'].filter((c) => names[c]).map((c) => (
        <span className="key" key={c}>
          <span className="swatch" style={{ background: campFill(c === 'none' ? null : c, true) }} />{names[c]}
        </span>
      ))}
      <span className="key muted">{note}</span>
    </div>
  )
}
