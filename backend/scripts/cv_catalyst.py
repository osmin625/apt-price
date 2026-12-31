"""호재·악재 후보가 가격에 이미 얹혀 있는가, 그 뒤로 더 올랐는가 — **cv_model 과 같은 자로** 잰다.

사용법 (backend/ 에서, DB 사본에 `DATABASE_URL` 을 걸고):
    python -m scripts.cv_catalyst --table cat.csv --factor 예정역=plan_1km,plan_1_2km
    python -m scripts.cv_catalyst --table cat.csv --factor 허가구역=toheo --only change \\
        --subset border --fe pair --cut 2025-11

## 왜 필요한가

모델은 **지금 있는 것**(역까지 도보, 연식, 학교 거리 …)만 본다. 개통 예정 노선이나 정비사업
같은 호재·악재는 어디에도 없다. 넣기 전에 두 가지를 따로 물어야 한다.

1. **수준** — 그 호재가 지금 가격에 이미 얹혀 있는가. Stage 2 설계행렬에 후보 열을 더해
   표본 밖 가중 RMSE 가 주는지 본다. cv_model 이 요인을 넣을지 정하는 것과 같은 질문이다.
2. **변화** — 그 호재가 있는 단지가 **기간 안에 더 올랐는가.** 기간을 둘로 잘라 Stage 1 을
   따로 맞추고, 단지 고유값의 차이 Δα 를 같은 방식으로 교차검증한다. 수준에 없던 것이
   여기서 보이면 '반영되는 중' 이다.

둘을 섞으면 안 된다. 수준만 보면 "이미 비싸다" 와 "오르고 있다" 를 못 가르고, 변화만 보면
오래전에 다 반영된 호재를 없다고 읽는다.

## 후보 표

`complex_id` 와 후보 열(0/1 또는 수치)이 있는 CSV 다. `--factor 이름=열1,열2` 로 열 묶음을
하나의 후보로 잰다(거리대 더미처럼 같이 들어가야 뜻이 있는 것). 표에 없는 단지는 0 으로 본다
— 몇 곳이 없는지는 찍는다. 표가 어디서 왔는지, 좌표가 어림인지는 이 스크립트가 모른다.
기록할 때 같이 적는다.

## 구 단위 후보는 경계에서만 잰다

토지거래허가구역처럼 **구 전체**에 걸리는 것은 구 고정효과와 겹쳐 수준으로는 잴 수 없다.
변화로 재되, 지정된 구와 안 된 구가 맞닿은 곳의 단지만 남기고(`--subset`) 구 고정효과
대신 '어느 경계인가' 를 고정효과로 둔다(`--fe`). 그래도 지정된 쪽이 원래 더 오르던 곳일 수
있다 — `--start`·`--end`·`--cut` 으로 **지정 전 기간만 둘로 잘라** 같은 값을 재 보면
(위약) 지정 때문인지 원래 그랬는지가 갈린다. `--control-level` 은 앞 기간 α 를 통제한다
— 비싼 단지가 더 오른 기간에는 비싼 동네에 놓인 호재가 전부 '올랐다' 로 보이기 때문이다.

## 연식 곡선의 모양 탓인가 — `--base`

오래된 단지에 걸리는 후보(재건축 기대)는 연식 스플라인이 못 따라간 굴곡을 대신 먹을 수 있다.
`--base 열1,열2` 는 그 열을 **기준과 후보 양쪽에** 넣는다. 준공 구간 더미를 넣고도 후보가
남으면 모양 탓이 아니다.

## 읽는 법

변화율이 음수면 후보를 넣은 쪽이 낫다. 해당 단지가 수십 곳뿐인 후보(선도지구)는 교차검증이
거의 움직이지 않는다 — 그런 것은 계수와 95% 범위를 본다. 계수는 로그 차이를 % 로 바꾼 것이고
범위가 0 을 걸치면 방향도 말할 수 없다.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import math
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.db import SessionLocal  # noqa: E402
from app.realestate.services import hedonic  # noqa: E402
from scripts import cv_model  # noqa: E402


def _load_table(path: str) -> dict[int, dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        out = {int(r["complex_id"]): r for r in csv.DictReader(f)}
    if not out:  # 빈 표는 조용히 '효과 없음' 으로 읽힌다
        raise SystemExit(f"후보 표가 비었습니다: {path}")
    return out


def _columns(np, table, ids, cols: list[str]):
    """표의 열을 alpha 의 단지 순서로. (행렬, 표에 없는 단지 수)"""
    missing = 0
    M = np.zeros((len(ids), len(cols)))
    for i, cid in enumerate(ids):
        row = table.get(int(cid))
        if row is None:
            missing += 1
            continue
        for j, c in enumerate(cols):
            if c not in row:
                raise SystemExit(f"후보 표에 열이 없습니다: {c}")
            # 빈 칸을 0 으로 읽지 않는다. 눈으로 보려고 둔 원값 열(용적률 `far` 같은 것)은 없는
            # 단지가 빈 칸이라, 요인으로 주면 '용적률 0%' 인 단지가 수백 곳 생긴 채로 돈다.
            # 없는 값은 표를 만드는 쪽이 0 과 결측 더미로 적는다.
            try:
                M[i, j] = float(row[c])
            except (TypeError, ValueError):  # 칸이 모자란 줄은 None 으로 온다
                raise SystemExit(f"후보 표의 {c} 열이 숫자가 아닙니다(단지 {cid}: {row[c]!r}) — "
                                 "빈 칸은 0 으로 읽지 않는다. 없는 값은 0 과 결측 더미로 적는다") from None
    return M, missing


def _knots(alpha):
    nk = hedonic.knots_for(len(alpha))
    knots = {}
    for var in cv_model.ABLATABLE:
        if var in alpha.columns and alpha[var].notna().any():
            k = hedonic._knots(alpha[var].dropna().astype(float).to_numpy(), nk)
            if k:
                knots[var] = k
    return knots


def _cv(np, sm, X, F, y, w, folds: int, reps: int):
    """기준(X)과 후보를 더한 쪽([X F])의 겹별 가중 RMSE. 첫 회는 cv_model 의 그 겹이다."""
    XF = np.hstack([X, F])
    base, plus = [], []
    for rep in range(reps):
        fold = np.random.default_rng(cv_model.SEED + rep).permutation(len(y)) % folds
        for f in range(folds):
            tr, te = fold != f, fold == f
            for D, out in ((X, base), (XF, plus)):
                beta = sm.WLS(y[tr], D[tr], weights=w[tr]).fit().params
                e = y[te] - D[te] @ beta
                out.append(float(np.sqrt(np.average(e**2, weights=w[te]))))
    return base, plus


def _report(np, sm, label: str, X, y, w, factors, table, ids, folds: int, reps: int, base=()) -> None:
    if base:
        # 기준에 먼저 넣을 열. 후보가 '연식 곡선이 못 따라간 모양' 일 뿐인지 보려면 연식 구간
        # 더미를 기준에 넣고도 남는지를 봐야 한다 — 후보끼리 나란히 재서는 알 수 없다.
        B, _ = _columns(np, table, ids, list(base))
        keep = [j for j in range(B.shape[1]) if B[:, j].std() > 0]
        X = np.hstack([X, B[:, keep]])
        dead = [base[j] for j in range(len(base)) if j not in keep]
        print(f"   기준에 더한 열 {len(keep)}개(합쳐 {X.shape[1]}열): {','.join(base[j] for j in keep)}"
              + (f" · 전부 같은 값이라 뺀 열: {','.join(dead)}" if dead else ""))
    base_printed = False
    for name, cols in factors:
        F, missing = _columns(np, table, ids, cols)
        live = [j for j in range(F.shape[1]) if F[:, j].std() > 0]
        if not live:
            print(f"   [{name}] 이 표본에는 해당 단지가 없거나 전부 같은 값이다 — 잴 수 없다")
            continue
        F, cols_live = F[:, live], [cols[j] for j in live]
        # 기준 설계와 겹치는 후보(구 단위 지정 + 구 고정효과)는 오류 없이 뜻 없는 계수가 나온다
        # — WLS 가 pinv 로 최소노름 해를 내기 때문이다. 허가구역을 수준으로 넣자 겹별 RMSE 는
        # 기준과 같은데 '+56% (95% +45 ~ +68)' 가 찍혔다. 기준 설계는 상수 열이 둘이라
        # (cv_model._design) 늘 rank 가 하나 모자라므로, 후보가 rank 를 올리는지로 본다.
        if np.linalg.matrix_rank(np.hstack([X, F])) - np.linalg.matrix_rank(X) < F.shape[1]:
            print(f"   [{name}] 기준 설계(고정효과)와 겹쳐 잴 수 없다 — 경계만 남겨(--subset) 묶음 고정효과(--fe)로 잰다")
            continue
        base, plus = _cv(np, sm, X, F, y, w, folds, reps)
        if not base_printed:
            print(f"   기준 가중 RMSE {np.mean(base):.5f} ({folds}겹 x {reps}회) · 첫 회 겹별 "
                  + " ".join(f"{e:.4f}" for e in base[:folds]))
            base_printed = True
        better = sum(1 for a, b in zip(plus, base) if a < b * (1 - 1e-9))
        print(f"   [{name}] 변화 {(np.mean(plus) / np.mean(base) - 1) * 100:+.2f}% · 나아진 겹 "
              f"{better}/{folds * reps} · 첫 회 겹별 " + " ".join(f"{e:.4f}" for e in plus[:folds])
              + (f" · 표에 없는 단지 {missing}곳" if missing else ""))
        # 계수는 전체로 한 번. 겹이 못 보는 작은 집단은 여기서 읽는다.
        res = sm.WLS(y, np.hstack([X, F]), weights=w).fit(cov_type="HC1")
        for j, c in enumerate(cols_live):
            b, s = float(res.params[X.shape[1] + j]), float(res.bse[X.shape[1] + j])
            n = int((F[:, j] != 0).sum())
            print(f"        {c:<14} 해당 {n:>4}곳 · {(math.exp(b) - 1) * 100:+6.2f}% "
                  f"(95% {(math.exp(b - 1.96 * s) - 1) * 100:+.2f} ~ {(math.exp(b + 1.96 * s) - 1) * 100:+.2f})")
    if not base_printed:
        print(f"   {label}: 잴 후보가 없다")


def run_level(rows, months_label: str, key: str, factors, table, folds: int, reps: int, base=()) -> None:
    import numpy as np
    import statsmodels.api as sm

    fit = hedonic.fit(rows, spec=key)
    alpha = fit["alpha"].reset_index(drop=True)
    X = cv_model._design(hedonic, alpha, hedonic.SPECS[key], _knots(alpha)).to_numpy()
    y = alpha["alpha"].astype(float).to_numpy()
    w = 1.0 / (alpha["se_alpha"].astype(float).to_numpy() ** 2 + float(fit["tau"]) ** 2)
    print(f"== 수준 · {months_label} · {key} · 단지 {len(alpha):,}곳 · 열 {X.shape[1]}")
    _report(np, sm, "수준", X, y, w, factors, table, alpha["complex_id"].tolist(), folds, reps, base)
    print()


def run_change(rows, start: str, cut: str, end: str, factors, table, folds: int, reps: int,
               subset: str | None, fe: str | None, control_level: bool = False, base=()) -> None:
    import numpy as np
    import pandas as pd
    import statsmodels.api as sm

    early = [r for r in rows if start <= r["deal_ym"] < cut]
    late = [r for r in rows if cut <= r["deal_ym"] < end]
    # 두 쪽을 따로 맞춘다. α 는 쪽마다 기준 달이 달라 상수만큼 어긋나는데, 그 상수는 Δα 의
    # 절편으로 들어가 후보 계수에는 닿지 않는다.
    a0 = hedonic.fit(early, spec="M2")["alpha"]
    a1 = hedonic.fit(late, spec="M2")["alpha"]
    m = a1.merge(a0[["complex_id", "alpha", "se_alpha"]], on="complex_id", suffixes=("", "_early"))
    note = f"앞 {len(a0):,}곳 · 뒤 {len(a1):,}곳 · 양쪽 다 {len(m):,}곳"
    for col in (subset, fe):
        # 열 이름을 틀리면 --fe 는 고정효과가 하나도 없는 회귀가, --subset 은 빈 표본이 된다.
        if col and col not in next(iter(table.values())):
            raise SystemExit(f"후보 표에 열이 없습니다: {col}")
    if subset:
        keep = [int(c) in table and float(table[int(c)].get(subset) or 0) != 0 for c in m["complex_id"]]
        m = m.loc[keep]
        note += f" · '{subset}' 만 {len(m):,}곳"
    if fe:
        # 묶음이 빈 단지는 전부 '' 라는 한 묶음이 된다 — 구 고정효과를 뺀 채로 경계 밖 단지가
        # 지역 구분 없이 한 집단으로 견줘진다. 빼고 몇 곳인지 찍는다.
        has = [bool(table.get(int(c), {}).get(fe)) for c in m["complex_id"]]
        if not all(has):
            note += f" · 묶음 '{fe}' 가 빈 {len(has) - sum(has):,}곳 제외"
            m = m.loc[has]
    m = m.reset_index(drop=True)
    if len(m) < 50:
        raise SystemExit(f"표본이 {len(m)}곳뿐이다 — --subset·--fe 열과 기간을 확인할 것")

    spec = hedonic.SPECS["M2"]
    if fe:
        # 구 FE 를 빼고 표의 묶음 열로 바꾼다 — 경계마다 따로 견주려고.
        spec = dataclasses.replace(spec, use_sgg_fe=False, use_umd_fe=False)
    X = cv_model._design(hedonic, m, spec, _knots(m))
    if fe:
        lab = pd.Series([table.get(int(c), {}).get(fe, "") for c in m["complex_id"]])
        d = pd.get_dummies(lab, prefix="fe", dtype=float, drop_first=True)
        if d.shape[1] == 0:
            raise SystemExit(f"묶음 '{fe}' 가 하나뿐이다 — 고정효과가 되지 않는다")
        d.index = X.index
        X = pd.concat([X, d], axis=1)
    if control_level:
        # 비싼 단지가 더 오른 기간이면 '비싼 동네에 놓인 호재' 는 전부 오른 것으로 보인다.
        # 앞 기간 α 를 통제해 그 몫을 뺀다. 다만 α 의 추정오차가 Δα 에 부호를 바꿔 들어가
        # 계수가 음(-)으로 치우치므로(평균 회귀) 이 판은 대조용이다 — 본 판을 대신하지 않는다.
        X = X.assign(alpha_early=m["alpha_early"].astype(float).to_numpy())
    X = X.to_numpy()
    y = (m["alpha"] - m["alpha_early"]).astype(float).to_numpy()
    se2 = (m["se_alpha"] ** 2 + m["se_alpha_early"] ** 2).astype(float).to_numpy()
    # τ² 는 hedonic._tau_squared 와 같은 식 — 기준 설계의 OLS 잔차 분산에서 표본오차 평균을 뺀다.
    resid = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
    tau2 = max(0.0, float(resid @ resid) / max(len(y) - np.linalg.matrix_rank(X), 1) - float(se2.mean()))
    w = 1.0 / (se2 + tau2)

    print(f"== 변화 · {start} ~ {cut} 대 {cut} ~ {end} (끝 달 제외) · {note}")
    print(f"   Δα 표준편차 {y.std():.4f} · 열 {X.shape[1]} · τ {math.sqrt(tau2):.5f}"
          + (f" · 고정효과 '{fe}'" if fe else " · 구 고정효과") + (" · 앞 기간 α 통제" if control_level else ""))
    _report(np, sm, "변화", X, y, w, factors, table, m["complex_id"].tolist(), folds, reps, base)
    print()


def main() -> int:
    ap = argparse.ArgumentParser(description="호재·악재 후보를 수준과 변화로 잰다")
    ap.add_argument("--table", required=True, help="complex_id 와 후보 열이 있는 CSV")
    ap.add_argument("--factor", action="append", required=True,
                    help="이름=열1,열2 (반복 가능). 열 묶음이 한 후보다")
    ap.add_argument("--only", choices=("level", "change"))
    ap.add_argument("--months", type=int, default=12, help="수준을 잴 최근 개월 수")
    ap.add_argument("--spec", nargs="+", default=["M2", "M3"])
    ap.add_argument("--start", default="0000-00", help="변화의 앞 기간 시작(YYYY-MM)")
    ap.add_argument("--cut", default="2025-11", help="앞·뒤를 가르는 달 — 이 달부터 뒤")
    ap.add_argument("--end", default="9999-99", help="뒤 기간 끝(이 달은 빠진다)")
    ap.add_argument("--subset", help="변화: 이 열이 0 이 아닌 단지만")
    ap.add_argument("--fe", help="변화: 구 고정효과 대신 쓸 묶음 열")
    ap.add_argument("--control-level", action="store_true",
                    help="변화: 앞 기간 α 를 통제한다(비싼 곳이 더 오른 몫을 뺀 대조)")
    ap.add_argument("--base", default="", help="기준에도 넣을 열(쉼표) — 이것을 통제하고도 후보가 남는지")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--reps", type=int, default=5)
    args = ap.parse_args()

    if not hedonic.available():
        print("모델 의존성이 없습니다. pip install -r requirements.txt")
        return 1
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    warnings.filterwarnings("ignore")

    factors = []
    for f in args.factor:
        name, _, cols = f.partition("=")
        if not cols:
            raise SystemExit(f"--factor 는 이름=열1,열2 꼴이다: {f}")
        factors.append((name, cols.split(",")))
    table = _load_table(args.table)
    base = tuple(c for c in args.base.split(",") if c)
    print(f"{args.folds}겹 x {args.reps}회 · 시드 {cv_model.SEED} · 후보 표 {len(table):,}곳\n")

    if args.only != "change" and (args.subset or args.fe):
        print("--subset·--fe 는 변화에만 쓴다 — 수준은 건너뛴다\n")
        args.only = "change"
    if args.only != "change":
        with SessionLocal() as db:
            rows = hedonic.load_rows(db, months=args.months)
        for key in args.spec:
            run_level(rows, f"최근 {args.months}개월", key, factors, table, args.folds, args.reps, base)
    if args.only != "level":
        with SessionLocal() as db:
            rows = hedonic.load_rows(db, months=600)  # 있는 것 전부. 기간은 --start·--end 로 자른다
        run_change(rows, args.start, args.cut, args.end, factors, table,
                   args.folds, args.reps, args.subset, args.fe, args.control_level, base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
