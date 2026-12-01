"""집 구하기 탭(`frontend/src/realestate/guide/catalog.js`) — 결정·링크 목록이 온전한지.

## 왜

결정 열네 개와 바깥 자료 쉰 개 남짓을 손으로 적었다. 틀려도 화면은 멀쩡히 뜬다 — 묶음 id 를 잘못 적은 결정은 어느
묶음에도 안 그려지고 조용히 빠지고, 정적 사이트에 없는 탭으로 '이 앱에서' 를 걸면 누른 사람만 빈 화면을 본다. 그래서

1. **목록** — 결정 id 가 하나씩이고 묶음이 GROUPS 가운데 하나, 제목·한 줄이 있다. 블로그 글(`post`)은 비었거나 블로그
   주소다. 글이 없는 결정은 임시 자료가 3~5개이고, 자료마다 종류(KINDS)·제목·낸 곳·고른 까닭·https 주소가 있다. 날짜는
   'YYYY-MM'.
2. **이 앱에서** — `see` 가 가리키는 탭이 부동산 탭에 있고 `static: true` 다(정적 사이트에도 있는 탭).
3. **숫자를 적지 않았나** — 한 줄·고른 까닭에 '70%', '2억', '200만원' 꼴이 없다. 대출 한도·세율·감면액은 정책으로 바뀐다
   (catalog.js 머리 주석). 자료 제목은 원문 그대로라 보지 않는다.
4. **걸리는 것까지** — 묶음·종류·주소·이어 보기·숫자를 틀린 목록을 넣으면 실제로 걸리고, 멀쩡한 목록은 안 걸린다.

링크가 살아 있는지는 여기서 보지 않는다 — 바깥 사이트에 기대면 CI 가 남의 서버 사정으로 깨진다.
`scripts/probe_guide_links.py` 를 손으로 돌린다(docs/screens/design.md '집 구하기는 링크 목록이다').
"""

from __future__ import annotations

NEEDS_DB = False

import copy
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "frontend" / "src" / "realestate" / "guide" / "catalog.js"
TABS = ROOT / "frontend" / "src" / "realestate" / "tabs.jsx"
BLOG = "https://osmin625.github.io/"
fails: list[str] = []

# 정책으로 바뀌는 숫자의 꼴 — 퍼센트·억·만 원·원·배. '3~5개' 같은 셈은 걸리지 않는다.
NUMBER = re.compile(r"\d[\d,.]*\s*(%|퍼센트|억|만\s*원|천만|원|배)")


def check(ok: bool, what: str) -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {what}")
    if not ok:
        fails.append(what)


def _str(block: str, f: str) -> str | None:
    m = re.search(rf"\b{f}: '((?:[^'\\]|\\.)*)'", block)
    return m.group(1) if m else None


def parse(src: str) -> tuple[list[str], list[str], list[dict]]:
    """(묶음 id, 종류 id, 결정들) — node 없이(CI 백엔드 칸)도 돌게 소스에서 읽는다. 결정은 `  {` 로 시작해 `  },` 로 끝난다."""
    groups = re.findall(r"\{ id: '([a-z-]+)', label:", re.search(r"export const GROUPS = \[(.*?)\n\]", src, re.S).group(1))
    kinds = re.findall(r"(\w+): '", re.search(r"export const KINDS = \{(.*?)\}", src, re.S).group(1))
    body = re.search(r"export const DECISIONS = \[(.*?)\n\]", src, re.S).group(1)
    out = []
    for block in re.findall(r"\n  \{\n(.*?)\n  \},", body, re.S):
        head, _, links = block.partition("links: [")
        d = {f: _str(head, f) for f in ("id", "group", "title", "one")}
        post = re.search(r"\bpost: (null|'[^']*')", head)
        d["post"] = None if not post or post.group(1) == "null" else post.group(1).strip("'")
        see = re.search(r"see: \[(.*?)\]", head, re.S)
        d["see"] = re.findall(r"href: '#([a-z-]+)", see.group(1)) if see else []
        d["links"] = [{f: _str(lb, f) for f in ("kind", "title", "by", "url", "why", "when")}
                      for lb in re.findall(r"\{\n\s+kind: (.*?)\n\s+\}", links, re.S)
                      for lb in ["kind: " + lb]]
        out.append(d)
    return groups, kinds, out


def static_tabs(src: str) -> set[str]:
    """부동산 탭 가운데 `static: true` 인 것. 조건부(`static: STATIC_MAP`)는 정적 사이트에 없을 수 있어 넣지 않는다."""
    tab_src = src.split("export const TABS", 1)[1]
    return set(re.findall(r"\bid: '([a-z-]+)',[^}]*?\bstatic: true", tab_src, re.S))


def problems(decisions: list[dict], groups: list[str], kinds: list[str], tabs: set[str]) -> list[str]:
    out = []
    ids = [d.get("id") for d in decisions]
    out += [f"id 겹침 {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for d in decisions:
        i = d.get("id") or "?"
        if d.get("group") not in groups:
            out.append(f"{i}: 묶음 {d.get('group')} 이 GROUPS 에 없다")
        for f in ("title", "one"):
            if not d.get(f):
                out.append(f"{i}: {f} 가 비었다")
        if d.get("post") and not d["post"].startswith(BLOG):
            out.append(f"{i}: 블로그 글 주소가 {BLOG} 가 아니다 ({d['post']})")
        if not d.get("post") and not 3 <= len(d["links"]) <= 5:
            out.append(f"{i}: 글이 없는데 임시 자료가 {len(d['links'])}개(3~5개)")
        for s in d["see"]:
            if s not in tabs:
                out.append(f"{i}: 이 앱에서 #{s} 가 정적 사이트에도 있는 부동산 탭이 아니다")
        if d.get("one") and NUMBER.search(d["one"]):
            out.append(f"{i}: 한 줄에 정책 숫자 '{NUMBER.search(d['one']).group(0)}'")
        for k, l in enumerate(d["links"]):
            w = f"{i}.links[{k}]"
            if l.get("kind") not in kinds:
                out.append(f"{w}: 종류 {l.get('kind')} 가 KINDS 에 없다")
            for f in ("title", "by", "why"):
                if not l.get(f):
                    out.append(f"{w}: {f} 가 비었다")
            if not str(l.get("url") or "").startswith("https://"):
                out.append(f"{w}: 주소가 https 가 아니다 ({l.get('url')})")
            if l.get("when") and not re.fullmatch(r"\d{4}-\d{2}", l["when"]):
                out.append(f"{w}: 날짜가 'YYYY-MM' 이 아니다 ({l['when']})")
            if l.get("why") and NUMBER.search(l["why"]):
                out.append(f"{w}: 고른 까닭에 정책 숫자 '{NUMBER.search(l['why']).group(0)}'")
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    groups, kinds, decisions = parse(CATALOG.read_text(encoding="utf-8"))
    tabs = static_tabs(TABS.read_text(encoding="utf-8"))
    n_links = sum(len(d["links"]) for d in decisions)

    print("1·2·3. 목록 · 이 앱에서 · 숫자")
    check(len(decisions) >= 10 and len(groups) == 4, f"결정 {len(decisions)}개 · 묶음 {groups} · 자료 {n_links}개")
    check(set(kinds) == {"official", "post", "video"}, f"종류 {kinds}")
    check({"buy-guide", "regime", "macro"} <= tabs and "map" not in tabs and "compare" not in tabs,
          f"정적 탭 읽기 — {sorted(tabs)}")
    check(all(d["links"] or d["post"] for d in decisions), "결정마다 글이나 자료가 있다")
    p = problems(decisions, groups, kinds, tabs)
    check(not p, f"필드가 온전하다 {p[:5]}")

    print("4. 걸리는 것까지")
    bad = copy.deepcopy(decisions)
    bad[0]["group"] = "nope"
    bad[1]["links"][0]["url"] = "http://example.com"
    bad[2]["links"][0]["kind"] = "podcast"
    bad[3]["see"] = ["map"]
    bad[4]["one"] = "LTV 70% 까지 빌린다"
    bad[5]["links"][0]["why"] = "감면 한도 200만원"
    bad[6]["links"] = bad[6]["links"][:2]
    bad[7]["post"] = "https://example.com/post"
    got = len(problems(bad, groups, kinds, tabs)) - len(p)
    check(got == 8, f"여덟 군데를 틀린 목록에 {got}건이 더 걸린다")
    ok = copy.deepcopy(decisions)
    ok[0]["post"], ok[0]["links"] = BLOG + "posts/afford/", []
    ok[1]["one"] = "3~5개 자료를 견준다"
    check(len(problems(ok, groups, kinds, tabs)) == len(p), "블로그 글이 생겨 자료가 없는 결정, 셈 숫자는 안 걸린다")

    print(f"\n{'FAIL ' + str(len(fails)) if fails else '모두 통과'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
