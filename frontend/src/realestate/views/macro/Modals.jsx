import { fmt } from '../../../shared/Charts'
import HeatLegend from '../../../shared/HeatLegend'
import Modal from '../../../shared/Modal'
import MacroBars from '../../components/MacroBars'
import { ChartGuide } from './ChartGuide'
import { CycleChart, RallyChart, VolumeChart, depthSpan, spreadEdge } from './Charts'
import { GapChart, GapTable } from './Gap'

/**
 * 시군구 가격 탭의 카드 창 — 카드(`index.jsx` 의 PanelCard)를 누르면 뜨는 큰 그림과 읽는 법.
 *
 * 창마다 같은 모양이다: 백엔드가 준 한 줄(`note`) → 읽는 법(`ChartGuide`) → 큰 그림. 그래서 받기·고르기는
 * `index.jsx` 에 두고 여기는 그리기만 한다. `ins` 는 `/api/macro/insights` 응답이다.
 */

export function CycleModal({ ins, onClose }) {
  return (
    <Modal title="지금 어느 국면인가" onClose={onClose} wide>
      <p className="muted small">{ins.cycle.note}</p>
      <ChartGuide
        axes={[
          ['가로 — 전고점 대비 (%)', '얼마나 회복했나. 0(맨 오른쪽)은 지금이 역대 최고가라는 뜻이고, 왼쪽으로 갈수록 과거 고점에서 멀다.'],
          ['세로 — 최근 3개월 (%)', '지금 어느 방향인가. 0 위는 오르는 중, 아래는 내리는 중.'],
        ]}
        why="한 축만으로는 구분이 안 된다. 전고점 대비만 보면 '바닥에서 기어오르는 곳' 과 '고점에서 막 꺾인 곳' 이 섞이고, 최근 3개월만 보면 '신고가 경신 중' 인지 '낙폭 과대에서 반등 중' 인지 알 수 없다."
        quadrants={[
          ['오른쪽 위 · 신고가 경신 중', '지금이 고점인데 계속 오른다. 비교할 과거 고점이 없어 과거로는 싸다·비싸다를 판단할 수 없는 구간이다.'],
          ['오른쪽 아래 · 고점 부근에서 꺾임', '고점을 찍은 지 얼마 안 됐는데 최근 3개월이 마이너스다.'],
          ['왼쪽 위 · 바닥에서 반등', '과거 고점에서 크게 빠졌다가 올라오는 중.'],
          ['왼쪽 아래 · 정체·하락', '많이 빠졌는데 회복도 느리고 지금도 거의 안 움직인다.'],
        ]}
        tips={[
          '가로축은 "싸다" 가 아니다. 전고점 대비 -18% 는 저평가라는 뜻이 아니라, 그때 그 값을 찍었는데 지금은 거기 못 미친다는 사실일 뿐이다. 그때가 과열이었을 수도 있다.',
          '세로축은 짧은 창이라 흔들린다. 점에 마우스를 올리면 12개월 변화와 가속도(직전 3개월 대비)가 같이 나온다. 많이 올랐지만 속도는 붙지 않는 곳과, 덜 올랐지만 가팔라지는 곳이 갈린다.',
          '왼쪽 아래에서 오른쪽 위로 가는 대각선으로 읽으면 "덜 회복·정체" → "신고가·가속" 이 된다. 경기 남부가 하나의 시장이 아니라 서로 다른 국면이 섞여 있다는 것이 이 그림의 요점이다.',
        ]}
        caveat="월간 매매가격지수 기준이다. 어디가 어느 국면인지까지만 말하고, 거기서 투자 판단으로 넘어가는 것은 이 데이터 밖이다."
      />
      <HeatLegend>
        점 색은 지금 지수가 그 구의 자기 평균보다 얼마나 위·아래인지입니다. 좋고 나쁨이 아닙니다
      </HeatLegend>
      <CycleChart ins={ins} />
      {ins.cycle.excluded.length > 0 && (
        <p className="paste-warn" style={{ marginTop: 8 }}>
          {ins.cycle.excluded.join(' · ')}는 공표 기간이 24개월이 안 돼 사이클을
          판단할 수 없어 뺐습니다. 분구 시점에 통계가 새로 시작했기 때문입니다.
        </p>
      )}
    </Modal>
  )
}

export function RallyModal({ ins, onClose }) {
  return (
    <Modal title="그 상승을 전세가 받쳐 줬나" onClose={onClose} wide>
      <p className="muted small">{ins.rally.note}</p>
      <ChartGuide
        axes={[
          ['가로 — 12개월 매매 변화 (%)', '지난 1년 동안 얼마나 올랐나.'],
          ['세로 — 전세가율 12개월 변화 (%p)', '매매가 대비 전세가의 거리가 좁아졌나 벌어졌나. 위로 갈수록 전세가 따라붙었다는 뜻이다.'],
        ]}
        why="'얼마나 올랐나' 보다 한 단계 깊은 질문에 답한다 — 그 상승을 전세(실수요)가 받쳐 줬는가. 매매가 전세보다 빨리 오르면 전세가율이 떨어진다."
        quadrants={[
          ['오른쪽 위 · 오르고 전세도 붙음', '실수요가 함께 움직인 상승.'],
          ['오른쪽 아래 · 매매만 간 상승', '올랐지만 전세는 못 따라왔다.'],
          ['왼쪽 위 · 안 올랐는데 전세는 붙음', '매매는 조용한데 전세가 올라와 갭이 좁아지는 중.'],
          ['왼쪽 아래 · 안 오르고 전세도 빠짐', '양쪽 다 힘이 없다.'],
        ]}
        tips={[
          '점들이 오른쪽 아래로 흐르는 모양이 보인다면, 많이 오른 곳일수록 전세가 못 따라왔다는 뜻이다.',
          '전세가율은 매매가가 오르기만 해도 떨어진다. 인과가 아니라 같은 현상의 두 측면으로 읽어야 한다.',
        ]}
        caveat="전세가율이 떨어진 것 자체가 고평가라는 뜻은 아니다. 상승의 성격이 다르다는 것까지만 말해 준다."
      />
      <RallyChart ins={ins} />
    </Modal>
  )
}

export function VolumeModal({ ins, onClose }) {
  return (
    <Modal title="거래가 받쳐 준 상승인가" onClose={onClose} wide>
      <p className="muted small">{ins.volume.note}</p>
      <ChartGuide
        axes={[
          ['가로 — 12개월 매매가 변화 (%)', '지난 1년 동안 얼마나 올랐나. 다른 차트와 같은 축이다.'],
          ['세로 — 거래량, 5년 평균 대비 (%)', '그 구의 최근 12개월 거래 건수를 직전 5년 연평균과 비교한 값. 0 은 평상시만큼, 위는 평상시보다 활발, 아래는 말랐다는 뜻이다.'],
        ]}
        why={
          '이 탭의 가격 지표들은 서로 거의 같은 말을 한다. 거래량은 다른 말을 한다' +
          (ins.volume.spearman != null
            ? ` — 거래 배수와 12개월 가격 변화의 순위상관이 지금 ${fmt(ins.volume.spearman, 3)} 이다`
            : '') +
          ". 가격만 봐서는 '거래가 받쳐 준 상승' 과 '거래 없이 호가만 오른 상승' 이 구분되지 않는다."
        }
        quadrants={[
          ['오른쪽 위 · 거래가 받쳐 준 상승', '올랐고 거래도 평상시보다 많다. 값이 실제로 손바뀜되면서 올라갔다는 뜻이다.'],
          ['오른쪽 아래 · 거래 없이 오른 상승', '올랐는데 거래는 평상시보다 적다.'],
          ['왼쪽 위 · 거래는 되는데 안 오름', '손바뀜은 활발한데 가격은 제자리다.'],
          ['왼쪽 아래 · 거래도 가격도 조용함', '양쪽 다 움직이지 않는다.'],
        ]}
        tips={[
          '세로축은 절대 건수가 아니라 그 구의 평상시 대비다. ' + depthSpan(ins.depth) + '건수로는 같은 축에 놓을 수 없다.',
          '오른쪽 아래가 곧 거품이라는 뜻은 아니다. 매물이 안 나와서 거래가 없을 수도 있다. 이 그림은 상승의 종류가 다르다는 것까지만 말한다.',
          '가로축 순서와 세로축 순서가 엇갈리는 것이 요점이다. 비슷하게 오른 두 구라도 거래가 받쳐 준 정도는 다를 수 있다 — 같은 크기의 상승이 아니다.',
        ]}
        caveat="거래량의 마지막 달은 신고 지연(계약 후 30일 안에 신고)으로 과소집계될 수 있다. 12개월 합이라 영향은 작지만, 배수가 경계에 걸린 구는 한두 달 뒤 위치가 조금 바뀔 수 있다."
      />
      <VolumeChart ins={ins} />
      {ins.volume.excluded.length > 0 && (
        <p className="paste-warn" style={{ marginTop: 8 }}>
          {ins.volume.excluded.join(' · ')}는 비교할 과거 5년이 없어 뺐습니다.
          분구 시점(2026-02)부터 공표가 시작됐기 때문입니다.
        </p>
      )}
    </Modal>
  )
}

export function DepthModal({ ins, onClose }) {
  return (
    <Modal title="지수가 몇 건으로 만들어졌나" onClose={onClose} wide>
      <p className="muted small">{ins.depth.note}</p>
      <ChartGuide
        axes={[
          ['막대 길이 — 월평균 매매 거래 건수', '최근 12개월 평균. 지수가 몇 건의 거래에서 나왔는지를 뜻한다.'],
        ]}
        why={
          '이 탭은 구마다 지수를 같은 굵기의 선으로 나란히 그린다. 그런데 구마다 거래 규모가 크게 다르다' +
          (depthSpan(ins.depth) ? ` — ${depthSpan(ins.depth).replace(/ $/, '')}` : '.') +
          " 거래가 적은 구의 '전고점 대비 -5%' 와 많은 구의 같은 숫자는 무게가 다른데, 선만 봐서는 구분되지 않는다."
        }
        quadrants={null}
        tips={[
          '표본이 얇다고 값이 틀렸다는 뜻은 아니다. 다만 한두 건의 특이 거래에 지수가 더 흔들린다.',
          "'얇다' 표시는 전체 구 중위값의 절반 미만이다. 절대 건수로 선을 그으면 지역 규모가 바뀔 때 거짓이 된다.",
          '국면 차트에서 점에 마우스를 올리면 그 구의 월 거래 건수가 같이 나온다 — 그 점의 무게를 그 자리에서 알 수 있다.',
        ]}
        caveat="한국부동산원 지수의 실제 표본 설계는 공표 거래 건수와 다르다. 이것은 '그 구에서 한 달에 몇 건이 거래되는가' 라는 대리지표이고, 지수 산정에 쓰인 표본 수 그 자체는 아니다."
      />
      <MacroBars
        items={ins.depth.items}
        value={(d) => d.per_month}
        decimals={0}
        suffix="건"
        mark={(d) => d.thin}
        markLabel="얇다"
        tip={(d) => (
          <>
            <div className="t-title">{d.name}</div>
            <div className="t-row">월평균 {fmt(d.per_month, 0)}건 (최근 {d.window}개월)</div>
            <div className="t-row">공표 자료 {d.months}개월 · 최신 {d.latest_ym}</div>
            {d.thin && <div className="t-row">중위 {fmt(ins.depth.median, 0)}건의 절반 미만 — 지수가 더 흔들립니다</div>}
          </>
        )}
      />
    </Modal>
  )
}

export function SpreadModal({ ins, onClose }) {
  return (
    <Modal title="구 안의 가격 편차" onClose={onClose} wide>
      <p className="muted small">{ins.spread.note}</p>
      <ChartGuide
        axes={[
          ['막대 길이 — 평균 ÷ 중위 (%)', '0 은 평균과 중위가 같다는 뜻. 오른쪽(플러스)은 평균이 중위보다 높고, 왼쪽은 낮다.'],
        ]}
        why="우리 모델은 구마다 계수 하나(`sgg_*`)를 둔다. 그것이 뜻을 가지려면 구가 어느 정도 균질해야 한다. 공표되는 평균과 중위를 나누면 그 가정을 검산할 수 있다 — 편차가 큰 구는 계수 하나로 묶기 어렵다는 신호다."
        quadrants={null}
        tips={[
          '평균이 중위보다 크게 높으면 고가 단지 몇 곳이 평균을 끌어올렸다는 뜻이다 — 성격이 다른 동네(예: 신도시와 구도심)가 한 구에 섞여 있을 때 그렇다.' +
            spreadEdge(ins.spread, 'max'),
          '평균이 중위보다 낮으면 저가 쪽이 아니라 고가 쪽이 얇다는 말이다.' + spreadEdge(ins.spread, 'min'),
          '마우스를 올리면 평균 평수(= 한 채 평균가 ÷ 평당가)가 같이 나온다. 평당가 순위와 한 채 가격 순위가 왜 다른지가 여기서 설명된다 — 큰 평형이 많은 구는 평당가가 낮아도 한 채 값은 비싸다.',
        ]}
        caveat="편차가 크다는 것이 그 구가 비싸다·싸다는 뜻은 아니다. 구 평균값을 그 구의 대표값으로 쓸 때 조심하라는 뜻이다."
      />
      <MacroBars
        items={ins.spread.items}
        value={(d) => d.spread_pct}
        diverging
        suffix="%"
        tip={(d) => (
          <>
            <div className="t-title">{d.name}</div>
            <div className="t-row">
              평균 {fmt(d.avg, 0)}만원 · 중위 {fmt(d.med, 0)}만원
            </div>
            <div className="t-row">
              평균이 중위보다 {d.spread_pct > 0 ? '+' : ''}
              {fmt(d.spread_pct, 1)}%
            </div>
            {d.pyeong != null && <div className="t-row">평균 평수 {fmt(d.pyeong, 1)}평</div>}
          </>
        )}
      />
    </Modal>
  )
}

export function GapModal({ ins, onClose }) {
  return (
    <Modal title="모델과 어긋나는 곳" onClose={onClose} wide>
      {!ins.has_fit ? (
        <p className="empty">
          적합이 아직 캐시에 없어 비교할 수 없습니다. <b>단지 요인</b> 탭을 한 번
          열면 계산되고, 그 뒤 이 화면으로 돌아오면 보입니다.
        </p>
      ) : (
        <>
          <p className="muted small">{ins.model_gap.note}</p>
          <ChartGuide
            axes={[
              ['가로 — 부동산원 평당가 순위', '공표되는 ㎡당 평균가격 기준. 오른쪽일수록 비싸다.'],
              ['세로 — 모델 구 계수 순위', '면적·층·시점·연식 등을 통제한 뒤 남은 구 효과. 위일수록 높게 본다.'],
            ]}
            why="두 값은 서로 다른 데이터와 방법에서 나온다. 부동산원은 보정 없는 공표 평균이고, 우리 계수는 그것들을 통제한 뒤 남은 구 효과다. 그래서 순위가 맞는 것이 기본이고, 크게 벌어지는 지역이 눈여겨볼 곳이다."
            quadrants={null}
            tips={[
              '점선(45도)에 가까울수록 두 값이 같은 순서다. 선에서 멀리 떨어진 지역이 볼 곳이다.',
              '선 위쪽에 있으면 모델이 공표 평균보다 그 지역을 낮게 본다 — 평균가는 높은데 면적·연식 구성을 걷어내면 그만큼은 아니라는 뜻이다.',
              '선 아래쪽은 반대다. 공표 평균은 중간인데 통제하고 나면 높게 나온다.',
            ]}
            caveat="어느 쪽이 맞는지는 이 그림이 말해 주지 않는다. 그 지역의 평형·연식 구성이 특이해 단순 평균이 끌려갔거나, 모델이 뭔가를 놓쳤거나다. 어디를 들여다볼지만 알려 준다."
          />
          <GapChart ins={ins} />
          <GapTable gap={ins.model_gap} />
        </>
      )}
    </Modal>
  )
}
