import { useMemo, useState } from 'react'

import Card from '../../shared/Card'
import { BLOG, DECISIONS, GROUPS, KINDS, search } from '../guide/catalog'

/**
 * 집 구하기 — 집을 살 때의 굵직한 결정마다 그 결정을 설명하는 글로 잇는다(2026-12-02 grill).
 *
 * 예전에는 사기 전부터 입주 후까지의 할 일 체크리스트와, 답을 고르면 흐름이 바뀌는 갈림길 설문(목적·대출·매물 유형 …)
 * 이었다(2026-11-14~12-01). 설문으로 하지 말고 굵직한 결정마다 설명하는 영상·글로 잇는 편이 낫다는 요청에 따라 통째로
 * 걷었다 — 경위는 docs/screens/design.md '집 구하기는 링크 목록이다'.
 *
 * **결정 하나에 카드 하나.** 카드마다 `#buy-guide/<결정 id>` 링크가 있어 "대출은 이 글" 처럼 바로 나눈다. 묶음(예산·대출 →
 * 매물 유형·입지 → 사는 시점 → 계약·잔금 위험)은 결정을 내리는 순서이기도 하다.
 *
 * **블로그 글이 먼저, 바깥 자료는 그때까지.** 글이 생긴 결정은 글 단추 하나만 크게 두고, 없으면 '글 준비 중' 과 임시 자료를
 * 보인다(`catalog.js` 머리 주석). 자료 줄의 종류(공식·글·영상)와 낸 곳·날짜를 앞에 둔다 — 같은 제목이라도 누가 언제 말했는지가
 * 믿을 만한가를 정한다.
 *
 * 서버를 부르지 않는다. 정적 사이트에도 그대로 실린다.
 */
const NOTES = [
  '집을 살 때 정해야 하는 굵직한 것들을 결정마다 한 장씩 모았습니다. 결정마다 그것을 설명하는 블로그 글로 잇습니다.',
  "블로그 글이 아직 없는 결정은 그동안 볼 바깥 자료를 붙였습니다 — 공공기관의 제도 설명·조회 서비스를 먼저, 그다음 매체·금융사·전문가의 글과 영상입니다.",
  '대출 한도·세율·감면액·중개보수 요율은 정책으로 바뀌어 여기 적지 않습니다. 원문에서 보세요. 기사·영상은 날짜를 붙였습니다 — 그때의 제도입니다.',
  "'이 앱에서' 는 그 결정에 쓸 수 있는 이 앱의 탭입니다.",
]

function LinkRow({ l }) {
  return (
    <li className={`gd-link is-${l.kind}`}>
      <span className="badge is-muted">{KINDS[l.kind]}</span>
      <div>
        <a href={l.url} target="_blank" rel="noopener noreferrer">{l.title} ↗</a>
        <div className="muted small">{l.by}{l.when ? ` · ${l.when.replace('-', '.')}` : ''} — {l.why}</div>
      </div>
    </li>
  )
}

function Decision({ d }) {
  return (
    <Card title={d.title} linkId={d.id} className="gd-card">
      <p className="gd-one">{d.one}</p>
      {d.post ? (
        <a className="badge rp-out gd-post" href={d.post} target="_blank" rel="noopener noreferrer">블로그 글 읽기 ↗</a>
      ) : (
        <>
          <div className="gd-pending">블로그 글 준비 중 · 그동안 볼 자료</div>
          <ul className="gd-links">{d.links.map((l) => <LinkRow key={l.url + l.title} l={l} />)}</ul>
        </>
      )}
      {d.see.length > 0 && (
        <div className="gd-see small">
          이 앱에서 —{' '}
          {d.see.map((s, i) => (
            <span key={s.href}>
              {i > 0 && ' · '}
              <a href={s.href}>{s.label}</a>
            </span>
          ))}
        </div>
      )}
    </Card>
  )
}

export default function GuideView() {
  const [q, setQ] = useState('')
  const found = useMemo(() => search(q), [q])
  const ids = new Set(found.map((d) => d.id))
  const posted = DECISIONS.filter((d) => d.post).length

  return (
    <>
      <Card title="집 구하기 — 결정마다 읽을 글" hint={NOTES} hintWide>
        <p className="muted small">
          결정 {DECISIONS.length}개 · 블로그 글 {posted}편 · <a href={BLOG} target="_blank" rel="noopener noreferrer">블로그</a>
        </p>
        <input
          className="gd-search"
          type="search"
          placeholder="찾기 — 대출, 재건축, 등기부, 세입자 …"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="결정·자료 이름으로 찾기"
        />
        <div className="gd-jump">
          {GROUPS.map((g) => (
            <a key={g.id} className="chip" href={`#gd-${g.id}`}
               onClick={(e) => {
                 e.preventDefault()
                 document.getElementById(`gd-${g.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
               }}>
              {g.label}
            </a>
          ))}
        </div>
        {q && <p className="muted small">찾은 결정 {found.length}개</p>}
      </Card>
      {GROUPS.filter((g) => found.some((d) => d.group === g.id)).map((g) => (
        <div key={g.id} className="gd-group" id={`gd-${g.id}`}>
          <h3 className="gd-group-head">{g.label}</h3>
          <div className="gd-grid">
            {DECISIONS.filter((d) => d.group === g.id && ids.has(d.id)).map((d) => <Decision key={d.id} d={d} />)}
          </div>
        </div>
      ))}
      {!found.length && <Card title="찾기"><p className="empty">'{q}' 에 맞는 결정이 없습니다</p></Card>}
    </>
  )
}
