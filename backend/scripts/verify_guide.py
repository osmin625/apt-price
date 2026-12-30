"""집 구하기 탭(`frontend/src/realestate/guide/catalog.js`) — 단계·결정·확인 질문·챙길 것·링크 목록이 온전한지.

## 왜

결정 열다섯 개와 확인 질문 일흔 개 남짓, 챙길 것 예순 개 남짓, 바깥 자료 쉰 개 남짓을 손으로 적었다. 틀려도 화면은 멀쩡히
뜬다 — 단계 id 를 잘못 적은 결정·챙길 것은 어느 단계에도 안 그려지고 조용히 빠지고, 주체를 잘못 적은 챙길 것은 어느
갈래에도 안 그려지고, 매물 유형을 잘못 적은 질문은 '내 상황' 에 답하는 순간 영영
사라지고, 정적 사이트에 없는 탭으로 '이 앱에서' 를 걸면 누른 사람만 빈 화면을 본다. 그래서

1. **목록** — 결정 id 가 하나씩이고 단계가 STAGES 가운데 하나, 제목·한 줄이 있다. 블로그 글(`post`)은 비었거나 블로그
   주소다. 글이 없는 결정은 임시 자료가 3~5개이고, 자료마다 종류(KINDS)·제목·낸 곳·고른 까닭·https 주소가 있다. 날짜는
   'YYYY-MM'.
   확인 질문(`checks`)은 3~6개이고, 질문·결정의 `when` 은 '내 상황' 의 열쇠(결정은 type, 질문은 type·horizon)만 쓰며
   매물 유형 값은 TYPES 가운데 하나다. 재건축·재개발·리모델링 결정은 그 유형에 매여 있다.
2. **이 앱에서** — `see` 가 가리키는 탭이 부동산 탭에 있고 `static: true` 다(정적 사이트에도 있는 탭).
3. **숫자를 적지 않았나** — 한 줄·확인 질문·고른 까닭에 '70%', '2억', '200만원' 꼴이 없다. 대출 한도·세율·감면액은 정책으로 바뀐다
   (catalog.js 머리 주석). 자료 제목은 원문 그대로라 보지 않는다. 생애최초 판정의 선은 `guide/firstHome.js` 한 곳에만
   둔다 — 거기에 조문·확인한 날·기한이 있는지 본다.
4. **챙길 것** — id 가 하나씩이고 결정 id 와도 안 겹친다(체크를 같은 열쇠에 저장한다). 단계는 STAGES, 주체는 WHO 가운데
   하나다. 기관·은행의 것은 어디인지(`by`)가 있다. 단계마다 내가 챙길 것이 하나는 있고, 한 단계·한 주체에 여섯 줄을 넘지
   않는다 — 넘으면 옛 할 일 120줄로 돌아가는 중이다. 정책 숫자가 없다. `when` 은 결정과 같은 규칙이다.
5. **걸리는 것까지** — 묶음·종류·주소·이어 보기·숫자·질문 수·매물 유형을 틀린 목록을 넣으면 실제로 걸리고, 멀쩡한 목록은
   안 걸린다.

링크가 살아 있는지는 여기서 보지 않는다 — 바깥 사이트에 기대면 CI 가 남의 서버 사정으로 깨진다.
`scripts/probe_guide_links.py` 를 손으로 돌린다(docs/screens/design.md '집 구하기는 타임라인이다').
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
FIRST_HOME = ROOT / "frontend" / "src" / "realestate" / "guide" / "firstHome.js"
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


def _when(text: str) -> dict:
    """`when: { type: ['new'], horizon: { lo: … } }` → {'type': ['new'], 'horizon': True}. 열쇠와 매물 유형 값만 본다."""
    m = re.search(r"when: \{(.*)\}", text)
    if not m:
        return {}
    out = {}
    for key, rest in re.findall(r"(\w+): (\[[^\]]*\]|\{)", m.group(1)):
        if key in ("lo", "hi", "lt", "lte", "gt", "gte"):
            continue
        out[key] = re.findall(r"'([a-z-]+)'", rest) if rest.startswith("[") else True
    return out


def _checks(head: str) -> list[dict]:
    """확인 질문 — 한 줄에 하나. 문자열이거나 `{ t: '…', when: {…} }`."""
    m = re.search(r"checks: \[\n(.*?)\n    \],", head, re.S)
    out = []
    for line in (m.group(1).splitlines() if m else []):
        line = line.strip()
        t = re.match(r"(?:\{ t: )?'((?:[^'\\]|\\.)*)'", line)
        if t:
            out.append({"t": t.group(1), "when": _when(line)})
    return out


def parse_tasks(src: str) -> tuple[list[str], list[dict]]:
    """(주체 id, 챙길 것들) — 챙길 것은 한 줄에 하나다. 주석 줄은 건너뛴다."""
    who = re.findall(r"\{ id: '([a-z-]+)', label:", re.search(r"export const WHO = \[(.*?)\n\]", src, re.S).group(1))
    body = re.search(r"export const TASKS = \[(.*?)\n\]", src, re.S).group(1)
    out = []
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        t = {f: _str(line, f) for f in ("id", "stage", "who", "t", "by")}
        t["doc"] = bool(re.search(r"\bdoc: true\b", line))
        t["when"] = _when(line)
        out.append(t)
    return who, out


def parse(src: str) -> tuple[list[str], list[str], list[dict]]:
    """(단계 id, 종류 id, 결정들) — node 없이(CI 백엔드 칸)도 돌게 소스에서 읽는다. 결정은 `  {` 로 시작해 `  },` 로 끝난다."""
    groups = re.findall(r"\{ id: '([a-z-]+)', label:", re.search(r"export const STAGES = \[(.*?)\n\]", src, re.S).group(1))
    kinds = re.findall(r"(\w+): '", re.search(r"export const KINDS = \{(.*?)\}", src, re.S).group(1))
    body = re.search(r"export const DECISIONS = \[(.*?)\n\]", src, re.S).group(1)
    out = []
    for block in re.findall(r"\n  \{\n(.*?)\n  \},", body, re.S):
        head, _, links = block.partition("links: [")
        d = {f: _str(head, f) for f in ("id", "stage", "title", "one")}
        post = re.search(r"\bpost: (null|'[^']*')", head)
        d["post"] = None if not post or post.group(1) == "null" else post.group(1).strip("'")
        see = re.search(r"see: \[(.*?)\]", head, re.S)
        d["see"] = re.findall(r"href: '#([a-z-]+)", see.group(1)) if see else []
        d["checks"] = _checks(head)
        top = re.sub(r"checks: \[\n.*?\n    \],", "", head, flags=re.S)
        d["when"] = _when(next((ln for ln in top.splitlines() if ln.strip().startswith("when:")), ""))
        d["links"] = [{f: _str(lb, f) for f in ("kind", "title", "by", "url", "why", "when")}
                      for lb in re.findall(r"\{\n\s+kind: (.*?)\n\s+\}", links, re.S)
                      for lb in ["kind: " + lb]]
        out.append(d)
    return groups, kinds, out


def types(src: str) -> list[str]:
    """'내 상황' 의 매물 유형 값."""
    return re.findall(r"\{ v: '([a-z-]+)', label:", re.search(r"export const TYPES = \[(.*?)\n\]", src, re.S).group(1))


def static_tabs(src: str) -> set[str]:
    """부동산 탭 가운데 `static: true` 인 것. 조건부(`static: STATIC_MAP`)는 정적 사이트에 없을 수 있어 넣지 않는다."""
    tab_src = src.split("export const TABS", 1)[1]
    return set(re.findall(r"\bid: '([a-z-]+)',[^}]*?\bstatic: true", tab_src, re.S))


WAITING = {"rebuild": "rebuild", "redevelop": "redevelop", "remodel": "remodel"}


def problems(decisions: list[dict], groups: list[str], kinds: list[str], tabs: set[str], type_vs: list[str]) -> list[str]:
    out = []
    ids = [d.get("id") for d in decisions]
    out += [f"id 겹침 {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for d in decisions:
        i = d.get("id") or "?"
        if d.get("stage") not in groups:
            out.append(f"{i}: 단계 {d.get('stage')} 가 STAGES 에 없다")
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
        if not 3 <= len(d.get("checks", [])) <= 6:
            out.append(f"{i}: 확인 질문이 {len(d.get('checks', []))}개(3~6개)")
        if set(d.get("when", {})) - {"type"}:
            out.append(f"{i}: 결정의 when 열쇠 {sorted(d['when'])} — type 만 쓴다")
        if i in WAITING and d.get("when", {}).get("type") != [WAITING[i]]:
            out.append(f"{i}: 결정이 매물 유형 {WAITING[i]} 에 매여 있지 않다")
        # 결정의 다른 열쇠는 바로 위에서 한 번만 센다 — 여기서는 매물 유형 값만.
        own = {k: v for k, v in d.get("when", {}).items() if k == "type"}
        for c in [own] + [c["when"] for c in d.get("checks", [])]:
            for k, v in c.items():
                if k not in ("type", "horizon"):
                    out.append(f"{i}: when 열쇠 {k} 가 '내 상황' 에 없다")
                elif k == "type" and (not v or set(v) - set(type_vs)):
                    out.append(f"{i}: 매물 유형 {v} 이 TYPES 에 없다")
        for c in d.get("checks", []):
            if NUMBER.search(c["t"]):
                out.append(f"{i}: 확인 질문에 정책 숫자 '{NUMBER.search(c['t']).group(0)}'")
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


LANE_MAX = 6  # 한 단계·한 주체의 줄 수. 넘으면 읽지 않고 넘긴다 — 처음의 할 일 120줄이 그랬다.


def task_problems(tasks: list[dict], stages: list[str], who: list[str], decision_ids: list[str], type_vs: list[str]) -> list[str]:
    out = []
    ids = [t.get("id") for t in tasks]
    out += [f"챙길 것 id 겹침 {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    out += [f"챙길 것 id {i} 가 결정 id 와 겹친다" for i in sorted(set(ids) & set(decision_ids))]
    for t in tasks:
        i = t.get("id") or "?"
        if t.get("stage") not in stages:
            out.append(f"{i}: 단계 {t.get('stage')} 가 STAGES 에 없다")
        if t.get("who") not in who:
            out.append(f"{i}: 주체 {t.get('who')} 가 WHO 에 없다")
        if not t.get("t"):
            out.append(f"{i}: 한 줄이 비었다")
        elif NUMBER.search(t["t"]):
            out.append(f"{i}: 챙길 것에 정책 숫자 '{NUMBER.search(t['t']).group(0)}'")
        if t.get("who") == "inst" and not t.get("by"):
            out.append(f"{i}: 기관·은행의 것인데 어디인지(by)가 없다")
        for k, v in t.get("when", {}).items():
            if k not in ("type", "horizon"):
                out.append(f"{i}: when 열쇠 {k} 가 '내 상황' 에 없다")
            elif k == "type" and (not v or set(v) - set(type_vs)):
                out.append(f"{i}: 매물 유형 {v} 이 TYPES 에 없다")
    for s in stages:
        if not any(t.get("stage") == s and t.get("who") == "me" for t in tasks):
            out.append(f"단계 {s}: 내가 챙길 것이 없다")
        for w in who:
            n = sum(1 for t in tasks if t.get("stage") == s and t.get("who") == w)
            if n > LANE_MAX:
                out.append(f"단계 {s} · {w}: 챙길 것이 {n}줄({LANE_MAX}줄까지)")
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    src = CATALOG.read_text(encoding="utf-8")
    groups, kinds, decisions = parse(src)
    type_vs = types(src)
    tabs = static_tabs(TABS.read_text(encoding="utf-8"))
    n_links = sum(len(d["links"]) for d in decisions)
    n_checks = sum(len(d["checks"]) for d in decisions)

    print("1·2·3. 목록 · 이 앱에서 · 숫자")
    check(len(decisions) >= 10 and len(groups) >= 5, f"결정 {len(decisions)}개 · 단계 {groups} · 질문 {n_checks}개 · 자료 {n_links}개")
    check(n_checks >= 3 * len(decisions) and any(c["when"] for d in decisions for c in d["checks"]),
          f"확인 질문을 읽었다 — 조건 붙은 것 {sum(1 for d in decisions for c in d['checks'] if c['when'])}개")
    check({"new", "old", "rebuild", "redevelop", "remodel"} <= set(type_vs), f"매물 유형 {type_vs}")
    check(set(kinds) == {"official", "post", "video"}, f"종류 {kinds}")
    check({"buy-guide", "regime", "macro"} <= tabs and "map" not in tabs and "compare" not in tabs,
          f"정적 탭 읽기 — {sorted(tabs)}")
    check(all(d["links"] or d["post"] for d in decisions), "결정마다 글이나 자료가 있다")
    p = problems(decisions, groups, kinds, tabs, type_vs)
    check(not p, f"필드가 온전하다 {p[:5]}")
    fh = FIRST_HOME.read_text(encoding="utf-8")
    law = re.search(r"law: '([^']+)'", fh)
    dates = {k: re.search(rf"{k}: '(\d{{4}}-\d{{2}}-\d{{2}})'", fh) for k in ("checked", "until")}
    check(bool(law and all(dates.values())) and dates["checked"].group(1) < dates["until"].group(1),
          f"생애최초 판정에 조문·확인한 날·기한 — {law and law.group(1)} · "
          f"{dates['checked'] and dates['checked'].group(1)} 확인 · {dates['until'] and dates['until'].group(1)} 까지")

    print("4. 챙길 것")
    who, tasks = parse_tasks(src)
    n_lines = sum(1 for ln in re.search(r"export const TASKS = \[(.*?)\n\]", src, re.S).group(1).splitlines()
                  if ln.strip().startswith("{"))
    check(set(who) == {"me", "agent", "inst"}, f"주체 {who}")
    check(len(tasks) == n_lines and len(tasks) >= 3 * len(groups) and all(t["id"] and t["t"] for t in tasks),
          f"챙길 것 {len(tasks)}줄을 다 읽었다 — 서류 {sum(t['doc'] for t in tasks)} · "
          + " · ".join(f"{w} {sum(t['who'] == w for t in tasks)}" for w in who))
    check(all(any(t["who"] == w for t in tasks) for w in who) and any(t["doc"] for t in tasks) and any(t["when"] for t in tasks),
          "주체 셋에 다 있고, 서류와 '내 상황' 에 매인 것이 있다")
    d_ids = [d["id"] for d in decisions]
    tp = task_problems(tasks, groups, who, d_ids, type_vs)
    check(not tp, f"챙길 것이 온전하다 {tp[:5]}")

    print("5. 걸리는 것까지")
    tbad = copy.deepcopy(tasks)
    me = [k for k, t in enumerate(tbad) if t["who"] == "me"]
    inst = [k for k, t in enumerate(tbad) if t["who"] == "inst"]
    tbad[me[0]]["id"] = tbad[me[1]]["id"]            # id 겹침
    tbad[me[2]]["id"] = d_ids[0]                      # 결정 id 와 겹침
    tbad[me[3]]["who"] = "seller"                     # 없는 주체
    tbad[me[4]]["t"] = "계약금 10% 를 보낸다"           # 정책 숫자
    tbad[inst[0]]["by"] = None                        # 어디인지 없음
    tbad[inst[1]]["when"] = {"type": ["castle"]}      # 없는 매물 유형
    tbad[inst[2]]["stage"] = "nope"                   # 없는 단계
    got = len(task_problems(tbad, groups, who, d_ids, type_vs)) - len(tp)
    check(got == 7, f"일곱 군데를 틀린 챙길 것에 {got}건이 더 걸린다")
    last = groups[-1]
    lost = [t for t in tasks if not (t["stage"] == last and t["who"] == "me")]
    check(len(task_problems(lost, groups, who, d_ids, type_vs)) - len(tp) == 1, "한 단계에서 내가 챙길 것을 다 빼면 걸린다")
    fat = tasks + [dict(tasks[me[0]], id=f"x-{k}") for k in range(LANE_MAX)]
    check(len(task_problems(fat, groups, who, d_ids, type_vs)) - len(tp) == 1, f"한 갈래가 {LANE_MAX}줄을 넘으면 걸린다")
    fine = copy.deepcopy(tasks)
    fine[me[0]]["t"] = "두세 곳에서 견적을 받는다"
    check(len(task_problems(fine, groups, who, d_ids, type_vs)) == len(tp), "셈 숫자가 없는 멀쩡한 줄은 안 걸린다")

    bad = copy.deepcopy(decisions)
    bad[0]["stage"] = "nope"
    bad[1]["links"][0]["url"] = "http://example.com"
    bad[2]["links"][0]["kind"] = "podcast"
    bad[3]["see"] = ["map"]
    bad[4]["one"] = "LTV 70% 까지 빌린다"
    bad[5]["links"][0]["why"] = "감면 한도 200만원"
    bad[6]["links"] = bad[6]["links"][:2]
    bad[7]["post"] = "https://example.com/post"
    bad[8]["checks"] = bad[8]["checks"][:2]
    bad[9]["checks"][0]["t"] = "LTV 70% 까지 빌렸나"
    bad[10]["checks"][0]["when"] = {"type": ["castle"]}
    bad[11]["when"] = {"loan": ["bank"]}
    reb = next(k for k, d in enumerate(bad) if d["id"] == "rebuild")
    bad[reb]["when"] = {}
    got = len(problems(bad, groups, kinds, tabs, type_vs)) - len(p)
    check(got == 13, f"열세 군데를 틀린 목록에 {got}건이 더 걸린다")
    ok = copy.deepcopy(decisions)
    ok[0]["post"], ok[0]["links"] = BLOG + "posts/afford/", []
    ok[1]["one"] = "3~5개 자료를 견준다"
    ok[2]["checks"][0]["t"] = "두세 곳 견적을 받았나 — 3~5개 자료"
    check(len(problems(ok, groups, kinds, tabs, type_vs)) == len(p), "블로그 글이 생겨 자료가 없는 결정, 셈 숫자는 안 걸린다")

    print(f"\n{'FAIL ' + str(len(fails)) if fails else '모두 통과'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
