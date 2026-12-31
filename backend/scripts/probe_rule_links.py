"""대출·세금 규칙표의 원문 링크(`policy_rules.SOURCES`)가 아직 그 문서를 여는지 — 손으로 돌린다.

    python -m scripts.probe_rule_links

검진에 넣지 않은 까닭과 상태 코드를 읽는 법은 `scripts/probe_guide_links.py` 머리와 같다. 거기와 다른 것은 셋이다.

- **제목을 우리 표의 제목과 나란히 찍는다.** 법제처·정책브리핑은 없는 글에도 200 을 준다 — 코드가 아니라 제목을 본다.
- **첨부 파일(별표·PDF)은 본문을 받지 않는다.** 열리는지와 파일 종류만 본다.
- 주소에 한글이 있으면(`/법령/…`) 바꿔 적어 부른다.
"""

from __future__ import annotations

import html
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app.realestate.services.policy_rules import PENDING, SOURCES, Source


def probe(link: str) -> tuple[str, str]:
    url = urllib.parse.quote(link, safe=":/?&=%#,()~+;@!$*'")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "linkcheck/1.0", "Accept": "text/html,*/*"})
        with urllib.request.urlopen(req, timeout=25) as r:
            kind = r.headers.get_content_type()
            if "html" not in kind:
                return str(r.status), f"({kind})"
            text = r.read(400_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception as e:  # noqa: BLE001 — 무엇이든 찍고 넘어간다
        if "SSL" in str(e) or "CERTIFICATE" in str(e):
            return "SSL", "파이썬이 인증서를 못 따라감 — 브라우저로 본다"
        return str(getattr(e, "code", "ERR")), str(e)[:80]
    # 정책브리핑의 <title> 은 사이트 이름뿐이라 og:title 을 먼저 본다
    for pattern in (r'property="og:title"\s+content="([^"]+)"', r"<title[^>]*>(.*?)</title>"):
        m = re.search(pattern, text, re.S | re.I)
        if m and m.group(1).strip():
            return "200", " ".join(html.unescape(m.group(1)).split())[:70]
    return "200", "-"


def main() -> int:
    with ThreadPoolExecutor(6) as ex:
        got = dict(zip([*SOURCES, *PENDING], ex.map(probe, [x.url for x in (*SOURCES.values(), *PENDING)])))
    bad = 0
    for key, s in SOURCES.items():
        status, title = got[key]
        bad += status not in ("200", "SSL", "307", "308")
        print(f"{status:>4}  {key:14} {s.org} · {s.title}\n{'':21}{title}")
    for p in PENDING:
        status, title = got[p]
        bad += status not in ("200", "SSL", "307", "308")
        print(f"{status:>4}  확인할 것      {p.what[:60]}\n{'':21}{title}")
    print(f"\n출처 {len(SOURCES)}개·확인할 것 {len(PENDING)}개 · 안 열림 {bad}개")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
