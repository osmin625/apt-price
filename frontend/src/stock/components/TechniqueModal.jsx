import { useState } from 'react'

import { fmt } from '../../shared/Charts'
import Hint from '../../shared/Hint'
import Modal from '../../shared/Modal'
import ExampleChart from './ExampleChart'
import LiveSection, { day } from './LiveSection'
import ValuationSection, { realChart, ym } from './ValuationSection'

/**
 * 기법 하나의 설명 창 — 저장소의 초점이 설명이라(2026-11-12 합의) 카드에는 한 줄만 두고 나머지를 여기 둔다.
 *
 * 순서는 '무엇인가 → 왜 → 어떻게 → 예시 → 언제 통하고 언제 틀리나 → 어디서 왔나'. 예시는 늘 '예시' 라고
 * 머리에 적는다 — 합성 가격이나 가상 회사 숫자가 실제 지수·종목으로 읽히지 않게(CLAUDE.md '추정을 사실처럼
 * 보여 주지 않는다').
 *
 * 단기 기법 중 종가로 재는 것은 실제 지수에 돌린 결과(`live`, backend/app/stock/trading.py)가 붙는다 — '실제 지수에서'
 * 절과, 예시의 실제 사례. 사례가 있으면 실제가 먼저, 없으면 합성(2026-11-12 합의). 실제 사례는 고르지 않고 규칙으로
 * 정한다 — 뒤 60거래일이 다 지난 가장 최근 신호. 보기 좋은 것을 고르면 기법이 실제보다 좋아 보인다.
 *
 * 장기 지수 평가 넷(`need === 'index'`)은 실제 지수의 그 평가 계열이 붙는다(`live.measures`, backend/app/stock/valuation.py)
 * — '실제 지수에서' 절과, 예시 자리의 실제 계열 그림. 고를 사례가 없이 계열 전체를 그린다.
 *
 * 위에서 종목을 골랐으면(`co`) 그 종목에 기법을 돌린 그림과 계산 표가 '실제 종목' 절로 붙는다(docs/stock/picks.md).
 */
const ASSUME = new Set(['dcf', 'margin-of-safety', 'ddm', 'reverse-dcf'])

/** 위에서 고른 종목에 이 기법을 돌린 것 — 그림과 마지막 달의 계산 표(techniques/longStock.js). */
function StockSection({ t, co, stock }) {
  const na = stock.NA_WHY[t.id]
  const spec = na ? null : stock.chart(t.id, co)
  const n = co.now
  return (
    <>
      <h3>
        실제 {co.label} <span className="badge">{co.symbol}</span>
        {!na && (
          <Hint
            notes={[
              '재무는 실적 발표 때 알려진 것입니다. 달마다 그달까지 발표된 마지막 실적으로 값을 내고 주가는 그달 수정 종가라, 발표와 발표 사이에는 선이 평평하고 주가만 움직입니다.',
              '주가는 분할·배당을 반영한 수정 종가이고 로그 눈금입니다. 주당 값은 발표 때의 주식 수로 나눠 수정 주가와 같은 자로 맞췄습니다 — 표의 주당 값과 그림의 마지막 값이 조금 다를 수 있습니다.',
              ASSUME.has(t.id)
                ? `가정은 하나로 정해 두었습니다: 할인율 = 발표 전달의 10년 국채 + 베타 × ${n.erp}%, 5년 성장률 = 지난 ${n.growth_years}년 매출 성장률(${fmt(n.g_clip[0] * 100, 0)}~${fmt(n.g_clip[1] * 100, 0)}% 로 자름), 그 뒤 영구 성장 ${fmt(n.tg * 100, 1)}%. 계산 과정을 보이려는 것이지 적정가가 아닙니다 — 가정을 조금만 바꿔도 값이 크게 달라집니다.`
                : null,
              spec?.clipped ? '아래 칸에서 5~95% 밖의 값은 칸 끝에 붙였습니다 — 이익이 0 근처인 달의 배수가 칸을 납작하게 만들어서입니다.' : null,
              '재무는 미국 SEC EDGAR, 주가는 Alpha Vantage 입니다.',
            ]}
          />
        )}
      </h3>
      {na ? (
        <p className="muted">해당 없음 — {na}</p>
      ) : (
        <>
          <ExampleChart spec={spec} />
          {stock.calc(t.id, co).map((c) => (
            <div key={c.caption} className="tq-calc">
              <div className="muted small">{c.caption}</div>
              <div className="table-wrap">
                <table className="coef">
                  <thead>
                    <tr>{c.cols.map((h, i) => <th key={i}>{h}</th>)}</tr>
                  </thead>
                  <tbody>
                    {c.rows.map((r, i) => (
                      <tr key={i}>{r.map((v, j) => <td key={j}>{v}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </>
      )}
    </>
  )
}

export default function TechniqueModal({ t, needLabel, onClose, live, liveError, co, stock }) {
  const rule = live?.rules?.[t.id]
  const measure = live?.measures?.[t.id]
  const runs = live !== undefined && t.need === 'close'
  const values = live !== undefined && t.need === 'index'
  const [ix, setIx] = useState(() => live?.indices?.[0]?.id)
  const index = live?.indices?.find((x) => x.id === ix) || live?.indices?.[0]
  const real = rule && index ? rule.by[index.id]?.example : null
  const vBy = measure && index ? measure.by[index.id] : null
  const vReal = vBy && !vBy.missing ? realChart(t.id, measure, vBy) : null
  const [mode, setMode] = useState('real')
  const showReal = (real || vReal) && mode === 'real'
  const ex = t.example()
  const synthChart = ex.chart || (ex.close || ex.bars ? ex : null)
  const chart = !showReal
    ? synthChart
    : vReal || { ...real, priceLabel: `${index.label} 종가`, axis: true, dates: [day(real.first), day(real.last)],
                 markNames: rule.kind === 'hold' ? null : rule.names }
  const virtual = t.need === 'company'
  return (
    <Modal title={`${t.name} · ${t.en}`} onClose={onClose} wide>
      <p className="tq-summary">{t.summary}</p>

      <h3>원리</h3>
      <p>{t.idea}</p>

      <h3>어떻게 쓰나</h3>
      <ol className="tq-list">
        {t.rules.map((r) => <li key={r}>{r}</li>)}
      </ol>

      {runs && (
        <LiveSection rid={t.id} live={live} error={liveError} ix={index?.id} setIx={setIx} />
      )}
      {values && (
        <ValuationSection id={t.id} live={live} error={liveError} ix={index?.id} setIx={setIx} />
      )}
      {co && stock && <StockSection t={t} co={co} stock={stock} />}

      <h3>
        {vReal && showReal ? '실제 계열' : '예시'} <span className="badge">{virtual ? '가상 회사 숫자' : showReal ? `실제 ${index.label}` : '합성 데이터'}</span>
        <Hint
          notes={[
            showReal && vReal
              ? (t.id === 'trend-position'
                ? `실제 ${index.label} 의 물가를 뺀 지수입니다(지금 = 100). 점선은 지금까지의 자료로 맞춘 추세라 과거 구간에는 그때 몰랐던 자료가 들어 있습니다 — 아래 칸의 편차는 그달까지의 자료로 맞춘 추세에서 잰 것이라 위 그림의 점선과의 거리와 다를 수 있습니다.`
                : `실제 ${index.label} 의 ${measure.label} 입니다(${ym(vBy.series.dates[0])}~). ${t.id === 'fed-model' ? '아래 칸이 두 수익률의 차이입니다.' : '평균과 띠는 전체 기간으로 낸 것이라 과거 구간에는 그때 몰랐던 자료가 들어 있습니다 — 표의 백분위는 그달까지의 값으로만 냈습니다.'}`)
              : null,
            showReal && real
              ? `실제 ${index.label} 종가입니다. 규칙에 맞는 신호 가운데 뒤 ${live.after}거래일이 다 지난 가장 최근 것을 골랐습니다 — 보기 좋은 것을 고르면 기법이 실제보다 좋아 보입니다. 표시는 이 구간 안의 모든 신호입니다.`
              : null,
            showReal ? null : virtual
              ? '실제 회사가 아니라 계산 과정을 보여 주려고 지은 숫자입니다. 표의 값은 위 입력에서 그 자리에서 계산했습니다.'
              : '실제 지수가 아니라 모양을 정해 만든 가짜 가격입니다. 진입·청산 표시는 손으로 찍지 않고 위 규칙을 이 가격에 그대로 돌려 얻었습니다 — 규칙이 늦게 반응하면 표시도 늦게 찍힙니다.',
            !showReal && chart && !chart.yTicks ? '가격 축에 숫자를 적지 않았습니다 — 합성 가격이라 값 자체에는 뜻이 없습니다.' : null,
            rule && !real ? `${index.label} 에서는 규칙에 맞는 신호가 난 적이 없어 합성 예시를 보여 줍니다.` : null,
          ]}
        />
      </h3>
      {(real || vReal) && (
        <div className="seg" role="tablist" aria-label="예시">
          <button role="tab" aria-selected={mode === 'real'} onClick={() => setMode('real')}>{vReal ? '실제 계열' : '실제 사례'}</button>
          <button role="tab" aria-selected={mode !== 'real'} onClick={() => setMode('synth')}>합성 예시</button>
        </div>
      )}
      {showReal && real && (
        <p className="muted small">
          {day(real.at)} {real.dir > 0 ? '▲' : '▼'}{real.kind ? ` ${real.kind}` : ''} · 다음 날 종가에서 {live.after}거래일 뒤{' '}
          {real.after == null ? '—' : <b className={real.after >= 0 ? 'tone-pos' : 'tone-neg'}>{real.after >= 0 ? '+' : '−'}{fmt(Math.abs(real.after), 1)}%</b>}
        </p>
      )}
      {chart && <ExampleChart spec={chart} />}
      {!showReal && (ex.calc || []).map((c) => (
        <div key={c.caption} className="tq-calc">
          <div className="muted small">{c.caption}</div>
          <div className="table-wrap">
            <table className="coef">
              <thead>
                <tr>{c.cols.map((h, i) => <th key={i}>{h}</th>)}</tr>
              </thead>
              <tbody>
                {c.rows.map((r, i) => (
                  <tr key={i}>{r.map((v, j) => <td key={j}>{v}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
      {!showReal && <p className="tq-read">{t.read}</p>}

      <div className="tq-two">
        <div>
          <h3>잘 통할 때</h3>
          <ul className="tq-list">{t.works.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
        <div>
          <h3>함정</h3>
          <ul className="tq-list">{t.traps.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      </div>

      <h3>원전</h3>
      <p>
        {t.by}
        {t.link && <> <a href={t.link.url} target="_blank" rel="noopener noreferrer">{t.link.label}</a></>}
      </p>
      <p className="muted small">필요한 데이터: {needLabel}</p>
    </Modal>
  )
}
