import { useState } from 'react'

import Hint from '../../shared/Hint'
import { ITEMS } from '../reports/catalog.js'
import { CHECKED, THEMES, isStale } from '../reports/digest.js'

/**
 * 보고서 탭 머리의 '주제별 종합' — 링크 목록 위에서 보고서들이 지금 무엇이라고 하는지를 주제로 묶어 보여 준다
 * (2026-12-30 요청, docs/stock/reports.md '주제별 종합').
 *
 * 주제는 한 번에 하나만 편다. 다 펴 두면 종합이 화면 몇 장을 차지해 그 아래 링크 목록 — 이 탭의 원래 쓰임 — 이
 * 한참 밀린다.
 *
 * 줄마다 **몇 년 몇 월 판을 읽은 것인지**가 붙는다. 판 주기가 지났으면 '새 판이 나왔을 수 있음' 을 화면이 스스로
 * 띄운다 — 내용은 손으로 읽고 적은 것이라 저절로 새로워지지 않고, 낡은 것을 최신처럼 보여 주는 쪽이 더 나쁘다.
 */
const NOTES = [
  '보고서의 최신 판을 열어 읽고 주제별로 묶은 것입니다. 줄마다 어느 판을 읽었는지가 붙어 있습니다.',
  '보고서는 판마다 결론이 바뀝니다. 판 주기가 지난 줄에는 "새 판이 나왔을 수 있음" 이 뜹니다 — 그 줄은 원문에서 확인하세요.',
  '"원문 밖에서 확인" 은 낸 곳의 페이지가 아니라 그 보고서를 옮긴 기사·요약에서 읽은 줄입니다. 단추에 어디서 읽었는지 적혀 있습니다.',
  '맨 위 종합은 이 앱이 보고서들을 견주어 적은 것이지 어느 보고서의 문장이 아닙니다. 투자 권유가 아닙니다.',
]

const BY_ID = Object.fromEntries(ITEMS.map((x) => [x.id, x]))

export default function ReportDigest({ onPick }) {
  const [on, setOn] = useState(THEMES[0].id)
  const t = THEMES.find((x) => x.id === on)
  const today = new Date()
  const all = THEMES.flatMap((x) => x.points)
  const old = all.filter((p) => isStale(p, today)).length

  return (
    <section className="card">
      <h2>
        지금 보고서들이 말하는 것
        <Hint wide notes={NOTES} />
      </h2>
      <p className="muted small">
        {CHECKED} 에 읽음 · {new Set(all.map((p) => p.report)).size}개 보고서
        {old > 0 && ` · 새 판이 나왔을 수 있는 줄 ${old}개`}
      </p>
      <div className="tq-jump" role="tablist" aria-label="주제">
        {THEMES.map((x) => (
          <button key={x.id} type="button" role="tab" aria-selected={x.id === on}
                  className={`chip${x.id === on ? ' on' : ''}`} onClick={() => setOn(x.id)}>
            {x.label}
          </button>
        ))}
      </div>
      <h3 className="rp-ask">{t.ask}</h3>
      <ul className="tq-list rp-gist">{t.gist.map((g) => <li key={g}>{g}</li>)}</ul>
      <div className="rp-points">
        {t.points.map((p) => (
          <div className="rp-point" key={p.report}>
            <div className="rp-who">
              <button type="button" className="rp-name" onClick={() => onPick(p.report)}>
                {BY_ID[p.report].name}
              </button>
              <span className="badge is-muted">{p.edition} 판</span>
              {p.via && <span className="badge is-muted">원문 밖에서 확인</span>}
              {isStale(p, today) && <span className="badge is-close">새 판이 나왔을 수 있음</span>}
            </div>
            <p className="rp-says">{p.says}</p>
            <div className="rp-srcs">
              <a className="badge rp-out" href={p.src} target="_blank" rel="noopener noreferrer">
                {p.via || '읽은 곳'} ↗
              </a>
              {p.also && (
                <a className="badge rp-out" href={p.also} target="_blank" rel="noopener noreferrer">함께 읽은 곳 ↗</a>
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
