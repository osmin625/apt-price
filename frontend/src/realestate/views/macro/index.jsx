import { useEffect, useState } from 'react'

import { api } from '../../../api'
import { fmt } from '../../../shared/Charts'
import PanelCard from '../../../shared/PanelCard'
import Hint from '../../../shared/Hint'
import RegionMap from '../../topics/RegionMap'
import TopicModal from '../../topics/TopicModal'
import { topicFor } from '../../topics/registry'
import ChartLink from '../../../shared/ChartLink'
import { CycleChart, DepthBars, RallyChart, SpreadBars, VolumeChart } from './Charts'
import { GapChart } from './Gap'
import { CycleModal, DepthModal, GapModal, RallyModal, SpreadModal, VolumeModal } from './Modals'

/**
 * 매크로 — 한국부동산원 공표 통계를 경기 남부 17개 시군구로 묶어 본다.
 *
 * ## 왜 만들었나
 *
 * KB부동산 데이터허브에도 같은 통계가 있다. 그런데 거기서 경기 남부만 모아 보려
 * 하면 **차트에 5개까지만 그려지고**, 무엇보다 지역 선택이 URL 에도 공유링크에도
 * 남지 않아 열 때마다 17번을 다시 골라야 했다. 여기서는 17개가 기본이다.
 *
 * ## 이 탭의 성격
 *
 * 다른 탭은 전부 **우리 모델**이 낸 값이다. 이 탭만 바깥에서 가져온 **공표 통계**다.
 * 그래서 모델이 맞는지 보는 바깥 기준이 된다 — 예를 들어 평당 매매가격 순위가
 * 분해 모델의 구 계수 순서와 어긋나면 둘 중 하나를 의심해야 한다.
 *
 * 숫자가 KB 와 다른 것은 정상이다. 조사 주체와 표본이 다르다.
 */
export default function MacroView() {
  const [meta, setMeta] = useState(null)
  const [since, setSince] = useState('202001')
  /* 지표를 **칩으로 고르게 하지 않는다.** 몇 개 안 되고 카드 축소판은 한 장이
     작으므로, 고르는 수고를 시키느니 전부 깔고 눈으로 훑게 하는 쪽이 빠르다.
     선택식일 때는 '전세가율이 어떻더라' 를 보려면 칩을 누르고 기다려야 했다.

     `series` 는 지표 키 -> 응답. 기간을 바꾸면 전부 한꺼번에 다시 받는다. */
  const [series, setSeries] = useState({})
  const [error, setError] = useState(null)
  const [hidden, setHidden] = useState(() => new Set())

  const [ins, setIns] = useState(null)
  // 어떤 카드를 창으로 띄웠나. null 이면 격자만 보인다.
  const [open, setOpen] = useState(null)

  useEffect(() => {
    api.macroMetrics().then(setMeta).catch(() => setMeta(null))
    api.macroInsights().then(setIns).catch(() => setIns(null))
  }, [])

  // 카드를 두는 지표만. `card: False` 인 것(평균·중위 매매가격)은 '구 안의 가격 편차'
  // 카드가 둘을 직접 견주므로 따로 그리지 않는다 — 데이터 하나에 카드 하나.
  const metrics = (meta?.metrics || []).filter((m) => m.card !== false)

  useEffect(() => {
    if (!metrics.length) return
    let alive = true
    setError(null)
    setSeries({})
    /* 지표마다 따로 받고 **오는 대로 그린다.** 전부 Promise.all 로 묶으면 제일
       느린 하나가 전부를 잡는데, 정적 사이트에서는 지표마다 파일 하나라 그럴 이유가 없다.
       하나가 실패해도 나머지는 그려야 한다 — 그래서 실패를 모아 오류로 올리지 않고
       그 카드만 비운다. */
    for (const m of metrics) {
      api
        .macroSeries({ metric: m.key, since })
        .then((d) => alive && setSeries((prev) => ({ ...prev, [m.key]: d })))
        .catch(() => {})
    }
    return () => {
      alive = false
    }
    // metrics 는 meta 에서 한 번 오고 바뀌지 않는다. 길이로만 의존한다.
  }, [metrics.length, since])

  const close = () => setOpen(null)

  const toggle = (sgg) =>
    setHidden((h) => {
      const n = new Set(h)
      n.has(sgg) ? n.delete(sgg) : n.add(sgg)
      return n
    })

  if (error) {
    return (
      <div className="card">
        <h2>매크로</h2>
        <p className="empty">{error}</p>
      </div>
    )
  }

  return (
    <>
      <div className="card">
        <h2>
          경기 남부 시군구를 한 화면에
          <Hint
            notes={[
              '한국부동산원이 공표하는 아파트 통계입니다. 다른 탭은 우리 모델이 낸 값이지만 이 탭만 바깥에서 가져온 공표 통계라, 모델을 견주어 볼 바깥 기준이 됩니다.',
              'KB 등 다른 기관 수치와 다를 수 있습니다 — 조사 주체와 표본이 다릅니다.',
            ]}
          />
          <ChartLink id="metrics" />
        </h2>

        <div className="filters">
          <div className="field">
            <label htmlFor="mc-since">기간</label>
            <select id="mc-since" value={since} onChange={(e) => setSince(e.target.value)}>
              <option value="202401">최근 3년</option>
              <option value="202001">최근 7년</option>
              <option value="201201">전체(2012~)</option>
            </select>
          </div>
        </div>

      </div>

      <div className="macro-grid">
        <PanelCard
          title="지금 어느 국면인가"
          sub={ins ? `시군구 ${ins.cycle.items.length}곳 · 전고점 대비 × 최근 3개월 · 점 색은 역대 위치` : '불러오는 중'}
          onOpen={() => setOpen('cycle')}
          linkId="cycle"
          ready={!!ins}
        >
          {ins && <CycleChart ins={ins} compact />}
        </PanelCard>

        <PanelCard
          title="그 상승을 전세가 받쳐 줬나"
          sub="12개월 매매 × 전세가율 변화"
          onOpen={() => setOpen('rally')}
          linkId="rally"
          ready={!!ins}
        >
          {ins && <RallyChart ins={ins} compact />}
        </PanelCard>

        <PanelCard
          title="거래가 받쳐 준 상승인가"
          sub={
            ins?.volume?.items?.length
              ? `시군구 ${ins.volume.items.length}곳 · 가격 × 거래량`
              : '거래량 적재가 필요합니다'
          }
          onOpen={() => setOpen('volume')}
          linkId="volume"
          ready={!!ins?.volume?.items?.length}
        >
          {ins?.volume?.items?.length > 0 && <VolumeChart ins={ins} compact />}
        </PanelCard>

        <PanelCard
          title="지수가 몇 건으로 만들어졌나"
          sub={
            ins?.depth?.items?.length
              ? `중위 ${fmt(ins.depth.median, 0)}건/월 · 얇은 곳 ${
                  ins.depth.items.filter((i) => i.thin).length
                }곳`
              : '거래량 적재가 필요합니다'
          }
          onOpen={() => setOpen('depth')}
          linkId="depth"
          ready={!!ins?.depth?.items?.length}
        >
          {ins?.depth?.items?.length > 0 && <DepthBars ins={ins} compact />}
        </PanelCard>

        <PanelCard
          title="구 안의 가격 편차"
          sub={
            ins?.spread?.items?.length
              ? `시군구 ${ins.spread.items.length}곳 · 평균 ÷ 중위`
              : '불러오는 중'
          }
          onOpen={() => setOpen('spread')}
          linkId="spread"
          ready={!!ins?.spread?.items?.length}
        >
          {ins?.spread?.items?.length > 0 && <SpreadBars ins={ins} compact />}
        </PanelCard>

        <PanelCard
          title="모델과 어긋나는 곳"
          sub={
            ins?.model_gap?.spearman != null
              ? `순위상관 ${fmt(ins.model_gap.spearman, 3)}`
              : '적합이 필요합니다'
          }
          onOpen={() => setOpen('gap')}
          linkId="gap"
          ready={!!ins && ins.has_fit}
        >
          {ins && ins.has_fit && <GapChart ins={ins} compact />}
        </PanelCard>

        {/* 지표마다 한 장. 순서는 `METRICS` 가 정한 순서 그대로다 — 지수·가율이
            앞이고 금액이 뒤인데, 그게 '변화' 에서 '수준' 으로 가는 순서다.
            축소판은 선 17개가 아니라 **마지막 달 지도**다. 300px 칸에서 선 17개는 서로 감겨
            어느 구인지 읽을 수 없었다. 추이는 눌러서 여는 창에 선 그림으로 있다. */}
        {metrics.map((m) => {
          const d = series[m.key]
          return (
            <PanelCard
              key={m.key}
              title={m.label}
              sub={
                d
                  ? `${d.unit} · ${d.months[d.months.length - 1]} 지도`
                  : '불러오는 중'
              }
              onOpen={() => setOpen(m.key)}
              linkId={m.key}
              ready={!!d}
            >
              {d && <RegionMap data={d} compact />}
            </PanelCard>
          )
        })}
      </div>

      {open === 'cycle' && ins && <CycleModal ins={ins} onClose={close} />}
      {open === 'rally' && ins && <RallyModal ins={ins} onClose={close} />}
      {open === 'volume' && ins?.volume?.items?.length > 0 && <VolumeModal ins={ins} onClose={close} />}
      {open === 'depth' && ins?.depth?.items?.length > 0 && <DepthModal ins={ins} onClose={close} />}
      {open === 'spread' && ins?.spread?.items?.length > 0 && <SpreadModal ins={ins} onClose={close} />}
      {open === 'gap' && ins && <GapModal ins={ins} onClose={close} />}

      {/* 지표 창 — 주제 창(`TopicModal`)으로 띄운다. 전세가율·거래량처럼 거시
          분석에도 카드가 있는 지표는 거기서 열어도 같은 창이다(realestate/topics/registry.js). */}
      {series[open] && (
        <TopicModal
          topic={topicFor('metric', open, { since, title: series[open].label })}
          hidden={hidden}
          onToggle={toggle}
          onClose={close}
        />
      )}
    </>
  )
}
