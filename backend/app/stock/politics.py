"""미국 정권 — 대통령과 그 정당, 하원·상원 다수당(2026-12-02 요청: 부동산 거시 탭의 정권 띠처럼).

지수 분석의 '경제지표와 S&P 500 — 한 그림에' 가 바탕(대통령 정당)과 띠 둘(하원·상원 다수당)로 칠한다.
부동산의 `realestate/services/policy.py` 의 GOVERNMENTS·ASSEMBLIES 와 같은 꼴이다 — 자산끼리 import 하지 않아
여기 따로 둔다. 진영 이름(`camp`)도 같다: 'dem'(민주당) · 'con'(공화당). 화면의 색(민주 파랑·공화 빨강)이
미국의 관례와도 맞는다.

## 대조

기억이 아니라 대조로 적었다(2026-12-02) — 위키백과 'Party divisions of United States Congresses' 의 표와
각주, 'List of presidents of the United States'. 어긋난 것은 하나였다.

- 제퍼즈 상원의원의 탈당(2001)은 위키백과 각주가 5월 24일로 적는다. 그날은 **발표**한 날이고 민주당이 상원을
  넘겨받은 것은 6월 6일이다(senate.gov 'Party Division' — 대슐이 그날 다수당 대표가 됐다). 다수당이 바뀐 날을
  쓰므로 6월 6일이다.

## 한 달에 둘이 걸치면

그림이 달 단위라 한 달 안에 바뀌면 새로 들어선 쪽이 그 달을 갖는다(화면 `spans`). 2001년 1월 상원은
3~20일 민주(고어 부통령의 캐스팅 보트) → 20일부터 공화(체니)라, 1월은 공화다. 2021년 1월도 3~20일 공화 →
20일부터 민주(해리스)라 1월은 민주다. 짧은 구간도 지우지 않고 적어 둔다 — 툴팁이 아니라 표가 사실이어야 한다.

## 왜 1953년부터

경제지표가 대개 1950년대에 시작한다(기준금리 1954-07, 10년 금리 1953-04). 그림의 '전체' 가 1953-01 에서
시작하므로 정권도 아이젠하워부터 적는다 — 더 앞을 적으면 대조할 것이 늘 뿐 그림에 나오지 않는다.

여대야소인가는 응답이 아니라 화면이 정한다(대통령 정당 = 그 원의 다수당). 미국 말로는 '분점 정부'
(divided government)다 — 대통령 정당이 두 원 가운데 하나라도 놓친 때.
"""

from __future__ import annotations

SOURCE = "https://en.wikipedia.org/wiki/Party_divisions_of_United_States_Congresses"

PRESIDENTS: tuple[dict, ...] = (
    {"start": "1953-01-20", "name": "아이젠하워", "camp": "con"},
    {"start": "1961-01-20", "name": "케네디", "camp": "dem"},
    {"start": "1963-11-22", "name": "존슨", "camp": "dem", "note": "케네디 암살 뒤 승계."},
    {"start": "1969-01-20", "name": "닉슨", "camp": "con"},
    {"start": "1974-08-09", "name": "포드", "camp": "con", "note": "닉슨 사임 뒤 승계."},
    {"start": "1977-01-20", "name": "카터", "camp": "dem"},
    {"start": "1981-01-20", "name": "레이건", "camp": "con"},
    {"start": "1989-01-20", "name": "부시", "camp": "con"},
    {"start": "1993-01-20", "name": "클린턴", "camp": "dem"},
    {"start": "2001-01-20", "name": "부시(아들)", "camp": "con"},
    {"start": "2009-01-20", "name": "오바마", "camp": "dem"},
    {"start": "2017-01-20", "name": "트럼프", "camp": "con"},
    {"start": "2021-01-20", "name": "바이든", "camp": "dem"},
    {"start": "2025-01-20", "name": "트럼프", "camp": "con", "note": "두 번째 임기."},
)

# 의회 회기는 홀수 해 1월 3일에 바뀐다. 다수당이 같은 회기가 이어지면 한 줄로 묶는다.
HOUSE: tuple[dict, ...] = (
    {"start": "1953-01-03", "camp": "con", "label": "83대"},
    {"start": "1955-01-03", "camp": "dem", "label": "84~103대"},
    {"start": "1995-01-03", "camp": "con", "label": "104~109대"},
    {"start": "2007-01-03", "camp": "dem", "label": "110~111대"},
    {"start": "2011-01-03", "camp": "con", "label": "112~115대"},
    {"start": "2019-01-03", "camp": "dem", "label": "116~117대"},
    {"start": "2023-01-03", "camp": "con", "label": "118대~"},
)

# 상원은 50:50 이면 부통령의 캐스팅 보트가 다수를 정한다. 무소속이 민주당과 함께하는 회기(110~113대 등)는
# 민주 다수로 적는다 — 위키백과 표도 그렇게 센다.
SENATE: tuple[dict, ...] = (
    {"start": "1953-01-03", "camp": "con", "label": "83대"},
    {"start": "1955-01-03", "camp": "dem", "label": "84~96대"},
    {"start": "1981-01-03", "camp": "con", "label": "97~99대"},
    {"start": "1987-01-03", "camp": "dem", "label": "100~103대"},
    {"start": "1995-01-03", "camp": "con", "label": "104~106대"},
    {"start": "2001-01-03", "camp": "dem", "label": "107대 · 50:50 고어"},
    {"start": "2001-01-20", "camp": "con", "label": "107대 · 50:50 체니"},
    {"start": "2001-06-06", "camp": "dem", "label": "107대 · 제퍼즈 탈당"},
    {"start": "2003-01-03", "camp": "con", "label": "108~109대"},
    {"start": "2007-01-03", "camp": "dem", "label": "110~113대"},
    {"start": "2015-01-03", "camp": "con", "label": "114~116대"},
    {"start": "2021-01-20", "camp": "dem", "label": "117~118대"},
    {"start": "2025-01-03", "camp": "con", "label": "119대~"},
)


def as_months(rows: tuple[dict, ...]) -> list[dict]:
    """화면용 — 시작 날을 달(YYYYMM)로. 그림의 x 축이 달이다."""
    return [{"from": r["start"][:4] + r["start"][5:7], **{k: v for k, v in r.items() if k != "start"},
             "start": r["start"]} for r in rows]
