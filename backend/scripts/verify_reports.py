"""보고서 탭(`frontend/src/stock/reports/catalog.js`) — 목록이 온전한지.

## 왜

보고서 쉰 개 남짓을 손으로 적었다. 틀려도 화면은 멀쩡히 뜬다 — 묶음 id 를 잘못 적은 보고서는 어느 카드에도 안
그려지고 조용히 빠지며, 한국 보고서를 미국 것보다 앞에 적어도 아무것도 멈추지 않는다. 그래서

1. **목록** — id 가 하나씩이고, 묶음·지역·종류가 정한 것 가운데 하나이고, 단발은 날짜('YYYY-MM' 또는 'YYYY')가,
   모두 한 줄·읽는 법·https 주소가 있다. 다른 탭으로 잇는 `see` 는 주식 탭에 실제로 있는 id 다.
2. **미국이 먼저** — 묶음 안에서 지역이 미국 → 세계 → 유럽 → 일본 → 한국 순이다(backend/app/stock/CLAUDE.md).
3. **찾기** — '미란보고서'(붙여 씀)가 미란 보고서를, 'kpmg' 가 KPMG 셋을 찾는다. node 가 있어야 돈다.
4. **걸리는 것까지** — 묶음을 틀리게·순서를 뒤집은·주소를 http 로 바꾼 목록을 넣으면 1·2 가 실제로 걸린다.

링크가 살아 있는지는 여기서 보지 않는다 — 바깥 사이트에 기대면 CI 가 남의 서버 사정으로 깨진다.
`scripts/probe_report_links.py` 를 손으로 돌린다(docs/stock/reports.md '링크 확인').
"""

from __future__ import annotations

NEEDS_DB = False

import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "frontend" / "src" / "stock" / "reports" / "catalog.js"
TABS = ROOT / "frontend" / "src" / "stock" / "tabs.jsx"
fails: list[str] = []

FIELDS = ("id", "group", "region", "name", "en", "by", "kind", "when", "one", "url", "link")


def check(ok: bool, what: str) -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {what}")
    if not ok:
        fails.append(what)


def ids_of(src: str, const: str) -> list[str]:
    """`export const GROUPS = [ { id: 'x', ... }, ... ]` 의 id 들."""
    m = re.search(rf"export const {const} = \[(.*?)\n\]", src, re.S)
    return re.findall(r"\{ id: '([a-z]+)'", m.group(1)) if m else []


def parse(src: str) -> list[dict]:
    """ITEMS 를 소스에서 읽는다 — node 없이(CI 백엔드 칸)도 돌게. 항목은 `  {` 로 시작해 `  },` 로 끝난다."""
    body = re.search(r"export const ITEMS = \[(.*?)\n\]", src, re.S).group(1)
    items = []
    for block in re.findall(r"\n  \{\n(.*?)\n  \},", body, re.S):
        d = {}
        for f in FIELDS:
            m = re.search(rf"\b{f}: '((?:[^'\\]|\\.)*)'", block)
            if m:
                d[f] = m.group(1)
        d["read"] = len(re.findall(r"^      '", block, re.M)) + len(re.findall(r"read: \['", block))
        see = re.search(r"see: \{ href: '#([a-z-]+)'", block)
        d["see"] = see.group(1) if see else None
        items.append(d)
    return items


def problems(items: list[dict], groups: list[str], regions: list[str], tabs: set[str]) -> list[str]:
    out = []
    ids = [x.get("id") for x in items]
    out += [f"id 겹침 {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for x in items:
        i = x.get("id", "?")
        if x.get("group") not in groups:
            out.append(f"{i}: 묶음 {x.get('group')} 이 GROUPS 에 없다")
        if x.get("region") not in regions:
            out.append(f"{i}: 지역 {x.get('region')} 이 REGIONS 에 없다")
        if x.get("kind") not in ("regular", "once"):
            out.append(f"{i}: 종류 {x.get('kind')}")
        if x.get("kind") == "once" and not re.fullmatch(r"\d{4}(-\d{2})?", x.get("when", "")):
            out.append(f"{i}: 단발인데 날짜가 'YYYY-MM' 이 아니다 ({x.get('when')})")
        for f in ("name", "en", "by", "when", "one"):
            if not x.get(f):
                out.append(f"{i}: {f} 가 비었다")
        if not x.get("read"):
            out.append(f"{i}: 읽는 법이 없다")
        if not str(x.get("url", "")).startswith("https://"):
            out.append(f"{i}: 주소가 https 가 아니다 ({x.get('url')})")
        if x.get("see") and x["see"] not in tabs:
            out.append(f"{i}: 이어 보기 #{x['see']} 가 주식 탭에 없다")
    return out


def order_problems(items: list[dict], groups: list[str], regions: list[str]) -> list[str]:
    """묶음 안에서 지역 순서가 거꾸로 간 곳. 묶음끼리 섞여 적혀도(한 묶음이 두 덩이로) 잡는다."""
    out, seen_groups, last = [], [], None
    rank = {r: k for k, r in enumerate(regions)}
    for x in items:
        g = x.get("group")
        if g != last and g in seen_groups:
            out.append(f"{x.get('id')}: 묶음 {g} 가 두 덩이로 나뉘어 적혔다")
        if g != last:
            seen_groups.append(g)
            prev = -1
        r = rank.get(x.get("region"), -1)
        if r < prev:
            out.append(f"{x.get('id')}: {g} 안에서 {x.get('region')} 이 앞 보고서의 지역보다 뒤에 와야 한다")
        prev, last = max(prev, r), g
    return out


def search_checks() -> None:
    node = shutil.which("node")
    if not node:
        print("3. node 가 없어 건너뜀(CI 백엔드 칸)")
        return
    code = (f"const C = await import({json.dumps(CATALOG.as_uri())});"
            "console.log(JSON.stringify({miran: C.search('미란보고서').map(x => x.id),"
            " kpmg: C.search('kpmg').map(x => x.id), none: C.search('없는보고서이름').length,"
            " all: C.search('').length, n: C.ITEMS.length}))")
    out = subprocess.run([node, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60, encoding="utf-8")
    if out.returncode:
        check(False, f"node 실행 실패: {out.stderr.strip()[:300]}")
        return
    d = json.loads(out.stdout)
    print("3. 찾기")
    check(d["miran"] == ["miran"], f"'미란보고서' → {d['miran']}")
    check(len(d["kpmg"]) == 3, f"'kpmg' → {d['kpmg']} (미국·세계·삼정)")
    check(d["none"] == 0 and d["all"] == d["n"], "없는 이름은 0개, 빈 칸은 전부")


def main() -> int:
    src = CATALOG.read_text(encoding="utf-8")
    groups, regions = ids_of(src, "GROUPS"), ids_of(src, "REGIONS")
    # 탭 목록 뒤의 `id:` 만 센다. 예전에는 `id: '…', label:` 으로 붙여 찾았는데, 묶음(`group`)이 둘 사이에
    # 들어오자(2026-12-01) 탭이 하나도 안 잡혀 '이어 보기' 검사가 멀쩡한 목록에서 실패했다.
    tab_src = TABS.read_text(encoding="utf-8").split("export const TABS", 1)[1]
    tabs = set(re.findall(r"\bid: '([a-z-]+)',", tab_src))
    items = parse(src)

    print("1. 목록")
    check(len(items) >= 40 and len(groups) >= 5, f"보고서 {len(items)}개 · 묶음 {len(groups)}개 · 지역 {regions}")
    check(regions[:1] == ["us"], "지역 목록이 미국으로 시작한다")
    check("reports" in tabs, "주식 탭에 reports 가 있다")
    p = problems(items, groups, regions, tabs)
    check(not p, f"필드가 온전하다 {p[:5]}")
    once = [x["id"] for x in items if x.get("kind") == "once"]
    check("miran" in once, f"미란 보고서가 단발로 들어 있다 (단발 {len(once)}개)")

    print("2. 미국이 먼저")
    o = order_problems(items, groups, regions)
    check(not o, f"묶음 안 지역 순서 {o[:3]}")

    search_checks()

    print("4. 걸리는 것까지")
    bad = copy.deepcopy(items)
    bad[0]["group"] = "nope"
    bad[1]["url"] = "http://example.com"
    bad[2]["see"] = "no-such-tab"
    got = len(problems(bad, groups, regions, tabs)) - len(p)
    check(got == 3, f"묶음·주소·이어 보기를 틀린 목록에 {got}건이 더 걸린다")
    flip = copy.deepcopy(items)
    k = next(i for i, x in enumerate(flip) if x["region"] == "kr")
    flip.insert(next(i for i, x in enumerate(flip) if x["group"] == flip[k]["group"]), flip.pop(k))
    check(bool(order_problems(flip, groups, regions)), "한국 보고서를 묶음 맨 앞으로 옮기면 2 가 걸린다")
    split = copy.deepcopy(items)
    split.append(copy.deepcopy(split[0]) | {"id": "dup-tail"})
    check(bool(order_problems(split, groups, regions)), "한 묶음이 두 덩이로 나뉘면 2 가 걸린다")

    print(f"\n{'FAIL ' + str(len(fails)) if fails else '모두 통과'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
