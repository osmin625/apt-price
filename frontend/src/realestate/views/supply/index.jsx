import { useState } from 'react'

import { api } from '../../../api'
import { fmt } from '../../../shared/Charts'
import Card from '../../../shared/Card'
import ErrorState from '../../../shared/ErrorState'
import Modal from '../../../shared/Modal'
import PanelCard from '../../../shared/PanelCard'
import HeatLegend from '../../../shared/HeatLegend'
import { heatVars } from '../../../shared/heat'
import { GapLines } from '../../topics/SupplyTables'
import TopicModal from '../../topics/TopicModal'
import { topicFor } from '../../topics/registry'
import useApi from '../../../shared/useApi'
import { AgeBars, AgeDetail, LeadDetail, LeadMini, PipeLines, gapSub } from './Adequacy'
import { SouthBars, SouthTable, southSub } from './South'
import { UnsoldLine, unsoldPos, unsoldSub } from './Unsold'

/**
 * 공급 탭 — 적정 공급량과 실제 공급을 견준다.
 *
 * ## 왜 가격 탭과 따로인가
 *
 * 시군구 가격은 **값이 어떻게 움직였나**를 보고, 여기는 **왜 그렇게 될 수밖에
 * 없었나**를 본다. 공급은 2~3년 전에 정해져서 지금 나타나므로, 가격 추이와 같은
 * 축에 놓으면 둘 다 안 읽힌다.
 *
 * ## 적정선을 상수로 두지 않는다
 *
 * '서울 연 5만 호' 는 널리 쓰이는 어림이지만 우리는 **가구 증가 + 멸실**로 계산한다.
 * 해마다 달라지는 값이고(서울은 2011~2015 에 46,000~54,000 이었다가 2019년 이후
 * 올라갔다), 상수로 두면 그 변화가 안 보인다.
 *
 * ## 서울은 앞을 보지 않는다
 *
 * 착공이 준공을 선행하는지 재 보니 경기는 27개월 시차에서 상관 +0.895 인데 서울은
 * 시차 0에서 +0.693 이고 시차가 늘수록 떨어진다. 그래서 경기만 가늠하고 서울은
 * **왜 못 하는지를 적는다.** 빈 카드보다 낫고, 억지로 낸 숫자보다는 훨씬 낫다.
 */
/**
 * 공표 통계의 '경기' 는 **북부를 포함한다.** 공급 표에 시 단위 분류가 하나도 없어
 * (준공·착공·인허가·가구수·멸실 전부 0개) 좁힐 수가 없다. 화면에 그렇게 적는다 —
 * 경기 전체를 경기 남부처럼 부르지 않는다.
 *
 * 얼마나 다른지는 미분양에서 보인다(그것만 시 단위가 있다). 2026-06 기준 경기
 * 전체가 14,509호인데 **경기 남부 8개 시는 834호**다. 17배 차이다.
 */
const REGION_LABEL = { 서울: '서울', 경기: '경기 전체' }
const regionName = (r) => REGION_LABEL[r] || r

export default function SupplyView() {
  const { data, error, retry } = useApi(() => api.supplyOverview())
  const [open, setOpen] = useState(null)

  if (error && !data) {
    return (
      <Card title="적정 대비 공급">
        <ErrorState error={error} onRetry={retry} />
      </Card>
    )
  }
  if (!data) {
    return (
      <Card title="적정 대비 공급">
        <p className="empty">공급 통계를 불러오는 중…</p>
      </Card>
    )
  }

  const seoul = data.regions.find((r) => r.sgg_cd === '11')
  const gg = data.regions.find((r) => r.sgg_cd === '41')

  return (
    <>
      <Card
        title="적정보다 더 지었나, 덜 지었나"
        hintWide
        hint={[
          '적정 공급 = 가구 증가 + 멸실. 해마다 달라지는 값이라 고정된 목표치를 두지 않습니다. 공급은 2~3년 전에 정해져 지금 나타나므로, 지금 부족하면 그 영향은 몇 해 더 갑니다.',
          '적정 공급과 준공을 같은 축에 겹쳤습니다. 붉게 칠한 해는 그해 새로 생긴 가구와 없어진 집을 합친 것보다 덜 지은 해, 파랗게 칠한 해는 더 지은 해입니다.',
          '점선은 해마다의 차이를 더해 온 값입니다(오른쪽 축). 0 아래로 내려가면 그 기간 전체로 덜 지었다는 뜻입니다.',
          data.note,
        ]}
        linkId="adequacy"
      >
        <div className="macro-grid">
          {data.regions.map((r) => (
            <PanelCard
              key={r.sgg_cd}
              title={`${regionName(r.region)} — 적정 대비 공급`}
              sub={gapSub(r)}
              onOpen={() => setOpen({ kind: 'balance', r })}
            >
              <GapLines rows={r.rows} cumFrom={r.cum_from} />
            </PanelCard>
          ))}
          {data.regions.map((r) => (
            <PanelCard
              key={`p-${r.sgg_cd}`}
              title={`${regionName(r.region)} 파이프라인`}
              sub="인허가 → 착공 → 준공 (12개월 누적)"
              onOpen={() => setOpen({ kind: 'pipeline', r })}
            >
              <PipeLines series={r.pipeline.series} />
            </PanelCard>
          ))}
          <PanelCard
            title="2~3년 뒤 입주 (경기 전체)"
            sub={gg?.lead?.available
              ? `착공 ${gg.lead.lag_months}개월 뒤 · 상관 ${gg.lead.corr?.toFixed(3)}`
              : '가늠할 수 없음'}
            onOpen={() => setOpen({ kind: 'lead' })}
          >
            {gg?.lead?.available ? <LeadMini lead={gg.lead} /> : null}
          </PanelCard>
          <PanelCard
            title="노후 재고 압력"
            sub={`경기 남부 단지 ${fmt(data.age_pressure.total_complexes)}곳 · 30년 초과 ${data.age_pressure.old_pct}%`}
            onOpen={() => setOpen({ kind: 'age' })}
          >
            <AgeBars bands={data.age_pressure.bands} />
          </PanelCard>
        </div>
      </Card>

      <Card
        title="경기 남부는 얼마나 지어졌나"
        hintWide
        hint={[
          '공급 통계가 시 단위로 오지 않아, K-apt 의무관리대상 아파트를 경기 남부 구 전수로 받아 사용승인 연도별로 모았습니다.',
          "위의 '준공' 과는 다른 값입니다 — 소규모 단지와 비아파트가 빠지고, 철거된 단지가 없어 과거일수록 적게 잡힙니다. 적정 공급에서 빼지 않고 추세만 봅니다.",
          '짝이 되는 가구 증가도 경기도기본통계에서 시 단위로 받아 나란히 두지만 빼지 않습니다 — 가구 증가는 모든 주택 유형의 수요이고, 위 값은 아파트만입니다.',
        ]}
        linkId="south"
      >
        <div className="macro-grid">
          <PanelCard
            title="경기 남부 아파트 입주 물량"
            sub={southSub(data.south_supply)}
            onOpen={() => setOpen({ kind: 'south' })}
          >
            <SouthBars d={data.south_supply} />
          </PanelCard>
        </div>
      </Card>

      {open?.kind === 'south' && (
        <Modal title="경기 남부 아파트 입주 물량" onClose={() => setOpen(null)} wide>
          <SouthTable d={data.south_supply} />
        </Modal>
      )}

      <Card
        title="미분양 — 지어 놓고 안 팔린 집"
        hint={[
          '공급 지표 가운데 시 단위가 있는 것은 미분양뿐이라, 여기서만 경기 남부를 따로 낼 수 있습니다.',
          '지역마다 자릿수가 달라 한 축에 겹치지 않고 카드를 나눴습니다.',
          data.unsold.note,
        ]}
        linkId="unsold"
      >
        <HeatLegend>
          카드 색은 지금 미분양이 그 지역의 자기 평균보다 얼마나 위·아래인지입니다. 좋고 나쁨이 아닙니다
        </HeatLegend>
        <div className="macro-grid">
          {data.unsold.regions.map((u) => (
            <PanelCard
              key={u.sgg_cd}
              title={u.region}
              sub={unsoldSub(u)}
              heat={heatVars(unsoldPos(u))}
              onOpen={() => setOpen({ kind: 'unsold' })}
            >
              <UnsoldLine u={u} />
            </PanelCard>
          ))}
        </div>
      </Card>

      {/* 미분양·적정 대비 공급은 거시 탭에도 요인이 있다(미분양 · 공급). 어디서
          열든 같은 주제 창이다 — realestate/topics/registry.js. */}
      {open?.kind === 'unsold' && (
        <TopicModal topic={topicFor('supply', 'unsold')} onClose={() => setOpen(null)} />
      )}
      {/* 적정 대비 공급은 거시 탭의 '공급' 요인과 같은 데이터다 — 어디서 열든 같은 주제 창. */}
      {open?.kind === 'balance' && (
        <TopicModal topic={topicFor('supply', 'balance', { region: open.r.sgg_cd })}
                    onClose={() => setOpen(null)} />
      )}
      {open?.kind === 'pipeline' && (
        <TopicModal topic={topicFor('supply', 'pipeline', { region: open.r.sgg_cd })}
                    onClose={() => setOpen(null)} />
      )}
      {open?.kind === 'lead' && (
        <Modal title="2~3년 뒤 입주" onClose={() => setOpen(null)} wide>
          <LeadDetail seoul={seoul} gg={gg} />
        </Modal>
      )}
      {open?.kind === 'age' && (
        <Modal title="노후 재고 압력" onClose={() => setOpen(null)} wide>
          <AgeDetail age={data.age_pressure} />
        </Modal>
      )}
    </>
  )
}
