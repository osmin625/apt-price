import { useCallback, useEffect, useState } from 'react'

/**
 * 화면이 값 하나를 받아 올 때의 틀 — `{ data, error, loading, retry }`.
 *
 * 화면마다 같은 열 줄을 손으로 적고 있었다(2026-12-01 에 `.catch` 스물일곱 곳): `alive` 플래그, `setData`·
 * `setError`, 화면을 떠난 뒤 늦게 온 응답이 상태를 바꾸지 않게 끊는 정리 함수. 그날 재 보니 넷은 `alive` 가
 * 없었다(단지 상세 둘·시군구 가격·App) — 단지를 빨리 넘기면 앞 단지의 늦은 응답이 뒤 단지를 덮을 수 있는
 * 모양이다. 손으로 적으면 이렇게 빠진다. 한 곳에 둔다.
 *
 * - `load` 는 프라미스를 돌려주는 함수다(`() => api.supplyOverview()`). 의존 값은 `deps` 로 따로 준다 —
 *   `load` 를 매번 새로 만들어도 다시 받지 않게.
 * - 다시 받는 동안 **옛 값을 지우지 않는다.** 기간을 바꿀 때마다 화면이 '불러오는 중' 으로 비었다가 다시
 *   그려지면 무엇이 바뀌었는지 못 본다. 처음 받을 때만 `data` 가 null 이다.
 * - `retry()` 는 같은 요청을 다시 보낸다. 오류 화면의 '다시 시도' 가 쓴다(`ErrorState`).
 *
 * 로딩 표시를 언제 띄울지(0.4초 규칙)는 여기서 정하지 않는다 — `Loading` 이 정한다. 이 훅은 상태만 준다.
 */
export default function useApi(load, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, error: null, loading: true }))
    load()
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((error) => alive && setState((s) => ({ ...s, error, loading: false })))
    return () => {
      alive = false
    }
    // load 는 deps 로 대신한다 — 위 주석
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce])

  const retry = useCallback(() => setNonce((n) => n + 1), [])
  return { ...state, retry }
}
