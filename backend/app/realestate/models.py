from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Complex(Base):
    """아파트 단지."""

    __tablename__ = "complexes"
    # 단지명 완전일치가 아니라 정규화 키로 묶는다. 카카오 POI와 국토부 실거래가의
    # 표기가 달라(공백·'아파트' 접미·'제1단지') 완전일치로는 같은 단지가 갈라진다.
    __table_args__ = (UniqueConstraint("sgg_cd", "umd_nm", "name_key", name="uq_complex"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    name_key: Mapped[str] = mapped_column(String(120), index=True, default="")
    sgg_cd: Mapped[str] = mapped_column(String(10), index=True)  # 법정동 시군구코드
    sgg_name: Mapped[str] = mapped_column(String(40), default="")
    umd_nm: Mapped[str] = mapped_column(String(40), default="")  # 법정동
    jibun: Mapped[str | None] = mapped_column(String(40))
    road_address: Mapped[str | None] = mapped_column(String(200))

    build_year: Mapped[int | None] = mapped_column(Integer)
    max_floor: Mapped[int | None] = mapped_column(Integer)  # 관측된 최고 거래층 = 최고층 추정

    # 단지 규모. 국토부 실거래가 API 에는 없어서 K-apt(공동주택관리정보시스템)에서 받는다.
    # K-apt 로 못 채운 단지(의무관리대상이 아니거나 이름이 안 붙은 곳)는 건축물대장 세대수로 메운다 — 어느 값이
    # 대장에서 왔는지는 `BldRecap.filled_hh` 가 안다(`scripts/ingest_bld_recap.py`). 대장 값은
    # 법정동 전수 표제부·실거래의 동·K-apt 전수와 어긋나면 들어오지 않고 빈 채로 둔다.
    # 대단지 프리미엄은 한국 아파트 가격의 큰 설명변수다 — 커뮤니티 시설, 관리비 규모의
    # 경제, 거래 유동성, 학군 형성까지 세대수에 딸려 온다.
    household_count: Mapped[int | None] = mapped_column(Integer)
    dong_count: Mapped[int | None] = mapped_column(Integer)
    # 밀도 — 용적률(%)과 세대당 대지면적(㎡). 출처는 단지 대장 하나뿐이라 세대수처럼 '누가 채웠나' 를
    # 가를 일이 없다. `scripts/ingest_bld_recap.py` 가 채우고, 대장이 없거나 못 믿으면 비운다.
    # 세대당 대지의 분모는 위의 `household_count` 가 아니라 **그 대장이 말한 세대수**다 — 같은 줄의
    # 대지면적과 세대수의 비라야 한다. 비가 안 맞는 것이 드러난 대장이면 비운다(`Reading.land_hh`).
    far_pct: Mapped[float | None] = mapped_column(Float)
    land_hh_m2: Mapped[float | None] = mapped_column(Float)
    kapt_code: Mapped[str | None] = mapped_column(String(20), index=True)
    # K-apt 의 codeAptNm — '아파트' / '도시형생활주택' / '주상복합' 등.
    # 국토부 실거래가에는 이 구분이 없어 전용면적으로 추정했는데, 실제 값이 있으면
    # 그걸 쓴다(hedonic.MIN_MAX_AREA_M2 휴리스틱보다 정확하다).
    apt_type: Mapped[str | None] = mapped_column(String(40), index=True)

    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    geocoded_at: Mapped[datetime | None] = mapped_column(DateTime)

    # 'kakao' = POI 수집, 'molit' = 실거래가 적재 중 생성, 'seed' = 데모 시드
    source: Mapped[str] = mapped_column(String(20), default="seed", index=True)
    kakao_place_id: Mapped[str | None] = mapped_column(String(32), index=True)

    # 직선거리 기반 레거시 필드 — 기존 3개 탭이 의존하므로 의미를 바꾸지 않는다.
    station_name: Mapped[str | None] = mapped_column(String(60))
    station_line: Mapped[str | None] = mapped_column(String(60))
    station_distance_m: Mapped[float | None] = mapped_column(Float)

    # 도보 실거리 기반 — complex_stations에서 비정규화. 지도·모델이 조인 없이 읽는다.
    nearest_station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    walk_distance_m: Mapped[float | None] = mapped_column(Float)
    walk_seconds: Mapped[int | None] = mapped_column(Integer)
    best_access_station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    total_access_min: Mapped[float | None] = mapped_column(Float)

    trades: Mapped[list["Trade"]] = relationship(back_populates="complex")
    nearest_station: Mapped["Station | None"] = relationship(
        foreign_keys=[nearest_station_id]
    )
    best_access_station: Mapped["Station | None"] = relationship(
        foreign_keys=[best_access_station_id]
    )


class Station(Base):
    """지하철역. 강남 접근성 계산의 기준점."""

    __tablename__ = "stations"
    __table_args__ = (UniqueConstraint("name", "line", name="uq_station"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), index=True)
    line: Mapped[str] = mapped_column(String(40))
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)

    # 강남역 도착 기준 전철 소요시간(분). 수기 관리 — 시드 참값이 여기 의존하므로
    # 실행 때마다 값이 흔들리면 복원 검증이 불안정해진다.
    minutes_to_gangnam: Mapped[int | None] = mapped_column(Integer)
    transfers_to_gangnam: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20), default="curated")


class ComplexDong(Base):
    """단지 안의 개별 동(101동, 나동, A동…)과 그 동의 좌표·역거리.

    같은 단지라도 동에 따라 역까지 거리가 100~330m 차이난다. 단지 중심점 하나로는
    이 차이가 통째로 사라지는데, 이건 단순한 정밀도 문제가 아니다 — **같은 단지
    안에서의 비교**는 학군·브랜드·관리상태·조망이 자동으로 통제되는, 이 데이터에서
    얻을 수 있는 가장 깨끗한 식별이다.

    국토부는 소유권 이전등기가 끝난 거래에만 동을 공개하므로 84% 정도만 채워진다.
    카카오 동 단위 좌표 조회 성공률은 표본 기준 87%다.
    """

    __tablename__ = "complex_dongs"
    __table_args__ = (UniqueConstraint("complex_id", "dong", name="uq_complex_dong"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    complex_id: Mapped[int] = mapped_column(ForeignKey("complexes.id"), index=True)
    dong: Mapped[str] = mapped_column(String(20), index=True)

    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    geocoded_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 카카오가 돌려준 이름. 엉뚱한 곳을 잡지 않았는지 사람이 확인할 근거로 남긴다.
    matched_name: Mapped[str | None] = mapped_column(String(120))

    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    straight_distance_m: Mapped[float | None] = mapped_column(Float)
    walk_distance_m: Mapped[float | None] = mapped_column(Float)
    walk_seconds: Mapped[int | None] = mapped_column(Integer)
    walk_source: Mapped[str] = mapped_column(String(20), default="estimate")

    complex: Mapped[Complex] = relationship()
    station: Mapped["Station | None"] = relationship()


class ComplexStation(Base):
    """단지↔역 쌍의 도보 경로. 최근접역만이 아니라 N개 후보를 저장한다.

    먼 신분당선 역이 가까운 수인분당선 역보다 강남 접근성이 좋은 경우가 있어,
    도보시간 argmin과 접근성 argmin이 서로 다른 역을 가리킨다.
    """

    __tablename__ = "complex_stations"
    __table_args__ = (
        UniqueConstraint("complex_id", "station_id", name="uq_cx_station"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    complex_id: Mapped[int] = mapped_column(ForeignKey("complexes.id"), index=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)

    straight_distance_m: Mapped[float] = mapped_column(Float)  # 하버사인, 항상 채움
    walk_distance_m: Mapped[float | None] = mapped_column(Float)
    walk_seconds: Mapped[int | None] = mapped_column(Integer)
    walk_source: Mapped[str] = mapped_column(String(20), default="estimate")  # tmap|estimate
    path_geojson: Mapped[str | None] = mapped_column(Text)  # LineString — 지도 오버레이
    routed_at: Mapped[datetime | None] = mapped_column(DateTime)
    rank: Mapped[int] = mapped_column(Integer, default=0)  # 직선거리 순위(1 = 최근접)

    complex: Mapped[Complex] = relationship()
    station: Mapped[Station] = relationship()


class Trade(Base):
    """아파트 매매 실거래."""

    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint(
            "complex_id",
            "deal_date",
            "exclusive_area",
            "floor",
            "deal_amount",
            name="uq_trade",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    complex_id: Mapped[int] = mapped_column(ForeignKey("complexes.id"), index=True)

    deal_date: Mapped[date] = mapped_column(Date, index=True)
    deal_ym: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM

    exclusive_area: Mapped[float] = mapped_column(Float)  # 전용면적 ㎡
    floor: Mapped[int | None] = mapped_column(Integer)
    deal_amount: Mapped[int] = mapped_column(Integer)  # 만원
    build_year: Mapped[int | None] = mapped_column(Integer)
    apt_dong: Mapped[str | None] = mapped_column(String(20))

    # 국토부 `dealingGbn`. '중개거래' | '직거래' | '' (적재 전 행은 빈 문자열).
    #
    # 왜 담나: 직거래는 같은 단지·같은 전용면적 안에서도 **16.6% 싸다**(실측,
    # 190칸 중 171칸 음수). 증여성 거래·친족 간 이전이 섞여 있다. 전체의 3.7%
    # 뿐이지만 직거래가 몰린 단지는 시세가 통째로 내려간다.
    #
    # NULL 이 아니라 빈 문자열을 기본값으로 쓴다. 적재 전 행과 '값이 없는 행' 을
    # 같은 것으로 다루기 위해서이고, SQLite 의 UNIQUE 가 NULL 끼리를 서로 다른
    # 값으로 보는 것과도 맞춘다(이 저장소 규약).
    deal_type: Mapped[str] = mapped_column(String(10), default="", server_default="")

    # 'seed' = 합성 거래, 'molit' = 실거래가. 둘이 한 DB에 공존할 수 있어야 한다.
    source: Mapped[str] = mapped_column(String(20), default="seed", index=True)

    complex: Mapped[Complex] = relationship(back_populates="trades")


class Quote(Base):
    """붙여넣은 매물의 **호가 기록**. 실거래가 못 잡는 것을 잡으려고 쌓는다.

    ## 왜 필요한가

    안 팔리는 물건의 가격은 실거래에 안 남는다. 값을 못 받는 매도자는 싸게 파는 대신
    거둬들이기 때문에, 유동성이 낮은 동의 관측 거래가는 **위로 편향**된다. 실제로
    수원센트럴아이파크자이 130동은 129동과 구조가 같은데도 같은 기간 거래가 3건 대 42건
    이고, 그 3건은 129동보다 오히려 비싸게 찍혔다. 내려간 물건은 거래가 아니라
    **호가에만** 있다.

    그래서 사용자가 매물을 붙여넣을 때마다 호가를 남긴다. 실거래를 대체하지 않고,
    거래가 뜸한 동의 선행지표로 나란히 쓴다.

    ## 중복 처리

    같은 (단지·동·평형·층·호가) 가 다시 들어오면 **새로 쌓지 않고** `last_seen_at`
    과 `seen_count` 만 올린다. 같은 매물을 여러 번 붙여넣어도 표본이 부풀지 않는다.
    반대로 **가격이 바뀌면 새 행**이 된다 — 그 변화가 바로 보고 싶은 신호다.

    층이나 동을 모르면 NULL 이 아니라 빈 값/0 을 쓴다. SQLite 의 UNIQUE 제약은
    NULL 끼리를 서로 다른 값으로 보기 때문에, NULL 을 두면 중복이 그대로 쌓인다.
    """

    __tablename__ = "quotes"
    __table_args__ = (
        UniqueConstraint(
            "complex_id", "dong", "area_key", "floor", "asking_price", name="uq_quote"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    complex_id: Mapped[int] = mapped_column(ForeignKey("complexes.id"), index=True)
    dong: Mapped[str] = mapped_column(String(20), default="", index=True)
    area_key: Mapped[int] = mapped_column(Integer, index=True)  # 전용면적 반올림(㎡)
    exclusive_area: Mapped[float] = mapped_column(Float)
    floor: Mapped[int] = mapped_column(Integer, default=0)  # 0 = 모름
    floor_band: Mapped[str] = mapped_column(String(20), default="정보없음")
    asking_price: Mapped[int] = mapped_column(Integer)  # 만원

    # 매물에 적힌 확인일자. 우리가 언제 봤는지(`first_seen_at`)와 다르다 — 한 번에
    # 붙여넣은 매물은 목격 시각이 전부 같지만 확인일자는 제각각이다.
    confirmed_on: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)

    # 중개사가 매물에 붙인 한 줄 메모("세끼고 피3000 확정가500할인됨" 같은).
    # 원문을 **그대로** 둔다. 키워드는 읽을 때 뽑는다(`realestate/services/memo_tags.py`) —
    # 저장할 때 뽑아 두면 사전을 고쳐도 옛 행은 옛 태그를 달고 있다. 실제로 이
    # 저장소에서 '측정으로 사전을 고친다' 를 전제로 만든 것이라 다시 뽑을 수 있어야 한다.
    #
    # 같은 (단지·동·평형·층·호가)를 중개사 여러 곳이 올리면 메모도 여럿이다.
    # 덮어쓰지 않고 줄바꿈으로 **덧붙인다** — 한 곳만 '급매' 라고 적었어도 그건 사실이고,
    # 덮어쓰면 나중에 들어온 것이 앞의 것을 조용히 지운다.
    # 향. 매물에 적혀 있는데 지금까지 버리고 있었다 — 같은 단지·같은 평형이라도
    # 남향과 북향은 값이 다르다.
    #
    # **모델에는 안 넣는다.** 국토부 실거래에 향이 없어 계수를 추정할 길이 없다.
    # 추정할 수 없는 것을 요인으로 넣으면 다른 계수가 그 자리를 대신 먹는다.
    # 보여 주기만 한다.
    #
    # 빈 문자열이 '모름' 이다. NULL 을 쓰면 유니크 키가 걸린 다른 컬럼들과 규칙이
    # 달라져 헷갈린다(이 표의 dong·floor 가 같은 이유로 ""·0 을 쓴다).
    aspect: Mapped[str] = mapped_column(String(10), default="")

    memo: Mapped[str] = mapped_column(Text, default="")

    first_seen_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    seen_count: Mapped[int] = mapped_column(Integer, default=1)


class RebStat(Base):
    """공표 통계 — 지역·월 단위. 한국부동산원이 대부분이고 한국은행이 둘이다.

    ## 왜 우리 DB 에 넣나

    KB부동산 데이터허브에서 경기 남부 17개 시군구를 모아 보려다 막혔다. 시군구
    선택은 되는데 차트가 5개까지만 그려지고, 무엇보다 **선택이 URL 에도 공유링크에도
    남지 않아** 열 때마다 17번을 다시 클릭해야 했다. 그래서 공표 통계를 직접 받아
    한 화면에 놓는다.

    ## 한 행의 뜻

    (시군구, 지표, 월) 하나에 값 하나. 지표는 `reb.TABLES` 의 이름을 쓴다
    (sale_index, jeonse_index, jeonse_ratio, avg_sale_price, avg_unit_price,
    med_sale_price).

    지표를 세로로 쌓는(long) 구조인 이유: 한국부동산원이 표를 늘리면 컬럼이 아니라
    행만 늘어난다. 가로로(wide) 두면 표가 추가될 때마다 마이그레이션이 필요하다.

    ## 유니크 키에 NULL 을 두지 않는다

    SQLite 의 UNIQUE 는 NULL 끼리를 서로 다른 값으로 보므로, 키에 들어가는 세 컬럼은
    전부 NOT NULL 이다. 값이 없으면 행을 만들지 않는다 — 0 으로 채우면 '그 달에
    지수가 0' 이라는 거짓이 된다.
    """

    __tablename__ = "reb_stats"
    __table_args__ = (
        UniqueConstraint("sgg_cd", "metric", "ym", name="uq_reb_stat"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sgg_cd: Mapped[str] = mapped_column(String(5), index=True)
    metric: Mapped[str] = mapped_column(String(32), index=True)
    ym: Mapped[str] = mapped_column(String(6), index=True)  # "YYYYMM"
    value: Mapped[float] = mapped_column(Float)

    # 받은 그대로의 지역 경로(경기>경부2권>수원시>영통구). 나중에 코드가 낡아
    # 엉뚱한 지역이 들어왔는지 **사후에도** 확인할 수 있게 남긴다.
    region_name: Mapped[str] = mapped_column(String(60), default="")

    # 한국부동산원이 붙여 주는 단위(UI_NM). '지수' / '%' / '천원' / '천원/㎡'.
    #
    # 값을 우리 단위(만원)로 바꿔서 저장하지 않는다. 받은 숫자를 그대로 두고 단위를
    # 같이 적는 쪽이 안전하다 — 처음에 천원을 만원으로 읽어 평당 2.2억이라는 값을
    # 만들 뻔했다. 공표값과 저장값이 같아야 나중에 대조할 수 있다.
    # 화면에 쓸 때 `realestate/services/macro.py` 가 한 곳에서 환산한다.
    unit: Mapped[str] = mapped_column(String(16), default="")

    # 공표 기준시점 문구(RPSTUI_NM). 지수에만 있다 — '기준시점 : 2026.06.=100.0'.
    #
    # 코드에 "2026년 1월 = 100" 이라고 박았다가 틀렸다. 한국부동산원은 주기적으로
    # 기준을 옮기므로(리베이스) 기억으로 적으면 언젠가 거짓이 된다. 받아서 저장하면
    # 리베이스될 때 다음 적재에서 저절로 따라간다.
    base: Mapped[str] = mapped_column(String(40), default="")

    # 어디서 받은 값인가. 한국은행(ECOS) 값도 여기 들어 있었다 — M2 와 기준금리만
    # R-ONE 에 없어서다. 2026-11 에 macro.db(`app/macro`)로 옮기고 여기 행은 지웠다
    # (docs/data/reb.md '한국은행 ECOS').
    # 표 이름을 바꾸지 않은 이유: SQLite 테이블 이름 변경은 `migrate.py` 가 하는
    # ADD COLUMN 으로 안 되고, 이름보다 출처가 적혀 있는 쪽이 실제로 쓸모 있다.
    source: Mapped[str] = mapped_column(String(8), default="REB", index=True)

    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class KaptUnit(Base):
    """K-apt 의 **의무관리대상 공동주택 전수**. 우리 단지와 별개로 통째로 받는다.

    ## 왜 `Complex` 에 붙이지 않나

    `ingest_kapt` 는 K-apt 세대수를 **우리가 가진 단지에 붙인다.** 이름이 정확히
    맞는 것만 붙이므로(잘못 붙이면 모델이 조용히 틀어진다) 2,472곳 중 847곳(34%)
    만 채워져 있다. 그 구멍은 매칭의 한계이지 K-apt 의 한계가 아니다.

    **공급량을 세는 데는 매칭이 필요 없다.** 시군구 코드로 목록을 통째로 받아
    사용승인 연도별 세대수를 더하면 된다. 그래서 받은 것을 그대로 담는 표를 따로
    둔다 — 집계값만 저장하면 나중에 다시 나눠 볼 수 없다.

    ## 이것으로 재는 것과 못 재는 것

    경기 남부 17개 구에 1,945곳이 있다(재서 확인했다). 여기서 나오는 것은
    **'경기 남부 아파트 입주 물량(의무관리대상 기준)'** 이지 '준공' 이 아니다.

    - 의무관리대상만 — 소규모 단지·빌라·단독은 빠진다
    - **지금 존재하는 단지만** — 철거된 단지가 없어 과거 연도가 과소집계된다
    - 아파트만 — R-ONE 의 주택 준공(주택 전체)과 직접 뺄 수 없다

    그래서 적정 공급(가구 증가+멸실)에서 이 값을 빼지 않는다. 추세만 견준다.
    """

    __tablename__ = "kapt_units"

    id: Mapped[int] = mapped_column(primary_key=True)
    # K-apt 단지 코드(A10022542 꼴). 이름이 아니라 이것으로 중복을 막는다 —
    # 같은 이름 단지가 한 구에 여럿 있다.
    kapt_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    sgg_cd: Mapped[str] = mapped_column(String(5), index=True)
    name: Mapped[str] = mapped_column(String(80), default="")

    # 세대수·사용승인연도가 **없을 수 있다.** 분양 중이거나 자료가 덜 들어간
    # 단지가 있다(과천포레하임 2026년이 0세대로 온다). 0 으로 채우지 않고 비워
    # 두고, 집계할 때 몇 곳이 비었는지 같이 센다.
    household_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dong_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    build_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    apt_type: Mapped[str] = mapped_column(String(20), default="")
    address: Mapped[str] = mapped_column(String(160), default="")

    # 언제 처음 봤고 **마지막으로 언제 봤나**(YYYYMMDD).
    #
    # 멸실이 시군구로 공표되지 않아서 넣는다. R-ONE·KOSIS·통계누리를 다 뒤졌는데
    # 주택멸실현황은 셋 다 시도 단위다(통계누리 내부 JSON 을 직접 열어 20행 =
    # 전국·수도권·지방 + 시도 17개인 것을 확인했다).
    #
    # 그래서 **우리가 직접 관측한다.** 전수를 해마다 받아 두면, 지난번에 있었는데
    # 이번에 없는 단지가 그 사이 사라진 단지다. 공표값은 아니지만 경기 전체 멸실을
    # 비중으로 안분하는 **추정보다 낫다** — 안분은 무엇으로 나누느냐에 따라 값이
    # 달라지고 어느 쪽도 근거가 없다.
    #
    # 행을 스냅샷마다 쌓지 않고 두 날짜만 갱신하는 이유: 1,945곳 × 해마다 쌓으면
    # 같은 값이 되풀이되는데, 우리가 묻는 것은 "언제 사라졌나" 하나뿐이다.
    # 유니크 키(`kapt_code`)를 그대로 둘 수 있어 `migrate.py` 의 ADD COLUMN 으로
    # 끝나는 것도 이유다 — SQLite 는 유니크 제약을 바꾸려면 표를 다시 만들어야 한다.
    first_seen: Mapped[str] = mapped_column(String(8), default="", index=True)
    last_seen: Mapped[str] = mapped_column(String(8), default="", index=True)

    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class KaptRun(Base):
    """K-apt 전수를 **언제 어느 시군구까지 받았나.**

    이것이 없으면 `last_seen` 이 옛 날짜인 단지를 보고 '사라졌다' 고 할 수 없다.
    그 시군구를 아예 안 돌렸을 수도 있기 때문이다. 둘은 전혀 다른 뜻인데 표에서는
    똑같이 보인다 — 이 저장소가 가장 경계하는 모양이다.

    그래서 **돌린 사실 자체를 기록한다.** 사라진 단지는 '그 시군구를 실제로 두 번
    돌렸고, 뒤쪽 실행에서 안 보인 단지' 로만 센다.
    """

    __tablename__ = "kapt_runs"
    __table_args__ = (
        UniqueConstraint("sgg_cd", "taken_on", name="uq_kapt_run"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sgg_cd: Mapped[str] = mapped_column(String(5), index=True)
    taken_on: Mapped[str] = mapped_column(String(8), index=True)  # YYYYMMDD
    units: Mapped[int] = mapped_column(Integer, default=0)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BldUnit(Base):
    """건축물대장 표제부 전수. **멸실을 직접 관측하기 위한 스냅샷**이다.

    `KaptUnit` 과 같은 구조이고 범위만 넓다 — K-apt 는 의무관리대상 아파트뿐이라
    단독주택 멸실을 못 잡는다(2024년 전국 멸실 85,069호 중 단독이 39,169호, 46%).

    해마다 전수를 떠서 `last_seen` 이 옛 날짜로 남은 건축물을 센다. 그것이 그 사이
    대장에서 말소된 것이고, 멸실의 법적 정의가 바로 '건축물대장 말소' 다.

    ## 0 을 조심한다

    이 API 는 간헐적으로 빈 결과를 정상 응답으로 돌려준다(`realestate/clients/bldrgst.py`).
    법정동 439개를 두 번 세었더니 265,799동과 295,324동이 나왔다 — 10% 차이다.
    빈 결과를 성공으로 넘기면 **그만큼이 멸실로 잘못 세어진다.** 그래서 적재는
    법정동마다 기대 건수를 먼저 받아 두고 대조한다.
    """

    __tablename__ = "bld_units"

    id: Mapped[int] = mapped_column(primary_key=True)
    # 관리건축물대장 PK. 주소가 바뀌어도 이것은 유지된다.
    pk: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    sigungu_cd: Mapped[str] = mapped_column(String(5), index=True)
    bjdong_cd: Mapped[str] = mapped_column(String(5), index=True)
    plat_plc: Mapped[str] = mapped_column(String(160), default="")
    bld_nm: Mapped[str] = mapped_column(String(80), default="")
    # 주용도명. 단독주택·공동주택만 골라야 '주택 멸실' 이 된다.
    main_purps: Mapped[str] = mapped_column(String(40), default="", index=True)
    hhld_cnt: Mapped[int] = mapped_column(Integer, default=0)
    tot_area: Mapped[float] = mapped_column(Float, default=0.0)
    use_apr_day: Mapped[str] = mapped_column(String(8), default="")

    first_seen: Mapped[str] = mapped_column(String(8), default="", index=True)
    last_seen: Mapped[str] = mapped_column(String(8), default="", index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BldRun(Base):
    """건축물대장을 **언제 어느 법정동까지** 받았나.

    `KaptRun` 과 같은 이유다 — 이게 없으면 `last_seen` 이 옛 날짜인 건축물을 보고
    멸실이라고 할 수 없다. 그 법정동을 아예 안 돌렸을 수도 있다.

    `expected` 는 그때 API 가 말한 총 건수다. `fetched` 와 다르면 중간에 빈 쪽이
    섞인 것이므로 **그 법정동은 비교에서 뺀다.**
    """

    __tablename__ = "bld_runs"
    __table_args__ = (
        UniqueConstraint("sigungu_cd", "bjdong_cd", "taken_on", name="uq_bld_run"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sigungu_cd: Mapped[str] = mapped_column(String(5), index=True)
    bjdong_cd: Mapped[str] = mapped_column(String(5), index=True)
    taken_on: Mapped[str] = mapped_column(String(8), index=True)
    expected: Mapped[int] = mapped_column(Integer, default=0)
    fetched: Mapped[int] = mapped_column(Integer, default=0)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BldRecap(Base):
    """단지 하나의 건축물대장 — 총괄표제부, 한 동짜리는 표제부.

    `BldUnit` 은 법정동 전수(멸실을 세려고)이고 이것은 **단지의 속성**(세대수·용적률·
    대지면적)을 읽으려고 단지 지번으로 한 필지씩 물은 것이다. K-apt 는 의무관리대상 단지만
    주고 그것도 이름이 맞아야 붙어서, 우리 단지의 3분의 2 가 세대수 없이 비어 있었다.

    ## 받은 줄을 그대로 둔다

    `recap_json`·`title_json` 에 대장 줄을 JSON 으로 둔다. 값을 뽑아 컬럼으로 두지 않은
    까닭은 **뽑는 규칙이 두 번 바뀌었기 때문**이다 — 대지면적이 1/1000 로 적힌 대장,
    건폐율이 796% 인 대장을 본 뒤에야 거르는 규칙이 생겼다. 규칙은
    `realestate/services/bld_recap.py` 에 있고, 줄이 남아 있으면 다시 받지 않고 다시 뽑는다.

    총괄표제부를 받은 단지도 `title_json` 에 그 필지의 동별 표제부를 둔다 — 동 이름과 층수를
    실거래와 견주려는 것이다. 빈 글은 '아직 안 물었다', `'[]'` 는 '물었는데 비어 왔다' 다. 둘 다
    다음 실행에서 다시 묻는다 — 총괄표제부가 있는 필지에 동이 없을 수는 없어서 빈 응답으로 본다.

    ## `filled_hh` — 이 적재가 채운 세대수

    `Complex.household_count` 가 비어 있을 때만 대장 세대수로 채우고, 채운 값을 여기 남긴다.
    그래야 다음 실행이 '내가 채운 값' 과 'K-apt 가 준 값' 을 가른다 — K-apt 값은 덮지 않는다.
    """

    __tablename__ = "bld_recaps"

    id: Mapped[int] = mapped_column(primary_key=True)
    complex_id: Mapped[int] = mapped_column(ForeignKey("complexes.id"), unique=True, index=True)
    sigungu_cd: Mapped[str] = mapped_column(String(5), default="")
    bjdong_cd: Mapped[str] = mapped_column(String(5), default="")
    plat_gb: Mapped[str] = mapped_column(String(1), default="0")  # 0 대지, 1 산
    bun: Mapped[str] = mapped_column(String(4), default="")
    ji: Mapped[str] = mapped_column(String(4), default="")
    # 'recap' 총괄표제부 · 'title' 표제부 · '' 못 받음(왜인지는 `skip`)
    kind: Mapped[str] = mapped_column(String(8), default="", index=True)
    # 못 물은 까닭 — 'lot'(지번이 숫자 모양이 아님) · 'dong'(법정동 코드를 못 찾음) · 'none'(대장 0건) ·
    # 'odd'(응답의 앞뒤가 안 맞아 건너뜀 — 받아 둔 대장이 있으면 `kind` 와 줄은 그대로다). 있으면 다시 묻는다
    skip: Mapped[str] = mapped_column(String(8), default="")
    recap_json: Mapped[str] = mapped_column(Text, default="")
    title_json: Mapped[str] = mapped_column(Text, default="")
    filled_hh: Mapped[int] = mapped_column(Integer, default=0)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class MemoTagPref(Base):
    """메모 키워드를 **비고에 띄울지** 여부. 사전 자체가 아니라 그 사전의 표시 설정이다.

    ## 왜 규칙이 아니라 설정만 저장하나

    규칙(정규식)은 `realestate/services/memo_tags.py` 의 `RULES` 에 있고 코드다. 그걸 DB 로
    옮기면 규칙을 고칠 때마다 '실제 메모에 재 보고 적중 수를 주석에 남긴다' 는
    고리가 끊긴다 — 화면에서 아무렇게나 고칠 수 있게 되면 아무도 재지 않는다.

    반면 **무엇을 띄울지**는 취향이고 사람마다·때마다 다르다. 실측에서 가장 많이
    걸린 것이 '시스템에어컨'(22/50)인데, 가격 판단에는 거의 쓸모가 없다. 그런
    것들을 끄는 자리가 필요하다.

    ## 없는 행은 켜진 것으로 본다

    규칙을 새로 더했을 때 행이 없다고 꺼져 있으면, 더해 놓고 왜 안 보이는지
    한참 찾게 된다. 기본은 **켬**이고, 끈 것만 행으로 남는다.
    """

    __tablename__ = "memo_tag_prefs"

    id: Mapped[int] = mapped_column(primary_key=True)
    # RULES 의 이름. 규칙이 사라지면 이 행은 그냥 안 쓰이게 둔다 — 지우면 규칙을
    # 되살렸을 때 꺼 둔 설정이 조용히 켜진다.
    name: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class QuoteNote(Base):
    """매물 줄에 사람이 적는 비고. "130동 민간임대" 처럼.

    ## 왜 Quote 가 아니라 유닛에 붙나

    순위표의 한 줄은 호가 하나가 아니라 **접힌 단위**(단지·동·평형·층)다. 같은 집이
    값을 바꿔 다시 올라오면 새 `Quote` 행이 생기고 대표도 그 새 행으로 바뀐다.
    메모를 `quote_id` 에 붙이면 **값이 바뀌는 순간 메모가 사라진다** — 적어 둔 사람은
    아무 경고도 못 받는다.

    그래서 `quotes.unit_key()` 와 **같은 키**에 붙인다. 호가가 바뀌어도, 새 매물이
    같은 층대에 올라와도 그 줄의 메모는 그대로 남는다.

    ## 유니크 키에 NULL 을 두지 않는다

    SQLite 의 UNIQUE 는 NULL 끼리를 서로 다른 값으로 보므로 동은 "", 층은 0 을 쓴다.
    `Quote` 가 같은 이유로 같은 규칙을 쓰고 있고, 두 키가 어긋나면 메모가 엉뚱한
    줄에 붙는다.
    """

    __tablename__ = "quote_notes"
    __table_args__ = (
        UniqueConstraint("complex_id", "dong", "area_key", "floor", name="uq_quote_note"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    complex_id: Mapped[int] = mapped_column(ForeignKey("complexes.id"), index=True)
    dong: Mapped[str] = mapped_column(String(20), default="")
    area_key: Mapped[int] = mapped_column(Integer)
    floor: Mapped[int] = mapped_column(Integer, default=0)

    text: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class DongTag(Base):
    """사람이 동에 붙이는 표시. 지금은 민간임대 하나다.

    ## 왜 ComplexDong 에 컬럼을 더하지 않나

    `ComplexDong` 은 국토부 동 정보와 카카오 좌표로 **다시 채워지는** 테이블이다.
    사람이 손으로 표시한 값을 거기 섞어 두면 적재 한 번에 조용히 날아갈 수 있다.
    들어온 데이터와 사람이 적은 것은 섞지 않는다.

    ## 민간임대를 왜 표시하나

    민간임대 동은 분양 물건과 성격이 달라 같은 단지·같은 평형이어도 시세가 다르다.
    그런데 국토부 실거래가에는 그 구분이 없다. 매물 순위에서 '왜 이 동만 유독 싼가'
    를 매번 다시 알아내는 대신, 한 번 표시해 두고 그 줄에 띄운다.

    표시는 **비고에 글자를 써 넣지 않고** 파생해서 보여 준다. 써 넣으면 표시를 끈
    뒤에도 글자가 남고, 사용자가 직접 쓴 메모와 구분되지 않는다.
    """

    __tablename__ = "dong_tags"
    __table_args__ = (UniqueConstraint("complex_id", "dong", name="uq_dong_tag"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    complex_id: Mapped[int] = mapped_column(ForeignKey("complexes.id"), index=True)
    dong: Mapped[str] = mapped_column(String(20), index=True)

    rental: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class ComplexAmenity(Base):
    """단지 주변 입지. 단지당 한 줄.

    ## 무엇을 담나

    모델에 실제로 들어가는 네 가지만 담는다. 처음에는 열 가지를 모았지만(음식점·
    소매·의원·숙박·오락·주점·대형마트…), 교차검증으로 하나씩 가려 보니 **학교 거리와
    학원 수 위에 아무것도 더하지 못했다.** 자세한 경과는 docs/model/method.md 에 있다.

    - `elem_dist_m`·`mid_dist_m` — 가장 가까운 초·중학교까지 직선거리. 반경 안에
      없으면 상한값(1500)을 넣는다. NULL 로 두면 그 단지가 적합에서 통째로 빠지는데,
      그러면 '학교가 먼 단지' 만 골라 버리는 셈이 된다.
    - `academy_500` — 반경 500m 교육 업종 수(학원·교습소)
    - `adult_500` — 반경 500m 일반유흥주점·무도유흥주점 수

    ## 왜 원자료를 안 남기나

    반경 500m 상가는 단지당 중위 511건, 많게는 2,981건이다. 2,469곳이면 백만 행이
    넘는데, 우리가 쓰는 것은 집계값 네 개다. 다시 세고 싶으면 적재를 다시 돌리는 쪽이
    싸다(전체 15분).

    ## 갱신

    상가 데이터는 분기마다 바뀌고 학교는 거의 안 바뀐다. `collected_at` 을 보고
    오래된 것부터 다시 돌린다. 거래 가격은 수시로 들어오지만 이 값은 단지의 성질이라
    자주 받을 이유가 없다.
    """

    __tablename__ = "complex_amenities"

    complex_id: Mapped[int] = mapped_column(
        ForeignKey("complexes.id"), primary_key=True
    )

    elem_dist_m: Mapped[float | None] = mapped_column(Float)
    mid_dist_m: Mapped[float | None] = mapped_column(Float)
    academy_500: Mapped[int | None] = mapped_column(Integer)
    adult_500: Mapped[int | None] = mapped_column(Integer)

    # 받은 상가 총건수. 0 이면 '그 동네에 가게가 없다' 가 아니라 **좌표나 호출이
    # 잘못된 것**일 가능성이 높다 — 실측 최소가 3건이었다. 검사에 쓴다.
    store_count: Mapped[int | None] = mapped_column(Integer)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    complex: Mapped[Complex] = relationship()
