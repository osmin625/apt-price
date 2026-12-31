"""단지 대장(총괄표제부·표제부)에서 세대수·용적률·대지면적을 읽는 규칙.

받는 것은 `realestate/clients/bldrgst.py`, 담는 것은 `scripts/ingest_bld_recap.py` 다. 여기는
**받은 줄에서 무엇을 믿을지**만 정한다 — 그래서 `read` 는 DB 도 네트워크도 안 쓴다.
규칙이 바뀌면 다시 받지 않고 다시 읽는다(`BldRecap` 이 줄을 그대로 들고 있다).

## 세대수와 밀도는 따로 판정한다

대장의 칸마다 믿을 만한 정도가 다르다. 세대수는 K-apt 와 견줄 수 있는 단지의 대부분이
5% 안에서 맞았지만, 대지면적은 옛 대장에 아예 비어 있거나 틀리게 적힌 곳이 있다.
대지면적이 이상하다고 세대수까지 버리면 정작 메우려던 옛 단지를 잃는다. 그래서
`Reading` 은 까닭을 둘로 둔다 — `hh_why`(세대수를 못 쓰는 까닭)·`far_why`(밀도를 못 쓰는 까닭).

## 버리는 쪽으로 기운다

대장이 그 단지 것인지 확신이 없으면 버린다. 잘못 붙인 세대수는 조용히 모델에 들어가지만
비어 있는 세대수는 결측 표시자가 받는다(`hedonic._stage2_design`).

## 세대수는 대장 밖의 것과 어긋나면 안 쓴다

처음에는 총괄표제부의 세대수를 그대로 믿었다. 그 값이 채울 단지(K-apt 값이 없는 단지)에서는
아무것과도 견줘지지 않았고, 두 가지로 틀렸다.

- **총괄표제부가 옆 지번의 다른 단지까지 센다.** 샛별한양6(고층1109)에 3,227세대가 들어갔는데
  그 필지의 다섯 동은 657세대다. 3,227 은 옆 네 단지를 합친 값이고 그 네 단지도 각자 채워졌다.
  칸이 틀린 대장도 있다(가야3주공 3,698 — 정확히 두 배, 삼성미도 12 — 실제 76).
- **동마다 지번이 다른 단지는 한 동만 읽힌다.** 단지의 지번은 처음 본 거래의 지번 하나다.
  용인보정대림(1차)에 101동의 18세대가 들어갔는데 단지는 13필지 13동 232세대다.

그래서 `Evidence` 를 받는다. 넷이다.

1. 법정동 전수 표제부(`BldUnit`)에서 센 **그 필지의 세대수**. 총괄표제부가 그것과 5% 넘게
   다르면 버린다. 표제부 단지에는 근거가 못 된다 — 같은 대장의 같은 줄이라 늘 같다.
2. 같은 이름의 동이 **다른 단지가 올라앉지 않은 필지**에 있을 때 그 세대수(사용승인 연도가 한 해
   안). 단지가 그 필지까지 걸쳐 있을 수 있다.
3. **실거래에 나온 동과 층.** 거래의 동이 대장에 없으면 그 대장은 단지의 일부다.
4. **K-apt 전수의 그 지번 단지**(`KaptUnit`). K-apt 가 이름으로 못 붙은 단지도 주소로는 붙는다.
   앞의 셋을 다 통과하고도 틀린 곳이 여기서 걸린다 — 한 지번에 두 단지가 있는 곳(주몽2-10
   2,118 = 927 + 1,191), 이웃 단지의 동이 그 필지에 얹힌 곳(목화 490 ↔ 420).

K-apt 값이 있는 단지로 재면(2026-12-31, 825곳) 1~3 의 대조 없이는 5% 안이 97.3%, 두 배 넘게
틀린 곳이 9곳이고, 대조하면 99.1%(805곳) 와 1곳이다. 채울 단지에서 재면 — 4 가 붙는 694곳 —
1~3 을 통과한 값의 95.1% 가 맞고, 나머지는 4 가 버린다. 총괄과 전수가 어긋난 쌍에서 어느 쪽이
맞는지는 갈린다(K-apt 로 가른 14곳 중 총괄 5·전수 8). 고르지 않고 버린다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

MANUAL = Path(__file__).resolve().parents[3] / "data" / "manual"

# 사용승인 연도와 DB 준공 연도가 이만큼까지 달라도 같은 건물로 본다. 총괄표제부의 사용승인일만
# 보면 받은 단지 중 7곳이 실거래의 건축년도와 한 해 어긋난다(동별 표제부까지 보면 다 맞는다).
YEAR_SLACK = 1

# 총괄표제부의 용적률과 '용적률 산정 연면적 ÷ 대지면적' 이 이 비율 넘게 다르면 면적 칸을
# 안 믿는다. 맞는 대장은 소수 둘째 자리까지 같다.
FAR_FORMULA_TOL = 0.02

# 총괄에 대지면적이 비어 동별 표제부로 다시 셀 때, 표제부가 적은 용적률과 이 비율 넘게
# 다르면 그 대지면적은 필지의 일부다.
FAR_TITLE_TOL = 0.15

# 용적률(%)이 이 밖이면 칸이 틀린 것이다. 저층 연립도 20% 는 넘고, 일반상업지역의 법정
# 상한이 1,300% 다.
FAR_RANGE = (20.0, 1500.0)

# 건폐율(%)이 이보다 크면 면적 칸이 틀린 것이다(중심상업지역 상한이 90%).
BC_MAX = 90.0

# 세대당 대지(㎡)가 이보다 크면 대지면적이 지구 전체로 적힌 것이다. 22층 단지가 용적률 24%,
# 세대당 517㎡ 로 적혀 있었다.
LAND_PER_HH_MAX = 300.0

# 지상 연면적은 '건축면적 x 최고층' 을 넘을 수 없다. 총괄표제부의 용적률이 그 상한을 이 비율 넘게
# 넘으면 연면적 칸이 틀린 것이다. 한양백두(25층)가 794% 로 적혀 있었다 — 동별 산정 연면적이 연면적보다
# 크게 적혔고 총괄이 그것을 더해, 용적률과 연면적÷대지가 서로는 맞아 `FAR_FORMULA_TOL` 을 통과했다.
# 총괄의 건축면적이 틀린 곳도 있어(성원2차이화) 동별 합과 견줘 큰 쪽을 쓴다. 1,500곳 중 하나가 걸린다.
FAR_CAP_TOL = 0.10

# K-apt 전수와 세대수가 어긋난 대장에서 세대당 지상 연면적(㎡)이 이보다 크면 세대수를 일부만 센 것이다.
# 그런 대장 22곳에서 둘이 250·349㎡ 이고 나머지는 163㎡ 이하였다.
FLOOR_PER_HH_MAX = 200.0

# 단지의 일부 동만 읽힌 대장에서, 같은 이름의 다른 필지 동까지 합친 용적률이 이보다 높으면 그 대지는
# 읽힌 동만의 것이다. 제3종 일반주거지역의 법정 상한이 300% 다.
WHOLE_FAR_MAX = 300.0

# K-apt 세대수와 이 배수 넘게 다르면 다른 건물의 대장이다.
HH_RATIO = (0.5, 2.0)

# 읽은 세대수가 법정동 전수 표제부의 합과 이 비율 넘게 다르면 안 쓴다. K-apt 와 견줄 때의
# 허용 폭과 같다 — 맞는 대장은 대부분 한 자리도 안 틀린다(K-apt 와 정확히 같은 곳이 92%).
CENSUS_TOL = 0.05
KAPT_LOT_WHY = "K-apt 전수의 그 지번 단지와 다름"
CENSUS_WHY = "전수 표제부 합과 다름"
ORPHAN_WHY = "같은 이름의 동이 다른 필지에도 있음"
DONG_WHY = "거래에 나온 동이 대장에 없음"
PART_WHYS = (ORPHAN_WHY, DONG_WHY)  # 단지의 일부 동만 읽혔을 수 있는 까닭
WRONG_LOT_WHY = "대장의 주소가 물은 지번과 다름"
TOTAL_ROW_WHY = "표제부에 합계 줄이 섞임"


@dataclass(frozen=True)
class Lot:
    plat_gb: str  # 0 대지, 1 산
    bun: str      # 4자리
    ji: str       # 4자리


@dataclass(frozen=True)
class Reading:
    kind: str            # '총괄' · '표제부' · '총괄+표제부' · '' (못 읽음)
    hh: int              # 대장이 말하는 세대수. 못 읽으면 0. **쓸 값은 `hh_ok`**
    hh_why: str          # 세대수를 못 쓰는 까닭. '' 이면 쓴다
    far: float           # 용적률(%). 못 읽으면 0
    land: float          # 대지면적(㎡)
    far_why: str         # 용적률·대지면적을 못 쓰는 까닭. '' 이면 쓴다
    year: int | None     # 사용승인 연도(DB 준공 연도에 가장 가까운 것)

    @property
    def hh_ok(self) -> int:
        """믿고 쓸 세대수. 못 믿으면 0 — `hh` 는 대조하려고 남겨 둔 값이라 그대로 쓰면 안 된다."""
        return 0 if self.hh_why else self.hh

    @property
    def land_hh(self) -> float:
        """세대당 대지(㎡). 못 쓰면 0.

        **대장이 말한 세대수**(`hh`)로 나눈다. 채울 값(`hh_ok`)이 아니다 — 같은 줄의 대지면적과
        세대수의 비라, 대장이 옆 단지까지 센 값이어도 대개 맞는다. 안 맞는 것이 드러난 셋을 뺀다.

        - 합계 줄이 섞인 표제부와 전수 표제부 합과 다른 줄. 세대수 칸이 틀린 대장이 거기 있고(삼성미도
          12 — 실제 76, 세대당 281㎡ 로 표본의 최댓값이었다), 옆 단지까지 센 대장과 가를 근거가 없다.
        - K-apt 와 어긋나면서 세대당 지상 연면적이 `FLOOR_PER_HH_MAX` 를 넘는 줄. 대지는 단지 전체인데
          세대수는 일부다 — 엘지빌리지4 는 네 차수의 대지 161,139㎡ 를 4차 998세대로 나눠 161㎡ 가 됐다
          (3,234세대면 50㎡). 평균 전용 74㎡ 인 단지의 세대당 연면적이 349㎡ 였다.

        업무·공장 동과 한 대지에 있으면 그 땅까지 센다(힉스유타워). 아파트 몫만 세는 판은 표본 밖이 더
        나빠서 안 썼다 — docs/model/density.md '모델에 넣은 뒤'.
        """
        if self.far_why or not self.hh or self.hh_why in (CENSUS_WHY, TOTAL_ROW_WHY):
            return 0.0
        if self.hh_why == KAPT_LOT_WHY and self.far / 100 * self.land / self.hh > FLOOR_PER_HH_MAX:
            return 0.0
        return round(self.land / self.hh, 2)


@dataclass(frozen=True)
class Evidence:
    """세대수를 견줄 대장 밖의 근거. `Census.evidence` 와 실거래에서 온다."""
    lot_hh: int | None                         # 전수 표제부의 그 필지 공동주택 세대수 합. None = 그 법정동의 전수가 없다
    orphan_hh: int = 0                         # 같은 이름·연도(한 해 안)의 동이 '다른 단지가 없는' 다른 필지에 있을 때 그 세대수 합
    trade_dongs: frozenset[str] = frozenset()  # 실거래에 나온 동 이름
    top_floor: int | None = None               # 실거래에 나온 최고층
    # 같은 지번·같은 준공 연도의 K-apt 전수 단지들의 세대수(이름으로 다른 단지에 붙은 것은 뺀다).
    # K-apt 가 이름으로는 못 붙인 단지도 주소로는 붙는다 — 채울 단지의 절반쯤이 이렇게 견줘진다.
    kapt_lot: tuple[int, ...] = ()
    # 받은 줄의 주소가 물은 지번·법정동이 아니다. 전수와 견줄 필지를 **받은 줄의 주소**에서 꺼내므로
    # 남의 필지 대장은 남의 필지 전수와 늘 맞는다 — 주소부터 봐야 한다.
    wrong_lot: bool = False


def parse_jibun(jibun: str | None) -> Lot | None:
    """'123-4'·'산12' 를 대장 조회 키로. 숫자 모양이 아니면 None — 블록·로트 지번은 못 묻는다."""
    m = re.fullmatch(r"(산)?\s*(\d{1,4})(?:-(\d{1,4}))?", (jibun or "").strip())
    if not m:
        return None
    return Lot("1" if m.group(1) else "0", m.group(2).zfill(4), (m.group(3) or "0").zfill(4))


def bjdong_index() -> dict[tuple[str, str], str]:
    """(시군구코드, 법정동 이름) → 법정동코드. `data/manual/bjdong_*.tsv` 에서 읽는다.

    이름은 목록의 **끝 낱말**이다('경기도 수원시 장안구 파장동' → '파장동'). 읍·면 아래의
    리는 '남양읍 신남리' 처럼 두 낱말로도 넣는다 — 단지의 법정동 칸이 어느 쪽으로도 온다.
    한 구 안에서 같은 이름이 둘이면 그 이름은 **뺀다**(어느 리인지 모른다).
    """
    found = sorted(MANUAL.glob("bjdong_*.tsv"))
    if not found:
        raise FileNotFoundError(f"{MANUAL} 에 bjdong_*.tsv 가 없습니다")
    out: dict[tuple[str, str], str] = {}
    dup: set[tuple[str, str]] = set()
    for line in found[-1].read_text(encoding="utf-8").splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 3:
            continue
        words = f[2].split()
        names = {words[-1]}
        if len(words) >= 2 and words[-2][-1:] in "읍면":
            names.add(" ".join(words[-2:]))
        for name in names:
            k = (f[0], name)
            if k in out and out[k] != f[1]:
                dup.add(k)
            out[k] = f[1]
    for k in dup:
        del out[k]
    return out


def addr_lot(address: str | None) -> tuple[str, Lot] | None:
    """K-apt 의 주소('경기도 군포시 산본동 1055 …')에서 (법정동 이름, 지번)을. 도로명 주소면 None.

    '…동/리/가' 로 끝나는 낱말 바로 뒤가 지번 모양일 때만 읽는다. 이름으로 붙은 K-apt 단지로
    재면 이렇게 읽은 지번이 우리 단지의 지번과 같은 곳이 817곳 중 737곳이다.

    부번이 없으면 '파장동 635- 북수원하우스토리' 처럼 하이픈만 남겨 오기도 한다(1,945곳 중 48곳).
    못 읽으면 그 단지는 '견줄 K-apt 가 없다' 로 조용히 통과하므로 떼고 읽는다.
    """
    toks = (address or "").split()
    for name, nxt in zip(toks, toks[1:]):
        lot = parse_jibun(nxt.rstrip("-"))
        if lot and name[-1:] in "동리가":
            return name, lot
    return None


def _f(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _plc(text) -> str:
    # 정규식 대신 split 이다. 전수 5만 줄에 부르는데 `re.sub` 로는 그것만 1.2초였다.
    return " ".join(str(text or "").split())


def plc_lot(plat_plc: str) -> Lot | None:
    """대장의 지번 주소('… 영통동 973-3번지')에서 지번을. 단지의 지번과 같은 모양으로 맞춘다."""
    m = re.search(r"(산)?\s*(\d{1,4})(?:-(\d{1,4}))?번지$", _plc(plat_plc))
    if not m:
        return None
    return Lot("1" if m.group(1) else "0", m.group(2).zfill(4), (m.group(3) or "0").zfill(4))


class Census:
    """법정동 전수 표제부(`BldUnit`)를 필지와 이름으로 찾는다. DB 를 모른다 — 줄을 받아 색인만 한다.

    `units` 는 (시군구, 법정동코드, 지번 주소, 건물명, 주용도, 세대수, 사용승인일, last_seen),
    `owned` 는 {(시군구, 법정동코드): 단지가 올라앉은 `Lot` 들} 이다.

    법정동마다 **가장 최근 스냅샷에 있던 줄만** 쓴다. 그 전에 말소된 건축물이 섞이면 재건축
    단지의 필지에 옛 동과 새 동이 같이 세어진다.

    `latest` 는 {(시군구, 법정동코드): 온전히 받은 가장 최근 스냅샷 날짜}. 안 주면 `units` 의
    가장 늦은 last_seen 으로 센다. 따로 받는 까닭은 둘이다. 부르는 쪽이 공동주택 줄만 읽어 오게
    하려는 것(전수 32만 줄 중 공동주택은 5만 줄 — 다 읽으면 6.5초, 공동주택만 읽으면 1초. 공동주택이
    하나도 없는 법정동도 '전수가 있는 법정동' 으로 남아야 한다), 그리고 **모자라게 받은 스냅샷을
    믿지 않으려는 것**이다 — `ingest_bldrgst` 는 기대한 줄 수와 받은 수가 달라도 받은 줄의 날짜를
    올린다. 그 날짜를 '최근' 으로 잡으면 안 온 줄이 말소된 건축물로 읽혀, 임자 없는 같은 이름
    동이 사라지고 버리던 단지가 통과한다.
    """

    def __init__(self, units, owned: dict[tuple[str, str], set[Lot]],
                 latest: dict[tuple[str, str], str] | None = None):
        units = list(units)
        if latest is None:
            latest = {}
            for sgg, bjd, _plc_, _nm, _purps, _hh, _apr, seen in units:
                k = (sgg, bjd)
                if (seen or "") > latest.get(k, ""):
                    latest[k] = seen or ""
        self.dongs = set(latest)
        self.owned = owned
        self.by_plc: dict[tuple[str, str, str], list[tuple[str, str, int]]] = {}
        self.by_name: dict[tuple[str, str, str], list[tuple[str, int, int]]] = {}
        for sgg, bjd, plc, nm, purps, hh, apr, seen in units:
            # 단지가 없는 법정동은 색인하지 않는다(법정동의 절반이 넘는다).
            if (sgg, bjd) not in owned and owned:
                continue
            # '같다' 가 아니라 '그 뒤' 다. `latest` 가 온전히 받은 마지막 스냅샷이면, 그 뒤의
            # 모자란 스냅샷에서 본 줄은 날짜가 더 늦고 못 본 줄은 그 날짜에 머문다 — 둘 다 산 줄이다.
            if (sgg, bjd) not in latest or (seen or "") < latest[(sgg, bjd)] or "공동주택" not in (purps or ""):
                continue
            plc, name, year = _plc(plc), "".join((nm or "").split()), str(apr or "")[:4]
            self.by_plc.setdefault((sgg, bjd, plc), []).append((name, year, int(hh or 0)))
            if name and year.isdigit():
                self.by_name.setdefault((sgg, bjd, name), []).append((plc, int(year), int(hh or 0)))

    def evidence(self, sgg: str, bjd: str, plat_plcs: set[str]) -> tuple[int | None, int]:
        """(그 필지의 세대수 합, 임자 없는 같은 이름 동의 세대수 합). 전수가 없는 법정동이면 (None, 0).

        '임자 없는' 은 그 필지에 우리 단지가 하나도 없다는 뜻이다. 같은 이름의 동이 다른 단지의
        필지에 있으면 그것은 그 단지 것이다(가림29차 101동·102동은 DB 에 따로 있다). 아무 단지도
        없는 필지에 있으면 이 단지가 여러 필지에 걸쳐 있을 가능성이 크다.
        """
        if (sgg, bjd) not in self.dongs:
            return None, 0
        plcs = {_plc(p) for p in plat_plcs if _plc(p)}
        mine = [row for p in plcs for row in self.by_plc.get((sgg, bjd, p), [])]
        lot_hh = sum(hh for _, _, hh in mine)
        orphan = 0
        owned = self.owned.get((sgg, bjd), set())
        for name in {n for n, _, _ in mine if n}:
            years = {int(y) for n, y, _ in mine if n == name and y.isdigit()}
            for plc, year, hh in self.by_name.get((sgg, bjd, name), []):
                # 연도는 한 해까지 어긋나도 같은 단지로 본다. 여러 필지에 걸친 단지는 단계로
                # 준공되는 것이 보통이다 — 서동탄역우남퍼스트빌은 10동이 2002년, 옆 필지의 6동이
                # 2003년이라 연도가 같은 것만 찾던 때는 옆 필지가 안 잡혔다. 값은 있다: 지금 자료에서
                # 이것만으로 막힌 틀린 값은 없고(그 단지는 거래의 동으로도 걸린다), 작은 단지 6곳이
                # 이름만 같은 이듬해 건물 때문에 빈 채로 남는다. 버리는 쪽을 골랐다.
                if plc not in plcs and plc_lot(plc) not in owned and any(abs(year - y) <= YEAR_SLACK for y in years):
                    orphan += hh
        return lot_hh, orphan


def norm_dong(text) -> str:
    """'제101동'·'101 동'·'a동' 을 '101'·'101'·'A' 로. 대장과 실거래의 동 이름을 견주려고.

    '청계포레스트 403동'·'114동(68세대)' 처럼 군말이 붙은 것은 '숫자+동' 만 뗀다. 그런 이름이
    하나만 섞여도 그 단지의 동 대조가 통째로 꺼졌다.

    번호가 있어도 아파트 동의 이름이 아닌 것은 빈 이름으로 돌린다. '주건축물제1동' 은 동 이름을
    안 적은 건물에 붙는 기본 이름이라 어느 필지에나 있다 — '1' 로 읽으면 필지마다 한 동인 단지의
    모든 동이 '같은 1동' 이 된다. '상가1동', 여러 동을 묶은 '701동내지708동' 도 그렇다.
    """
    d = "".join(str(text or "").split()).upper()
    if re.search(r"주건축물|부속건축물|상가|내지", d):
        return ""
    m = re.search(r"(\d{1,4})동", d)
    if m:
        return m.group(1)
    return re.sub(r"동$", "", re.sub(r"^제", "", d))


def _dong_like(d: str) -> bool:
    return bool(re.fullmatch(r"\d{1,4}|[A-Z]|[가-힣]", d))


def _year(row: dict) -> int | None:
    y = str(row.get("useAprDay") or "").strip()[:4]
    return int(y) if y.isdigit() and int(y) > 1900 else None


def _main(r: dict) -> bool:
    # 이 API 는 빈 칸을 None 이 아니라 ' ' 로 주기도 한다(건물명·동 이름·사용승인일이 그렇게 온다).
    return (str(r.get("mainAtchGbCdNm") or "").strip() or "주건축물") == "주건축물"


def apt_rows(rows: list[dict]) -> list[dict]:
    """공동주택 주건축물 동만. 상가·관리동·주차장 동의 세대수·면적을 섞지 않는다."""
    return [r for r in rows if "공동주택" in (r.get("mainPurpsCdNm") or "") and _main(r)]


def _has_total_row(titles: list[dict]) -> bool:
    """동별 표제부에 합계 줄이 섞였나. 신우에는 '701동내지708동' 518세대가, 권선삼성에는
    '(총괄)' 634세대가 동 여덟 줄과 나란히 있었다 — 더하면 두 배가 된다."""
    hh = [_f(t.get("hhldCnt")) for t in titles]
    total = sum(hh)
    return len(hh) >= 3 and any(h > 0 and abs(2 * h - total) <= 0.01 * total for h in hh)


_RECAP_FILL = ("hhldCnt", "vlRat", "platArea", "vlRatEstmTotArea", "bcRat", "useAprDay")


def one_recap(rows: list[dict]) -> dict | None:
    """총괄표제부가 여러 줄이면 한 줄로. **서로 다른 값을 말하면 None** — 고를 근거가 없다.

    한 필지에 총괄표제부가 둘인 29곳을 열어 보니 24곳은 같은 대장이 두 번 실렸거나 칸이 다 빈
    껍데기가 하나 딸린 것이었다(K-apt 와 견줄 수 있는 6곳이 전부 5% 안). 나머지 5곳은 두 줄이
    다른 세대수를 적었다(1,186 과 1,201). 그래서 0 이 아닌 세대수가 한 가지, 용적률·대지면적도
    한 가지일 때만 합친다. 용적률을 반올림해서 견주지 않는다 — 그러면 기흥삼정선비마을이 살아나는데
    (236.74 와 236.7437), 대장의 312 는 상가동 세대까지 센 값이고 전수·K-apt 는 299 다.
    """
    if len(rows) == 1:
        return rows[0]
    hh = {int(_f(r.get("hhldCnt"))) for r in rows} - {0}
    dens = {(_f(r.get("vlRat")), _f(r.get("platArea"))) for r in rows
            if _f(r.get("vlRat")) > 0 and _f(r.get("platArea")) > 0}
    if len(hh) > 1 or len(dens) > 1:
        return None
    filled = lambda r: sum(_f(r.get(k)) > 0 for k in ("hhldCnt", "vlRat", "platArea"))  # noqa: E731
    best = dict(max(rows, key=filled))
    for k in _RECAP_FILL:
        if not str(best.get(k) or "").strip() or (k != "useAprDay" and _f(best.get(k)) <= 0):
            for r in rows:
                if str(r.get(k) or "").strip() and (k == "useAprDay" or _f(r.get(k)) > 0):
                    best[k] = r[k]
                    break
    return best


def pick_recap(rows: list[dict], ev: Evidence | None) -> dict | None:
    """세대수가 서로 다른 총괄 여러 줄에서 **전수 표제부 합과 맞는 줄**을. 없으면 None.

    `one_recap` 이 '고를 근거가 없다' 며 버린 다섯 곳은 전부 한 줄이 전수 합의 5% 안이었다
    (신현대1차 324·264 ↔ 264, 운암주공5단지 1,201·1,186 ↔ 1,186 = K-apt). 가장 가까운 값을
    고르고, 똑같이 가까운 값이 둘이면 안 고른다.
    """
    if ev is None or not ev.lot_hh:
        return None
    goals = (ev.lot_hh, ev.lot_hh + ev.orphan_hh)
    gap = lambda h: min(abs(h / g - 1) for g in goals)  # noqa: E731
    near = sorted((gap(h), h) for h in {int(_f(r.get("hhldCnt"))) for r in rows} - {0} if gap(h) <= CENSUS_TOL)
    if not near or (len(near) > 1 and near[0][0] == near[1][0]):
        return None
    return one_recap([r for r in rows if int(_f(r.get("hhldCnt"))) == near[0][1]])


def read(recap_rows: list[dict], title_rows: list[dict], *, build_year: int | None,
         shared_lot: bool = False, kapt_hh: int | None = None,
         evidence: Evidence | None = None) -> Reading:
    """대장 줄에서 세대수·용적률·대지면적을. 못 믿는 값은 까닭을 적는다(`Reading.hh_ok`).

    `kapt_hh` 는 K-apt 가 준 세대수다(대장이 채운 값을 넣으면 자기와 견주게 된다).
    `evidence` 가 없으면 세대수는 안 쓴다 — 대조 없이 채우던 것이 이 모듈의 첫 결함이었다.
    """
    def nothing(why: str) -> Reading:
        return Reading("", 0, why, 0.0, 0.0, why, None)

    if not recap_rows and not title_rows:
        return nothing("대장 없음")
    # 한 지번에 단지가 여럿이면 대장이 누구 것인지 모른다(주상복합의 아파트와 오피스텔,
    # 이름만 다른 차수). 나눠 가질 근거가 없다.
    if shared_lot:
        return nothing("한 지번에 단지 여럿")
    if evidence is not None and evidence.wrong_lot:
        return nothing(WRONG_LOT_WHY)

    titles = apt_rows(title_rows)
    if recap_rows:
        x = one_recap(recap_rows) or pick_recap(recap_rows, evidence)
        if x is None:
            return nothing("총괄표제부 여러 개")
        kind = "총괄"
        hh = _f(x.get("hhldCnt"))
        summed = hh <= 0
        if summed:
            hh = sum(_f(t.get("hhldCnt")) for t in titles)
        far, land, bc = _f(x.get("vlRat")), _f(x.get("platArea")), _f(x.get("bcRat"))
        est = _f(x.get("vlRatEstmTotArea"))
        years = [y for y in [_year(x), *map(_year, titles)] if y]
        far_why = ""
        if far > 0 and land > 0:
            # 한주(1995)·행림마을진로는 대지면적이 1/1000 로 적혀(7.6㎡·9.7㎡) 세대당 대지가
            # 0.04㎡ 였다. 그 두 점이 세대당 대지의 계수를 절반으로 눌렀다. 어느 칸이 틀렸는지
            # 모르니 용적률까지 버린다.
            if est > 0 and abs(far / (est / land * 100) - 1) > FAR_FORMULA_TOL:
                far_why = "용적률이 연면적÷대지와 안 맞음"
            elif titles and far > _far_cap(x, titles, land) * (1 + FAR_CAP_TOL):
                far_why = "용적률이 건축면적×층수를 넘음"
        elif titles:
            # 옛 총괄표제부에는 대지면적이 없다. 동별 표제부의 대지면적(가장 큰 값)과 용적률
            # 산정 연면적으로 다시 센다.
            land2 = max(_f(t.get("platArea")) for t in titles)
            est2 = est or sum(_f(t.get("vlRatEstmTotArea")) for t in titles)
            tv = sorted(v for v in (_f(t.get("vlRat")) for t in titles) if v > 0)
            if land2 <= 0 or est2 <= 0:
                far_why = "용적률·대지면적 빔"
            elif not tv:
                far_why = "표제부에 용적률 없음(대조 불가)"
            elif abs(est2 / land2 * 100 / tv[len(tv) // 2] - 1) > FAR_TITLE_TOL:
                far_why = "총괄·표제부 용적률 불일치"
            else:
                far, land, kind = est2 / land2 * 100, land2, "총괄+표제부"
        else:
            far_why = "용적률·대지면적 빔"
    else:
        if not titles:
            # 주용도가 업무·판매시설로 적힌 한 동짜리 주상복합이 있다(세대수는 적혀 있다). K-apt 와
            # 견줄 수 있는 곳이 하나도 없어 그 세대수를 믿을 근거가 없다. 까닭만 갈라 적는다.
            odd = any(_main(t) and _f(t.get("hhldCnt")) > 0 for t in title_rows)
            return nothing("주용도가 공동주택이 아님" if odd else "공동주택 동 없음")
        kind = "표제부"
        hh = sum(_f(t.get("hhldCnt")) for t in titles)
        summed = True
        land = max(_f(t.get("platArea")) for t in titles)
        est = sum(_f(t.get("vlRatEstmTotArea")) for t in titles)
        far = _f(titles[0].get("vlRat")) if len(titles) == 1 else (est / land * 100 if land > 0 else 0.0)
        bc = _f(titles[0].get("bcRat"))
        years = [y for y in map(_year, titles) if y]
        far_why = "" if far > 0 and land > 0 else "용적률·대지면적 빔"
        if _has_total_row(titles):
            far_why = TOTAL_ROW_WHY  # 산정 연면적도 두 번 더해져 용적률이 두 배가 된다

    # 그 지번에 선 건물이 우리 단지인가. 사용승인 연도가 다르면 재건축됐거나 다른 건물이다.
    year = min(years, key=lambda y: abs(y - build_year)) if years and build_year else (years[0] if years else None)
    if year and build_year and abs(year - build_year) > YEAR_SLACK:
        return nothing("사용승인 연도가 다름")
    hh = int(round(hh))
    if kapt_hh and hh and not HH_RATIO[0] <= hh / kapt_hh <= HH_RATIO[1]:
        return nothing("세대수가 K-apt 와 2배 넘게 다름")

    hh_why = _hh_why(hh, summed and _has_total_row(titles), titles, evidence,
                     no_titles=bool(recap_rows) and not title_rows)
    if not far_why:
        if not FAR_RANGE[0] <= far <= FAR_RANGE[1]:
            far_why = "용적률 범위 밖"
        # 23층인데 용적률 87%·건폐율 796% 로 적힌 대장이 있었다.
        elif bc > BC_MAX or (bc > 0 and far < bc):
            far_why = "건폐율과 안 맞음"
        # 여기의 세대수는 **대장이 말한 그대로**다(`hh_ok` 가 아니다). 세대당 대지는 같은 줄의
        # 대지면적과 세대수의 비라, 그 대장이 옆 단지까지 세었더라도 비는 맞는다. 세대수 칸이
        # 틀린 대장(수리산힐스테이트 2세대, 실제 441)은 여기서 넘쳐 밀도까지 버려진다 — 어느
        # 칸이 틀렸는지 모르니 그 편이 낫다.
        elif hh and land / hh > LAND_PER_HH_MAX:
            far_why = "세대당 대지 300㎡ 넘음"
        elif hh_why in PART_WHYS and evidence and _whole_land(far, titles, evidence):
            far_why = "단지의 일부 동만 읽힘"
    if far_why:
        far, land = 0.0, 0.0
    return Reading(kind, hh, hh_why, round(far, 2), round(land, 2), far_why, year)


def _whole_land(far: float, titles: list[dict], ev: Evidence) -> bool:
    """일부 동만 읽힌 대장의 대지가 **단지 전체의 것일 수 있나.** 그러면 용적률이 몇 분의 1 이 된다.

    권선3지구주공1단지는 두 필지 일곱 동 397세대인데 한 필지의 세 동 156세대만 읽혀, 14층 단지의
    용적률이 80% 로 적혔다. 나머지 동까지 합치면 205% 로 흔한 값이다 — 대지가 전체의 것이라는 뜻이다.
    용인보정대림(1차)은 필지마다 동이 하나라 합치면 1,000% 를 넘는다. 그 대지는 그 동의 것이다.
    거래에 대장에 없는 동이 나오는 13곳을 다 버리면 멀쩡한 쪽이 더 많이 없어진다.

    나머지 동이 읽힌 동의 15% 도 안 되면(망포역아이파크 512세대에 42세대) 대지가 누구 것이든 값이 그만큼밖에
    안 달라 쓴다. 나머지가 몇 세대인지 모르면 한 세대만 더해 본다 — 그래도 상한 아래면(신호정자 71%) 못
    가르니 버리고, 넘으면(한솔아파트 107동 294%, 거래의 동 칸에 '1' 이 적혔다) 읽힌 동의 대지다.
    """
    if _dongs_seen(titles, ev) is not False or not ev.lot_hh:
        return False
    if 0 < ev.orphan_hh <= FAR_TITLE_TOL * ev.lot_hh:
        return False
    return far * (ev.lot_hh + (ev.orphan_hh or 1)) / ev.lot_hh <= WHOLE_FAR_MAX


def _dongs_seen(titles: list[dict], ev: Evidence) -> bool | None:
    """거래에 나온 동이 전부 대장에 있나. 동 이름으로 견줄 수 없으면 None.

    번호·글자 꼴의 동 이름끼리만 견준다. 대장에는 '상가'·'관리동'·'지하차고' 가 공동주택 주건축물로
    적힌 줄이 섞여 있고, 그런 이름 하나 때문에 대조를 통째로 끄면 안 된다."""
    reg = {d for d in (norm_dong(t.get("dongNm")) for t in titles) if _dong_like(d)}
    trd = {norm_dong(d) for d in ev.trade_dongs} - {""}
    if not (reg and trd and all(map(_dong_like, trd))):
        return None
    return trd <= reg


def _far_cap(recap: dict, titles: list[dict], land: float) -> float:
    """건축면적과 최고층으로 잰 용적률(%)의 상한. 못 재면 무한대."""
    foot = max(_f(recap.get("archArea")), sum(_f(t.get("archArea")) for t in titles), _f(recap.get("bcRat")) / 100 * land)
    floors = max(_f(t.get("grndFlrCnt")) for t in titles)
    return foot * floors / land * 100 if foot > 0 and floors > 0 else float("inf")


def _hh_why(hh: int, total_row: bool, titles: list[dict], ev: Evidence | None, no_titles: bool = False) -> str:
    """세대수를 못 쓰는 까닭. 쓸 수 있으면 ''.

    전수 표제부도 같은 대장에서 나온 것이라, **동마다 세대수 칸이 틀린 대장은 못 잡는다**
    (우림그린빌리지: 총괄 208 = 동 일곱의 합 208, K-apt 642). 세대당 연면적으로 걸러 봤으나
    가르지 못해 넣지 않았다 — 250㎡ 를 넘는 곳이 K-apt 와 맞는 2곳·다른 1곳이고, 면적 칸이
    틀린 대장과 세대수 칸이 틀린 대장을 그 비로는 못 가른다. 표제부 단지(한 동짜리)는 더하다 —
    읽은 값과 전수의 그 필지 합이 **같은 줄**이라 늘 같다. 그 종류에서 남는 근거는 다른 필지의
    같은 이름 동, 거래의 동·층, K-apt 전수의 그 지번 단지뿐이다.
    """
    if hh <= 0:
        return "세대수 빔"
    if total_row:
        return TOTAL_ROW_WHY
    if ev is None:
        return "대조할 근거 없음"
    if ev.lot_hh is None:
        return "법정동 전수 없음"
    if ev.lot_hh <= 0:
        return "전수 표제부에 그 필지가 없음"
    why = _census_why(hh, titles, ev)
    if why:
        return why
    # 총괄표제부만 있고 동별 표제부가 없으면 동·층을 못 견준다. '못 견줌' 을 '어긋나지 않음' 으로
    # 읽으면 안 된다 — 표제부를 받기 전의 사본에서는 채울 값의 절반이 그렇게 통과했다. 총괄이
    # 있는 필지에 표제부가 정말 없는 일은 받은 것 중에 없었다. 빈 것은 못 받은 것이다.
    if no_titles:
        return "동별 표제부 없음"
    # K-apt 전수의 그 지번 단지와 견준다. 대장이 한 지번의 두 단지를 합쳐 적은 곳이 있다 —
    # 주몽2-10 은 총괄 2,118 = 전수의 그 필지 합이고 거래의 동도 다 대장에 있는데, K-apt 는 그
    # 지번에 927세대(8동)와 1,191세대(9동) 두 단지를 둔다. 거래는 8동에서만 난다. 반대로 대장이
    # 작은 곳은 우리 단지가 K-apt 단지의 일부인 곳이 많다(1·2단지를 묶어 관리하는 단지의 1단지).
    # 어느 쪽이 맞는지는 단지를 어떻게 끊느냐에 달려 있어 고르지 않고 버린다.
    if ev.kapt_lot and not any(abs(hh / k - 1) <= CENSUS_TOL for k in ev.kapt_lot):
        return KAPT_LOT_WHY
    return ""


def _census_why(hh: int, titles: list[dict], ev: Evidence) -> str:
    """전수 표제부의 합·임자 없는 같은 이름 동·거래의 동과 층으로 본 까닭."""
    seen = _dongs_seen(titles, ev)
    only_lot = abs(hh / ev.lot_hh - 1) <= CENSUS_TOL
    if abs(hh / (ev.lot_hh + ev.orphan_hh) - 1) <= CENSUS_TOL:
        if not only_lot:
            # 대장이 임자 없는 필지의 동까지 센 값이다(서희스타힐스포레스트: 총괄 1,872 = 이 필지
            # 838 + 다른 필지 1,034). 동별 표제부는 이 필지 것만 받았으므로 거래의 동·층과
            # 견주면 멀쩡한 대장이 걸린다. 합이 맞은 것으로 충분하다.
            return ""
    elif not (ev.orphan_hh and only_lot):
        return CENSUS_WHY
    # 읽은 값이 그 필지의 합과는 맞는데 같은 이름의 동이 임자 없는 필지에 더 있다. 둘 중
    # 하나다 — 단지가 그 필지까지 걸쳐 있거나(진산마을삼성5차: 대장 611, K-apt 1,828),
    # 이름만 같은 남이거나(거래가 없어 DB 에 없는 임대 단지, 이름이 같은 옆 동). 거래에
    # 나온 동이 전부 이 필지의 동이면 뒤쪽으로 본다. 견줄 수 없으면 버린다.
    elif not seen:
        return ORPHAN_WHY
    if seen is not None:
        # 거래에 나온 동이 전부 대장에 있으면 층은 더 안 본다. 대장의 층수가 낮게 적힌 동이
        # 있다 — 휴먼시아물푸레마을3단지는 35동이 다 맞는데 대장 최고가 15층이고 거래는 331·
        # 334·335동의 16·17층에 일곱 건 있다. 층으로 버리면 멀쩡한 988세대를 잃는다.
        return "" if seen else DONG_WHY
    # 동 이름으로 못 견줄 때만 층으로 본다(개성하이뷰: 대장 6층 한 동, 거래 8층).
    floors = max((int(_f(t.get("grndFlrCnt"))) for t in titles), default=0)
    if floors and ev.top_floor and ev.top_floor > floors:
        return "거래 층이 대장 층수보다 높음"
    return ""


def rows_of(text: str) -> list[dict]:
    return json.loads(text) if text else []
