"""보고서 탭의 링크가 아직 살아 있는지 — 손으로 돌린다(docs/stock/reports.md '링크 확인').

검진(`checkup`)에 넣지 않은 것은 바깥 사이트에 기대서다 — 남의 서버가 잠깐 느리면 검진이 깨진다. 몇 달에 한 번,
그리고 목록을 고친 뒤에 돌린다.

    backend/.venv/Scripts/python.exe -m scripts.probe_report_links

찍는 것: 상태 코드·페이지 제목·옮겨 간 주소. 읽는 법은 셋이다.

- **200** — 열린다. 제목이 그 보고서인지 눈으로 본다(옮겨 가면서 엉뚱한 페이지로 가는 수가 있다 — KPMG 세계 전망
  주소는 2026-11 에 웹캐스트 안내로 옮겨 가 있었다).
- **403** — 스크립트 요청을 막는 사이트(OECD·CBO·S&P·IEA, 클라우드플레어 확인 화면). IMF·AAII 처럼 한 번은 200, 연달아
  부르면 403 인 곳도 있다. 사람이 브라우저로 열면 열린다. 확인을 우회하지 않는다 — 검색 색인에 그 주소가 있는지로 본다.
- **SSL** — 이 PC 의 파이썬이 인증서 사슬을 못 따라간다(ECB). 브라우저로는 열린다.
- **404·연결 실패** — 고친다.

판 하나를 건 링크(`link: '2026년 판'`)는 따로 모아 찍는다 — 새 판이 나왔으면 주소를 바꾼다.
"""

from __future__ import annotations

import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from scripts.verify_reports import CATALOG, parse

# 브라우저인 척하지 않는다(backend/app/stock/CLAUDE.md '출처는 공식') — 막는 곳은 막힌 채로 찍는다.
UA = "apt-price-linkcheck/1.0"


def probe(url: str) -> tuple[str, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/pdf,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read(300_000)
            if "pdf" in r.headers.get("Content-Type", ""):
                return str(r.status), "PDF", r.geturl()
            cs = r.headers.get_content_charset() or ("euc-kr" if b"euc-kr" in body[:3000].lower() else "utf-8")
            m = re.search(r"<title[^>]*>(.*?)</title>", body.decode(cs, "replace"), re.S | re.I)
            return str(r.status), (" ".join(m.group(1).split())[:80] if m else "-"), r.geturl()
    except Exception as e:  # noqa: BLE001 — 무엇이든 찍고 넘어간다
        if "CERTIFICATE_VERIFY_FAILED" in str(e):
            return "SSL", "파이썬 인증서 묶음이 중간 인증서를 못 따라감 — 브라우저로 본다", ""
        return str(getattr(e, "code", "ERR")), str(e)[:80], ""


def probe_twice(url: str) -> tuple[str, str, str]:
    """연결 실패·5xx 는 한 번 더 — 2026-11-29 에 브리지워터가 한 번은 이름 풀이 실패, 다음은 200 이었다."""
    got = probe(url)
    return probe(url) if got[0] == "ERR" or got[0].startswith("5") else got


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    items = parse(CATALOG.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(lambda x: probe_twice(x["url"]), items))
    bad = 0
    for x, (st, title, final) in zip(items, res):
        moved = f"  → {final}" if final and final.rstrip("/") != x["url"].rstrip("/") else ""
        print(f"{st:>4}  {x['id']:16s} {title}{moved}")
        bad += st not in ("200", "403", "SSL")
    editions = [(x["id"], x["link"]) for x in items if re.search(r"\d{4}년 판", x.get("link", ""))]
    print("\n판 하나를 건 링크 — 새 판이 나왔나 본다:")
    for i, link in editions:
        print(f"  {i:16s} {link}")
    print(f"\n열림·막힘 밖 {bad}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
