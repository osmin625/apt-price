"""집 구하기 탭의 링크가 아직 살아 있는지 — 손으로 돌린다(docs/screens/design.md '집 구하기는 결정 트리다').

검진(`checkup`)에 넣지 않은 것은 바깥 사이트에 기대서다 — 남의 서버가 잠깐 느리면 검진이 깨진다. 몇 달에 한 번, 목록을
고친 뒤, 블로그 글 주소를 채운 뒤에 돌린다.

    backend/.venv/Scripts/python.exe -m scripts.probe_guide_links

찍는 것: 상태 코드·페이지 제목(영상은 [채널] 제목)·옮겨 간 주소. 읽는 법.

- **200** — 열린다. 제목이 그 자료인지 눈으로 본다. 영상은 oEmbed 로 채널 이름을 받는다 — 지워진 영상은 404 다(유튜브
  페이지 자체는 없는 영상에도 200 을 준다).
- **SSL** — 이 PC 의 파이썬이 인증서 사슬을 못 따라간다. 2026-12-02 에 국토교통부(molit.go.kr 의 rt·rtms·irts·정책정보)·
  기금e든든·부동산공시가격 알리미·R-ONE 이 그랬다가 같은 날 다시 돌리니 200 이었다 — 때에 따라 다르다. PowerShell
  (`Invoke-WebRequest`, 윈도 인증서 저장소)로는 모두 200 이었다. 확인을 우회하지 않는다 — 브라우저나 PowerShell 로 본다.
- **307·308** — 파이썬이 따라가지 않는 넘김(세움터, 국토교통부 정책정보). 브라우저로는 열린다.
- **404·연결 실패** — 고친다.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from scripts.verify_guide import load

# 브라우저인 척하지 않는다 — 막는 곳은 막힌 채로 찍는다.
UA = "apt-price-linkcheck/1.0"


def probe(url: str) -> tuple[str, str, str]:
    try:
        if "youtube.com/watch" in url:
            q = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe="")
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": UA}), timeout=20) as r:
                d = json.load(r)
                return "200", f"[{d.get('author_name')}] {d.get('title')}"[:90], url
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read(400_000)
            cs = r.headers.get_content_charset() or ("euc-kr" if b"euc-kr" in body[:3000].lower() else "utf-8")
            m = re.search(r"<title[^>]*>(.*?)</title>", body.decode(cs, "replace"), re.S | re.I)
            return str(r.status), (" ".join(m.group(1).split())[:80] if m else "-"), r.geturl()
    except Exception as e:  # noqa: BLE001 — 무엇이든 찍고 넘어간다
        if "CERTIFICATE_VERIFY_FAILED" in str(e) or "SSL" in str(e):
            return "SSL", "파이썬이 인증서를 못 따라감 — 브라우저·PowerShell 로 본다", ""
        return str(getattr(e, "code", "ERR")), str(e)[:80], ""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    nodes = [n for t in load().values() for n in t["nodes"]]
    rows = [(n["id"], n["post"]) for n in nodes if n.get("post")]
    rows += [(n["id"], l["url"]) for n in nodes for l in n.get("links", [])]
    urls = sorted({u for _, u in rows})
    with ThreadPoolExecutor(12) as ex:
        got = dict(zip(urls, ex.map(probe, urls)))
    bad = 0
    for i, u in rows:
        st, title, final = got[u]
        moved = f"  → {final}" if final and final.rstrip("/") != u.rstrip("/") else ""
        print(f"{st:>4}  {i:10s} {u[:60]:60s} {title}{moved}")
        bad += st not in ("200", "SSL", "307", "308")
    print(f"\n블로그 글 {sum(1 for n in nodes if n.get('post'))}편 · 자료 {sum(len(n.get('links', [])) for n in nodes)}개 · 열림·SSL·넘김 밖 {bad}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
