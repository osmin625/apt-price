/**
 * 받지 못했을 때의 한 줄 — 무엇이 잘못됐고 무엇을 하면 되는지.
 *
 * 문구는 `api.js` 의 `ApiError` 가 이미 그렇게 쓴다('백엔드에 연결할 수 없습니다. 서버가 실행 중인지
 * 확인하세요', '이 조합은 스냅샷에 없습니다 … 다시 내보내야 합니다'). 여기서는 사과하거나 꾸미지 않고 그대로
 * 보여 준 뒤, **다시 해서 나아질 수 있을 때만** '다시 시도' 를 둔다 — 연결이 끊겼거나(0) 서버가 넘어졌을
 * 때(5xx). 스냅샷에 없는 조합(404)이나 정적 사이트의 쓰기(405)는 다시 눌러도 같으니 단추가 거짓말이 된다.
 *
 * 단추 이름은 화면 전체가 '다시 시도' 다(시장 분석 탭에서 먼저 쓰던 말).
 */
export default function ErrorState({ error, onRetry }) {
  const s = error?.status
  const retriable = onRetry && (s === 0 || s === undefined || s >= 500)
  return (
    <div className="error-state" role="alert">
      <p className="empty">{error?.message || '값을 받지 못했습니다.'}</p>
      {retriable && (
        <button className="ghost" onClick={onRetry}>
          다시 시도
        </button>
      )}
    </div>
  )
}
