"""예정 역 목록(`app/realestate/planned.py`)이 아직 맞는지 — 이미 연 역이 남아 있지 않은지, 거리 셈이 맞는지.

사용법:
    python -m scripts.verify_planned

## 왜 있나

예정 역은 모델 요인이다. 역이 열어 `Station` 에 들어오면 도보 요인이 그 역을 세는데, 여기 목록에서 안 지우면 같은
역을 **두 번 센다.** 적합도 화면도 멀쩡하다. 좌표가 틀려도 마찬가지다 — 처음 쓴 좌표는 한 곳이 3.6km 어긋나 있었는데
아무것도 실패하지 않았다.

## 무엇을 보나

1. 목록 — 이름이 겹치지 않는지, 좌표가 경기 남부 안인지, 단계·대조 근거가 아는 값인지, 확인한 날이 날짜인지
2. 이미 연 역 — 이름이 같거나 `SAME_KM` 안에 있는 역이 `Station` 에 있으면 실패
3. 거리 — 따로 쓴 하버사인과 견준다. 모델 값을 거리로 되돌리면 같은지
4. 적합 캐시 — 목록을 고치면 옛 적합이 안 나가는지(소스 지문에 이 파일이 드는지)
5. 위의 규칙이 걸리는 것까지 — 틀린 목록을 넣어 본다
"""

from __future__ import annotations

NEEDS_DB = True  # 지금 있는 역과 견준다

import inspect
import math
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal  # noqa: E402
from app.realestate import planned  # noqa: E402
from app.realestate.models import Complex, Station  # noqa: E402
from app.realestate.services import model_view  # noqa: E402

# 카카오의 역 좌표는 출입구가 아니라 역사 가운데라, 같은 역이면 이 안에 든다. 가장 가까운 남의 역은 그보다 멀다.
SAME_KM = 0.3


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    a, b = math.radians(lat1), math.radians(lat2)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def bare(name: str) -> str:
    name = name.split("(")[0].replace(" ", "")
    return name[:-1] if name.endswith("역") else name


def wrong(stops, stations) -> list[str]:
    out = []
    names = [p[1] for p in stops]
    out += [f"{n}: 두 번 적혔습니다" for n in sorted({n for n in names if names.count(n) > 1})]
    for line, name, lat, lng, stage, basis in stops:
        if not (36.9 < lat < 37.5 and 126.6 < lng < 127.5):
            out.append(f"{name}: 좌표가 경기 남부 밖입니다 ({lat}, {lng})")
        if stage not in (planned.BUILDING, planned.ADDED) or basis not in ("지번", "도면", "조서", "지도"):
            out.append(f"{name}: 모르는 단계·근거입니다 ({stage}, {basis})")
        for s_name, s_lat, s_lng in stations:
            if bare(s_name) == bare(name) or haversine(lat, lng, s_lat, s_lng) < SAME_KM:
                out.append(f"{name}: 이미 있는 역({s_name})입니다 — 열었으면 목록에서 지웁니다")
    return out


def main() -> int:
    with SessionLocal() as db:
        stations = [tuple(r) for r in db.execute(
            select(Station.name, Station.lat, Station.lng).where(Station.lat.is_not(None)))]
        homes = [tuple(r) for r in db.execute(
            select(Complex.lat, Complex.lng).where(Complex.lat.is_not(None)))]
    found = wrong(planned.PLANNED, stations)
    for w in found:
        print("     ", w)
    first = planned.PLANNED[0]
    open_ = (first[0], "새역", *stations[0][1:], first[4], first[5])
    renamed = (first[0], stations[0][0], *first[2:])
    far = max((abs(planned.km_to_nearest(a, b) - min(haversine(a, b, p[2], p[3]) for p in planned.PLANNED))
               / max(planned.km_to_nearest(a, b), 0.1) for a, b in homes if planned.km_to_nearest(a, b) < 5), default=1)
    checks = [
        ("목록에 틀린 것이 없다", bool(stations) and not found),
        ("거리가 하버사인과 0.5% 안에서 같다(5km 안의 단지)", far < 0.005),
        ("모델 값을 거리로 되돌리면 같다", all(abs(planned.km_of(planned.nearness(k)) - k) < 1e-9 for k in (0.1, 1, 7, 30))),
        ("좌표가 없으면 거리도 없다", planned.km_to_nearest(None, 127.0) is None),
        ("확인한 날이 오늘보다 앞이다", date.fromisoformat(planned.CHECKED) <= date.today()),
        ("목록을 고치면 적합 캐시가 바뀐다", "planned.py" in inspect.getsource(model_view._code_fingerprint)),
        ("걸리나 — 이미 있는 역 자리", bool(wrong([open_], stations))),
        ("걸리나 — 이미 있는 역 이름", bool(wrong([renamed], stations))),
        ("걸리나 — 같은 이름 둘", bool(wrong([first, first], []))),
        ("걸리나 — 위도·경도를 바꿔 적음", bool(wrong([(*first[:2], first[3], first[2], *first[4:])], []))),
        ("안 걸리나 — 멀쩡한 한 줄", not wrong([first], stations)),
    ]
    for what, ok in checks:
        print(f"  {'[ok]' if ok else '[X] '} {what}")
    bad = sum(not ok for _, ok in checks)
    print("전부 통과" if not bad else f"실패 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
