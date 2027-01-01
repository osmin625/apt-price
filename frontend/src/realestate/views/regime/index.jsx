import { api } from '../../../api'
import HeatLegend from '../../../shared/HeatLegend'
import Card from '../../../shared/Card'
import ErrorState from '../../../shared/ErrorState'
import useApi from '../../../shared/useApi'
import { HistoryTable, PolicyList } from './History'
import { Overlay } from './Overlay'
import { Precedents } from './Precedents'
import { Reflect } from './Reflect'
import { FactorTile } from './Tiles'

/**
 * 거시 탭 — 집값에 닿는 거시 요인이 **지금 어떤 상태인지**, 그리고 **과거에 비슷했던 때
 * 그 뒤 집값이 어땠는지**.
 *
 * ## 예측하지 않는다
 *
 * 맨 위에 요인을 합쳐 그 뒤 12개월을 내는 카드와 줄다리기가 있었다. 표본 밖 성적이 과거 평균을
 * 이긴다는 것이 유의하지 않았고(docs/analysis/macro-model.md), 무엇보다 이 탭이 답할 질문이
 * 아니었다(2026-10-18 요청 — "앞으로의 결과를 예측할 필요는 없다"). 요인 카드의 방향 막대도
 * 그 판정을 쓰던 것이라 같이 뺐다.
 *
 * ## 사례는 시기로 세고, 기저율과 나란히 둔다
 *
 * '비슷했던 달 12개 중 12개 상승' 은 재 보니 두 시기였고, 아무 달이나 골라도 그 뒤 1년이 오른
 * 달이 70~85% 였다. 그래서 요인 카드마다 '지금과 비슷한 자리였던 때 몇 번 · 그 뒤 1년 오른 때' 를
 * 기저율과 같이 적는다. 숫자는 전부 응답이 그 자리에서 센다(regime.factor_then).
 *
 * ## 요인과 매매지수는 한 그림에
 *
 * '비슷했던 시기'(요인 전부가 가까웠던 시기와 그 뒤 가격 경로)와 요인 창의 '그 뒤 가격과의 관계'
 * 가 있었다. 2026-10-19 요청으로 둘을 걷고, 모든 요인과 매매지수 1년 변화율을 z 로 한 그림에
 * 겹쳤다(`Overlay`). 과거 국면 표는 분기·월로 촘촘하게, 글자 없이 배수만.
 *
 * ## 정책·세금은 방향을 내지 않는다
 *
 * 재 보면 상식과 반대로 나온다 — 규제강화 뒤 12개월 중위가 완화 뒤보다 높다. 정책이 거꾸로
 * 작동해서가 아니라 **오르니까 규제가 나오기 때문**이다. 숫자만 적고 왜 그렇게 보이는지를 적는다.
 */
export default function RegimeView() {
  const { data, error, retry } = useApi(() => api.regimeOverview())

  if (error && !data) {
    return (
      <Card title="거시 요인">
        <ErrorState error={error} onRetry={retry} />
      </Card>
    )
  }
  if (!data) {
    return (
      <Card title="거시 요인">
        <p className="empty">거시 요인을 불러오는 중…</p>
      </Card>
    )
  }

  return (
    <>
      <Card
        title="지금 상태 — 요인별로"
        hintWide
        hint={[
          '값이 아니라 자기 평균보다 얼마나 위·아래인지로 봅니다. 미분양 몇 호가 많은 것인지는 그 지역 미분양의 긴 역사에 비춰 봐야 알 수 있기 때문입니다.',
          "'몇 배' 는 평소 오르내림 폭(표준편차)의 몇 배인가입니다.",
          "카드 아래 '그때' 는 그 요인이 지금과 비슷한 자리였던 시기의 수와 그 뒤 1년 집값이 오른 시기의 수입니다. 이웃한 달은 한 시기로 묶고, 지금과 이어진 최근은 뺍니다. '기저' 는 같은 기간 아무 달이나 골랐을 때 그 뒤 1년이 오른 비율입니다.",
          '요인 하나만 맞춘 것이라 그때 다른 요인은 전혀 달랐을 수 있습니다 — 요인들이 함께 어땠는지는 아래 한 그림과 과거 국면 표에서 봅니다.',
          data.note,
        ]}
        linkId="now"
      >
        <HeatLegend>카드 색은 자기 평균에서의 위치입니다. 좋고 나쁨이 아닙니다.</HeatLegend>
        {/* 그림 없는 작은 카드로 한눈에. 추이는 아래 '한 그림에' 가 모든 요인을 겹쳐 보이므로
            카드마다 그리지 않는다(2026-10-19). 눌러서 여는 창도 없다 — 시기 목록은 '그때는' 호버에. */}
        <div className="stat-tiles">
          {data.factors.map((f) => <FactorTile key={f.key} f={f} />)}
        </div>
      </Card>

      {data.reflect?.available && <Reflect r={data.reflect} />}

      <Card
        title="요인과 매매지수 — 한 그림에"
        hintWide
        hint={[
          '모든 요인과 매매지수를 같은 자로 겹쳤습니다 — 자기 평균에서 평소 오르내림 폭(표준편차)의 몇 배인가. 단위가 호·%·%p·지수로 제각각이라 값 그대로는 한 축에 놓을 수 없습니다.',
          '매매지수는 1년 변화율로 그립니다(굵은 선). 지수 수준은 추세로만 올라, 요인들(대개 증감)과 같은 결로 견주려면 변화율이어야 합니다.',
          '그룹마다 색이 같고 그룹 안에서는 선 모양이 다릅니다. 아래 단추로 그룹을 켜고 끕니다. 그림 위에 마우스를 올리면 그 달의 모든 값이 나옵니다.',
          '같이 움직였다고 원인이라는 뜻은 아닙니다 — 요인들도 서로 얽혀 움직입니다.',
          '그림 위 이름과 세로선은 대통령 임기입니다(공식 임기 기준, 파면 뒤 선거까지는 권한대행).',
          '바탕색은 정부(대통령 소속 진영), 이름 아래 얇은 띠는 국회 단독 과반 정당입니다 — 민주당 계열 파랑, 보수 정당 빨강, 과반 정당이 없거나 권한대행이면 회색. 띠와 바탕이 같은 색이면 여대야소, 다르면 여소야대입니다. 마우스를 올리면 그 달의 정부·여대야소 여부·국회가 글로 나옵니다.',
          '국회 과반은 의석 변동 기록으로 정했고, 몇 달 만에 되찾은 짧은 미달(국회의장 탈당 등)은 넣지 않았습니다.',
        ]}
        linkId="overlay"
      >
        <Overlay factors={data.factors} price={data.price} governments={data.governments}
                 assemblies={data.assemblies} />
      </Card>

      <Card title="과거 국면 표" hint={[data.history.note]} linkId="history">
        <HistoryTable h={data.history} factors={data.factors} />
      </Card>

      <Precedents p={data.precedents} />

      <Card
        title="정책과 세금"
        hint={[
          `API 가 없어 손으로 적은 연표입니다(${data.policy_covers_from} 부터).`,
          '원문은 부처가 낸 보도자료입니다(정책브리핑 korea.kr — 첨부에 PDF·HWP 원본). 참고 기사는 처음 요약을 확인한 기사·해설입니다.',
          '사건 뒤 12개월 가격 변화를 함께 적되, 인과로 읽지 마세요 — 오르니까 규제가 나옵니다.',
          '대책은 발표 날 대통령 임기로 묶었습니다. 탄핵 소추로 직무가 정지된 기간은 그 대통령 임기 안에, 파면 뒤 선거까지는 권한대행으로 둡니다.',
        ]}
        linkId="policy"
      >
        <div className="rg-after">
          {data.policy_aftermath.map((a) => (
            <div key={a.kind} className="rg-after-cell">
              <div className="muted small">{a.kind}</div>
              <strong className={a.median >= 0 ? 'tone-pos' : 'tone-neg'}>
                {a.median >= 0 ? '+' : ''}
                {a.median}%
              </strong>
              <div className="muted small">
                {a.n}건 중위 · {a.min}~{a.max}%
              </div>
            </div>
          ))}
        </div>
        <PolicyList rows={data.policy} governments={data.governments} source={data.governments_source} />
      </Card>

    </>
  )
}
