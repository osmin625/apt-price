import ChartLink from './ChartLink'
import Hint from './Hint'

/**
 * 탭의 카드 한 장 — 제목, 그 옆 ⓘ, 그 옆 그림 링크(#), 그리고 내용.
 *
 * 화면 공통 규칙 둘을 부품이 지키게 한다(docs/screens/conventions.md).
 * - **설명은 호버로.** 읽는 법·방법·주의는 `hint`(문장 배열)로 넘기면 제목 옆 ⓘ 에 접힌다. 카드 아래에
 *   펼쳐 둘 자리가 없다.
 * - **그림마다 링크 하나.** `linkId` 를 넘기면 제목 끝에 `ChartLink` 가 붙는다.
 *
 * 2026-12-01 에 `<section className="card">` 를 손으로 적은 곳이 예순한 곳이었다. 그날까지는 순서(제목 → ⓘ → #)가
 * 다 같았지만 기억이 지킨 것이다 — 부품이 지키게 옮긴다. 새 카드는 이것으로 만든다.
 *
 * `hintWide` — 설명이 길면 넓은 말풍선. `className` — 카드에 덧붙일 클래스(`card` 는 늘 붙는다).
 */
export default function Card({ title, hint, hintWide = false, linkId, className, children }) {
  return (
    <section className={className ? `card ${className}` : 'card'}>
      <h2>
        {title}
        {hint && hint.length > 0 && <Hint wide={hintWide} notes={hint} />}
        {linkId && <ChartLink id={linkId} />}
      </h2>
      {children}
    </section>
  )
}
