"""단지 지번으로 건축물대장 총괄표제부(한 동짜리는 표제부)를 받아 `bld_recaps` 에 담고,
**비어 있는 세대수를 메우고 용적률·세대당 대지를 적는다.**

사용법:
    python -m scripts.ingest_bld_recap                  # 아직 안 물은 단지와 '0건' 이던 단지(처음은 두 시간 반쯤)
    python -m scripts.ingest_bld_recap --refetch        # 전부 다시 묻는다
    python -m scripts.ingest_bld_recap --district 41113 --limit 50
    python -m scripts.ingest_bld_recap --check          # 받지 않고 대조·채우기만 다시
    python -m scripts.ingest_bld_recap --check --csv far.csv   # 단지별 표(cv_catalyst 의 후보 표)

테이블이 없으면 먼저 `python -m scripts.migrate`. 법정동 전수 표제부(`scripts/ingest_bldrgst.py`)
가 먼저 있어야 한다 — 세대수를 그것과 대조한다.

## 왜 받나

세대수는 K-apt 에서만 왔는데 K-apt 는 의무관리대상 단지만 주고, 준 것도 이름이 맞는 단지에만
붙는다 — 단지의 3분의 2 가 비어 있었다(그 절반 가까이는 K-apt 에 있는데 이름으로 못 붙인 곳이다). 모델은 그 단지들을 중앙값으로 메우고 결측 표시자 하나로 받았다
(`hedonic._stage2_design`). 대장에는 한 동짜리 단지까지 세대수가 있다.

같은 줄에 용적률·대지면적도 온다. `Complex.far_pct`·`land_hh_m2` 로 적고 모델의 요인이 된다
(잰 기록은 [docs/model/density.md](../../docs/model/density.md)). 출처가 대장 하나라 세대수처럼
주인을 가를 일이 없다 — 매번 규칙이 말하는 값으로 맞추고, 못 믿게 되면 비운다. `--csv` 는 그것을
재던 후보 표를 낸다.

## K-apt 값은 덮지 않는다

`Complex.household_count` 가 비어 있을 때만 채우고, 채운 값을 `BldRecap.filled_hh` 에 남긴다.
다음 실행은 '지금 값이 내가 채운 값과 같은가' 로 제 것을 알아본다. K-apt 가 나중에 그 단지에
세대수를 쓰면 `ingest_kapt` 가 그 표시를 지운다(둘은 대부분 같은 수라 값만 봐서는 못 가른다).
규칙이 바뀌어 못 믿게 된 제 값은 도로 비운다.

## 조용히 틀리지 않게 — 매 실행 검사한다

- **접속 오류는 멈춘다.** 처음 받을 때 접속 오류를 '0건' 으로 적었다가 용인 세 구 351곳이
  통째로 '대장 없음' 이 됐다. 지금은 올리고, 받은 데까지 커밋한 뒤 종료 코드 1 로 끝난다
  (다시 돌리면 이어 받는다). 그 필지의 응답만 앞뒤가 안 맞는 것(`LotError`)은 `skip='odd'` 로 적고
  건너뛴다 — 거기서 멈추면 매 실행이 같은 단지 앞에서 끝난다. 다음 실행에서 다시 묻는다.
- **'0건' 이 이어지면 멈춘다.** 이 API 는 있는 것도 0 으로 준다. 정상일 때 '0건' 은 흩어져
  있어 id 순으로 둘이 붙은 적도 없다. 새로 물은 단지가 `NONE_RUN_MAX` 곳 연달아 '0건' 이면
  빈 응답 구간이다.
- **'0건' 은 굳히지 않는다.** '0건' 이던 단지, 총괄표제부는 왔는데 동별 표제부가 비었던 단지는
  실행마다 다시 묻는다. 반대로 받아 둔 대장이 있던 단지가 '0건' 으로 돌아오거나 총괄표제부가
  표제부로 내려앉으면 **덮지 않는다** — 대장은 사용승인 뒤로 없어지지 않는다.
- **한 구에 '0건' 이 몰리면 실패다.** 정상일 때 가장 높은 구가 2.9% 였다(103곳 중 3곳). 건너뛴 곳,
  받은 대장의 주소가 물은 지번과 다른 곳, 전수 표제부에 그 필지가 없는 곳도 구마다 본다.
- **K-apt 와 견준다.** K-apt 값이 있는 단지에서 대장 세대수가 5% 안에 드는 비율을 전체와
  구별·종류별로 본다. **크게 틀린 것도 분모에 넣는다** — 예전에는 '2배 넘게 다름' 으로 먼저 버린
  뒤에 세어서, 한 구가 통째로 남의 대장을 받아도 통과했다. K-apt 값이 있는 단지는 정의상 채우지
  않는 단지라, 채울 단지에서는 K-apt 전수를 지번으로 붙여 따로 잰다.
- **전수 표제부·실거래의 동·K-apt 전수와 어긋나는 값은 안 쓴다**(`services/bld_recap.py`
  머리말). 전수에 그 필지가 없으면 채우지 않는다. 모자라게 받은 전수는 건너뛰고 그 앞의 온전한 것을 쓴다.
- **대조를 통과한 비율이 무너져도 실패다.** 대장은 멀쩡한데 견주는 쪽(전수 합·거래의 동 이름)이
  망가지면 K-apt 와 어긋나는 값은 하나도 안 나온다 — 통과하는 단지가 없어질 뿐이고, 채우기는
  이미 채운 값을 전부 비운 채 성공으로 끝난다.
- **밀도도 같은 까닭으로 붙은 비율을 본다.** 대장에서 용적률 칸만 비어 오면 세대수 검사는 전부
  통과하고, 두 요인은 결측 표시자만 남은 채 조용히 사라진다.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, inspect, select  # noqa: E402

from app.core.db import SessionLocal, engine  # noqa: E402
from app.realestate.clients import bldrgst as br  # noqa: E402
from app.realestate.clients.molit import DISTRICTS  # noqa: E402
from app.realestate.models import BldRecap, BldRun, BldUnit, Complex, KaptUnit, Trade  # noqa: E402
from app.realestate.services import bld_recap as rule  # noqa: E402

# 한 구에서 '대장 0건' 이 이 비율을 넘으면 그 구는 빈 응답을 받은 것이다. 정상일 때 가장 높은
# 구가 2.9% 였다. 단지가 적은 구는 두세 곳으로도 넘으므로 `NONE_MIN_N` 곳 이상인 구만, 그리고
# `NONE_MIN` 곳 이상일 때만 본다 — 과천은 단지가 스무 곳이라 정말 없는 세 곳이면 13% 다. 정말
# 없는 단지는 다시 물어도 '0건' 이라, 그 셋이 전체 채우기를 영영 막는다.
# 법정동을 못 찾은 곳, 받은 줄의 주소가 물은 지번과 다른 곳(정상일 때 0곳), 전수 표제부에 그
# 필지가 없는 곳(가장 높은 구가 4.7%)도 같은 문턱으로 본다. 전체 비율로만 보면 작은 구 하나의
# 전수가 통째로 비어도 5% 안이라 통과하고, 채운 값이 조용히 비워진다.
NONE_MAX = 0.10
NONE_MIN_N = 20
NONE_MIN = 5

# 새로 물은 단지가 이만큼 연달아 '0건' 이면 멈춘다. 받은 2,497곳에서 id 순으로 '0건' 이
# 둘 붙은 적이 없다(가장 가까운 두 곳의 id 차가 3). 구별 비율만 보면 큰 구에서는 24곳이
# 연달아 비어도 10% 아래라 통과했다.
NONE_RUN_MAX = 5

# K-apt 세대수와 5% 안에서 맞는 비율의 하한. 크게 틀린 것까지 분모에 넣어 97.3% 였다.
# 한 구가 통째로 남의 대장을 받으면 전체가 90% 아래로, 그 구는 10% 아래로 떨어진다.
# 구별로는 이름으로 붙은 쌍과 지번으로 붙은 쌍을 더해서 센다 — 화성 만세구·병점구는 이름으로 붙은
# K-apt 단지가 하나도 없어, 이름 쌍만 세면 그 두 구는 통째로 틀려도 아무 데서도 안 걸린다.
# 대조하기 전의 값으로 센다(대조한 뒤의 값은 어긋난 것이 먼저 빠진다). 멀쩡한 구의 최저는
# 90%(병점구 61쌍 중 55)다. 하한을 그보다 낮게 두는 것은 스무 쌍짜리 구가 두세 곳에 흔들리지 않게 하려는 것이다.
MATCH_TOL = 0.05
MATCH_MIN = 0.90
MATCH_MIN_N = 50
DIST_MATCH_MIN = 0.70
DIST_MIN_N = 20

# 대조를 다 통과해 '채울 값' 이 된 것이 K-apt 와 맞는 비율의 하한.
FILL_MATCH_MIN = 0.97

# 같은 것을 받은 종류(총괄·표제부)별로. 섞어서만 보면 표제부 단지가 따로 무너져도 안 보인다 —
# K-apt 가 붙는 표제부 단지는 55곳뿐이라 17곳이 틀려도 전체는 97% 다. 표본이 작아 하한을 낮게 둔다.
KIND_MATCH_MIN = 0.90

# 대장에 세대수가 있는 단지 중 대조를 다 통과하는 비율의 하한 — 전체와 구별. 잰 값은 전체 95%,
# 가장 낮은 권선구가 89%(190곳 중 169)다. 전수 합을 절반으로 줄여 보면 0%, 거래의 동 이름 앞에
# 숫자를 하나 붙여 보면 35%, 한 구의 전수만 절반이면 그 구가 0~2% 로 떨어진다.
PASS_MIN = 0.85
DIST_PASS_MIN = 0.70

# 받은 대장에서 용적률이 읽히는 비율의 하한 — 전체와 구별. 잰 값은 전체 83%, 가장 낮은 군포시·동안구가
# 66%다. 1기 신도시가 있는 구가 낮다 — 1990년대 초 대장은 대지면적 칸이 비어 있는 곳이 많다. 전체
# 하한은 그 구보다 낮아야 한다. 0.70 이던 때는 빈 DB 에서 두 구 중 하나만 받으면 멀쩡한 대장이 실패했다.
FAR_MIN = 0.60
DIST_FAR_MIN = 0.45

# 채울 단지의 대장이 K-apt 전수의 그 지번 단지와 다른 비율의 상한. 잰 값은 5%(694곳 중 34곳)다 —
# 대부분 K-apt 가 1·2단지를 묶어 관리하는 곳의 한쪽이거나 대장이 두 단지를 합쳐 적은 곳이다.
KAPT_LOT_OFF_MAX = 0.15

# 대장을 받았는데 법정동 전수 표제부에 그 필지의 공동주택 세대수가 없는 단지의 비율. 정상일 때
# 2,467곳 중 32곳(대부분 주용도가 업무시설로 적힌 주상복합)이다. 이보다 많으면 전수가 비었거나
# 낡은 것이고, 그대로 두면 채운 값이 무더기로 비워진다.
CENSUS_MISS_MAX = 0.05

# 남은 호출이 이보다 적으면 멈춘다. 같은 키로 법정동 전수(`ingest_bldrgst`, 3,000콜)도 돈다.
QUOTA_FLOOR = 300

COMMIT_EVERY = 50

# 대장에 견줄 세대수가 아예 없는 까닭. K-apt 대조의 분모에서 뺀다 — 잘못 짚은 것이 아니다.
NO_VALUE = {"세대수 빔", "공동주택 동 없음", "주용도가 공동주택이 아님", "대장 없음", "한 지번에 단지 여럿",
            "총괄표제부 여러 개"}


def _lot_key(cx: Complex) -> tuple[str, str, str]:
    return (cx.sgg_cd, cx.umd_nm, cx.jibun)


def shared_lots(db) -> set[tuple[str, str, str]]:
    """단지가 둘 이상 올라앉은 (시군구, 법정동, 지번)."""
    seen = collections.Counter(
        (sgg, umd, jb) for sgg, umd, jb in db.execute(
            select(Complex.sgg_cd, Complex.umd_nm, Complex.jibun)) if jb)
    return {k for k, n in seen.items() if n > 1}


def _mine(cx: Complex, rec: BldRecap) -> bool:
    """지금 세대수가 이 적재가 채운 값인가."""
    return bool(rec.filled_hh) and cx.household_count == rec.filled_hh


def fetch(db, districts: list[str], refetch: bool, limit: int | None) -> tuple[int, str | None, int]:
    """안 물은 단지와 '0건' 이던 단지를 묻는다. (이번에 물은 수, 멈춘 까닭, 덮지 않고 둔 수)"""
    ix = rule.bjdong_index()
    have = {r.complex_id: r for r in db.execute(select(BldRecap)).scalars()}
    def want(cx: Complex) -> str:
        rec = have.get(cx.id)
        if refetch or rec is None or rec.skip:
            return "all"
        # 처음에는 총괄표제부에 빈 칸이 있을 때만 동별 표제부를 받았다. 지금은 늘 받는다 —
        # 동 이름과 층수가 있어야 거래와 견줄 수 있다. 그때 받은 줄은 표제부만 더 묻는다.
        # '[]'(지난번에 물었는데 비어 있었다)도 다시 묻는다 — '0건' 을 굳히지 않는 것과 같다.
        return "titles" if rec.kind == "recap" and not rule.rows_of(rec.title_json) else ""

    def turn(item: tuple[Complex, str]) -> tuple:
        # 안 물은 단지 → 표제부만 → '0건' 이던 단지 순. id 순으로만 두면 새 단지는 id 가 가장 커서
        # 맨 뒤고, 매번 다시 묻는 '0건' 서른 곳이 앞을 막아 `--limit 30` 은 새 단지에 영영 안 닿는다.
        # 묶음 안에서는(`--refetch` 는 전부가 한 묶음) 물은 지 오래된 것부터 — 나눠 돌려도 다음
        # 것으로 넘어간다. id 순이면 `--limit 3` 은 '0건' 서른 곳의 앞 세 곳만 영영 다시 묻는다.
        cx, w = item
        rec = have.get(cx.id)
        if rec is None:
            return 0, dt.datetime.min, cx.id
        return (1 if refetch or w == "titles" else 2), rec.fetched_at or dt.datetime.min, cx.id

    todo = sorted(((cx, w) for cx in db.execute(
        select(Complex).where(Complex.sgg_cd.in_(districts))).scalars() if (w := want(cx))), key=turn)
    if limit is not None:
        todo = todo[:limit]
    again = sum(1 for cx, w in todo if w == "all" and cx.id in have)
    more = sum(1 for _, w in todo if w == "titles")
    print(f"물을 단지 {len(todo):,}곳 (다시 묻는 {again:,}곳 · 표제부만 더 묻는 {more:,}곳 · 이미 받은 {len(have):,}곳)")

    dump = lambda r: json.dumps(r, ensure_ascii=False) if r else ""  # noqa: E731
    done, rem, stop, kept, run = 0, None, None, 0, 0
    odd: list[str] = []     # 응답의 앞뒤가 안 맞아 건너뛴 단지
    odd_run = 0

    def tick() -> str | None:
        if done % COMMIT_EVERY == 0:
            db.commit()
            print(f"  {done:,}/{len(todo):,} · 남은 호출 {rem}", flush=True)
        if isinstance(rem, str) and rem.isdigit() and int(rem) < QUOTA_FLOOR:
            return f"남은 호출이 {rem} 이라 멈춤 — 내일 다시 돌리면 이어 받는다"
        return None

    def empty_run(cx: Complex) -> str:
        return (f"{cx.name}({cx.id}) 까지 {run}곳이 연달아 '대장 0건' 이라 멈춤 — 빈 응답 구간입니다. "
                "잠시 뒤 다시 돌리면 이어서 묻는다")

    def skip_lot(cx: Complex, exc: Exception) -> str | None:
        """그 필지만의 오류면 적어 두고 넘어간다. 이어지면 필지 탓이 아니다.

        적지 않으면 그 단지는 다음 실행에서도 '안 물은 단지' 라 맨 앞에 선다. 처음에는 흩어져 있던
        다섯 곳이 다음 실행에서는 나란히 서고, 매 실행이 그 다섯에서 끝나 새 단지에 영영 안 닿는다.
        받아 둔 대장이 있으면 줄은 그대로 두고 표시만 한다. 지난번에도 이상했던 곳은 세지 않는다.
        """
        nonlocal odd_run
        odd.append(f"{cx.name}({cx.id}) {exc}")
        rec = have.get(cx.id)
        odd_run += rec is None or rec.skip != "odd"
        if rec is None:
            rec = have[cx.id] = BldRecap(complex_id=cx.id, filled_hh=0, sigungu_cd=cx.sgg_cd,
                                         bjdong_cd=ix.get((cx.sgg_cd, cx.umd_nm)) or "")
            db.add(rec)
        rec.skip = "odd"
        rec.fetched_at = dt.datetime.now()  # 안 적으면 오래된 것부터 물을 때 늘 맨 앞에 남는다
        return (f"{odd_run}곳이 연달아 응답의 앞뒤가 안 맞아 멈춤 — {odd[-1]}. 잠시 뒤 다시 돌리면 이어서 묻는다"
                if odd_run >= NONE_RUN_MAX else None)

    for cx, what in todo:
        rec = have.get(cx.id)
        if what == "titles":
            try:
                titles, rem = br.fetch_lot_titles(rec.sigungu_cd, rec.bjdong_cd, rec.plat_gb, rec.bun, rec.ji)
            except br.LotError as exc:
                if (stop := skip_lot(cx, exc)):
                    break
                continue
            except br.BldError as exc:
                stop = f"{cx.name}({cx.id}) 에서 멈춤 — {exc}. 받아 둔 것으로 채우기만 하려면 --check"
                break
            odd_run = 0
            rec.fetched_at = dt.datetime.now()
            # 총괄표제부가 있는 필지에 동별 표제부가 없는 일은 받은 1,752곳 중에 없었다. 빈 것은
            # 빈 응답이다. '[]' 로 적어 두되 다음에 또 묻고, 처음 빈 것은 '0건' 이 이어지는지에
            # 센다(지난번에도 비었던 곳은 안 센다 — 정말 없는 필지가 있으면 거기서 영영 멈춘다).
            if titles:
                rec.title_json, run = dump(titles), 0
            else:
                run += rec.title_json == ""
                rec.title_json = "[]"
            done += 1
            if run >= NONE_RUN_MAX:
                stop = empty_run(cx)
                break
            if (stop := tick()):
                break
            continue
        had = bool(rec and rec.kind)
        lot = rule.parse_jibun(cx.jibun)
        code = ix.get((cx.sgg_cd, cx.umd_nm))
        vals = {"sigungu_cd": cx.sgg_cd, "bjdong_cd": code or "", "plat_gb": lot.plat_gb if lot else "0",
                "bun": lot.bun if lot else "", "ji": lot.ji if lot else "",
                "kind": "", "skip": "", "recap_json": "", "title_json": "",
                "fetched_at": dt.datetime.now()}
        if lot is None:
            vals["skip"] = "lot"
        elif code is None:
            vals["skip"] = "dong"
        else:
            try:
                kind, rows, rem = br.fetch_lot(cx.sgg_cd, code, lot.plat_gb, lot.bun, lot.ji)
                titles: list[dict] = []
                if kind == "recap":
                    titles, rem = br.fetch_lot_titles(cx.sgg_cd, code, lot.plat_gb, lot.bun, lot.ji)
            except br.LotError as exc:
                if (stop := skip_lot(cx, exc)):
                    break
                continue
            except br.BldError as exc:
                stop = f"{cx.name}({cx.id}) 에서 멈춤 — {exc}. 받아 둔 것으로 채우기만 하려면 --check"
                break
            odd_run = 0
            vals["kind"] = kind
            vals["skip"] = "" if kind else "none"
            vals["recap_json"] = dump(rows if kind == "recap" else [])
            vals["title_json"] = dump(rows) if kind == "title" else (dump(titles) or "[]") if kind == "recap" else ""
            old_titles = rec.title_json if rec is not None and rule.rows_of(rec.title_json) else ""
            # '0건' 이 이어지는가. 지난번에도 '0건' 이던 단지는 세지 않는다 — 정말 없는 곳이다. 그래서
            # 처음 묻는 곳과 받아 둔 대장이 있던 곳만 센다. `skip` 이 'none' 인지로 가르면, 응답이
            # 이상했던 날 'odd' 로 덮인 '정말 없는 곳' 들이 다음 날 빈 응답 구간으로 보여 거기서 멈춘다.
            # 총괄은 왔는데 동별 표제부만 빈 것도 센다(위의 '표제부만 더 묻는' 길과 같은 까닭).
            if kind == "recap" and not titles:
                run += rec is None or rec.title_json != "[]"
                if old_titles:
                    vals["title_json"] = old_titles  # 받아 둔 표제부를 빈 응답으로 덮지 않는다
            elif kind:
                run = 0
            elif rec is None or had:
                run += 1
        done += 1
        if had and (not vals["kind"] or (rec.kind == "recap" and vals["kind"] == "title")):
            # 받아 둔 대장이 있던 단지가 '0건'(또는 못 묻는 지번)이 됐다. 대장은 사용승인 뒤로
            # 없어지지 않는다 — 빈 응답이다. 덮으면 다음 채우기가 세대수까지 비운다.
            # 총괄표제부를 받아 둔 단지가 표제부만 돌아온 것도 같다. 총괄 호출만 비었던 것이고,
            # 덮으면 총괄이 '전수 표제부 합과 다름' 으로 버려지던 단지가 표제부 합으로 채워진다
            # (표제부 합은 전수와 같은 줄이라 늘 맞는다).
            # 물은 날은 적는다. 안 적으면 `--refetch` 가 오래된 것부터 물을 때 이런 단지들이 맨 앞에
            # 몰려, 다섯 곳이 연달아 비는 순간 빈 응답 구간으로 보고 거기서 영영 멈춘다.
            rec.fetched_at = vals["fetched_at"]
            rec.skip = ""
            kept += 1
        else:
            if rec is None:
                rec = BldRecap(complex_id=cx.id, filled_hh=0)
                db.add(rec)
                have[cx.id] = rec
            for k, v in vals.items():
                setattr(rec, k, v)
        if run >= NONE_RUN_MAX:
            stop = empty_run(cx)
            break
        if (stop := tick()):
            break
    db.commit()
    if odd:
        print(f"[!] 응답의 앞뒤가 안 맞아 건너뛴 단지 {len(odd):,}곳 — 다음 실행에서 다시 묻는다: " + " · ".join(odd[:5]))
    return done, stop, kept


def evidence(db) -> dict[int, tuple[bool, rule.Evidence]]:
    """단지마다 (한 지번에 단지 여럿인가, 세대수를 견줄 근거). 받은 대장이 있는 단지만."""
    shared = shared_lots(db)
    recs = {r.complex_id: r for r in db.execute(select(BldRecap)).scalars()}
    cxs = [cx for cx in db.execute(select(Complex)).scalars() if cx.id in recs]
    owned: dict[tuple[str, str], set[rule.Lot]] = collections.defaultdict(set)
    for cx in cxs:
        lot = rule.parse_jibun(cx.jibun)
        if lot and recs[cx.id].bjdong_cd:
            owned[(cx.sgg_cd, recs[cx.id].bjdong_cd)].add(lot)
    # 법정동마다 **온전히 받은** 마지막 스냅샷. 줄의 last_seen 최댓값으로 잡지 않는다 —
    # `ingest_bldrgst` 는 기대한 줄 수와 받은 수가 달라도 받은 줄의 날짜를 올리므로, 한 쪽이 빠진
    # 스냅샷이 '최근' 이 되면 안 온 줄이 말소된 건축물로 읽힌다(`rule.Census` 머리말). 기대 0·받음 0
    # 도 온전한 것이 아니다 — 이 API 는 있는 것도 0 으로 줘서, 세류동(5,565동)이 한 번 0 으로 오면
    # 그 동네의 채운 세대수가 전부 비워진다. 동 하나로는 구별 검사에도 안 걸린다.
    latest = {(sgg, bjd): day or "" for sgg, bjd, day in db.execute(select(
        BldRun.sigungu_cd, BldRun.bjdong_cd, func.max(BldRun.taken_on)).where(
        BldRun.expected == BldRun.fetched, BldRun.expected > 0).group_by(BldRun.sigungu_cd, BldRun.bjdong_cd))}
    census = rule.Census(db.execute(select(
        BldUnit.sigungu_cd, BldUnit.bjdong_cd, BldUnit.plat_plc, BldUnit.bld_nm, BldUnit.main_purps,
        BldUnit.hhld_cnt, BldUnit.use_apr_day, BldUnit.last_seen).where(
        BldUnit.main_purps.like("%공동주택%"))).all(), owned, latest)
    dongs: dict[int, set[str]] = collections.defaultdict(set)
    for cid, dong in db.execute(select(Trade.complex_id, Trade.apt_dong).where(
            Trade.apt_dong.isnot(None)).group_by(Trade.complex_id, Trade.apt_dong)):
        if dong and dong.strip():
            dongs[cid].add(dong)
    # K-apt 전수의 그 지번 단지. 이름으로 우리 단지에 붙은 것은 뺀다 — 그 값은 이미
    # `household_count` 에 있거나(제 단지), 다른 단지의 것이다.
    linked = set(db.execute(select(Complex.kapt_code).where(Complex.kapt_code.isnot(None))).scalars())
    kapt: dict[tuple[str, str, rule.Lot], list[tuple[int, int]]] = collections.defaultdict(list)
    for code, sgg, addr, hh, year in db.execute(select(
            KaptUnit.kapt_code, KaptUnit.sgg_cd, KaptUnit.address, KaptUnit.household_count, KaptUnit.build_year)):
        at = rule.addr_lot(addr) if hh and year and code not in linked else None
        if at:
            kapt[(sgg, *at)].append((year, hh))
    out = {}
    for cx in cxs:
        rec = recs[cx.id]
        plcs = {str(r.get("platPlc") or "") for r in rule.rows_of(rec.recap_json) + rule.rows_of(rec.title_json)}
        lot_hh, orphan = census.evidence(cx.sgg_cd, rec.bjdong_cd, plcs)
        lot = rule.parse_jibun(cx.jibun)
        umd = (cx.umd_nm or "").split()
        near = kapt.get((cx.sgg_cd, umd[-1], lot), []) if lot and umd else []
        same = tuple(hh for year, hh in near if cx.build_year and abs(year - cx.build_year) <= rule.YEAR_SLACK)
        wrong = any(rule.plc_lot(p) != lot or umd[-1:] and umd[-1] not in p.split() for p in plcs if p.strip())
        out[cx.id] = (_lot_key(cx) in shared,
                      rule.Evidence(lot_hh, orphan, frozenset(dongs.get(cx.id, ())), cx.max_floor, same, wrong))
    return out


def readings(db, ev: dict | None = None, *, kapt_guard: bool = True) -> dict[int, rule.Reading]:
    """받은 줄을 규칙으로 읽는다. 단지마다 하나.

    `kapt_guard=False` 는 K-apt 값과 견주지 않고 읽는다 — `audit` 이 그 값을 K-apt 와 견준다.
    견준 뒤의 값으로 세면 가장 크게 틀린 것이 먼저 빠진다.
    """
    ev = evidence(db) if ev is None else ev
    recs = {r.complex_id: r for r in db.execute(select(BldRecap)).scalars()}
    out = {}
    for cx in db.execute(select(Complex)).scalars():
        rec = recs.get(cx.id)
        if rec is None or cx.id not in ev:
            continue
        shared, e = ev[cx.id]
        kapt = None if (not kapt_guard or _mine(cx, rec)) else cx.household_count
        out[cx.id] = rule.read(
            rule.rows_of(rec.recap_json), rule.rows_of(rec.title_json),
            build_year=cx.build_year, shared_lot=shared, kapt_hh=kapt, evidence=e)
    return out


def audit(db, ev: dict | None = None) -> list[str]:
    """받은 것이 믿을 만한가. 문제를 글로 돌려준다(빈 목록이면 통과)."""
    ev = evidence(db) if ev is None else ev
    bad: list[str] = []
    recs = {r.complex_id: r for r in db.execute(select(BldRecap)).scalars()}
    cxs = {c.id: c for c in db.execute(select(Complex)).scalars()}
    read = readings(db, ev)
    raw = readings(db, ev, kapt_guard=False)
    name = lambda sgg: DISTRICTS.get(sgg, sgg)  # noqa: E731

    # ① 못 받았거나 못 믿을 것이 한 구에 몰렸나. 구마다 본다 — 전체 비율에는 작은 구가 묻힌다
    n, got = collections.Counter(), collections.Counter()
    none, dong, odd, wrong, miss = (collections.Counter() for _ in range(5))
    for cid, rec in recs.items():
        sgg = cxs[cid].sgg_cd if cid in cxs else rec.sigungu_cd
        n[sgg] += 1
        none[sgg] += rec.skip == "none"
        dong[sgg] += rec.skip == "dong"
        odd[sgg] += rec.skip == "odd" and not rec.kind  # 받아 둔 대장이 있으면 채우는 데 지장이 없다
        if rec.kind and cid in ev:
            got[sgg] += 1
            wrong[sgg] += ev[cid][1].wrong_lot
            miss[sgg] += not ev[cid][1].lot_hh
    crowd = lambda part, whole, sgg: (whole[sgg] >= NONE_MIN_N and part[sgg] >= NONE_MIN  # noqa: E731
                                      and part[sgg] / whole[sgg] > NONE_MAX)
    for sgg in sorted(n):
        if crowd(none, n, sgg):
            bad.append(f"{name(sgg)} 의 {n[sgg]}곳 중 {none[sgg]}곳이 '대장 0건' 입니다 "
                       f"({none[sgg] / n[sgg]:.0%}) — 빈 응답을 받았습니다. 다시 돌리면 그 단지들을 다시 묻는다")
        if crowd(dong, n, sgg):
            bad.append(f"{name(sgg)} 의 {n[sgg]}곳 중 {dong[sgg]}곳의 법정동을 목록에서 못 찾았습니다 "
                       "— 구가 나뉘었거나 동 이름이 바뀌었습니다. backend/data/manual 의 법정동 목록을 다시 받는다")
        if crowd(odd, n, sgg):
            bad.append(f"{name(sgg)} 의 {n[sgg]}곳 중 {odd[sgg]}곳은 응답의 앞뒤가 안 맞아 못 받았습니다 "
                       f"({odd[sgg] / n[sgg]:.0%}) — 다시 돌리면 그 단지들을 다시 묻는다")
        if crowd(wrong, got, sgg):
            bad.append(f"{name(sgg)} 의 {got[sgg]}곳 중 {wrong[sgg]}곳이 받은 대장의 주소가 물은 지번과 다릅니다 "
                       "— 남의 대장을 받았습니다")
        if crowd(miss, got, sgg):
            bad.append(f"{name(sgg)} 에서 대장을 받은 {got[sgg]}곳 중 {miss[sgg]}곳이 법정동 전수 표제부에 없습니다 "
                       f"({miss[sgg] / got[sgg]:.0%}) — 그 구의 전수가 비었거나 낡았습니다. python -m scripts.ingest_bldrgst")

    # ② 전수 표제부가 있나. 없으면 견줄 것이 없어 전부 '못 믿음' 이 된다
    n_got, n_miss = sum(got.values()), sum(miss.values())
    if n_got and n_miss / n_got > CENSUS_MISS_MAX:
        bad.append(f"대장을 받은 {n_got:,}곳 중 {n_miss:,}곳이 법정동 전수 표제부에 없습니다 "
                   f"({n_miss / n_got:.0%}) — 전수가 비었거나 낡았습니다. python -m scripts.ingest_bldrgst")

    # ③ K-apt 와 견준다. 분모는 'K-apt 값이 있고 대장에 견줄 세대수가 있는 단지' 다
    tot, ok = collections.Counter(), collections.Counter()
    kept: dict[str, list[bool]] = collections.defaultdict(list)
    for cid, rd in raw.items():
        cx, rec = cxs[cid], recs[cid]
        if not cx.household_count or _mine(cx, rec) or (not rd.hh and rd.hh_why in NO_VALUE):
            continue
        hit = bool(rd.hh) and abs(rd.hh / cx.household_count - 1) <= MATCH_TOL
        tot[cx.sgg_cd] += 1
        ok[cx.sgg_cd] += hit
        if rd.hh_ok:
            kept[rd.kind.split("+")[0]].append(hit)  # '총괄+표제부' 는 세대수를 총괄에서 읽는다
    kinds = collections.Counter(rd.kind or "못 읽음" for rd in read.values())
    whys = collections.Counter(rd.hh_why for rd in read.values() if rd.hh_why)
    print(f"받은 단지 {len(recs):,}곳 / 전체 {len(cxs):,}곳 · " + " · ".join(f"{k} {v:,}" for k, v in kinds.most_common()))
    if whys:
        print("세대수를 못 쓰는 까닭: " + " · ".join(f"{k} {v}" for k, v in whys.most_common()))
    pairs, good = sum(tot.values()), sum(ok.values())
    if pairs < MATCH_MIN_N:
        bad.append(f"K-apt 와 견줄 단지가 {pairs}곳뿐입니다(하한 {MATCH_MIN_N}) — 대장이 맞게 붙었는지 확인할 수 "
                   "없어 채우지 않습니다. 더 받은 뒤 다시 돌린다")
    else:
        print(f"K-apt 와 견줄 수 있는 {pairs:,}곳 중 {good:,}곳이 {MATCH_TOL:.0%} 안 ({good / pairs:.1%})")
        if good / pairs < MATCH_MIN:
            bad.append(f"K-apt 세대수와 맞는 비율이 {good / pairs:.1%} 입니다(하한 {MATCH_MIN:.0%}) — 단지를 잘못 짚고 있습니다")
    flat = [h for hits in kept.values() for h in hits]
    if flat:
        rate = sum(flat) / len(flat)
        print(f"  그중 대조를 통과해 채울 값이 되는 {len(flat):,}곳은 {sum(flat):,}곳이 {MATCH_TOL:.0%} 안 ({rate:.1%}) — "
              + " · ".join(f"{k} {len(v):,}곳 중 {sum(v):,}" for k, v in sorted(kept.items())))
        if len(flat) >= MATCH_MIN_N and rate < FILL_MATCH_MIN:
            bad.append(f"대조를 통과한 세대수가 K-apt 와 맞는 비율이 {rate:.1%} 입니다(하한 {FILL_MATCH_MIN:.0%}) "
                       "— 대조가 걸러 내지 못하고 있습니다")
        for k, v in sorted(kept.items()):
            if len(v) >= DIST_MIN_N and sum(v) / len(v) < KIND_MATCH_MIN:
                bad.append(f"대조를 통과한 {k} 단지의 세대수가 K-apt 와 맞는 비율이 {sum(v) / len(v):.1%} 입니다"
                           f"({len(v)}곳, 하한 {KIND_MATCH_MIN:.0%}) — 그 종류의 대장을 잘못 읽고 있습니다")

    # ④ 채우는 표본에서 잰다. ③ 은 K-apt 가 이름으로 붙은 단지라 정의상 채우지 않는 단지다.
    # 채울 단지 가운데 K-apt 전수가 지번으로 붙는 곳에서, 다른 대조를 다 통과한 대장이 그
    # K-apt 단지와 맞는 비율을 본다. 안 맞는 곳은 규칙이 버리므로 채운 값에는 안 남는다 —
    # 여기서 보는 것은 그 비율이 갑자기 커지지 않았나다.
    near = off = 0
    for cid, rd in raw.items():
        cx, lots = cxs[cid], ev[cid][1].kapt_lot
        if not lots or not rd.hh or (cx.household_count and not _mine(cx, recs[cid])):
            continue
        tot[cx.sgg_cd] += 1
        ok[cx.sgg_cd] += any(abs(rd.hh / k - 1) <= MATCH_TOL for k in lots)
        if rd.hh_ok or rd.hh_why == rule.KAPT_LOT_WHY:
            near += 1
            off += not rd.hh_ok
    if near:
        print(f"채울 단지 중 K-apt 전수가 지번으로 붙는 {near:,}곳: {near - off:,}곳이 그 단지와 "
              f"{MATCH_TOL:.0%} 안 ({1 - off / near:.1%}) · 다른 {off:,}곳은 채우지 않는다")
        if near >= MATCH_MIN_N and off / near > KAPT_LOT_OFF_MAX:
            bad.append(f"채울 단지의 대장이 K-apt 전수의 그 지번 단지와 다른 비율이 {off / near:.0%} 입니다"
                       f"(상한 {KAPT_LOT_OFF_MAX:.0%}) — K-apt 가 이름으로 안 붙은 단지를 잘못 짚고 있습니다")

    # ⑤ 구마다 — 이름으로 붙은 쌍(③)과 지번으로 붙은 쌍(④)을 더해서
    thin = []
    for sgg in sorted(got):
        if tot[sgg] < DIST_MIN_N:
            thin.append(f"{name(sgg)} {tot[sgg]}쌍")
        elif ok[sgg] / tot[sgg] < DIST_MATCH_MIN:
            bad.append(f"{name(sgg)} 에서 K-apt 세대수와 맞는 곳이 {tot[sgg]}곳 중 {ok[sgg]}곳입니다 "
                       f"({ok[sgg] / tot[sgg]:.0%}, 하한 {DIST_MATCH_MIN:.0%}) — 그 구의 단지를 잘못 짚고 있습니다")
    # ⑥ 대조를 통과한 비율. 여기까지의 검사는 '통과한 값이 맞나' 라, 통과한 것이 없으면 다 지나간다
    n_hh, n_ok = collections.Counter(), collections.Counter()
    for cid, rd in raw.items():
        if rd.hh:
            n_hh[cxs[cid].sgg_cd] += 1
            n_ok[cxs[cid].sgg_cd] += bool(rd.hh_ok)
    all_hh, all_ok = sum(n_hh.values()), sum(n_ok.values())
    if all_hh:
        print(f"대장에 세대수가 있는 {all_hh:,}곳 중 {all_ok:,}곳이 대조를 다 통과했다 ({all_ok / all_hh:.1%})")
    low = [(name(s), n_ok[s], n_hh[s]) for s in sorted(n_hh)
           if n_hh[s] >= DIST_MIN_N and n_ok[s] / n_hh[s] < DIST_PASS_MIN]
    if all_hh >= MATCH_MIN_N and all_ok / all_hh < PASS_MIN:
        low.insert(0, ("전체", all_ok, all_hh))
    if low:
        bad.append("대조를 통과한 단지가 너무 적습니다 — " + " · ".join(f"{a} {x:,}/{y:,} ({x / y:.0%})" for a, x, y in low)
                   + ". 대장이 아니라 견주는 쪽(전수 표제부·거래의 동 이름)이 망가졌을 수 있습니다. "
                   "이대로 채우면 이미 채운 세대수를 비웁니다")
    # ⑦ 용적률이 읽히는 비율. 여기까지는 전부 세대수의 검사라, 용적률·대지면적 칸만 비어 와도 다 지나간다
    n_far = collections.Counter(cxs[cid].sgg_cd for cid, rd in read.items() if not rd.far_why)
    all_far = sum(n_far.values())
    if n_got:
        print(f"대장을 받은 {n_got:,}곳 중 {all_far:,}곳에서 용적률을 읽었다 ({all_far / n_got:.1%})")
    low = [(name(s), n_far[s], got[s]) for s in sorted(got)
           if got[s] >= DIST_MIN_N and n_far[s] / got[s] < DIST_FAR_MIN]
    if n_got >= MATCH_MIN_N and all_far / n_got < FAR_MIN:
        low.insert(0, ("전체", all_far, n_got))
    if low:
        bad.append("용적률을 읽은 단지가 너무 적습니다 — " + " · ".join(f"{a} {x:,}/{y:,} ({x / y:.0%})" for a, x, y in low)
                   + ". 용적률·대지면적 칸이 비어 왔거나 이름이 바뀌었을 수 있습니다. 이대로 채우면 이미 적은 "
                   "용적률·세대당 대지를 비웁니다")
    if thin:
        print(f"[!] K-apt 와 견줄 쌍이 {DIST_MIN_N}곳이 안 돼 구별로 확인하지 못한 구: {' · '.join(thin)}")
    wait = sum(1 for rec in recs.values() if rec.kind == "recap" and not rule.rows_of(rec.title_json))
    if wait:
        print(f"[!] 총괄표제부는 받았는데 동별 표제부를 못 받은 단지 {wait:,}곳 — 동·층을 못 견줘 채우지 않습니다. "
              "python -m scripts.ingest_bld_recap 가 그 단지들을 다시 묻는다")
    return bad


def _density(rd: rule.Reading | None) -> tuple[float | None, float | None]:
    """단지에 적을 (용적률, 세대당 대지). 못 믿는 값은 None."""
    if rd is None or rd.far_why:
        return None, None
    return rd.far, rd.land_hh or None


def pending(db) -> tuple[int, int, int]:
    """채우기를 다시 돌리면 달라질 단지 수 — (세대수 채울 곳, 비울 곳, 밀도가 어긋난 곳). 쓰지 않는다.
    검진이 부른다.

    대장을 받은 뒤에도 채울 값은 달라진다. 실거래 적재가 새 단지를 그 지번에 올리면 '한 지번에
    단지 여럿' 이 되고, 전수 표제부를 다시 받으면 견줄 합이 바뀐다.
    """
    read = readings(db)
    recs = {r.complex_id: r for r in db.execute(select(BldRecap)).scalars()}
    add = drop = off = 0
    for cx in db.execute(select(Complex)).scalars():
        rec = recs.get(cx.id)
        off += (cx.far_pct, cx.land_hh_m2) != _density(read.get(cx.id))
        if rec is None or (cx.household_count and not _mine(cx, rec)):
            continue
        want = read[cx.id].hh_ok if cx.id in read else 0
        if want and cx.household_count != want:
            add += 1
        elif not want and _mine(cx, rec):
            drop += 1
    return add, drop, off


def missing_columns(db) -> list[str]:
    """아직 `scripts.migrate` 를 안 돌린 DB 에 없는 단지 컬럼. 있으면 조회가 통째로 실패한다."""
    have = {c["name"] for c in inspect(db.get_bind()).get_columns(Complex.__tablename__)}
    return [c for c in ("far_pct", "land_hh_m2") if c not in have]


def fill(db, read: dict[int, rule.Reading]) -> dict[str, int]:
    """비어 있는 세대수를 대장 값으로. K-apt 값은 덮지 않고, 못 믿게 된 제 값은 도로 비운다."""
    recs = {r.complex_id: r for r in db.execute(select(BldRecap)).scalars()}
    out = collections.Counter()
    for cx in db.execute(select(Complex)).scalars():
        rec = recs.get(cx.id)
        if rec is None:
            continue
        mine = _mine(cx, rec)
        if cx.household_count and not mine:
            rec.filled_hh = 0  # 다른 출처가 값을 썼다. 이제 제 것이 아니다
            out["K-apt 값 그대로"] += 1
            continue
        rd = read.get(cx.id)
        want = rd.hh_ok if rd is not None else 0
        if want:
            out["그대로" if mine and cx.household_count == want else "채움"] += 1
            cx.household_count = want
            rec.filled_hh = want
        else:
            if mine:
                cx.household_count = None
                out["도로 비움"] += 1
            else:
                out["못 채움"] += 1
            # 옛 표시를 남기면, 나중에 다른 출처가 우연히 같은 수를 썼을 때 제 것으로 보고 지운다
            rec.filled_hh = 0
    db.commit()
    return dict(out)


def fill_density(db, read: dict[int, rule.Reading]) -> dict[str, int]:
    """용적률·세대당 대지를 규칙이 말하는 값으로 맞춘다. 대장이 없거나 못 믿으면 비운다."""
    out = collections.Counter()
    for cx in db.execute(select(Complex)).scalars():
        want = _density(read.get(cx.id))
        if (cx.far_pct, cx.land_hh_m2) != want:
            out["바꿈" if want[0] else "비움"] += 1
            cx.far_pct, cx.land_hh_m2 = want
        out["용적률 있음"] += want[0] is not None
        out["세대당 대지 있음"] += want[1] is not None
    db.commit()
    return dict(out)


def write_csv(path: str, db, read: dict[int, rule.Reading]) -> int:
    """단지별 표. `cv_catalyst --table` 이 읽는 모양이다.

    **요인으로 쓰는 열은 `lfar`·`lland`·`old_*` 와 더미(`miss`·`lmiss`·`old30`·`old_miss`)뿐이다.**
    `far`·`land_hh`·`hh`·`kind` 는 눈으로 보는 열이다 — 빈 칸이 있어 요인으로 주면 0 으로 읽힌다.
    `lland` 를 쓸 때는 `miss` 와 `lmiss` 를 같이 준다(`lmiss` 는 용적률은 있고 세대당 대지만 못 쓰는 곳).

    세대당 대지는 모델에 적는 값과 같은 규칙이다(`Reading.land_hh`). 못 쓰는 곳이 `lmiss` 다.
    """
    cxs = {c.id: c for c in db.execute(select(Complex)).scalars()}
    recs = {r.complex_id: r for r in db.execute(select(BldRecap)).scalars()}
    old_before = dt.date.today().year - 30
    has = {cid: rd for cid, rd in read.items() if not rd.far_why}
    lf = {cid: math.log(rd.far) for cid, rd in has.items()}
    ll = {cid: math.log(rd.land_hh) for cid, rd in has.items() if rd.land_hh}
    mlf = sum(lf.values()) / max(len(lf), 1)
    mll = sum(ll.values()) / max(len(ll), 1)
    rows = []
    for cid, cx in sorted(cxs.items()):
        rd, rec = read.get(cid), recs.get(cid)
        old = int(bool(cx.build_year) and cx.build_year <= old_before)
        x = lf[cid] - mlf if cid in lf else 0.0   # 평균을 뺀 로그. 없는 곳은 0 = 평균
        g = ll[cid] - mll if cid in ll else 0.0
        rows.append({
            "complex_id": cid, "kind": rd.kind if rd else "",
            "has": int(cid in has), "miss": int(cid not in has), "lmiss": int(cid in has and cid not in ll),
            "lfar": round(x, 5), "lland": round(g, 5),
            "old30": old, "old_miss": int(old and cid not in has),
            "old_lfar": round(x * old, 5), "old_lland": round(g * old, 5),
            "far": rd.far if cid in has else "",
            "land_hh": rd.land_hh if cid in ll else "",
            "hh": (rd.hh_ok or "") if rd else "",
            "hh_filled": int(rec is not None and _mine(cx, rec)),
        })
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description="단지 대장(총괄표제부) 적재 + 세대수 메우기")
    ap.add_argument("--district", action="append", help="지정하지 않으면 17개 구 전부")
    ap.add_argument("--refetch", action="store_true", help="이미 받은 단지도 다시 묻는다")
    ap.add_argument("--limit", type=int, help="이번에 물을 단지 수")
    ap.add_argument("--check", action="store_true", help="받지 않고 대조·채우기만")
    ap.add_argument("--no-fill", action="store_true", help="세대수·용적률·세대당 대지를 쓰지 않는다")
    ap.add_argument("--csv", help="단지별 표를 이 경로에 쓴다")
    args = ap.parse_args()

    if (odd := [d for d in args.district or [] if d not in DISTRICTS]):
        print(f"[X] 우리가 모으는 구가 아닙니다: {', '.join(odd)}")  # 안 막으면 '물을 단지 0곳' 으로 성공한다
        return 1
    if not inspect(engine).has_table(BldRecap.__tablename__):
        print("[X] bld_recaps 테이블이 없습니다 → python -m scripts.migrate")
        return 1
    with SessionLocal() as db:
        if (gone := missing_columns(db)):
            print(f"[X] complexes 에 {'·'.join(gone)} 컬럼이 없습니다 → python -m scripts.migrate")
            return 1
    if not args.check and not br.available():
        print("[X] MOLIT_SERVICE_KEY 가 없습니다(backend/.env)")
        return 1

    stop = None
    with SessionLocal() as db:
        if not args.check:
            done, stop, kept = fetch(db, args.district or list(DISTRICTS), args.refetch, args.limit)
            print(f"이번에 물은 단지 {done:,}곳")
            if kept:
                print(f"[!] 받아 둔 대장이 있는데 이번에 '0건' 으로 온 단지 {kept:,}곳 — 옛 줄을 그대로 뒀습니다")
        if not db.scalar(select(func.count(BldRecap.id))):
            print("[X] 받은 대장이 없습니다")
            return 1
        ev = evidence(db)
        bad = audit(db, ev)
        if stop:
            bad.append(stop)
        if bad:
            # 못 믿는 채로 세대수를 채우지 않는다. 이미 채운 값은 그대로 둔다.
            for b in bad:
                print(f"[X] {b}")
            return 1
        read = readings(db, ev)
        if not args.no_fill:
            got = fill(db, read)
            print("세대수: " + " · ".join(f"{k} {v:,}" for k, v in sorted(got.items())))
            read = readings(db, ev)  # 채운 뒤에는 '내 값' 이 달라진다
            got = fill_density(db, read)
            print("밀도: " + " · ".join(f"{k} {v:,}" for k, v in sorted(got.items())))
        have = db.scalar(select(func.count(Complex.id)).where(Complex.household_count > 0))  # 0 으로 적힌 곳은 빈 것이다
        total = db.scalar(select(func.count(Complex.id)))
        print(f"세대수 확보 {have:,}곳 / {total:,}곳")
        if args.csv:
            print(f"표 {write_csv(args.csv, db, read):,}줄 → {args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
