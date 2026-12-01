import { fmt, useMeasure } from '../../../shared/Charts'
import Hint from '../../../shared/Hint'
import { isShort } from '../../topics/SupplyTables'

export function gapSub(r) {
  // 부제도 그림과 **같은 기준(3년평균)** 으로 쓴다. 예전에는 단년 `gap` 으로 써서
  // 한 카드가 두 말을 했다 — 서울 끝 해는 단년 적정(31,122)이 준공(39,119)보다
  // 작아 부제는 '7,997호 더 지음' 인데, 그림은 3년평균(50,889)이 준공 위라 그
  // 해를 덜 지은 쪽으로 그렸다. 단년이 튀는 해(서울 2016)를 피하려고 그림을
  // 3년평균으로 바꿨으니, 그 그림 위에 단년 숫자를 얹으면 튀는 값이 부제로
  // 되돌아온다. '덜 지은 해 몇 번' 도 단년이면 6, 3년평균이면 5 로 갈렸다.
  const rows = r.rows.filter((x) => x.gap_smooth != null)
  const last = rows[rows.length - 1]
  if (!last) return '—'
  const short = rows.filter(isShort).length
  // '과부족 +7,997호' 는 읽는 사람이 부호의 뜻을 외워야 한다. 말로 적는다 —
  // "과부족이 부족한 물량 아니냐" 는 물음을 실제로 받았다.
  // 분모를 같이 적는다. '5번' 만으로는 몇 해 가운데인지 모른다.
  const word = isShort(last) ? '덜 지음' : '더 지음'
  return `${last.year}년 ${fmt(Math.abs(last.gap_smooth))}호 ${word} · `
    + `덜 지은 해 ${short}/${rows.length} (3년평균 기준)`
}

/** 인허가·착공·준공 세 줄. 값의 자릿수가 비슷해 한 축에 둔다. */
export function PipeLines({ series }) {
  const [ref, width] = useMeasure()
  const keys = ['permit', 'start', 'done']
  const all = keys.flatMap((k) => (series[k] || []).map((d) => d.value))
  if (!all.length) return <p className="empty">값이 없습니다</p>
  const max = Math.max(...all) * 1.08
  const H = 120
  const W = Math.max(width, 240)
  const n = Math.max(...keys.map((k) => (series[k] || []).length))
  const x = (i) => (i / Math.max(n - 1, 1)) * W
  const y = (v) => H - (v / max) * H

  return (
    <div ref={ref}>
      <svg width="100%" height={H} viewBox={`0 0 ${W} ${H}`}>
        {keys.map((k, ki) => {
          const s = series[k] || []
          if (!s.length) return null
          const off = n - s.length
          const d = s
            .map((p, i) => `${i ? 'L' : 'M'}${x(i + off)},${y(p.value)}`)
            .join(' ')
          return (
            <path
              key={k}
              d={d}
              fill="none"
              stroke={`var(--series-${ki + 1})`}
              strokeWidth="2"
              strokeLinejoin="round"
            />
          )
        })}
      </svg>
      <div className="legend">
        {['인허가', '착공', '준공'].map((name, i) => (
          <span className="key" key={name}>
            <span className="swatch" style={{ background: `var(--series-${i + 1})` }} />
            {name}
          </span>
        ))}
      </div>
    </div>
  )
}

export function LeadMini({ lead }) {
  const last = lead.series[lead.series.length - 1]
  if (!last) return null
  return (
    <div className="tile">
      <div className="label">{fmtYm(last.expect_ym)} 무렵</div>
      <div className="value sm">{fmt(last.value)}호</div>
      <div className="note">최근 12개월 착공 기준</div>
    </div>
  )
}

export function AgeBars({ bands }) {
  const max = Math.max(...bands.map((b) => b.pct)) || 1
  return (
    <div className="pbar">
      {bands.map((b) => (
        <div className="pbar-row" key={b.band}>
          <div className="pbar-label">{b.band}</div>
          <div className="pbar-track">
            <div
              className={`pbar-fill ${b.band.startsWith('3') || b.band.startsWith('4') ? 'warn' : 'plain'}`}
              style={{ left: 0, width: `${(b.pct / max) * 100}%` }}
            />
          </div>
          <div className="pbar-value">{b.pct}%</div>
        </div>
      ))}
    </div>
  )
}

export function LeadDetail({ seoul, gg }) {
  return (
    <>
      {gg?.lead?.available && (
        <>
          <p className="muted small">{gg.lead.note}</p>
          <div className="table-wrap">
            <table className="coef">
              <thead>
                <tr>
                  <th>착공 시점</th>
                  <th className="num">12개월 착공</th>
                  <th>입주 예상</th>
                </tr>
              </thead>
              <tbody>
                {gg.lead.series.slice(-12).reverse().map((d) => (
                  <tr key={d.ym}>
                    <td>{fmtYm(d.ym)}</td>
                    <td className="num">{fmt(d.value)}</td>
                    <td>{fmtYm(d.expect_ym)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="paste-warn" style={{ marginTop: 12 }}>
        <b>서울은 가늠하지 않습니다.</b> {seoul?.lead?.note}
      </p>
      <p className="muted small"><Hint pill wide label="설명">
        미래 입주 예정 물량은 공표 통계에 없습니다 — 준공실적은 이미 지어진 것이고,
        예정치는 민간 집계입니다. 여기 값은 <b>착공으로 미룬 추정</b>이지 확정된
        입주 물량이 아닙니다.
      </Hint></p>
    </>
  )
}

export function AgeDetail({ age }) {
  return (
    <>
      <p className="muted small">{age.note}</p>
      <div className="table-wrap">
        <table className="coef">
          <thead>
            <tr>
              <th>연식</th>
              <th className="num">단지</th>
              <th className="num">비중</th>
              <th className="num">세대</th>
            </tr>
          </thead>
          <tbody>
            {age.bands.map((b) => (
              <tr key={b.band}>
                <td>{b.band}</td>
                <td className="num">{fmt(b.complexes)}</td>
                <td className="num">{b.pct}%</td>
                <td className="num">{fmt(b.households)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small">{age.as_of_year}년 기준.</p>
    </>
  )
}

export function fmtYm(ym) {
  if (!ym || ym.length !== 6) return ym || '—'
  return `${ym.slice(0, 4)}.${ym.slice(4)}`
}
