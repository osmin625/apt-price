import { useState } from 'react'

/* 그림 읽는 법.
 *
 * 사분면 이름만으로는 축이 무엇인지까지는 알 수 없다. 그렇다고 설명을 늘 펼쳐 두면
 * 정작 그림이 아래로 밀린다 — 매크로 탭을 카드로 줄인 이유와 같다.
 *
 * 그래서 접어 둔다. 처음 보는 사람은 한 번 펼쳐 읽고, 아는 사람은 건드리지 않는다.
 * 창 안에 두는 이유: 카드 축소판에는 축 눈금도 사분면 이름도 없어서 읽는 법을 적어
 * 봐야 가리킬 것이 없다.
 */
export function ChartGuide({ axes, why, quadrants, tips, caveat }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="chart-guide">
      <button
        className="linklike guide-toggle"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        {open ? '읽는 법 접기 ▴' : '읽는 법 ▾'}
      </button>

      {open && (
        <div className="guide-body">
          <dl className="guide-axes">
            {axes.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>

          {why && <p className="guide-why">{why}</p>}

          {quadrants && (
            <ul className="guide-quad">
              {quadrants.map(([k, v]) => (
                <li key={k}>
                  <b>{k}</b>
                  <span>{v}</span>
                </li>
              ))}
            </ul>
          )}

          {tips?.length > 0 && (
            <ul className="guide-tips">
              {tips.map((t, i) => (
                <li key={i}>{t}</li>
              ))}
            </ul>
          )}

          {caveat && <p className="guide-caveat">{caveat}</p>}
        </div>
      )}
    </div>
  )
}
