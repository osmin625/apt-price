"""단지 대장(총괄표제부)을 받고·읽고·세대수를 메우는 규칙이 **겪은 실패를 막는지.**

`realestate/services/bld_recap.py` 의 규칙은 전부 실제로 본 대장에서 나왔다. 그 대장을 입력으로,
주석이 말하는 결과를 기대값으로 둔다 — 지금 출력을 얼리지 않는다.

1. 읽기 — 대지면적이 1/1000 로 적힌 총괄, 지구 전체가 대지로 적힌 총괄, 상가 동이 섞인 표제부,
   재건축된 지번, 한 지번에 단지 둘. **밀도를 버려도 세대수는 살린다**(둘을 따로 판정한다)
2. 대조 — 옆 단지까지 센 총괄(샛별한양6 3,227 ↔ 657), 한 동만 읽힌 단지(용인보정대림 18 ↔ 232),
   거래에 나온 동·층과 어긋난 대장, 한 지번의 두 단지를 합친 대장(주몽2-10 2,118 ↔ 927).
   이름만 같은 남의 동 때문에 멀쩡한 값을 버리지 않는지도
3. 받기 — 총괄표제부가 한 번 0 으로 와도 다시 묻는지, 접속 오류·한도 초과·잘린 응답을 '대장 없음'
   으로 적지 않는지(용인 세 구 351곳이 그렇게 비었다), 오류 글에 요청 주소(키)가 안 실리는지
4. 채우기 — K-apt 값을 덮지 않는지, 두 번 돌려도 같은지, 못 믿게 된 제 값을 도로 비우는지. 용적률·
   세대당 대지를 대장의 세대수로 나눠 적는지, 못 믿으면 비우는지.
   대조의 근거가 **DB 에서 규칙까지 실제로 이어지는지**(규칙만 시험하면 배선을 끊어도 통과한다)
5. 매 실행 검사 — 한 구에 '0건' 이 몰리면, K-apt 와 안 맞으면(크게 틀려도, 한 구만 틀려도), 용적률
   칸만 비어 와도 걸리는지
6. 적재 전체 — 중간에 끊기면 채우지 않고 이어 받는지, '0건' 이 이어지면 멈추는지, 받아 둔 줄을
   빈 응답으로 덮지 않는지

**규칙을 일부러 무르게 했을 때 이 검사가 실패하는지도 본다.** 안 그러면 전부 통과하게 써 놓고
통과했다고 할 수 있다. 무르게 한 채로는 겨눈 경우 하나만 다시 돈다 — 묶음을 통째로 돌리면
90초가 넘었다.

DB 없이 돈다(메모리 SQLite). 네트워크도 안 쓴다 — `_get`·`httpx.get` 을 가짜로 바꾼다.
"""

from __future__ import annotations

NEEDS_DB = False  # 메모리 DB 와 가짜 응답만 쓴다

import contextlib
import csv
import dataclasses
import datetime as dt
import io
import json
import re
import sys
import tempfile
import types
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.realestate.clients import bldrgst as br  # noqa: E402
from app.realestate.clients.kapt import KaptBasis  # noqa: E402
from app.realestate.models import Base, BldRecap, BldRun, BldUnit, Complex, KaptUnit, Trade  # noqa: E402
from app.realestate.services import bld_recap as rule  # noqa: E402
from scripts import ingest_bld_recap as ing  # noqa: E402
from scripts import ingest_bldrgst, ingest_kapt  # noqa: E402

E = rule.Evidence
LotError = br.LotError  # 가짜 API 가 던지는 것. `br.LotError` 를 바꿔치면 적재가 못 알아본다


def recap(**kw) -> dict:
    """멀쩡한 총괄표제부 한 줄. 300세대, 대지 15,000㎡, 용적률 200%."""
    row = {"hhldCnt": 300, "platArea": 15000, "vlRatEstmTotArea": 30000, "vlRat": 200,
           "bcRat": 18, "useAprDay": "20050630", "mainPurpsCdNm": "공동주택"}
    return {**row, **kw}


def title(**kw) -> dict:
    """멀쩡한 표제부 한 줄. 26세대 한 동."""
    row = {"hhldCnt": 26, "platArea": 900, "vlRatEstmTotArea": 2250, "vlRat": 250, "bcRat": 40,
           "useAprDay": "20120301", "mainPurpsCdNm": "공동주택", "mainAtchGbCdNm": "주건축물"}
    return {**row, **kw}


# 동별 표제부를 받기는 했는데 동 이름도 층도 면적도 안 적힌 줄. 총괄표제부가 있는 필지에는 표제부가
# 늘 있으므로(없으면 못 받은 것이다) 동을 따지지 않는 경우에도 이 줄을 딸려 보낸다.
BLANK = [title(dongNm=" ", hhldCnt=0, platArea=0, vlRat=0, vlRatEstmTotArea=0, grndFlrCnt=0, useAprDay="")]


def read(rec, tit, **kw):
    return rule.read(rec, tit or (BLANK if rec else []), **kw)


def dongs(names, hh=100, **kw) -> list[dict]:
    return [title(dongNm=f"{n}동", hhldCnt=hh, grndFlrCnt=15, useAprDay="20050630", **kw) for n in names]


# ── 1) 읽기 ────────────────────────────────────────────────────────────
def read_cases() -> dict[str, bool]:
    def R(rec, tit, *, lot=None, **kw):
        """전수 표제부가 대장과 같은 말을 하는 보통의 경우. `lot` 로 다르게 줄 수 있다."""
        if "evidence" not in kw:
            said = sum(float(r.get("hhldCnt") or 0) for r in (rec[:1] or rule.apt_rows(tit)))
            kw["evidence"] = E(int(said) if lot is None else lot)
        return read(rec, tit, **kw)

    out = {}
    a = R([recap()], [], build_year=2005)
    out["멀쩡한 총괄은 세대수·용적률·대지를 다 읽는다"] = (
        (a.kind, a.hh_ok, a.hh_why, a.far, a.land, a.far_why) == ("총괄", 300, "", 200.0, 15000.0, ""))

    # 한주(1995): 대지면적 7.625㎡ 에 180세대. 용적률 칸은 멀쩡해 보이지만 식이 안 맞는다.
    a = R([recap(hhldCnt=180, platArea=7.625, vlRatEstmTotArea=15200, vlRat=199.3, useAprDay="19950101")],
          [], build_year=1995)
    out["대지면적이 1/1000 인 총괄은 밀도를 버린다"] = a.far == 0 and a.far_why != ""
    out["그래도 세대수는 살린다"] = a.hh_ok == 180

    # 쌍용(873): 22층인데 용적률 24.21%, 대지 398,000㎡ — 식은 맞는다. 세대당 대지로만 걸린다.
    a = R([recap(hhldCnt=770, platArea=398000, vlRatEstmTotArea=96356, vlRat=24.21, bcRat=3)],
          [], build_year=2005)
    out["대지가 지구 전체로 적힌 총괄은 밀도를 버린다"] = a.far_why == "세대당 대지 300㎡ 넘음" and a.hh_ok == 770

    a = R([recap(vlRat=87.41, vlRatEstmTotArea=13111.5, bcRat=796)], [], build_year=2005)
    out["건폐율이 말이 안 되면 밀도를 버린다"] = a.far_why == "건폐율과 안 맞음" and a.hh_ok == 300

    # 한양백두: 동별 산정 연면적이 연면적보다 크게 적혔고 총괄이 그것을 더했다. 용적률과 연면적÷대지는
    # 서로 맞지만, 건축면적 2,700㎡ x 15층으로는 270% 를 넘을 수 없다.
    a = R([recap(vlRat=794, vlRatEstmTotArea=119100)], dongs(["101", "102", "103"]), build_year=2005)
    out["산정 연면적 칸이 틀린 총괄은 밀도를 버린다"] = a.far_why == "용적률이 건축면적×층수를 넘음" and a.hh_ok == 300
    # 성원2차이화: 총괄의 건축면적이 작게 적혔다. 동별 건축면적의 합으로는 넘지 않는다.
    a = R([recap(vlRat=258, vlRatEstmTotArea=38700, bcRat=12)], dongs(["101", "102", "103"], archArea=900), build_year=2005)
    out["총괄의 건축면적만 틀렸으면 밀도를 안 버린다"] = a.far == 258.0

    a = R([], [title(), title(hhldCnt=0, mainPurpsCdNm="제1종근린생활시설", platArea=5000),
               title(hhldCnt=99, mainAtchGbCdNm="부속건축물")], build_year=2012)
    out["표제부는 공동주택 주건축물 동만 센다"] = (a.kind, a.hh_ok, a.land) == ("표제부", 26, 900.0)
    a = R([], [title(mainAtchGbCdNm=" ")], build_year=2012)
    out["주·부속 칸이 빈칸 한 글자로 와도 주건축물로 읽는다"] = a.hh_ok == 26

    # 안양KCC스위첸: 주용도 '업무시설' 인 한 줄에 138세대. K-apt 와 견줄 곳이 없어 안 쓴다.
    a = R([], [title(mainPurpsCdNm="업무시설", hhldCnt=138)], build_year=2012, lot=138)
    out["주용도가 공동주택이 아니면 세대수가 있어도 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "주용도가 공동주택이 아님"
    a = R([], [title(mainPurpsCdNm="제2종근린생활시설", hhldCnt=0)], build_year=2012, lot=0)
    out["공동주택 동이 없으면 없다고 한다"] = a.hh_why == "공동주택 동 없음"

    a = R([recap()], [], build_year=1988)
    out["사용승인 연도가 다르면 버린다"] = a.hh_ok == 0 and a.hh_why == "사용승인 연도가 다름"
    a = R([recap(useAprDay="20041230")], [], build_year=2005)
    out["연도가 한 해 어긋난 것은 받는다"] = a.hh_ok == 300
    a = R([recap(useAprDay="")], [], build_year=2005)
    out["사용승인일이 빈 대장도 받는다"] = a.hh_ok == 300 and a.year is None

    a = R([recap()], [], build_year=2005, shared_lot=True)
    out["한 지번에 단지가 여럿이면 버린다"] = a.hh_ok == 0 and a.far == 0 and a.hh_why == "한 지번에 단지 여럿"
    a = R([recap(), recap(hhldCnt=120)], [], build_year=2005, lot=210)
    out["서로 다른 세대수를 말하는 총괄 둘은 버린다"] = a.hh_ok == 0 and a.hh_why == "총괄표제부 여러 개"
    # 도담마을아이파크: 빈 껍데기 한 줄 + 진짜 한 줄. 더리버하임: 같은 줄이 두 번.
    shell = recap(hhldCnt=0, platArea=0, vlRat=0, vlRatEstmTotArea=0, bcRat=0, useAprDay="")
    a = R([shell, recap()], [], build_year=2005, lot=300)
    b = R([recap(), recap()], [], build_year=2005)
    out["빈 껍데기가 딸린 총괄·두 번 실린 총괄은 한 줄로 읽는다"] = (
        (a.hh_ok, a.far, a.land, a.year) == (300, 200.0, 15000.0, 2005) and (b.hh_ok, b.far) == (300, 200.0))
    a = R([recap(), recap(platArea=9000, vlRatEstmTotArea=18000)], [], build_year=2005)
    out["대지면적이 서로 다른 총괄 둘은 버린다"] = a.hh_ok == 0 and a.far == 0
    # 운암주공5단지: 총괄 1,201 과 1,186, 전수의 그 필지 합 1,186 = K-apt. 전수가 고를 근거다.
    two_say = [recap(hhldCnt=1201), recap(hhldCnt=1186)]
    out["총괄 둘이 다르면 전수와 맞는 쪽을 고른다"] = R(two_say, [], build_year=2005, lot=1186).hh_ok == 1186
    out["어느 쪽도 전수와 안 맞으면 버린다"] = R(two_say, [], build_year=2005, lot=700).hh_why == "총괄표제부 여러 개"

    a = R([recap()], [], build_year=2005, kapt_hh=900)
    out["K-apt 의 절반도 안 되면 다른 건물이다"] = a.hh == 0 and "K-apt" in a.hh_why
    a = R([recap(hhldCnt=900)], [], build_year=2005, kapt_hh=300)
    out["K-apt 의 두 배가 넘으면 다른 건물이다"] = a.hh == 0 and "K-apt" in a.hh_why
    a = R([recap()], [], build_year=2005, kapt_hh=310)
    out["K-apt 와 조금 다른 것은 받는다"] = a.hh_ok == 300

    # 옛 총괄: 대지면적·용적률·세대수가 비고 동별 표제부에 있다.
    old = recap(hhldCnt=0, platArea=0, vlRat=0, vlRatEstmTotArea=30000, useAprDay="19920101")
    two = [title(hhldCnt=150, platArea=15000, vlRat=200, useAprDay="19920101") for _ in range(2)]
    a = R([old], two, build_year=1992, lot=300)
    out["옛 총괄은 동별 표제부로 메운다"] = (a.kind, a.hh_ok, a.far, a.land) == ("총괄+표제부", 300, 200.0, 15000.0)
    a = R([old], [title(hhldCnt=150, platArea=6000, vlRat=200, useAprDay="19920101") for _ in range(2)],
          build_year=1992, lot=300)
    out["표제부 대지가 필지 일부면 밀도만 버린다"] = a.far_why == "총괄·표제부 용적률 불일치" and a.hh_ok == 300

    a = R([recap(hhldCnt=0)], [], build_year=2005)
    out["세대수가 빈 대장은 세대수를 안 채운다"] = a.hh_why == "세대수 빔" and a.far == 200.0
    out["대장이 없으면 없다고 한다"] = R([], [], build_year=2005, lot=0).hh_why == "대장 없음"

    P = rule.parse_jibun
    out["지번을 조회 키로 바꾼다"] = (
        P("123-4") == rule.Lot("0", "0123", "0004") and P("산12") == rule.Lot("1", "0012", "0000")
        and P("7") == rule.Lot("0", "0007", "0000"))
    out["숫자 모양이 아닌 지번은 못 묻는다"] = P("B-3") is None and P("") is None and P(None) is None
    return out


# ── 2) 대조 ────────────────────────────────────────────────────────────
def census_cases() -> dict[str, bool]:
    R = read
    out = {}

    a = R([recap()], [], build_year=2005)
    out["대조할 근거가 없으면 세대수를 안 쓴다"] = a.hh == 300 and a.hh_ok == 0 and a.hh_why == "대조할 근거 없음"
    out["그래도 밀도는 읽는다"] = a.far == 200.0 and a.far_why == ""
    a = R([recap()], [], build_year=2005, evidence=E(None))
    out["그 법정동의 전수가 없으면 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "법정동 전수 없음"
    a = R([recap()], [], build_year=2005, evidence=E(0))
    out["전수에 그 필지가 없으면 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "전수 표제부에 그 필지가 없음"

    # 샛별한양6(고층1109): 총괄 3,227 은 옆 네 단지까지 센 값이고 그 필지의 다섯 동은 657세대다.
    a = R([recap(hhldCnt=3227)], [], build_year=2005, evidence=E(657))
    out["옆 단지까지 센 총괄은 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "전수 표제부 합과 다름"
    # 가야3주공: 총괄 3,698, 동 합 1,849 — 정확히 두 배. 삼성미도: 총괄 12, 동 합 76.
    a, b = (R([recap(hhldCnt=h)], [], build_year=2005, evidence=E(lot)) for h, lot in ((3698, 1849), (12, 76)))
    out["세대수 칸이 틀린 총괄은 안 쓴다"] = a.hh_ok == 0 and b.hh_ok == 0
    a = R([recap(hhldCnt=300)], [], build_year=2005, evidence=E(290))
    out["전수와 조금 다른 것은 받는다"] = a.hh_ok == 300

    # 서희스타힐스포레스트: 총괄 1,872 = 그 필지 838 + 같은 이름의 다른 필지 1,034. 총괄이 다 센 것이다.
    a = R([recap(hhldCnt=1872)], [], build_year=2005, evidence=E(838, 1034))
    out["여러 필지를 다 센 총괄은 받는다"] = a.hh_ok == 1872
    # 그 총괄에 딸린 동별 표제부는 이 필지 것뿐이다. 거래에는 다른 필지의 동·더 높은 층이 나온다.
    a = R([recap(hhldCnt=1872)], dongs(range(101, 109)), build_year=2005,
          evidence=E(838, 1034, frozenset({"101", "115", "120"}), 29))
    out["여러 필지를 다 센 총괄을 이 필지의 동·층으로 버리지 않는다"] = a.hh_ok == 1872
    # 진산마을삼성5차: 총괄 611 = 그 필지뿐. 같은 이름의 동이 임자 없는 필지에 1,217세대 더 있고
    # 거래에는 그 동들도 나온다(K-apt 1,828).
    lot_dongs = dongs(range(501, 507), hh=102)
    a = R([recap(hhldCnt=611)], lot_dongs, build_year=2005,
          evidence=E(611, 1217, frozenset(str(n) for n in range(501, 519))))
    out["단지가 다른 필지까지 걸쳐 있으면 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "같은 이름의 동이 다른 필지에도 있음"
    # 합치면 598% 다. 그 대지는 이 필지의 동만의 것이다.
    out["제 필지의 대지면 일부 동만 읽혀도 용적률은 쓴다"] = a.far == 200.0 and a.land_hh > 0
    # 권선3지구주공1단지: 세 동만 읽혔는데 대지는 일곱 동의 것이다. 합쳐야 205% 다.
    a = R([recap(hhldCnt=156, platArea=20027, vlRatEstmTotArea=16100, vlRat=80.39, bcRat=8.39)], dongs((125, 126, 127), hh=52),
          build_year=2005, evidence=E(156, 241, frozenset(str(n) for n in range(121, 128))))
    out["대지가 단지 전체의 것일 수 있으면 용적률도 안 쓴다"] = a.far == 0 and a.far_why == "단지의 일부 동만 읽힘"
    # 휴먼시아물푸레마을3단지: 같은 이름의 임대 단지가 옆에 있다(거래가 없어 DB 에 없다). 거래에
    # 나온 동은 전부 이 필지의 동이다.
    a = R([recap(hhldCnt=611)], lot_dongs, build_year=2005,
          evidence=E(611, 2667, frozenset({"501", "503", "506"})))
    out["이름만 같은 남의 동 때문에 멀쩡한 값을 버리지 않는다"] = a.hh_ok == 611
    a = R([recap(hhldCnt=611)], [], build_year=2005, evidence=E(611, 250, frozenset({"501"})))
    out["남인지 가를 동 이름이 없으면 버린다"] = a.hh_ok == 0
    # 합쳐도 282% 라 대지가 전체의 것일 수 있는 크기다. 그래도 동을 못 견주면 버릴 근거가 없다.
    out["일부만 읽혔다는 근거가 없으면 용적률은 쓴다"] = a.far == 200.0 and a.land_hh > 0

    # 용인보정대림(1차): 그 지번에는 101동 18세대뿐이고 단지는 13필지 13동 232세대다.
    one = [title(hhldCnt=18, dongNm="101동", grndFlrCnt=4)]
    a = R([], one, build_year=2012, evidence=E(18, 214, frozenset({"101", "102", "105", "113"})))
    out["한 동만 읽힌 단지는 안 쓴다"] = a.hh_ok == 0
    # 동은101동: DB 가 동 하나를 단지로 잡았다. 102동은 옆 지번에 있고 DB 에 없다.
    a = R([], one, build_year=2012, evidence=E(18, 18, frozenset({"101"})))
    out["동 하나가 단지인 곳은 받는다"] = a.hh_ok == 18

    # 신호정자: 그 지번의 대장은 102동 47세대·11층인데 거래에는 101동 15층이 나온다.
    sh = [title(hhldCnt=47, dongNm="102동", grndFlrCnt=11)]
    a = R([], sh, build_year=2012, evidence=E(47, 0, frozenset({"101", "102"})))
    out["거래에 나온 동이 대장에 없으면 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "거래에 나온 동이 대장에 없음"
    out["나머지 동의 크기를 모르고 용적률이 낮으면 안 쓴다"] = a.far == 0
    # 한솔아파트(107동): 한 필지 한 동 35세대인데 거래의 동 칸에 '1' 이 적혔다. 한 세대만 더해도 302% 다.
    a = R([], [title(hhldCnt=35, dongNm="107동", grndFlrCnt=10, platArea=1419.6, vlRatEstmTotArea=4167.3, vlRat=293.56,
                     bcRat=43.72, archArea=620.6)], build_year=2012, evidence=E(35, 0, frozenset({"1"})))
    out["읽힌 동만으로 법정 상한에 닿으면 동 이름이 어긋나도 용적률은 쓴다"] = round(a.far, 1) == 293.6 and a.land_hh > 0
    # 망포역아이파크: 512세대가 읽혔고 옆 필지에 109동 42세대가 더 있다. 누구 대지든 8% 차이다.
    a = R([recap(hhldCnt=512)], dongs(range(101, 109), hh=64), build_year=2005,
          evidence=E(512, 42, frozenset({"101", "109"})))
    out["빠진 동이 몇 세대 안 되면 용적률을 쓴다"] = a.far == 200.0 and a.land_hh > 0
    a = R([], sh, build_year=2012, evidence=E(47, 0, frozenset(), 15))
    out["거래 층이 대장 층수보다 높으면 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "거래 층이 대장 층수보다 높음"
    # 휴먼시아물푸레마을3단지: 거래에 나온 동이 전부 대장에 있는데 대장 층수가 낮게 적혔다.
    a = R([], sh, build_year=2012, evidence=E(47, 0, frozenset({"102"}), 15))
    out["거래에 나온 동이 전부 대장에 있으면 층으로 버리지 않는다"] = a.hh_ok == 47
    a = R([], [title(hhldCnt=47, dongNm="신호정자아파트", grndFlrCnt=11)], build_year=2012,
          evidence=E(47, 0, frozenset({"101"}), 11))
    out["대장의 동 이름이 건물명이면 동으로는 견주지 않는다"] = a.hh_ok == 47

    # 대장에는 '상가'·'관리동' 이 공동주택 주건축물로 적힌 줄이 섞인다. 그런 이름 하나로 대조가 꺼지면 안 된다.
    shop = dongs((101, 102)) + [title(dongNm="상가동", hhldCnt=0, useAprDay="20050630")]
    a = R([recap(hhldCnt=200)], shop, build_year=2005, evidence=E(200, 0, frozenset({"101", "102", "103"})))
    b = R([recap(hhldCnt=200)], shop, build_year=2005, evidence=E(200, 0, frozenset({"101", "102"})))
    out["대장에 상가동이 섞여도 거래의 동과 견준다"] = a.hh_why == "거래에 나온 동이 대장에 없음" and b.hh_ok == 200
    # 총괄표제부만 있고 동별 표제부를 못 받았다. '못 견줌' 은 '어긋나지 않음' 이 아니다.
    a = rule.read([recap()], [], build_year=2005, evidence=E(300, 0, frozenset({"101"})))
    out["동별 표제부를 못 받은 총괄은 안 쓴다"] = a.hh_ok == 0 and a.hh_why == "동별 표제부 없음" and a.far == 200.0

    # 주몽2-10: 총괄 2,118 = 전수의 그 필지 합, 거래의 동도 다 대장에 있다. K-apt 는 그 지번에
    # 927세대와 1,191세대 두 단지를 둔다.
    a = R([recap(hhldCnt=2118)], [], build_year=2005, evidence=E(2118, kapt_lot=(927, 1191)))
    out["한 지번의 두 단지를 합친 대장은 안 쓴다"] = a.hh_ok == 0 and a.hh_why == rule.KAPT_LOT_WHY
    out["대지와 세대수를 함께 센 대장의 비는 쓴다"] = a.land_hh == round(15000 / 2118, 2)
    # 엘지빌리지4: 대지는 네 차수의 것인데 세대수는 한 차수다. 용적률은 세대수와 무관해 맞는다.
    a = R([recap(hhldCnt=100)], [], build_year=2005, evidence=E(100, kapt_lot=(324,)))
    out["세대수를 일부만 센 대장은 용적률만 쓴다"] = a.far == 200.0 and a.land == 15000 and a.land_hh == 0
    # 세대당 연면적이 300㎡ 여도 K-apt 와 맞으면 세대수가 맞는 것이다 — 큰 평형이거나 복합 단지다.
    a = R([recap(hhldCnt=100)], [], build_year=2005, evidence=E(100))
    out["세대수가 맞는 대장은 연면적이 커도 비를 쓴다"] = a.hh_ok == 100 and a.land_hh == 150.0
    a = R([recap(hhldCnt=927)], [], build_year=2005, evidence=E(927, kapt_lot=(1191, 930)))
    out["그 지번의 K-apt 단지 하나와 맞으면 쓴다"] = a.hh_ok == 927
    a = R([recap()], [], build_year=2005, evidence=E(300, wrong_lot=True))
    out["물은 지번이 아닌 대장은 안 쓴다"] = a.hh_ok == 0 and a.far == 0 and a.hh_why == rule.WRONG_LOT_WHY

    # 신우: 표제부에 '701동내지708동' 518세대가 동 여덟 줄과 나란히 있다. 더하면 1,036 이다.
    agg = dongs(range(701, 709), hh=60) + [title(hhldCnt=480, dongNm="701동내지708동", useAprDay="20050630")]
    a = R([], agg, build_year=2005, evidence=E(960))
    out["합계 줄이 섞인 표제부는 안 쓴다"] = a.hh_ok == 0 and a.hh_why == a.far_why == "표제부에 합계 줄이 섞임"

    # 전수 표제부 색인. 그 필지 합, 임자 없는 같은 이름 동.
    u = lambda bjd, plc, nm, purps, hh, apr, seen="20261013": ("41117", bjd, plc, nm, purps, hh, apr, seen)  # noqa: E731
    owned = {("41117", "10300"): {rule.Lot("0", "0010", "0000"), rule.Lot("0", "0020", "0000")}}
    cen = rule.Census([
        u("10300", "경기도 수원시 영통동 10번지", "대림아파트", "공동주택", 18, "20020510"),
        u("10300", "경기도 수원시 영통동 10번지", "대림상가", "제1종근린생활시설", 5, "20020510"),
        u("10300", "경기도 수원시 영통동 10번지", "대림아파트", "공동주택", 40, "19900101", "20251013"),  # 말소된 옛 동
        u("10300", "경기도 수원시 영통동 11번지", "대림 아파트", "공동주택", 19, "20020601"),   # 임자 없는 필지
        u("10300", "경기도 수원시 영통동 20번지", "대림아파트", "공동주택", 300, "20020601"),   # 다른 단지의 필지
        u("10300", "경기도 수원시 영통동 12번지", "대림아파트", "공동주택", 77, "19950601"),    # 연도가 다르다
        u("10400", "경기도 수원시 원천동 1039번지", "우남", "공동주택", 700, "20021230"),
        u("10400", "경기도 수원시 원천동 1041번지", "우남", "공동주택", 413, "20030630"),       # 이듬해 준공된 옆 필지
    ], {**owned, ("41117", "10400"): {rule.Lot("0", "1039", "0000")}})
    out["이듬해 준공된 옆 필지의 같은 이름 동도 센다"] = (
        cen.evidence("41117", "10400", {"경기도 수원시 원천동 1039번지"}) == (700, 413))
    got = cen.evidence("41117", "10300", {"경기도  수원시 영통동 10번지 "})
    out["그 필지의 공동주택 세대수만, 가장 최근 전수에 있던 줄만 센다"] = got[0] == 18
    out["다른 단지의 필지에 있는 같은 이름 동은 세지 않는다"] = got[1] == 19
    out["전수가 없는 법정동은 없다고 한다"] = cen.evidence("41117", "99999", {"x"}) == (None, 0)
    out["지번 주소에서 지번을 읽는다"] = (
        rule.plc_lot("경기도 수원시 영통구 영통동 973-3번지") == rule.Lot("0", "0973", "0003")
        and rule.plc_lot("경기도 화성시 봉담읍 동화리 산12번지") == rule.Lot("1", "0012", "0000"))
    out["K-apt 주소에서 법정동과 지번을 읽는다"] = (
        rule.addr_lot("경기도 군포시 산본동 1055 매화마을") == ("산본동", rule.Lot("0", "1055", "0000"))
        and rule.addr_lot("경기도 수원장안구 파장동 635- 북수원하우스토리 아파트") == ("파장동", rule.Lot("0", "0635", "0000"))
        and rule.addr_lot("경기도 수원시 영통구 봉영로 1620") is None and rule.addr_lot(None) is None)
    out["동 이름을 같은 모양으로 맞춘다"] = (
        [rule.norm_dong(x) for x in ("제101동", "101 동", "a동", "가동", "청계포레스트 403동", "114동(68세대)")]
        == ["101", "101", "A", "가", "403", "114"])
    out["번호가 있어도 아파트 동이 아닌 이름은 견주지 않는다"] = (
        {rule.norm_dong(x) for x in ("주건축물제1동", "부속건축물제2동", "상가1동", "701동내지708동")} == {""})
    # 필지마다 한 동인 단지. 어느 필지에나 있는 기본 이름이 같다고 '이 필지의 동' 으로 보면 안 된다.
    a = read([], [title(hhldCnt=19, dongNm="주건축물제1동", grndFlrCnt=5)], build_year=2012,
             evidence=E(19, 19, frozenset({"주건축물제1동"})))
    out["기본 동 이름이 같은 것은 근거가 아니다"] = a.hh_ok == 0
    return out


# ── 3) 받기 ────────────────────────────────────────────────────────────
@contextmanager
def fake_api(script):
    """`_get` 을 가짜로. `script(op, params, n)` 이 (rows, total) 을 주거나 예외를 던진다. 부른 횟수를 센다."""
    class Calls(list):
        waits: list[float]

    calls = Calls()
    calls.waits = []

    def get(op, params):
        calls.append(op)
        rows, total = script(op, params, len(calls))
        return {"totalCount": total, "items": {"item": rows} if rows else ""}, "9000"

    keep = br._get, br.time
    br._get, br.time = get, types.SimpleNamespace(sleep=calls.waits.append)
    try:
        yield calls
    finally:
        br._get, br.time = keep


def _raises(fn) -> tuple[bool, str]:
    try:
        fn()
        return False, ""
    except br.BldError as exc:
        return True, str(exc)


# 특수문자가 든 가짜 키. 다 글자뿐인 키로 시험하면 인코딩한 꼴이 원문과 같아 못 지워도 통과한다.
KEY = "SECRET+k/9x8y=="


def fetch_cases() -> dict[str, bool]:
    out = {}
    lot = ("41117", "10300", "0", "0123", "0004")
    one = [{"hhldCnt": 26}]
    many = [{"hhldCnt": 60}, {"hhldCnt": 60}, {"hhldCnt": 60}]

    seen = {"recap": 0}

    def flaky(op, params, n):
        if "Recap" in op:
            seen["recap"] += 1
            return ([], 0) if seen["recap"] == 1 else ([{"hhldCnt": 180}], 1)
        return many, 3

    with fake_api(flaky):
        try:
            kind, rows, _ = br.fetch_lot(*lot)
        except br.BldError:
            kind, rows = "오류", []
    out["총괄이 한 번 0 으로 와도 다시 물어 받는다"] = kind == "recap" and rows[0]["hhldCnt"] == 180

    with fake_api(lambda op, p, n: ([], 0) if "Recap" in op else (one, 1)) as calls:
        kind, rows, _ = br.fetch_lot(*lot)
    out["한 동짜리는 총괄을 한 번만 더 묻고 표제부를 받는다"] = (
        kind == "title" and calls.count("getBrRecapTitleInfo") == 2 and calls.count("getBrTitleInfo") == 1)

    # 총괄표제부가 있는데 표제부가 한 줄인 필지(해오름 등 다섯 곳). 총괄이 처음 한 번만 0 으로 온다.
    seen["recap"] = 0
    with fake_api(lambda op, p, n: flaky(op, p, n) if "Recap" in op else (one, 1)):
        kind, rows, _ = br.fetch_lot(*lot)
    out["표제부가 한 줄이어도 총괄을 한 번 더 묻는다"] = kind == "recap"

    with fake_api(lambda op, p, n: ([], 0)) as calls:
        kind, rows, _ = br.fetch_lot(*lot)
    out["끝까지 비어야 '없음' 이다"] = kind == "" and len(calls) == 2 * br.ZERO_RETRY

    def down(op, params, n):
        raise httpx.ConnectError(f"https://apis.data.go.kr/x?serviceKey={KEY} 연결 실패")

    with fake_api(down):
        raised, msg = _raises(lambda: br.fetch_lot(*lot))
    out["접속 오류를 '대장 없음' 으로 적지 않는다"] = raised
    out["오류 글에 요청 주소(키)가 안 실린다"] = raised and "SECRET" not in msg and "serviceKey" not in msg

    def once(op, params, n):
        if n == 1:
            raise httpx.ReadTimeout("느림")
        return [{"hhldCnt": 300}], 1

    with fake_api(once):
        try:
            kind, rows, _ = br.fetch_lot(*lot)
        except br.BldError:
            kind = "오류"
    out["접속 오류 한 번은 다시 물어 넘긴다"] = kind == "recap"

    # 둘째 쪽의 총 건수가 0 으로 와도 첫 쪽의 값을 쥐고 끝까지 받는다.
    def paged(op, params, n):
        first = params["pageNo"] == 1
        return [{"hhldCnt": 1, "mgmBldrgstPk": f"{params['pageNo']}-{i}"} for i in range(100 if first else 50)], 150 if first else 0

    with fake_api(paged):
        kind, rows, _ = br.fetch_lot(*lot)
    out["쪽이 넘어가면 끝까지 받는다"] = len(rows) == 150

    def short(op, params, n):
        return ([{"hhldCnt": 1}] * 100, 150) if params["pageNo"] == 1 else ([], 150)

    with fake_api(short):
        raised, _ = _raises(lambda: br.fetch_lot(*lot))
    out["뒤쪽이 비면 모자란 채로 넘기지 않는다"] = raised
    with fake_api(lambda op, p, n: ([], 3)):
        raised, _ = _raises(lambda: br.fetch_lot(*lot))
    out["총 건수는 있는데 줄이 비면 '없음' 으로 읽지 않는다"] = raised

    def overlap(op, params, n):
        return [{"hhldCnt": 1, "mgmBldrgstPk": str(i)} for i in range(100 if params["pageNo"] == 1 else 50)], 150

    with fake_api(overlap):
        raised, _ = _raises(lambda: br.fetch_lot(*lot))
    out["쪽이 겹쳐 같은 대장이 두 번 오면 올린다"] = raised

    def kind_of(api) -> str:
        with fake_api(api):
            try:
                br.fetch_lot(*lot)
            except br.BldError as exc:
                return type(exc).__name__
        return ""

    out["그 필지만의 오류와 접속 오류를 가른다"] = [kind_of(f) for f in (short, overlap, down)] == ["LotError", "LotError", "BldError"]

    # 진짜 `_get` 을 지나는 길 — 응답의 모양. 한도 초과·게이트웨이 오류가 header 없는 JSON 으로 오면
    # 0건으로 읽혔다. `_get` 만 부르지 않고 `fetch_lot`·`fetch_lot_titles` 까지 부른다 — 중간에서 오류를
    # 빈 결과로 삼키면 같은 실패가 한 층 위에서 되살아난다.
    coded = quote(KEY, safe="")
    url = f"http://apis.data.go.kr/x?serviceKey={coded}"

    def http(status, text):
        req = httpx.Request("GET", url)
        keep = br.httpx, br.time, br.settings.molit_service_key
        br.httpx = types.SimpleNamespace(get=lambda *a, **k: httpx.Response(status, text=text, request=req),
                                         HTTPError=httpx.HTTPError)
        br.time = types.SimpleNamespace(sleep=lambda s: None)
        br.settings.molit_service_key = KEY  # 설정 객체째 바꾸면 `core/scrub.py` 가 이 키를 모른다
        try:
            return [_raises(lambda: fn(*lot)) for fn in (br.fetch_lot, br.fetch_lot_titles)]
        finally:
            br.httpx, br.time, br.settings.molit_service_key = keep

    def reply(code="00", msg="NORMAL SERVICE.", body='{"totalCount": "0", "items": {}}'):
        return f'{{"response": {{"header": {{"resultCode": "{code}", "resultMsg": "{msg}"}}, "body": {body}}}}}'

    out["정말 0건인 응답은 받는다"] = http(200, reply()) == [(False, ""), (False, "")]
    broken = {
        "한도 초과(429)": (429, '{"message": "limit"}'),
        "서버 오류인데 본문은 정상 모양": (500, reply()),
        "게이트웨이 화면": (502, f"<html>The requested URL {url} was rejected"),
        "200 인데 요청 주소를 되돌리는 화면": (200, f"<html>Request rejected: {url}&_type=json"),
        "200 인데 키만 되돌리는 화면": (200, f"<html>key {KEY} is not registered"),
        "키를 인코딩해 되돌리는 화면": (200, f"<html>key {coded} is not registered"),
        "키를 소문자로 인코딩해 되돌리는 화면": (200, f"<html>key {coded.replace('%2B', '%2b').replace('%2F', '%2f').replace('%3D', '%3d')} x"),
        "키를 두 번 인코딩해 되돌리는 화면": (200, f"<html>key {quote(coded, safe='')} is not registered"),
        "결과 코드가 한도 초과": (200, reply("22", f"LIMITED {url}")),
        "header 없음": (200, "{}"),
        "response 가 글자": (200, '{"response": "error"}'),
        "잘린 응답": (200, reply()[:60]),
        "body 가 없음": (200, reply(body="null")),
        "totalCount 가 없음": (200, reply(body='{"items": {}}')),
    }
    got = {k: http(*v) for k, v in broken.items()}
    for k, pair in got.items():
        out[f"'대장 없음' 으로 읽지 않는다 — {k}"] = all(raised for raised, _ in pair)
    out["어느 오류 글에도 키가 안 실린다"] = all("SECRET" not in m and "http" not in m for pair in got.values() for _, m in pair)

    # 표제부만 묻는 길. 한 번 0 으로 와도 다시 묻고, 다시 물을 때마다 쉰다(몰아치면 또 0 이 온다).
    with fake_api(lambda op, p, n: ([], 0) if n < 3 else (many, 3)) as calls:
        rows, _ = br.fetch_lot_titles(*lot)
    out["동별 표제부가 0 으로 와도 다시 물어 받는다"] = len(rows) == 3 and calls == ["getBrTitleInfo"] * 3
    out["빈 응답 뒤에는 쉬었다 묻는다"] = calls.waits.count(br.ZERO_WAIT) == 2
    with fake_api(lambda op, p, n: ({"hhldCnt": 26, "dongNm": "101동"}, 1)):   # 한 줄이면 목록이 아니라 줄 하나로 온다
        rows, _ = br.fetch_lot_titles(*lot)
    out["한 줄짜리 응답도 읽는다"] = len(rows) == 1 and rows[0].get("dongNm") == "101동"
    with fake_api(lambda op, p, n: ([{"mgmBldrgstPk": None}, {"mgmBldrgstPk": ""}, {"mgmBldrgstPk": "1"}], 3)):
        raised, _ = _raises(lambda: br.fetch_lot_titles(*lot))
    out["대장 번호가 빈 줄 둘을 겹친 것으로 보지 않는다"] = not raised
    # 규칙이 읽는 칸을 하나라도 안 남기면 그 대조가 소리 없이 꺼진다.
    used = set(re.findall(r"\.get\(\"(\w+)\"\)", Path(rule.__file__).read_text(encoding="utf-8"))) | set(rule._RECAP_FILL)
    out["규칙이 읽는 칸을 다 남긴다"] = len(used) > 8 and used | {"platPlc", "mgmBldrgstPk"} <= set(br.LOT_KEEP)
    return out


# ── 4) 채우기 · 5) 매 실행 검사 ─────────────────────────────────────────
PLC = "경기도 수원시 영통구 영통동 {}번지"
SEEN = "20261013"


def _db() -> Session:
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    db = Session(eng, autoflush=False, expire_on_commit=False)
    _run_of(db)
    return db


def _run_of(db: Session, day=SEEN, sgg=("41117", "41461", "41173"), expected=9, fetched=9) -> None:
    """법정동 전수를 온전히 받았다는 기록. 이것이 없으면 전수를 안 믿는다."""
    for g in sgg:
        db.add(BldRun(sigungu_cd=g, bjdong_cd="10300", taken_on=day, expected=expected, fetched=fetched))


def _unit(db: Session, pk: str, jibun: str, name: str, hh: int, *, year=2005, sgg="41117", seen=SEEN) -> None:
    db.add(BldUnit(pk=pk, sigungu_cd=sgg, bjdong_cd="10300", plat_plc=PLC.format(jibun), bld_nm=name,
                   main_purps="공동주택", hhld_cnt=hh, use_apr_day=f"{year}0630", last_seen=seen))


def _add(db: Session, cid: int, *, hh=None, jibun=None, year=2005, sgg="41117",
         recap_rows=None, title_rows=None, skip="", census="same", plc=None) -> None:
    """단지 하나와 그 대장. `census` 는 전수 표제부가 그 필지에 적은 세대수('same' = 대장과 같다, None = 없다).
    `plc` 는 받은 줄에 적힌 주소(안 주면 물은 지번)."""
    jibun = jibun or str(cid)
    at = plc or PLC.format(jibun)
    put = lambda rows: json.dumps([{**r, "platPlc": at} for r in rows]) if rows else ""  # noqa: E731
    db.add(Complex(id=cid, name=f"단지{cid}", name_key=f"k{cid}", sgg_cd=sgg, umd_nm="영통동",
                   jibun=jibun, build_year=year, household_count=hh))
    kind = "recap" if recap_rows else "title" if title_rows else ""
    db.add(BldRecap(complex_id=cid, kind=kind, skip=skip, filled_hh=0, sigungu_cd=sgg, bjdong_cd="10300",
                    recap_json=put(recap_rows), title_json=put(title_rows or (BLANK if recap_rows else None))))
    said = sum(int(r.get("hhldCnt") or 0) for r in (recap_rows or title_rows or [])) if census == "same" else census
    if said is not None and kind and not db.query(BldUnit).filter_by(plat_plc=at, sigungu_cd=sgg).count():
        _unit(db, f"u{cid}", jibun if plc is None else plc.split()[-1].removesuffix("번지"), f"단지{cid}아파트", said,
              year=year, sgg=sgg)
        db.flush()


def _hh(db: Session) -> dict[int, int | None]:
    return {c.id: c.household_count for c in db.query(Complex)}


def fill_cases() -> dict[str, bool]:
    out = {}
    db = _db()
    _add(db, 1, hh=500, recap_rows=[recap(hhldCnt=510)])           # K-apt 가 이미 준 곳
    _add(db, 2, recap_rows=[recap(hhldCnt=120)])                   # 빈 곳
    _add(db, 3, jibun="77", recap_rows=[recap()])                  # 한 지번에 둘
    _add(db, 4, jibun="77", recap_rows=[recap()])
    _add(db, 5, skip="none")                                       # 대장 없음
    _add(db, 6, year=2012, title_rows=[title()])                   # 한 동짜리
    _add(db, 7, recap_rows=[recap(hhldCnt=3227)], census=657)      # 옆 단지까지 센 총괄
    _add(db, 8, recap_rows=[recap()], census=None)                 # 전수에 그 필지가 없다
    db.commit()

    todo = ing.pending(db)
    got = ing.fill(db, ing.readings(db))
    first = _hh(db)
    out["K-apt 값은 덮지 않는다"] = first[1] == 500
    out["빈 세대수를 대장 값으로 채운다"] = first[2] == 120 and first[6] == 26
    out["못 믿는 대장으로는 안 채운다"] = first[3] is None and first[4] is None and first[5] is None
    out["전수 표제부와 안 맞는 세대수로는 안 채운다"] = first[7] is None and first[8] is None
    out["검진이 세는 '채울 곳' 이 실제로 채운 수와 같다"] = todo[:2] == (2, 0) and got["채움"] == 2 and ing.pending(db)[:2] == (0, 0)

    got = ing.fill(db, ing.readings(db))
    out["두 번 돌려도 같다"] = _hh(db) == first and not got.get("채움")

    db.get(Complex, 2).household_count = 130                       # K-apt 가 나중에 찾아 썼다
    db.commit()
    ing.fill(db, ing.readings(db))
    out["K-apt 가 나중에 쓴 값도 덮지 않는다"] = _hh(db)[2] == 130
    out["그 단지의 '대장이 채운 값' 표시를 지운다"] = db.query(BldRecap).filter_by(complex_id=2).one().filled_hh == 0

    db.get(Complex, 6).build_year = 1990                           # 이제 연도가 안 맞는다
    db.commit()
    todo = ing.pending(db)
    got = ing.fill(db, ing.readings(db))
    out["못 믿게 된 제 값은 도로 비운다"] = _hh(db)[6] is None and got.get("도로 비움") == 1 and todo[:2] == (0, 1)
    db.close()

    # K-apt 와 대장은 대부분 같은 수다. K-apt 가 같은 수를 쓴 뒤 대장을 못 믿게 돼도 그 값은 남아야 한다.
    db = _db()
    _add(db, 1, year=2012, title_rows=[title()])
    db.commit()
    ing.fill(db, ing.readings(db))
    ingest_kapt._release(db, [1])                                  # K-apt 가 26 을 썼다
    db.get(Complex, 1).build_year = 1990
    db.commit()
    ing.fill(db, ing.readings(db))
    out["K-apt 가 같은 수를 쓴 뒤에는 대장 것이 아니다"] = _hh(db)[1] == 26
    db.close()

    # 못 채운 단지에 옛 표시가 남아 있으면, 다른 출처가 우연히 같은 수를 썼을 때 그것을 지운다.
    db = _db()
    _add(db, 1, year=1990, title_rows=[title()])                   # 연도가 달라 못 채운다
    db.get(BldRecap, 1).filled_hh = 26                             # 예전에 채웠던 표시
    db.commit()
    ing.fill(db, ing.readings(db))
    out["못 채운 단지의 옛 표시를 지운다"] = db.query(BldRecap).one().filled_hh == 0
    db.close()
    return out


def density_cases() -> dict[str, bool]:
    """용적률·세대당 대지. 출처가 대장 하나라 주인을 가르지 않는다 — 늘 규칙이 말하는 값이다."""
    out = {}
    db = _db()
    _add(db, 1, hh=500, recap_rows=[recap(hhldCnt=600)], census=600)  # K-apt 500, 대장 600 · 대지 15,000㎡
    _add(db, 2, recap_rows=[recap()])                                 # 300세대 · 용적률 200%
    _add(db, 3, jibun="77", recap_rows=[recap()])                     # 한 지번에 둘 — 대장이 누구 것인지 모른다
    _add(db, 4, jibun="77", recap_rows=[recap()])
    _add(db, 5, skip="none")                                          # 대장 없음
    _add(db, 6, recap_rows=[recap(hhldCnt=60)], census=300)           # 세대수 칸이 틀린 대장
    _add(db, 7, recap_rows=[recap(platArea=15)])                      # 대지면적이 1/1000
    db.add(Complex(id=8, name="단지8", name_key="k8", sgg_cd="41117", umd_nm="영통동", jibun="8", build_year=2005))  # 아직 안 물었다
    db.commit()
    dens = lambda: {c.id: (c.far_pct, c.land_hh_m2) for c in db.query(Complex)}  # noqa: E731

    def fill() -> dict[str, int]:
        ing.fill(db, ing.readings(db))
        return ing.fill_density(db, ing.readings(db))

    off = ing.pending(db)[2]
    got, first = fill(), dens()
    out["용적률과 세대당 대지를 적는다"] = first[2] == (200.0, 50.0)
    out["K-apt 단지에도 적고, 세대당 대지는 대장의 세대수로 나눈다"] = first[1] == (200.0, 25.0)
    out["못 믿는 대장의 밀도는 안 적는다"] = all(first[i] == (None, None) for i in (3, 4, 5, 7, 8))
    out["세대수 칸이 틀린 대장은 용적률만 적는다"] = first[6] == (200.0, None)
    out["검진이 세는 '밀도가 어긋난 곳' 이 실제로 바꾼 수와 같다"] = off == got["바꿈"] == 3 and ing.pending(db)[2] == 0
    again = fill()
    out["밀도도 두 번 돌리면 그대로다"] = dens() == first and not again.get("바꿈") and not again.get("비움")

    db.get(Complex, 2).build_year = 1990                              # 이제 연도가 안 맞는다
    db.commit()
    off, got = ing.pending(db)[2], fill()
    out["못 믿게 된 밀도는 비운다"] = dens()[2] == (None, None) and off == got.get("비움") == 1
    # `scripts.migrate` 를 안 돌린 DB. 못 알아채면 검진이 역추적만 남기고 죽는다.
    old = Session(create_engine("sqlite://", poolclass=StaticPool))
    old.execute(text("create table complexes (id integer, far_pct float)"))
    out["옛 DB 에 없는 컬럼을 이름으로 알린다"] = ing.missing_columns(old) == ["land_hh_m2"] and not ing.missing_columns(db)
    old.close()
    db.close()
    return out


def wiring_cases() -> dict[str, bool]:
    """대조의 근거가 DB 에서 규칙까지 이어지는가. 규칙은 손으로 만든 근거로 시험하므로, `evidence()` 가
    동·층·이웃 필지·K-apt 를 안 넘겨도 그 시험은 다 통과한다."""
    out = {}
    db = _db()
    trade = lambda cid, dong, floor: db.add(Trade(  # noqa: E731
        complex_id=cid, deal_date=dt.date(2026, 5, 1), deal_ym="2026-05", exclusive_area=84.9, floor=floor,
        deal_amount=50000, apt_dong=dong))
    lot3 = lambda: dongs((101, 102, 103))  # noqa: E731
    _add(db, 1, recap_rows=[recap()], title_rows=lot3())            # 거래에 104동이 나온다
    trade(1, "101", 5); trade(1, "104", 6)                          # noqa: E702
    _add(db, 2, recap_rows=[recap()], title_rows=lot3())            # 거래의 동이 다 대장에 있다
    trade(2, "101", 5); trade(2, "103동", 6)                        # noqa: E702
    _add(db, 3, title_rows=[title(dongNm=" ", grndFlrCnt=6)], year=2012)   # 6층 건물에 거래는 8층
    db.flush()
    db.get(Complex, 3).max_floor = 8
    _add(db, 4, recap_rows=[recap()])                               # 임자 없는 옆 필지에 같은 이름의 동
    _unit(db, "x4", "904", "단지4 아파트", 400, year=2006)
    _add(db, 5, recap_rows=[recap()])                               # 같은 이름이지만 다른 단지(6)의 필지다
    _add(db, 6, recap_rows=[recap()], census=None)
    _unit(db, "x6", "6", "단지5아파트", 300)
    _add(db, 7, recap_rows=[recap(hhldCnt=2118)])                   # K-apt 는 그 지번에 두 단지를 둔다
    kapt = lambda code, jibun, hh, year=2005: db.add(KaptUnit(  # noqa: E731
        kapt_code=code, sgg_cd="41117", name=code, household_count=hh, build_year=year,
        address=f"경기도 수원시 영통구 영통동 {jibun} {code}아파트", first_seen=SEEN, last_seen=SEEN))
    kapt("A7", "7", 927); kapt("B7", "7", 1191)                     # noqa: E702
    _add(db, 8, recap_rows=[recap()])                               # 재건축 전의 K-apt 단지는 다른 단지다
    kapt("A8", "8", 900, year=1985)
    _add(db, 9, recap_rows=[recap()])                               # 그 K-apt 는 이름으로 10 에 붙어 있다
    _add(db, 10, hh=900, recap_rows=[recap(hhldCnt=900)])
    db.flush()
    db.get(Complex, 10).kapt_code = "A9"
    kapt("A9", "9", 900)
    _add(db, 11, recap_rows=[recap()], plc=PLC.format("511"))       # 511번지 대장이 왔다
    _add(db, 12, recap_rows=[recap()])                              # 총괄만 받고 표제부를 못 받았다
    db.flush()
    db.query(BldRecap).filter_by(complex_id=12).one().title_json = "[]"
    db.commit()
    why = {cid: rd.hh_why for cid, rd in ing.readings(db).items()}
    out["거래의 동이 규칙까지 간다"] = why[1] == "거래에 나온 동이 대장에 없음" and why[2] == ""
    out["거래의 최고층이 규칙까지 간다"] = why[3] == "거래 층이 대장 층수보다 높음"
    out["임자 없는 필지의 같은 이름 동이 규칙까지 간다"] = why[4] == "같은 이름의 동이 다른 필지에도 있음"
    out["다른 단지가 올라앉은 필지의 동은 세지 않는다"] = why[5] == ""
    out["K-apt 전수의 그 지번 단지가 규칙까지 간다"] = why[7] == rule.KAPT_LOT_WHY
    out["준공 연도가 다르거나 다른 단지에 붙은 K-apt 와는 안 견준다"] = why[8] == "" and why[9] == ""
    out["받은 줄의 주소가 물은 지번과 다르면 안 쓴다"] = why[11] == rule.WRONG_LOT_WHY
    out["표제부를 못 받은 총괄은 채우지 않는다"] = why[12] == "동별 표제부 없음"

    # 다음 스냅샷에서 그 법정동이 통째로 0 으로 왔다. 기대 0·받음 0 이라 '온전' 해 보인다.
    _run_of(db, "20270110", ("41117",), 0, 0)
    db.commit()
    out["0 으로 온 전수를 '온전히 받음' 으로 읽지 않는다"] = {cid: rd.hh_why for cid, rd in ing.readings(db).items()} == why

    # 다음 스냅샷이 모자라게 왔다(9줄 중 8줄). 안 온 줄은 말소가 아니라 못 받은 것이다.
    _run_of(db, "20270115", ("41117",), 9, 8)
    for u in db.query(BldUnit).filter(BldUnit.pk != "x4"):
        u.last_seen = "20270115"
    db.commit()
    again = {cid: rd.hh_why for cid, rd in ing.readings(db).items()}
    out["모자라게 받은 전수의 빈 줄을 말소로 읽지 않는다"] = again == why
    # 온전히 받은 스냅샷에서 사라진 줄은 정말 말소다.
    _run_of(db, "20270201", ("41117",), 8, 8)
    for u in db.query(BldUnit).filter(BldUnit.pk != "x4"):
        u.last_seen = "20270201"
    db.commit()
    out["온전히 받은 전수에서 사라진 동은 세지 않는다"] = ing.readings(db)[4].hh_why == ""

    # 후보 표. 세대수 칸이 틀린 대장(전수와 다름)으로 세대당 대지를 나누지 않는다.
    _add(db, 13, recap_rows=[recap(hhldCnt=60, platArea=15000)], census=300)
    _add(db, 14, title_rows=[title(dongNm=f"{d}동", hhldCnt=100, vlRatEstmTotArea=10000, platArea=15000) for d in (101, 102, 103)]
         + [title(dongNm="(총괄)", hhldCnt=300, vlRatEstmTotArea=30000, platArea=15000)], year=2012, census=300)
    for pk in ("u13", "u14"):
        db.query(BldUnit).filter_by(pk=pk).one().last_seen = "20270201"
    db.commit()
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "far.csv")
        ing.write_csv(path, db, ing.readings(db))
        with open(path, encoding="utf-8") as f:
            table = {int(r["complex_id"]): r for r in csv.DictReader(f)}
    out["세대수가 틀린 대장으로 세대당 대지를 나누지 않는다"] = (
        (table[13]["miss"], table[13]["lmiss"], table[13]["lland"]) == ("0", "1", "0.0") and table[2]["lmiss"] == "0")
    out["합계 줄이 섞인 표제부는 후보 표에서 뺀다"] = table[14]["miss"] == "1"
    out["후보 표의 요인 열에는 빈 칸이 없다"] = all(
        r[c] != "" for r in table.values() for c in ("lfar", "lland", "miss", "lmiss", "old30", "old_miss", "old_lfar", "old_lland"))
    db.close()
    return out


def _quiet(fn):
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        got = fn()
    return got, buf.getvalue()


def _problems(build) -> tuple[list[str], str]:
    db = _db()
    build(db)
    db.commit()
    got = _quiet(lambda: ing.audit(db))
    db.close()
    return got


def audit_cases() -> dict[str, Callable[[], bool]]:
    """경우마다 함수 하나 — 무르게 한 규칙은 겨눈 경우만 다시 본다."""
    problems = lambda build: _problems(build)[0]  # noqa: E731

    def town(n_none=1, off=1.0, census="same", n=60, wrong=0, title_wrong=None):
        """K-apt 300세대 단지 `n` 곳. 앞 `n_none` 곳은 '0건', 뒤 `wrong` 곳은 대장이 `off` 배.
        `title_wrong` 을 주면 뒤에 한 동짜리 25곳을 더하고 그중 그만큼을 `off` 배로 둔다."""
        def build(db):
            for i in range(1, n + 1):
                if i <= n_none:
                    _add(db, i, hh=300, skip="none")
                else:
                    k = off if (not wrong or i > n - wrong) and title_wrong is None else 1.0
                    _add(db, i, hh=300, recap_rows=[recap(hhldCnt=round(300 * k))], census=census)
            for i in range(n + 1, n + 26) if title_wrong is not None else ():
                _add(db, i, hh=100, year=2012,
                     title_rows=[title(hhldCnt=round(100 * (off if i <= n + title_wrong else 1.0)))])
        return build

    # 전수는 K-apt 와 같은 말을 한다(300). 그래야 '채울 값' 검사가 아니라 이 검사가 걸린다.
    whole = lambda bad: any("세대수와 맞는 비율이" in b for b in bad)   # 전체 일치율  # noqa: E731
    one = lambda bad: any("맞는 곳이" in b for b in bad)                # 한 구의 일치율  # noqa: E731

    def years_off(db):
        for i in range(1, 61):
            _add(db, i, hh=300, year=1990, recap_rows=[recap()])

    def one_district(db):
        # 세 구 가운데 한 구만 남의 대장을 받았다. 전체로는 92% 가 맞는다.
        for i in range(1, 301):
            sgg = "41117" if i <= 276 else "41461"
            _add(db, i, hh=300, sgg=sgg, recap_rows=[recap(hhldCnt=300 if i <= 276 else 520)], census=300)

    def lots_only(good: int):
        """이름으로 붙은 K-apt 가 하나도 없는 구(41461). 지번으로 붙는 K-apt 24곳 중 `good` 곳만 맞는다."""
        def build(db):
            for i in range(1, 301):
                sgg = "41117" if i <= 276 else "41461"
                _add(db, i, hh=300 if i <= 276 else None, sgg=sgg, recap_rows=[recap()])
                if i > 276:
                    db.add(KaptUnit(kapt_code=f"K{i}", sgg_cd=sgg, name="x", build_year=2005, address=f"경기도 용인시 영통동 {i}",
                                    household_count=300 if i <= 276 + good else 520, first_seen=SEEN, last_seen=SEEN))
        return build

    def uneven(db):
        # 멀쩡한 구도 일치율이 100% 는 아니다. 이것은 걸리면 안 된다.
        # 전체의 8% 가 어긋나지만 전부 전수와도 달라 '채울 값' 이 아니다.
        for i in range(1, 301):
            sgg = "41117" if i <= 260 else "41173"
            bad = i % 13 == 0 if i <= 260 else i % 8 == 0
            _add(db, i, hh=300, sgg=sgg, recap_rows=[recap(hhldCnt=240 if bad else 300)], census=300)

    def with_mine(off_n: int):
        """K-apt 60곳(그중 `off_n` 곳이 어긋남)과 대장이 채운 600곳. 제 값은 제 값과 늘 맞는다."""
        def build(db):
            for i in range(1, 661):
                _add(db, i, hh=300, recap_rows=[recap(hhldCnt=520 if i <= off_n else 300)], census=300)
            db.flush()
            for r in db.query(BldRecap).filter(BldRecap.complex_id > 60):
                r.filled_hh = 300
        return build

    def broken_side(only_one: bool):
        """대장은 K-apt 와 같은데 전수의 합이 절반이다. 통과한 값이 없으니 '맞는 비율' 에는 아무것도 안 걸린다."""
        def build(db):
            for i in range(1, 301):
                sgg = "41117" if i <= 276 else "41461"
                _add(db, i, hh=300, sgg=sgg, recap_rows=[recap()], census=150 if i > 276 or not only_one else "same")
        return build

    def scattered(db):
        # 전수에 없는 단지가 세 구에 7% 씩 흩어졌다. 어느 구도 10% 를 안 넘는다.
        for i in range(1, 301):
            _add(db, i, hh=300, sgg=("41117", "41461", "41173")[i % 3], recap_rows=[recap()], census=None if i <= 21 else "same")

    def lots_off(db):
        # 채울 단지 60곳 중 12곳(20%)이 K-apt 전수의 그 지번 단지와 다르다. 구별 하한 70% 에는 안 걸린다.
        for i in range(1, 161):
            sgg = "41117" if i <= 100 else "41461"
            _add(db, i, hh=300 if i <= 100 else None, sgg=sgg, recap_rows=[recap()])
            if i > 100:
                db.add(KaptUnit(kapt_code=f"K{i}", sgg_cd=sgg, name="x", build_year=2005, address=f"경기도 용인시 영통동 {i}",
                                household_count=300 if i <= 148 else 520, first_seen=SEEN, last_seen=SEEN))

    def lots_with(said: int, census: int, n_off: int, kapt: int):
        """이름으로 붙은 K-apt 가 없는 구의 60곳. 앞 `n_off` 곳은 대장이 `said`, 전수가 `census` 다."""
        def build(db):
            for i in range(1, 361):
                off = 300 < i <= 300 + n_off
                _add(db, i, hh=300 if i <= 300 else None, sgg="41117" if i <= 300 else "41461",
                     recap_rows=[recap(hhldCnt=said if off else 300)], census=census if off else "same")
                if i > 300:
                    db.add(KaptUnit(kapt_code=f"K{i}", sgg_cd="41461", name="x", build_year=2005, address=f"경기도 용인시 영통동 {i}",
                                    household_count=kapt if off else 300, first_seen=SEEN, last_seen=SEEN))
        return build

    def no_far(where: str, n: int):
        """세대수는 멀쩡한데 용적률·대지면적 칸만 비어 온 대장. 큰 구 276곳과 작은 구(41461) 24곳."""
        def build(db):
            for i in range(1, 301):
                sgg = "41117" if i <= 276 else "41461"
                blank = i <= n if where == "큰 구" else i > 300 - n
                _add(db, i, hh=300, sgg=sgg, recap_rows=[recap(platArea=0, vlRat=0) if blank else recap()])
        return build

    def no_dong(db):
        for i in range(1, 81):
            _add(db, i, hh=300, **({"skip": "dong"} if i <= 12 else {"recap_rows": [recap()]}))

    def no_titles(db):
        town()(db)
        db.flush()
        db.query(BldRecap).filter_by(complex_id=9).one().title_json = "[]"

    few = lambda bad: [b for b in bad if "통과한 단지가 너무 적습니다" in b]  # noqa: E731

    def small(n_none: int, bad_lot=0, no_census=0):
        """단지 스무 곳짜리 구(41461)와 멀쩡한 큰 구."""
        def build(db):
            for i in range(1, 301):
                sgg, k = ("41117", 99) if i <= 280 else ("41461", i - 280)
                if k <= n_none:
                    _add(db, i, hh=300, sgg=sgg, skip="none")
                else:
                    _add(db, i, hh=300, sgg=sgg, recap_rows=[recap()], census=None if k <= no_census else "same",
                         plc=PLC.format(5000 + i) if k <= bad_lot else None)
        return build

    return {
        "멀쩡하면 안 걸린다": lambda: problems(town()) == [],
        "한 구에 '0건' 이 몰리면 걸린다": lambda: any("0건" in b for b in problems(town(n_none=12))),
        "작은 구에 정말 없는 단지 셋이 있다고 막지 않는다": lambda: problems(small(3)) == [],
        "작은 구에서도 '0건' 이 몰리면 걸린다": lambda: any("0건" in b for b in problems(small(6))),
        "작은 구가 통째로 남의 대장을 받으면 걸린다": lambda: any("주소가 물은 지번과" in b for b in problems(small(0, bad_lot=20))),
        # 전체로는 13/300(4%)이라 전체 하한에는 안 걸린다.
        "작은 구의 전수만 비어도 걸린다": lambda: (lambda bad: any("그 구의 전수가" in b for b in bad)
                                     and not any("곳이 법정동 전수 표제부에 없습니다" in b and "에서" not in b for b in bad))(
                                         problems(small(0, no_census=13))),
        "K-apt 와 조금씩 다 안 맞으면 걸린다": lambda: whole(problems(town(off=1.3, census=300))),
        # 예전에는 '2배 넘게 다름' 으로 먼저 버린 뒤에 세어서, 크게 틀릴수록 통과했다.
        "K-apt 와 세 배씩 달라도 걸린다": lambda: whole(problems(town(off=3.0, census=300))),
        "사용승인 연도가 전부 달라도 걸린다": lambda: whole(problems(years_off)),
        "한 구만 틀려도 걸린다": lambda: (lambda bad: one(bad) and not whole(bad))(problems(one_district)),
        "이름으로 붙은 K-apt 가 없는 구도 지번으로 걸린다": lambda: one(problems(lots_only(10))) and problems(lots_only(24)) == [],
        "일치율이 조금 낮은 구는 안 걸린다": lambda: problems(uneven) == [],
        "대장이 채운 값을 제 값과 견주지 않는다": lambda: whole(problems(with_mine(12))),
        # 대조를 통과했는데 K-apt 와 다르다 — 전수도 대장과 같은 틀린 말을 한다.
        "채울 값이 K-apt 와 안 맞으면 걸린다": lambda: any("걸러 내지" in b for b in problems(town(off=1.3, wrong=5))),
        # 한 동짜리 25곳 중 4곳이 틀렸다. 섞어 보면 164곳 중 4곳(2.4%)이라 통과한다.
        "한 동짜리만 따로 틀려도 걸린다": lambda: [("표제부 단지의" in b) for b in problems(town(off=1.3, n=140, title_wrong=4))] == [True],
        "전수 표제부가 비면 걸린다": lambda: any("전수가 비었거나" in b for b in problems(town(census=None))),
        "전수에 없는 단지가 여러 구에 흩어져도 걸린다": lambda: (lambda bad: len(bad) == 1 and "곳이 법정동 전수 표제부에 없습니다" in bad[0])(
            problems(scattered)),
        "견주는 쪽이 망가져 통과하는 단지가 없으면 걸린다": lambda: any("전체 0/300" in b for b in few(problems(broken_side(False)))),
        "한 구의 견주는 쪽만 망가져도 걸린다": lambda: (lambda bad: len(bad) == 1 and "0/24" in bad[0] and "전체" not in bad[0])(
            problems(broken_side(True))),
        "채울 단지가 그 지번의 K-apt 와 자주 다르면 걸린다": lambda: [("그 지번 단지와 다른 비율" in b) for b in problems(lots_off)] == [True],
        # 대장이 전수와도 K-apt 와도 다르다. 대조한 뒤의 값으로 세면 이 구의 쌍이 0 이 돼 '확인 못 한 구' 로 지나간다.
        "이름 쌍이 없는 구가 통째로 틀리면 지번 쌍으로 걸린다": lambda: one(problems(lots_with(520, 300, 60, 300))),
        # 전수와 달라 버린 12곳은 '그 지번의 K-apt 와 다르다' 가 아니다. 섞어 세면 멀쩡한 구가 막힌다.
        "다른 까닭으로 버린 단지는 그 비율에 안 센다": lambda: problems(lots_with(300, 240, 12, 300)) == [],
        # 군포시·동안구의 실제 비율이 66%다. 전체 하한이 그보다 높으면 그 구만 받은 DB 에서 멀쩡한 대장이 막힌다.
        "1기 신도시가 있는 구만 받아도 막지 않는다": lambda: problems(no_far("큰 구", 105)) == [],
        # 세대수 검사는 하나도 안 걸린다. 그대로 채우면 두 요인이 오류 없이 모델에서 사라진다.
        "용적률 칸만 비어 와도 걸린다": lambda: [("용적률을 읽은 단지가" in b and "전체" in b) for b in problems(no_far("큰 구", 140))] == [True],
        "한 구의 용적률만 비어 와도 걸린다": lambda: [("용적률을 읽은 단지가" in b and "전체" not in b) for b in problems(no_far("작은 구", 24))] == [True],
        "용적률이 없는 옛 단지가 좀 있다고 막지 않는다": lambda: problems(no_far("작은 구", 9)) == [],
        "법정동을 못 찾은 단지가 몰리면 걸린다": lambda: [("법정동을 목록에서" in b) for b in problems(no_dong)] == [True],
        "표제부를 못 받은 단지 수를 알린다": lambda: "동별 표제부를 못 받은 단지 1곳" in _problems(no_titles)[1],
        "견줄 단지가 적으면 채우지 않는다": lambda: any("견줄 단지가" in b for b in problems(town(n=30))),
        "확인하지 못한 구를 이름으로 알린다": lambda: "구별로 확인하지 못한 구: 용인시 처인구" in _problems(
            lambda db: (town()(db), [_add(db, i, hh=300, sgg="41461", recap_rows=[recap()]) for i in range(101, 111)]))[1],
    }


# ── 6) 적재 전체 — 받기부터 채우기까지 ─────────────────────────────────
class Api:
    """`br.fetch_lot`·`fetch_lot_titles` 의 가짜. 본번으로 단지를 알아본다."""

    def __init__(self, truth: dict[str, tuple[list, list]]):
        self.truth, self.asked = truth, []
        self.fail = lambda n, bun: False      # n 번째로 묻는 필지에서 오류를 낼까
        self.empty = lambda n, bun: False     # 빈 응답을 줄까(총괄·표제부 둘 다)
        self.no_recap = lambda bun: False     # 총괄 호출만 빌까
        self.no_titles = lambda bun: False    # 동별 표제부 호출만 빌까
        self.odd = lambda bun: False          # 그 필지의 응답만 앞뒤가 안 맞을까
        self.rem = "9000"

    def fetch_lot(self, sgg, code, gb, bun, ji):
        self.asked.append(("lot", bun))
        n = sum(1 for kind, _ in self.asked if kind == "lot")
        if self.fail(n, bun):
            raise br.BldError("getBrRecapTitleInfo: 접속 오류 ConnectError — 3번 모두 실패")
        if self.odd(bun):
            raise LotError("getBrRecapTitleInfo: 총 3줄 중 2줄만 받았습니다")
        rec, tit = self.truth.get(bun, ([], []))
        if self.empty(n, bun) or not (rec or tit):
            return "", [], self.rem
        return ("recap", rec, self.rem) if rec and not self.no_recap(bun) else ("title", tit, self.rem)

    def fetch_lot_titles(self, sgg, code, gb, bun, ji):
        self.asked.append(("titles", bun))
        if self.fail(0, bun):
            raise br.BldError("getBrTitleInfo: HTTP 429")
        if self.odd(bun):
            raise LotError("getBrTitleInfo: 같은 대장이 두 번 왔습니다")
        return [] if self.no_titles(bun) else self.truth.get(bun, ([], []))[1], self.rem

    def lots(self) -> list[str]:
        return [bun for kind, bun in self.asked if kind == "lot"]


class World:
    """메모리 DB·가짜 API 위의 적재. `run(*argv)` 가 종료 코드를, `said` 가 그때 찍은 글을 준다."""

    def __init__(self, Sess, api):
        self.Sess, self.api, self.said = Sess, api, ""

    def run(self, *argv) -> int:
        sys.argv = ["ingest_bld_recap", *argv]
        code, self.said = _quiet(ing.main)
        return code

    def hh(self) -> dict[int, int | None]:
        with self.Sess() as db:
            return _hh(db)

    def dens(self) -> dict[int, tuple[float | None, float | None]]:
        with self.Sess() as db:
            return {c.id: (c.far_pct, c.land_hh_m2) for c in db.query(Complex)}

    def recs(self) -> dict[int, BldRecap]:
        with self.Sess() as db:
            return {r.complex_id: r for r in db.query(BldRecap)}

    def aged(self, **days) -> None:
        """받은 날을 정해 둔다. `_40=1` 이면 40번 단지만 하루 더 오래됐다."""
        with self.Sess() as db:
            for r in db.query(BldRecap):
                r.fetched_at = dt.datetime(2026, 1, 10) - dt.timedelta(days=days.get(f"_{r.complex_id}", 0))
            db.commit()

    def empty_ones(self) -> list[int | None]:
        return [v for i, v in self.hh().items() if i > 60]


@contextmanager
def world(n_kapt=60, n_empty=6, off=1.0):
    """메모리 DB 에 K-apt 단지 `n_kapt` 곳과 세대수가 빈 단지 `n_empty` 곳. 대장은 아직 안 받았다."""
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)
    truth = {}
    with Sess() as db:
        _run_of(db)
        for i in range(1, n_kapt + n_empty + 1):
            plc = PLC.format(i)
            said = round(300 * off)
            db.add(Complex(id=i, name=f"단지{i}", name_key=f"k{i}", sgg_cd="41117", umd_nm="영통동", jibun=str(i),
                           build_year=2005, household_count=300 if i <= n_kapt else None))
            _unit(db, f"u{i}", str(i), f"단지{i}아파트", said)
            truth[f"{i:04d}"] = ([{**recap(hhldCnt=said), "platPlc": plc}],
                                 [{**t, "platPlc": plc} for t in dongs((101, 102, 103), hh=said // 3)])
        db.commit()
    api = Api(truth)
    keep = (ing.SessionLocal, ing.engine, rule.bjdong_index, br.available, br.fetch_lot, br.fetch_lot_titles, sys.argv)
    ing.SessionLocal, ing.engine = Sess, eng
    rule.bjdong_index = lambda: {("41117", "영통동"): "10300"}
    br.available, br.fetch_lot, br.fetch_lot_titles = (lambda: True), api.fetch_lot, api.fetch_lot_titles
    try:
        yield World(Sess, api)
    finally:
        (ing.SessionLocal, ing.engine, rule.bjdong_index, br.available, br.fetch_lot, br.fetch_lot_titles, sys.argv) = keep
        eng.dispose()


def run_whole() -> dict[str, bool]:
    out = {}
    with world() as w:
        code = w.run()
        hh, recs = w.hh(), w.recs()
        out["다 받으면 빈 세대수를 채우고 0 으로 끝난다"] = code == 0 and w.empty_ones() == [300] * 6
        out["다 받으면 모든 단지에 밀도를 적는다"] = set(w.dens().values()) == {(200.0, 50.0)}
        out["총괄을 받은 단지는 동별 표제부도 받아 둔다"] = all(len(rule.rows_of(r.title_json)) == 3 for r in recs.values())
        asked = len(w.api.asked)
        out["다시 돌리면 아무것도 묻지 않고 그대로다"] = w.run() == 0 and len(w.api.asked) == asked and w.hh() == hh

        # --refetch 중 일곱 곳이 빈 응답으로 온다(흩어져서). 받아 둔 줄도 채운 세대수도 그대로여야 한다.
        same = lambda: {i: (r.kind, r.recap_json, r.title_json) for i, r in w.recs().items()}  # noqa: E731
        before = same()
        w.api.empty = lambda n, bun: n % 9 == 0
        code = w.run("--refetch")
        out["받아 둔 대장을 빈 응답으로 덮지 않는다"] = code == 0 and w.hh() == hh and same() == before and "그대로 뒀습니다" in w.said
        w.api.empty = lambda n, bun: False
        w.api.no_recap = lambda bun: int(bun) % 9 == 0      # 총괄 호출만 비어 표제부로 내려앉는다
        code = w.run("--refetch")
        out["받아 둔 총괄을 표제부로 덮지 않는다"] = code == 0 and same() == before and "그대로 뒀습니다" in w.said
        w.api.no_recap = lambda bun: False
        w.api.no_titles = lambda bun: int(bun) % 9 == 0     # 표제부 호출만 빈다
        code = w.run("--refetch")
        out["받아 둔 동별 표제부를 빈 응답으로 덮지 않는다"] = code == 0 and same() == before
        w.api.no_titles = lambda bun: False
        w.api.empty = lambda n, bun: True                   # 다시 묻는 동안 API 가 통째로 비었다
        n = len(w.api.lots())
        code = w.run("--refetch")
        out["받아 둔 단지가 연달아 '0건' 으로 와도 멈춘다"] = (
            code == 1 and len(w.api.lots()) == n + ing.NONE_RUN_MAX and same() == before and w.hh() == hh)
    return out


def run_flags() -> dict[str, bool]:
    out = {}
    with world() as w:
        code = w.run("--limit", "0")
        out["--limit 0 은 아무것도 안 묻는다"] = w.api.asked == [] and code == 1
        code = w.run("--district", "99999")
        out["모르는 구 코드를 받은 것처럼 끝내지 않는다"] = code == 1 and "우리가 모으는 구가 아닙니다" in w.said
        code = w.run("--no-fill")
        out["--no-fill 은 받기만 한다"] = (
            code == 0 and len(w.recs()) == 66 and w.empty_ones() == [None] * 6 and set(w.dens().values()) == {(None, None)})
        asked = len(w.api.asked)
        with w.Sess() as db:                               # 안 물은 단지가 있어도 --check 는 API 를 안 쓴다
            db.add(Complex(id=99, name="새단지", name_key="k99", sgg_cd="41117", umd_nm="영통동", jibun="99", build_year=2005))
            db.commit()
        code = w.run("--check")
        out["--check 는 묻지 않고 채운다"] = code == 0 and len(w.api.asked) == asked and w.empty_ones() == [300] * 6 + [None]
    return out


def run_cut() -> dict[str, bool]:
    out = {}
    with world() as w:
        # 56번째에서 끊는다. 앞의 55곳만으로도 K-apt 대조가 통과하므로, 멈췄다는 사실을 빼먹으면 채우고 0 으로 끝난다.
        w.api.fail = lambda n, bun: n == 56
        code = w.run()
        out["중간에 끊기면 받은 데까지 두고 채우지 않는다"] = (
            code == 1 and len(w.recs()) == 55 and w.empty_ones() == [None] * 6 and "단지56(56) 에서 멈춤" in w.said)
        w.api.fail = lambda n, bun: False
        code = w.run()
        out["다시 돌리면 끊긴 단지부터 이어 받아 채운다"] = (
            code == 0 and w.api.lots()[55:57] == ["0056", "0056"] and len(w.api.lots()) == 67 and w.empty_ones() == [300] * 6)
    return out


def run_empty() -> dict[str, bool]:
    out = {}
    with world() as w:
        w.api.empty = lambda n, bun: 55 <= n < 75          # 빈 응답 구간. 앞에서 충분히 받아 다른 검사는 통과한다
        code = w.run()
        out["'0건' 이 이어지면 멈추고 채우지 않는다"] = (
            code == 1 and len(w.api.lots()) == 54 + ing.NONE_RUN_MAX and w.empty_ones() == [None] * 6
            and "연달아" in w.said)
        w.api.empty = lambda n, bun: False
        code = w.run()
        out["'0건' 이던 단지를 다음 실행에서 다시 묻는다"] = code == 0 and all(r.kind == "recap" for r in w.recs().values())
    return out


def run_absent() -> dict[str, bool]:
    out = {}
    with world() as w:
        gone = [f"{i:04d}" for i in (7, 17, 27, 37, 47, 57)]     # 정말 대장이 없는 단지 여섯(9%)
        for bun in gone:
            w.api.truth.pop(bun)
        codes = [w.run()]
        n = len(w.api.lots())
        codes += [w.run(), w.run()]
        out["정말 없는 단지도 다시 묻되 그것으로 멈추지는 않는다"] = codes == [0, 0, 0] and w.api.lots()[n:] == gone * 2
        # 새 단지가 생겼다. id 가 가장 크지만 '0건' 여섯 곳보다 먼저 물어야 한다.
        with w.Sess() as db:
            db.add(Complex(id=99, name="새단지", name_key="k99", sgg_cd="41117", umd_nm="영통동", jibun="99", build_year=2005))
            db.commit()
        n = len(w.api.lots())
        w.run("--limit", "3")
        out["--limit 는 안 물은 단지부터 쓴다"] = w.api.lots()[n:] == ["0099", *gone[:2]]
        # 나눠 돌려도 '0건' 을 다 한 번씩 다시 묻는다. id 순이면 앞 네 곳만 되풀이한다.
        w.aged()
        n = len(w.api.lots())
        w.run("--limit", "4"); w.run("--limit", "3")                # noqa: E702
        out["나눠 돌려도 '0건' 이던 단지를 다 다시 묻는다"] = w.api.lots()[n:] == [*gone, "0099"]
        w.aged(_40=2, _12=1)
        n = len(w.api.lots())
        w.run("--refetch", "--limit", "2")
        out["--refetch 는 받은 지 오래된 단지부터 묻는다"] = w.api.lots()[n:] == ["0040", "0012"]
    return out


def run_odd() -> dict[str, bool]:
    """한 필지의 응답이 늘 앞뒤가 안 맞는다. 거기서 멈추면 뒤의 단지는 영영 못 묻는다."""
    out = {}
    with world() as w:
        w.api.odd = lambda bun: bun == "0030"
        code = w.run()
        n = len(w.api.lots())
        out["한 필지의 응답이 이상해도 나머지를 받아 채운다"] = (
            code == 0 and len(w.recs()) == 66 and (w.recs()[30].kind, w.recs()[30].skip) == ("", "odd")
            and w.empty_ones() == [300] * 6 and "건너뛴 단지 1곳" in w.said)
        w.run()
        out["건너뛴 단지는 다음 실행에서 다시 묻는다"] = w.api.lots()[n:] == ["0030"]
    with world() as w:
        w.api.odd = lambda bun: int(bun) >= 55
        code = w.run()
        out["이상한 응답이 이어지면 멈춘다"] = code == 1 and len(w.api.lots()) == 54 + ing.NONE_RUN_MAX and w.empty_ones() == [None] * 6

    # 늘 이상한 필지 다섯이 흩어져 있다. 첫 실행은 지나가지만, 적어 두지 않으면 다음 실행에서 나란히 선다.
    with world() as w:
        bad = [f"{i:04d}" for i in (7, 17, 27, 37, 47)]
        w.api.odd = lambda bun: bun in bad
        codes = [w.run(), w.run()]
        with w.Sess() as db:
            db.add(Complex(id=99, name="새단지", name_key="k99", sgg_cd="41117", umd_nm="영통동", jibun="99", build_year=2005))
            db.commit()
        n = len(w.api.lots())
        codes.append(w.run("--limit", "2"))
        out["늘 이상한 필지 다섯이 새 단지를 막지 않는다"] = codes == [0, 0, 0] and w.api.lots()[n] == "0099" and 99 in w.recs()
        w.api.odd = lambda bun: False
        w.run()
        out["건너뛴 단지도 제대로 오면 받는다"] = all(r.kind == "recap" and not r.skip for i, r in w.recs().items() if i != 99)

    with world() as w:                                      # 받아 둔 단지를 다시 묻다가 이상한 응답을 받았다
        w.run()
        before = {i: (r.kind, r.recap_json, r.title_json) for i, r in w.recs().items()}
        w.api.odd = lambda bun: bun in ("0010", "0030")
        code = w.run("--refetch")
        out["건너뛴 단지의 받아 둔 줄과 세대수는 그대로다"] = code == 0 and w.empty_ones() == [300] * 6 and before == {
            i: (r.kind, r.recap_json, r.title_json) for i, r in w.recs().items()}
        w.api.odd = lambda bun: False
        n = len(w.api.lots())
        w.run()
        out["--refetch 에서 건너뛴 단지를 다음 실행이 다시 묻는다"] = sorted(w.api.lots()[n:]) == ["0010", "0030"]
        w.api.odd = lambda bun: int(bun) % 5 != 0           # 다섯에 넷이 이상하다. 연달아 넷이라 멈추지는 않는다
        with w.Sess() as db:
            db.add(Complex(id=99, name="새단지", name_key="k99", sgg_cd="41117", umd_nm="영통동", jibun="100", build_year=2005))
            _unit(db, "u99", "100", "새단지아파트", 300)
            db.commit()
        w.api.truth["0100"] = ([{**recap(), "platPlc": PLC.format(100)}], [{**t, "platPlc": PLC.format(100)} for t in dongs((101, 102, 103))])
        w.aged()                                            # 물은 순서를 id 순으로 되돌린다
        codes = [w.run("--refetch"), w.run()]
        out["받아 둔 단지를 많이 건너뛰어도 새 단지는 채운다"] = codes == [0, 0] and w.hh()[99] == 300 and "건너뛴 단지" in w.said

    with world() as w:                                      # 처음 받는데 다섯에 넷이 이상하다
        w.api.odd = lambda bun: int(bun) > 55 and int(bun) % 5 != 0
        code = w.run()
        out["못 받고 건너뛴 단지가 많으면 성공으로 끝내지 않는다"] = (
            code == 1 and "앞뒤가 안 맞아 못 받았습니다" in w.said and "연달아" not in w.said)

    with world(n_kapt=100) as w:                            # 정말 없는 단지 다섯이 나란히 있고, 하루 응답이 이상했다
        for i in (7, 17, 27, 37, 47):
            w.api.truth.pop(f"{i:04d}")
        codes = [w.run()]
        w.api.odd = lambda bun: True
        codes.append(w.run())
        w.api.odd = lambda bun: False
        codes += [w.run(), w.run()]
        out["이상한 날이 지나면 정말 없는 단지에 멈추지 않는다"] = codes == [0, 1, 0, 0] and {
            i for i, r in w.recs().items() if r.skip == "none"} == {7, 17, 27, 37, 47}
    return out


def census_run_cases() -> dict[str, bool]:
    """법정동 전수 적재(`ingest_bldrgst`)가 0건을 어떻게 적나. 여기 적힌 것을 단지 대장이 믿는다."""
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)
    with Sess() as db:
        _run_of(db, sgg=("41117",))
        _unit(db, "g1", "1", "사라진집", 1)
        db.commit()
    keep = (ingest_bldrgst.SessionLocal, ingest_bldrgst.load_dongs, br.available, br.count, sys.argv)

    def count(sgg, bjd):
        if bjd == "20000":
            raise br.BldError("getBrTitleInfo: HTTP 500")
        return 0, "9000"

    ingest_bldrgst.SessionLocal, br.available, br.count = Sess, (lambda: True), count
    sys.argv = ["ingest_bldrgst"]

    def go(bjds, *argv):
        sys.argv = ["ingest_bldrgst", *argv]
        ingest_bldrgst.load_dongs = lambda codes_: [("41117", b, "그 동") for b in bjds.split()]
        code, said = _quiet(ingest_bldrgst.main)
        with Sess() as db:
            return code, said, {(r.bjdong_cd, r.expected) for r in db.query(BldRun)}

    try:
        lost, never = go("10300"), go("25000")                      # 전에 건축물이 있던 동 · 원래 없던 동
        typo = go("10300", "--gone", "41117/99999")
        gone = go("10300", "--gone", "41117/10300")
        after = go("10300")
        moved = go("10300 20000")                                   # 같은 구의 다른 동을 못 받은 날
    finally:
        (ingest_bldrgst.SessionLocal, ingest_bldrgst.load_dongs, br.available, br.count, sys.argv) = keep
    eng.dispose()
    return {
        "건축물이 있던 법정동이 0 으로 오면 받은 것으로 적지 않는다":
            lost[0] == 1 and ("10300", 0) not in lost[2] and "--gone 41117/10300" in lost[1],
        "원래 건축물이 없는 법정동은 0 으로 적는다": never[0] == 0 and ("25000", 0) in never[2],
        "목록에 없는 법정동을 --gone 으로 주면 알린다": typo[0] == 1 and "목록에 없습니다: 41117/99999" in typo[1],
        "사람이 없어졌다고 한 법정동은 0 으로 적고 멸실로 센다":
            gone[0] == 0 and ("10300", 0) in gone[2] and "사라진 건축물 1동" in gone[1],
        "받아들인 0 은 다음 실행에서 다시 실패하지 않는다": after[0] == 0,
        "옮겨 갔을지 모르는 건축물을 멸실로 세지 않는다":
            moved[0] == 1 and "사라진 건축물 0동" in moved[1] and "건축물 1동은 옮겨 갔는지" in moved[1],
    }


def run_quota() -> dict[str, bool]:
    with world() as w:
        w.api.rem = "250"
        code = w.run()
        return {"남은 호출이 바닥이면 멈춘다": code == 1 and len(w.api.lots()) == 1 and "남은 호출이 250" in w.said}


def run_off() -> dict[str, bool]:
    with world(off=1.3) as w:
        code = w.run()
        return {"K-apt 와 안 맞으면 받기만 하고 채우지 않는다": code == 1 and w.empty_ones() == [None] * 6}


def run_no_far() -> dict[str, bool]:
    """다 채운 뒤 다시 받았는데 용적률·대지면적 칸만 비어 왔다."""
    with world() as w:
        w.run()
        before = w.dens()
        for rec, _tit in w.api.truth.values():
            rec[0].update(platArea=0, vlRat=0, vlRatEstmTotArea=0)
        for _rec, tit in w.api.truth.values():
            for t in tit:
                t.update(platArea=0, vlRat=0, vlRatEstmTotArea=0)
        code = w.run("--refetch")
        return {"용적률 칸이 비어 오면 적어 둔 밀도를 안 비운다": code == 1 and w.dens() == before and set(before.values()) == {(200.0, 50.0)}}


def run_titles() -> dict[str, bool]:
    """예전 적재는 총괄에 빈 칸이 있을 때만 표제부를 받았다. 그렇게 받은 줄은 표제부만 더 묻는다."""
    out = {}

    def forget(w, upto):
        with w.Sess() as db:
            for r in db.query(BldRecap).filter(BldRecap.complex_id <= upto):
                r.title_json = ""
            db.commit()

    with world() as w:
        w.run()
        forget(w, 10)
        n = len(w.api.asked)
        code = w.run()
        out["표제부가 빈 총괄 줄은 표제부만 더 묻는다"] = (
            code == 0 and w.api.asked[n:] == [("titles", f"{i:04d}") for i in range(1, 11)])

        # 그 길에서도 오류는 '빈 표제부' 가 아니고, 빈 응답이 이어지면 멈춘다.
        forget(w, 10)
        w.api.fail = lambda n, bun: bun == "0004"
        code = w.run()
        out["표제부를 받다 난 오류를 '표제부 없음' 으로 적지 않는다"] = (
            code == 1 and w.recs()[4].title_json == "" and "에서 멈춤" in w.said)
        w.api.fail = lambda n, bun: False
        w.api.no_titles = lambda bun: True
        n = len(w.api.asked)
        code = w.run()
        out["표제부의 빈 응답이 이어져도 멈춘다"] = code == 1 and len(w.api.asked) == n + ing.NONE_RUN_MAX and "연달아" in w.said
        w.api.no_titles = lambda bun: False
        code = w.run()
        out["빈 채로 적힌 표제부를 다음 실행에서 다시 묻는다"] = (
            code == 0 and all(len(rule.rows_of(r.title_json)) == 3 for r in w.recs().values()))

    with world() as w:                                      # 처음 받을 때 총괄은 오고 표제부만 빈다
        w.api.no_titles = lambda bun: int(bun) >= 55
        code = w.run()
        out["총괄만 오고 표제부가 이어서 비어도 멈춘다"] = code == 1 and len(w.api.lots()) == 54 + ing.NONE_RUN_MAX
    return out


def kapt_cases() -> dict[str, bool]:
    """K-apt 적재가 대장이 채운 값을 어떻게 다루나 — `ingest_kapt.run` 을 가짜 응답으로 끝까지 돌린다."""
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)
    names = {1: "가람마을", 2: "나래마을"}
    with Sess() as db:
        for i, nm in names.items():
            db.add(Complex(id=i, name=nm, name_key=ingest_kapt.candidate_keys(nm, "영통동")[0], sgg_cd="41117",
                           umd_nm="영통동", jibun=str(i), build_year=2005, household_count=300))
            db.add(BldRecap(complex_id=i, kind="recap", filled_hh=300))
        db.commit()
    said = {"A1": 300, "A2": None}   # K-apt 가 1 에는 같은 수를, 2 에는 빈 값을 준다
    keep = ingest_kapt.SessionLocal, ingest_kapt.list_complexes, ingest_kapt.basis_info
    ingest_kapt.SessionLocal = Sess
    ingest_kapt.list_complexes = lambda sgg, page=1, rows=100: (
        [{"kaptCode": f"A{i}", "kaptName": nm, "as3": "영통동"} for i, nm in names.items()], True)
    ingest_kapt.basis_info = lambda code: KaptBasis(code, "x", said[code], 3, 2005, None, "아파트")
    try:
        _quiet(lambda: ingest_kapt.run(["41117"], 0))
    finally:
        ingest_kapt.SessionLocal, ingest_kapt.list_complexes, ingest_kapt.basis_info = keep
    with Sess() as db:
        got = {c.id: (c.kapt_code, c.household_count) for c in db.query(Complex)}
        mark = {r.complex_id: r.filled_hh for r in db.query(BldRecap)}
    eng.dispose()
    return {
        "K-apt 가 쓴 단지는 '대장이 채운 값' 표시를 지운다": got[1] == ("A1", 300) and mark[1] == 0,
        "K-apt 의 빈 세대수로 대장 값을 덮지 않는다": got[2] == ("A2", 300) and mark[2] == 300,
    }


# ── 규칙을 무르게 했을 때 걸리는가 ─────────────────────────────────────
@contextmanager
def loosen(obj, name, value):
    keep = getattr(obj, name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, keep)


def _less(**drop):
    """근거의 한 칸을 비워 넘기는 `Evidence` — `evidence()` 의 배선을 끊은 것과 같다."""
    names = [f.name for f in dataclasses.fields(E)]
    return lambda *a, **kw: E(**{**dict(zip(names, a)), **kw, **drop})


SABOTAGE = [
    # (무르게 하는 법, 그때 실패해야 하는 경우, 그 경우를 내는 묶음)
    ((rule, "FAR_FORMULA_TOL", 1e9), "대지면적이 1/1000 인 총괄은 밀도를 버린다", read_cases),
    ((rule, "LAND_PER_HH_MAX", 1e9), "대지가 지구 전체로 적힌 총괄은 밀도를 버린다", read_cases),
    ((rule, "YEAR_SLACK", 99), "사용승인 연도가 다르면 버린다", read_cases),
    ((rule, "one_recap", lambda rows: rows[0]), "서로 다른 세대수를 말하는 총괄 둘은 버린다", read_cases),
    ((rule, "pick_recap", lambda rows, ev: None), "총괄 둘이 다르면 전수와 맞는 쪽을 고른다", read_cases),
    ((rule, "apt_rows", lambda rows: rows), "표제부는 공동주택 주건축물 동만 센다", read_cases),
    ((rule, "HH_RATIO", (0.0, 2.0)), "K-apt 의 절반도 안 되면 다른 건물이다", read_cases),
    ((rule, "HH_RATIO", (0.5, 1e9)), "K-apt 의 두 배가 넘으면 다른 건물이다", read_cases),
    ((rule, "CENSUS_TOL", 1e9), "옆 단지까지 센 총괄은 안 쓴다", census_cases),
    ((rule, "CENSUS_TOL", 1e9), "한 지번의 두 단지를 합친 대장은 안 쓴다", census_cases),
    ((rule, "YEAR_SLACK", 0), "이듬해 준공된 옆 필지의 같은 이름 동도 센다", census_cases),
    ((rule, "_dong_like", lambda d: False), "거래에 나온 동이 대장에 없으면 안 쓴다", census_cases),
    ((rule, "_dong_like", lambda d: True), "대장의 동 이름이 건물명이면 동으로는 견주지 않는다", census_cases),
    ((rule, "_has_total_row", lambda titles: False), "합계 줄이 섞인 표제부는 안 쓴다", census_cases),
    ((rule, "plc_lot", lambda plc: None), "다른 단지의 필지에 있는 같은 이름 동은 세지 않는다", census_cases),
    ((br, "ZERO_RETRY", 1), "총괄이 한 번 0 으로 와도 다시 물어 받는다", fetch_cases),
    ((br, "ZERO_RETRY", 2), "동별 표제부가 0 으로 와도 다시 물어 받는다", fetch_cases),
    ((br, "SINGLE_RETRY", 1), "표제부가 한 줄이어도 총괄을 한 번 더 묻는다", fetch_cases),
    ((br, "NET_RETRY", 1), "접속 오류 한 번은 다시 물어 넘긴다", fetch_cases),
    ((br, "_said", lambda text: str(text)[:120]), "어느 오류 글에도 키가 안 실린다", fetch_cases),
    ((br, "LOT_KEEP", tuple(k for k in br.LOT_KEEP if k != "dongNm")), "규칙이 읽는 칸을 다 남긴다", fetch_cases),
    ((ing, "_mine", lambda cx, rec: True), "K-apt 값은 덮지 않는다", fill_cases),
    ((ingest_kapt, "_release", lambda db, ids: None), "K-apt 가 같은 수를 쓴 뒤에는 대장 것이 아니다", fill_cases),
    ((ingest_kapt, "_release", lambda db, ids: None), "K-apt 가 쓴 단지는 '대장이 채운 값' 표시를 지운다", kapt_cases),
    ((rule, "Evidence", _less(trade_dongs=frozenset())), "거래의 동이 규칙까지 간다", wiring_cases),
    ((rule, "Evidence", _less(top_floor=None)), "거래의 최고층이 규칙까지 간다", wiring_cases),
    ((rule, "Evidence", _less(orphan_hh=0)), "임자 없는 필지의 같은 이름 동이 규칙까지 간다", wiring_cases),
    ((rule, "Evidence", _less(kapt_lot=())), "K-apt 전수의 그 지번 단지가 규칙까지 간다", wiring_cases),
    ((rule, "Evidence", _less(wrong_lot=False)), "받은 줄의 주소가 물은 지번과 다르면 안 쓴다", wiring_cases),
    ((ing, "NONE_MAX", 1.0), "한 구에 '0건' 이 몰리면 걸린다", audit_cases),
    ((ing, "NONE_MIN", 1), "작은 구에 정말 없는 단지 셋이 있다고 막지 않는다", audit_cases),
    ((ing, "NONE_MAX", 1.0), "작은 구가 통째로 남의 대장을 받으면 걸린다", audit_cases),
    ((ing, "NONE_MAX", 1.0), "작은 구의 전수만 비어도 걸린다", audit_cases),
    ((ing, "MATCH_MIN", 0.0), "K-apt 와 세 배씩 달라도 걸린다", audit_cases),
    ((ing, "DIST_MATCH_MIN", 0.0), "한 구만 틀려도 걸린다", audit_cases),
    ((ing, "DIST_MATCH_MIN", 0.0), "이름으로 붙은 K-apt 가 없는 구도 지번으로 걸린다", audit_cases),
    ((ing, "DIST_MATCH_MIN", 0.95), "일치율이 조금 낮은 구는 안 걸린다", audit_cases),
    ((ing, "_mine", lambda cx, rec: False), "대장이 채운 값을 제 값과 견주지 않는다", audit_cases),
    ((ing, "FILL_MATCH_MIN", 0.0), "채울 값이 K-apt 와 안 맞으면 걸린다", audit_cases),
    ((ing, "KIND_MATCH_MIN", 0.0), "한 동짜리만 따로 틀려도 걸린다", audit_cases),
    ((ing, "CENSUS_MISS_MAX", 9.0), "전수에 없는 단지가 여러 구에 흩어져도 걸린다", audit_cases),
    ((ing, "PASS_MIN", 0.0), "견주는 쪽이 망가져 통과하는 단지가 없으면 걸린다", audit_cases),
    ((ing, "DIST_PASS_MIN", 0.0), "한 구의 견주는 쪽만 망가져도 걸린다", audit_cases),
    ((ing, "KAPT_LOT_OFF_MAX", 9.0), "채울 단지가 그 지번의 K-apt 와 자주 다르면 걸린다", audit_cases),
    ((ing, "NONE_MAX", 1.0), "법정동을 못 찾은 단지가 몰리면 걸린다", audit_cases),
    ((ing, "FAR_MIN", 0.0), "용적률 칸만 비어 와도 걸린다", audit_cases),
    ((ing, "DIST_FAR_MIN", 0.0), "한 구의 용적률만 비어 와도 걸린다", audit_cases),
    ((ing, "DIST_FAR_MIN", 0.9), "용적률이 없는 옛 단지가 좀 있다고 막지 않는다", audit_cases),
    ((rule.Reading, "land_hh", property(lambda r: 0.0 if r.far_why else round(r.land / r.hh, 2))), "세대수 칸이 틀린 대장은 용적률만 적는다", density_cases),
    ((rule, "_dongs_seen", lambda t, e: False), "일부만 읽혔다는 근거가 없으면 용적률은 쓴다", census_cases),
    ((rule, "_whole_land", lambda f, t, e: rule._dongs_seen(t, e) is False and (
        not (e.orphan_hh and e.lot_hh) or f * (e.lot_hh + e.orphan_hh) / e.lot_hh <= 300)),
     "빠진 동이 몇 세대 안 되면 용적률을 쓴다", census_cases),
    ((rule, "_whole_land", lambda f, t, e: rule._dongs_seen(t, e) is False), "읽힌 동만으로 법정 상한에 닿으면 동 이름이 어긋나도 용적률은 쓴다", census_cases),
    ((rule, "_whole_land", lambda f, t, e: rule._dongs_seen(t, e) is False and bool(e.orphan_hh)), "나머지 동의 크기를 모르고 용적률이 낮으면 안 쓴다", census_cases),
    ((rule.Reading, "land_hh", property(lambda r: 0.0 if r.far_why or not r.hh or r.far / 100 * r.land / r.hh > 200
                                        else round(r.land / r.hh, 2))), "세대수가 맞는 대장은 연면적이 커도 비를 쓴다", census_cases),
    ((rule, "FAR_CAP_TOL", 99.0), "산정 연면적 칸이 틀린 총괄은 밀도를 버린다", read_cases),
    ((rule, "FLOOR_PER_HH_MAX", 1e9), "세대수를 일부만 센 대장은 용적률만 쓴다", census_cases),
    ((rule, "PART_WHYS", ()), "대지가 단지 전체의 것일 수 있으면 용적률도 안 쓴다", census_cases),
    ((rule, "WHOLE_FAR_MAX", 0.0), "대지가 단지 전체의 것일 수 있으면 용적률도 안 쓴다", census_cases),
    ((rule, "WHOLE_FAR_MAX", 1e9), "제 필지의 대지면 일부 동만 읽혀도 용적률은 쓴다", census_cases),
    ((ing, "FAR_MIN", 0.7), "1기 신도시가 있는 구만 받아도 막지 않는다", audit_cases),
    ((ing, "fill_density", lambda db, read: {}), "다 받으면 모든 단지에 밀도를 적는다", run_whole),
    ((ing, "audit", lambda db, ev=None: []), "용적률 칸이 비어 오면 적어 둔 밀도를 안 비운다", run_no_far),
    ((ing, "MATCH_MIN_N", 0), "견줄 단지가 적으면 채우지 않는다", audit_cases),
    ((ing, "NONE_RUN_MAX", 10**9), "'0건' 이 이어지면 멈추고 채우지 않는다", run_empty),
    ((ing, "NONE_RUN_MAX", 10**9), "표제부의 빈 응답이 이어져도 멈춘다", run_titles),
    ((br, "LotError", type("딴것", (br.BldError,), {})), "한 필지의 응답이 이상해도 나머지를 받아 채운다", run_odd),
    ((ing, "NONE_RUN_MAX", 10**9), "이상한 응답이 이어지면 멈춘다", run_odd),
    ((ing, "QUOTA_FLOOR", -1), "남은 호출이 바닥이면 멈춘다", run_quota),
    ((ing, "audit", lambda db, ev=None: []), "K-apt 와 안 맞으면 받기만 하고 채우지 않는다", run_off),
]

SUITES = [
    ("읽기", (read_cases,)), ("대조", (census_cases,)), ("받기", (fetch_cases,)),
    ("채우기", (fill_cases, density_cases, wiring_cases, kapt_cases, census_run_cases)), ("매 실행 검사", (audit_cases,)),
    ("적재 전체", (run_whole, run_flags, run_cut, run_empty, run_absent, run_odd, run_quota, run_off, run_no_far, run_titles)),
]


def _ok(v) -> bool:
    return bool(v() if callable(v) else v)


def main() -> int:
    bad = 0
    for head, parts in SUITES:
        got = {what: _ok(v) for cases in parts for what, v in cases().items()}
        print(f"== {head} ({len(got)}) ==")
        for what, ok in got.items():
            bad += not ok
            print(f"  {'[ok]' if ok else '[X] '} {what}")

    print(f"== 규칙을 무르게 하면 걸리는가 ({len(SABOTAGE)}) ==")
    for (obj, name, value), target, cases in SABOTAGE:
        with loosen(obj, name, value):
            got = cases()
            caught = target in got and not _ok(got[target])
        bad += not caught
        print(f"  {'[ok]' if caught else '[X] '} {obj.__name__.rsplit('.', 1)[-1]}.{name} 를 무르게 → '{target}' 실패")

    print("전부 통과" if not bad else f"실패 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
