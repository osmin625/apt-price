"""손으로 받은 국민연금 사업장 CSV → `data/manual/jobs_<연월>.csv` (500m 칸마다 일하는 사람 수).

사용법 (backend/ 에서):
    python -m scripts.build_jobs <받은.csv> data/manual/jobs_202611.csv

받는 곳: 공공데이터포털 15083277 '국민연금공단_국민연금 가입 사업장 내역'(매달, 로그인 없이 받는다, 115MB).
원본은 저장소에 넣지 않는다 — 사업장 이름이 있고 크다. 칸으로 모은 것만 남긴다.

- 주소가 **길 이름까지만** 있다(번지가 없다). 30명이 넘는 경기 사업장은 길의 좌표를, 나머지는 법정동의 좌표를 쓴다.
  길의 좌표가 동에서 6km 넘게 떨어지면 다른 곳의 같은 이름이라 보고 동의 좌표를 쓴다.
- **삼성전자는 뺀다.** 12만 명이 본사(매탄동) 한 줄에 있다. 어떻게 나눌지는 `cv_jobs.SITES` 가 정한다.
- w400·w500·w550 은 **회사 평균** 월급이 그만큼(만원) 넘는 곳의 사람 수다. 보험료를 9.5%(2026년 요율)로 나눠 얻고, 소득에
  상한(659만원)이 있어 그 위는 안 보인다.
"""

from __future__ import annotations

import csv
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.realestate.clients import kakao  # noqa: E402
from app.realestate.planned import KM_LAT, KM_LNG  # noqa: E402

CITIES = {"수원시", "성남시", "안양시", "광명시", "평택시", "안산시", "과천시", "오산시", "시흥시", "군포시", "의왕시", "하남시",
          "용인시", "이천시", "안성시", "화성시", "광주시"}
RATE, PAYS = 0.095, (400, 500, 550)
BIG = 30  # 이만큼부터 길의 좌표를 쓴다


def read(path: str):
    with open(path, encoding="cp949", errors="replace", newline="") as f:
        rows = csv.reader(f)
        head = next(rows)
        want = {1: "사업장명", 5: "사업장지번상세주소", 6: "사업장도로명상세주소", 9: "법정동주소광역시도코드", 18: "가입자수", 19: "당월고지금액"}
        if wrong := {i: head[i] for i, name in want.items() if head[i] != name}:
            raise SystemExit(f"열이 바뀌었습니다: {wrong}")
        for r in rows:
            at, n = r[5].split(), int(r[18] or 0)
            if r[3].strip() != "1" or not n or len(at) < 3 or not (r[9] == "11" or r[9] == "41" and at[1] in CITIES):
                continue
            if r[1] == "삼성전자(주)" and n > 50_000:
                print(f"삼성전자 {n:,}명은 뺐습니다 — cv_jobs.SAMSUNG 과 같은지 보세요")
                continue
            sgg = f"서울 {at[1]}" if r[9] == "11" else at[1] if at[1] == "화성시" or not at[2].endswith("구") else f"{at[1]} {at[2]}"
            yield sgg, " ".join(at), " ".join(r[6].split()) if r[9] == "41" and n >= BIG else "", n, int(r[19] or 0) / n / RATE / 1e4


def locate(names):
    def one(q):
        for i in range(4):
            try:
                return q, kakao.geocode(q)
            except Exception as e:  # noqa: BLE001 — 일시 오류는 쉬었다 다시
                last = e
                time.sleep(0.5 * (i + 1))
        raise SystemExit(f"좌표를 못 받았습니다: {type(last).__name__}")

    with ThreadPoolExecutor(4) as ex:
        return dict(ex.map(one, names))


def main(src: str, out: str) -> int:
    rows = list(read(src))
    if sum(r[3] for r in rows) < 4_000_000:
        raise SystemExit(f"사람 수가 너무 적습니다({sum(r[3] for r in rows):,}명) — 파일이 잘렸는지 보세요")
    where = locate(sorted({r[1] for r in rows} | {r[2] for r in rows if r[2]}))
    cell, lost = defaultdict(lambda: [0.0, 0.0, 0, 0, 0, 0]), 0
    for sgg, dong, road, n, pay in rows:
        home, at = where[dong], where.get(road)
        if at and home and ((at[0] - home[0]) * KM_LAT) ** 2 + ((at[1] - home[1]) * KM_LNG) ** 2 > 36:
            at = home
        at = at or home
        if not at:
            lost += n
            continue
        c = cell[sgg, round(at[0] / 0.0045), round(at[1] / 0.0056)]
        for i, v in enumerate((n * at[0], n * at[1], n, *(n * (pay >= p) for p in PAYS))):
            c[i] += v
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sgg", "lat", "lng", "workers", *(f"w{p}" for p in PAYS)])
        for (sgg, *_), (a, b, n, *high) in sorted(cell.items()):
            w.writerow([sgg, f"{a / n:.4f}", f"{b / n:.4f}", n, *high])
    print(f"{len(cell):,}칸 · {sum(c[2] for c in cell.values()):,}명 · 자리를 못 찾은 {lost:,}명")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]) if len(sys.argv) == 3 else print(__doc__) or 1)
