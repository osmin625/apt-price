"""집 구하기 탭(`frontend/src/realestate/guide/trees/*.json`) — 거래 유형마다의 결정 트리가 온전한지.

## 왜

월세·전세·매매 세 트리에 칸 백수십 개, 갈림 질문, 따져 볼 것, 서류, 바깥 자료를 손으로 적었다. 틀려도 화면은 멀쩡히 뜬다 —
단계 id 를 잘못 적은 칸은 어느 단계에도 안 그려지고 조용히 빠지고, 주체를 잘못 적은 칸은 어느 갈래에도 안 그려지고,
`when` 의 값을 잘못 적은 칸은 그 물음에 답하는 순간 영영 사라지고, 정적 사이트에 없는 탭으로 '이 앱에서' 를 걸면 누른
사람만 빈 화면을 본다. 그래서

1. **트리** — 셋(buy·jeonse·rent)이 다 있고, 단계가 5~8개이고 id 가 하나씩, 갈래가 만나는 날(`meet`)이 하나는 있다.
2. **칸** — 모르는 열쇠가 없다(오타 난 `whne` 은 조건 없는 칸이 되어 늘 보인다). id 가 세 트리를 통틀어 하나다(체크
   저장 열쇠이고 링크다). 단계·주체가 있는 것이고, 기관·은행 칸에는 어디인지(`by`)가 있다. 칸에 보이는 이름은 16자까지 —
   넘으면 좁은 칸에서 두세 줄로 꺾여 '한눈에' 가 깨진다. 한 단계·한 갈래에 여섯 칸까지 — 처음(2026-11)의 할 일 120줄이
   결정을 묻었다. 단계마다 내 칸이 하나는 있다.
3. **갈림** — 물음의 열쇠가 트리 안에서 하나이고 선택지가 2~6개. `when` 은 그 트리의 물음과 선택지만 가리키고, 물음이
   그 칸보다 뒤 단계에 있지 않다(답하기도 전에 가지가 먼저 나온다). `when` 이 있으면 꼬리표가 있다. 어느 칸도 가리키지
   않는 물음은 죽은 물음이다.
   갈림 질문은 제 물음에 매이지 않고, 다른 물음에 매이면(물음 안의 물음) 그 물음이 앞에 있다.
4. **패널** — 서류 칸(`doc`)이면 서류 목록이 있고, 이럴 땐 이렇게(3줄까지, 갈림 질문에는 2줄 이상), 따져 볼 것(6개까지), 서류, 바깥 자료(종류·제목·낸 곳·
   까닭·https·날짜 꼴), '이 앱에서' 가 정적 사이트에도 있는 탭인지, 블로그 글 주소.
5. **숫자를 적지 않았나** — '70%', '2억', '200만원', '30일 안에', '2년 안에', '14일까지' 꼴이 없다. 대출 한도·세율·신고 기한은 정책으로 바뀐다
   (catalog.js 머리 주석). 자료 제목은 원문 그대로라 보지 않는다. 생애최초 판정의 선은 `guide/firstHome.js` 한 곳에만
   둔다 — 거기에 조문·근거·확인한 날·적용 시작·기한이 있는지 본다. 공포 전 원문으로 맞춘 선이면 `[!]` 로 알린다 — 틀린
   것은 아니지만 공포된 글과 다시 대조해야 닫힌다.
6. **매매의 옛 id** — 결정 열다섯의 id 가 그대로 있다(나간 링크와 저장된 체크). 생애최초 판정이 매달리는 `cost` 칸,
   재건축·재개발·리모델링 칸이 그 매물 유형에 매여 있는지, 살 기간 물음(`stay`)의 선택지가 화면 코드가 읽는 셋인지.
7. **걸리는 것까지** — 틀린 트리를 넣으면 **그 까닭으로** 걸리고(건수가 아니라 문구로 본다 — 다른 까닭으로 걸린 것을
   통과로 세지 않게), 멀쩡한 트리는 안 걸린다.

읽는 쪽에 구멍이 없다 — JSON 을 그대로 읽는다. 2026-12-30 까지는 JS 객체를 정규식으로 읽었고 한 줄에 객체 둘, 큰따옴표,
줄바꿈한 `when` 을 조용히 건너뛰었다.

링크가 살아 있는지는 여기서 보지 않는다 — 바깥 사이트에 기대면 CI 가 남의 서버 사정으로 깨진다.
`scripts/probe_guide_links.py` 를 손으로 돌린다(docs/screens/design.md '집 구하기는 결정 트리다').
"""

from __future__ import annotations

NEEDS_DB = False

import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "frontend" / "src" / "realestate" / "guide"
TREES_DIR = GUIDE / "trees"
CATALOG = GUIDE / "catalog.js"
TABS = ROOT / "frontend" / "src" / "realestate" / "tabs.jsx"
FIRST_HOME = GUIDE / "firstHome.js"
BLOG = "https://osmin625.github.io/"
DEALS = ("buy", "jeonse", "rent")
WHO = ("me", "agent", "inst")
KINDS = ("official", "post", "video")
fails: list[str] = []

# 정책으로 바뀌는 숫자의 꼴 — 퍼센트·억·만 원·원·배, 그리고 기한의 일 수. '두세 곳' 같은 말과 '3~5개' 같은 셈은 안 걸린다.
NUMBER = re.compile(r"\d[\d,.]*\s*(%|퍼센트|억|만\s*원|천만|원|배|㎡|제곱미터)|\d+\s*(일|주|개월|달|년)\s*(안|이내|내|까지|전|이전|미만|이하)")
# 생애최초 파일에서만 더 넓게 — 거기서는 나이·해 수·날짜도 정책의 선이다. '1세대' 의 세는 아니다. 트리에 쓰면 '3~9년' 같은
# 선택지가 걸린다.
FH_NUMBER = re.compile(NUMBER.pattern + r"|\d+\s*(세(?!대)|년|개월)|\d{4}-\d{2}-\d{2}")

NODE_KEYS = {"id", "stage", "who", "by", "label", "one", "doc", "when", "tag", "ask", "guide", "checks", "docs", "links", "see", "post"}
LABEL_MAX, ONE_MAX, BY_MAX, TAG_MAX = 16, 110, 12, 14
OPT_LABEL_MAX, OPT_HINT_MAX, GUIDE_MAX = 10, 18, 40
LANE_MAX = 6  # 한 단계·한 갈래의 줄기 칸 수. 넘으면 읽지 않고 넘긴다. 가지에 매달린 칸은 안 센다 — 고르기 전에는 안 보인다.
BRANCH_MAX = 4  # 선택지 하나의 가지에 매달 칸 수. 고른 뒤에 펼쳐지는 것도 넘으면 안 읽는다.
# 매매의 옛 결정 id — PR #112~#116 에서 나간 링크(`#buy-guide/<id>`)와 저장된 체크가 이 이름이다.
BUY_KEPT = ("afford", "loan", "cost", "new-old", "rebuild", "redevelop", "remodel", "location", "unit", "when", "price",
            "precheck", "tenant", "closing", "move")
WAITING = ("rebuild", "redevelop", "remodel")


def first_home(src: str) -> tuple[list[str], list[str], str]:
    """생애최초 판정 파일에서 (틀린 것, 사람이 볼 것, 한 줄 요약).

    선을 한 곳에 두는 까닭은 화면이 '무슨 조문을, 무엇으로, 언제 확인했나' 를 같이 보이기 위해서다 — 그것들이 빠지면
    숫자만 남는다. `promulgated` 가 비어 있으면 국회를 통과했으나 공포 전인 글로 맞춘 것이다(2026-12-31 에 그랬다 —
    시행일 하루 전인데 관보에 없었다). 그 상태는 틀린 것이 아니라 열린 것이라 `[!]` 다. 번호만 채우고 근거는 개정안
    그대로 두면 `[X]` 다 — 알림만 끄고 공포된 글과는 대조하지 않은 꼴이다.

    줄 머리에서만 읽는다 — 옛 줄을 주석으로 남겨 두면 그 값을 읽을 뻔했다.
    """
    one = lambda k: (re.search(rf"^\s*{k}: '([^']*)'", src, re.M) or [None, None])[1]
    date = lambda k: (re.search(rf"^\s*{k}: '(\d{{4}}-\d{{2}}-\d{{2}})'", src, re.M) or [None, None])[1]
    law, basis, promulgated = one("law"), one("basis"), one("promulgated")
    checked, start, until = date("checked"), date("from"), date("until")
    out = [f"생애최초: {name} 이 없다" for name, v in
           (("조문(law)", law), ("근거(basis)", basis), ("확인한 날(checked)", checked),
            ("적용 시작(from)", start), ("기한(until)", until)) if not v]
    if promulgated is None:
        out.append("생애최초: 공포 번호 칸(promulgated)이 없다 — 공포 전이면 빈 글자로 둔다")
    if start and until and not start <= until:
        out.append(f"생애최초: 적용 시작 {start} 가 기한 {until} 보다 뒤다")
    if checked and until and not checked < until:
        out.append(f"생애최초: 확인한 날 {checked} 가 기한 {until} 뒤다")
    if promulgated and re.search("개정안|의안", basis or ""):
        out.append("생애최초: 공포 번호를 채웠는데 근거(basis)가 아직 개정안이다 — 공포된 글과 다시 대조하고 basis·checked 를 고친다")
    # 선은 FIRST_HOME 안에만. 화면 글자에 숫자를 박으면 법이 바뀔 때 거기만 남는다. `${FH.x}` 로 들어온 것만 뺀다 — `${…}` 를
    # 통째로 빼면 그 안의 조건식에 적은 글자까지 같이 빠진다.
    body = re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*|export const FIRST_HOME = \{.*?\n\}|\$\{FH\.[\w\[\]]+\}", "", src, flags=re.S)
    if m := FH_NUMBER.search(body):
        out.append(f"생애최초: 정책 숫자 '{m.group(0)}' 가 FIRST_HOME 밖 글자에 있다")
    notes = [] if promulgated or promulgated is None else [
        "생애최초 판정의 선이 공포 전 원문(국회 의결안)으로 맞춘 것이다 — 관보·법제처에서 법률 번호를 확인하고 조문을 다시 "
        "대조해 firstHome.js 의 promulgated·basis·checked 를 채운다(공포가 from 보다 늦었으면 from 도)"]
    return out, notes, f"{law} · {checked} 확인 · {start} ~ {until} 취득분 · {promulgated or '공포 전'}"


def check(ok: bool, what: str) -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {what}")
    if not ok:
        fails.append(what)


def load() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(TREES_DIR.glob("*.json"))}


def stay_bounds() -> dict[str, tuple[int, int]]:
    """GuideView 의 `STAY = { short: [1, 2], … }` — 살 기간 선택지를 해 수 범위로 옮기는 표."""
    src = (GUIDE.parent / "views" / "GuideView.jsx").read_text(encoding="utf-8")
    m = re.search(r"const STAY = \{([^}]*)\}", src)
    return {k: (int(a), int(b)) for k, a, b in re.findall(r"(\w+):\s*\[(\d+),\s*(\d+)\]", m.group(1))} if m else {}


def static_tabs(src: str) -> set[str]:
    """부동산 탭 가운데 `static: true` 인 것. 조건부(`static: STATIC_MAP`)는 정적 사이트에 없을 수 있어 넣지 않는다."""
    tab_src = src.split("export const TABS", 1)[1]
    return set(re.findall(r"\bid: '([a-z-]+)',[^}]*?\bstatic: true", tab_src, re.S))


def _text(x, n: int | None = None) -> bool:
    return isinstance(x, str) and bool(x.strip()) and (n is None or len(x) <= n)


def _when_problems(w: str, when, asks: dict[str, set], ask_stage: dict[str, int], at: int) -> list[str]:
    if not isinstance(when, dict) or not when:
        return [f"{w}: when 이 빈 것이거나 객체가 아니다"]
    out = []
    for k, vs in when.items():
        if k not in asks:
            out.append(f"{w}: when 열쇠 {k} 가 이 트리의 갈림 질문에 없다")
        elif not isinstance(vs, list) or not vs or set(vs) - asks[k]:
            out.append(f"{w}: when 값 {vs} 이 '{k}' 의 선택지에 없다")
        elif ask_stage[k] > at:
            out.append(f"{w}: 갈림 질문 '{k}' 가 이 칸보다 뒤 단계에 있다")
    return out


def problems(trees: dict[str, dict], tabs: set[str]) -> list[str]:
    out = [f"트리 {d} 가 없다" for d in DEALS if d not in trees]
    out += [f"모르는 트리 {d}" for d in trees if d not in DEALS]
    all_ids: list[str] = []
    for name, t in trees.items():
        if t.get("id") != name:
            out.append(f"{name}: id({t.get('id')})가 파일 이름과 다르다")
        for f in ("label", "me"):
            if not _text(t.get(f)):
                out.append(f"{name}: {f} 가 비었다")
        stages = t.get("stages") or []
        sids = [s.get("id") for s in stages]
        if not 5 <= len(stages) <= 8:
            out.append(f"{name}: 단계가 {len(stages)}개(5~8개)")
        out += [f"{name}: 단계 id 겹침 {i}" for i in sorted({i for i in sids if sids.count(i) > 1})]
        for s in stages:
            if s.get("meet") is not None and not _text(s["meet"]):
                out.append(f"{name}.{s.get('id')}: 만나는 날(meet)이 글자가 아니다")
        for f in ("label", "me"):
            if isinstance(t.get(f), str) and NUMBER.search(t[f]):
                out.append(f"{name}: {f} 에 정책 숫자")
        if not any(s.get("meet") for s in stages):
            out.append(f"{name}: 갈래가 만나는 날(meet)이 없다")
        for s in stages:
            for f in ("id", "label", "when"):
                if not _text(s.get(f)):
                    out.append(f"{name}.{s.get('id')}: 단계의 {f} 가 비었다")
            if set(s) - {"id", "label", "when", "meet"}:
                out.append(f"{name}.{s.get('id')}: 단계에 모르는 열쇠 {sorted(set(s) - {'id', 'label', 'when', 'meet'})}")
            for f in ("label", "when", "meet"):
                if isinstance(s.get(f), str) and NUMBER.search(s[f]):
                    out.append(f"{name}.{s.get('id')}: 단계 {f} 에 정책 숫자 '{NUMBER.search(s[f]).group(0)}'")
        nodes = t.get("nodes") or []
        if not 15 <= len(nodes) <= 80:
            out.append(f"{name}: 칸이 {len(nodes)}개(15~80개)")
        asks: dict[str, set] = {}
        ask_stage: dict[str, int] = {}
        for n in nodes:
            a = n.get("ask")
            if isinstance(a, dict) and isinstance(a.get("options"), list):
                k = a.get("key")
                if k in asks:
                    out.append(f"{name}.{n.get('id')}: 갈림 질문 열쇠 {k} 가 겹친다")
                asks[k] = {o.get("v") for o in a["options"] if isinstance(o, dict)}
                ask_stage[k] = sids.index(n["stage"]) if n.get("stage") in sids else 0
        order = {n["ask"].get("key"): i for i, n in enumerate(nodes) if isinstance(n.get("ask"), dict)}
        # 가지에 매달리는 칸 — 갈림 질문 바로 뒤에(같은 갈래·같은 단계) 오는, 그 물음의 선택지 하나에만 매인 칸. 화면이 그 가지에
        # 그리고, 고르기 전에는 안 그린다(catalog.hungOf 와 같은 규칙 — 한쪽만 고치면 화면이 그리는 칸과 여기서 세는 칸이 갈린다).
        # when 의 꼴이 틀린 칸은 여기서 넘기고 아래 _when_problems 가 알린다.
        hung: dict[str, tuple[str, str]] = {}
        for who in WHO:
            lane = [n for n in nodes if n.get("who") == who]
            for i, n in enumerate(lane):
                if not isinstance(n.get("ask"), dict):
                    continue
                key = n["ask"].get("key")
                for m in lane[i + 1:]:
                    wh = m.get("when")
                    if m.get("stage") != n.get("stage") or not isinstance(wh, dict) or list(wh) != [key] \
                            or not isinstance(wh[key], list) or len(wh[key]) != 1:
                        break
                    hung[m.get("id")] = (n.get("id"), str(wh[key][0]))
        # 여럿 고르는 물음에서 어느 칸의 when 도 가리키지 않는 선택지 — '안 써요' 처럼 '나머지가 아니다' 라는 답이다.
        pointed: dict[str, set] = {}
        for n in nodes:
            if isinstance(n.get("when"), dict):
                for k, vals in n["when"].items():
                    if isinstance(vals, list):
                        pointed.setdefault(k, set()).update(v for v in vals if isinstance(v, str))
        used: set[str] = set()
        for n in nodes:
            w = f"{name}.{n.get('id') or '?'}"
            all_ids.append(n.get("id"))
            if set(n) - NODE_KEYS:
                out.append(f"{w}: 모르는 열쇠 {sorted(set(n) - NODE_KEYS)}")
            if not re.fullmatch(r"[a-z][a-z0-9-]*", str(n.get("id") or "")):
                out.append(f"{w}: id 꼴이 다르다(소문자·숫자·하이픈)")
            if n.get("stage") not in sids:
                out.append(f"{w}: 단계 {n.get('stage')} 가 stages 에 없다")
            if n.get("who") not in WHO:
                out.append(f"{w}: 주체 {n.get('who')} 가 WHO 에 없다")
            if n.get("who") == "inst" and not _text(n.get("by"), BY_MAX):
                out.append(f"{w}: 기관·은행 칸인데 어디인지(by)가 없거나 {BY_MAX}자를 넘는다")
            if n.get("who") != "inst" and "by" in n:
                out.append(f"{w}: 기관·은행 칸이 아닌데 by 가 있다")
            if not _text(n.get("label"), LABEL_MAX):
                out.append(f"{w}: 이름(label)이 비었거나 {LABEL_MAX}자를 넘는다 ({len(str(n.get('label') or ''))}자)")
            if not _text(n.get("one"), ONE_MAX):
                out.append(f"{w}: 한 줄(one)이 비었거나 {ONE_MAX}자를 넘는다 ({len(str(n.get('one') or ''))}자)")
            if "doc" in n and n["doc"] is not True:
                out.append(f"{w}: doc 은 true 만 쓴다")
            if n.get("doc") is True and not n.get("docs"):
                out.append(f"{w}: 서류 칸(doc)인데 서류 목록(docs)이 비었다")
            at = sids.index(n["stage"]) if n.get("stage") in sids else 0
            if "when" in n:
                out += _when_problems(w, n["when"], asks, ask_stage, at)
                used |= set(n["when"]) if isinstance(n["when"], dict) else set()
                if not _text(n.get("tag"), TAG_MAX):
                    out.append(f"{w}: when 이 있는데 꼬리표(tag)가 없거나 {TAG_MAX}자를 넘는다")
            elif "tag" in n:
                out.append(f"{w}: when 이 없는데 꼬리표(tag)가 있다")
            a = n.get("ask")
            if a is not None:
                opts = a.get("options") if isinstance(a, dict) else None
                if n.get("who") != "me":
                    out.append(f"{w}: 갈림 질문은 내 갈래에만 둔다")
                # 제 답에 매이면 고르는 순간 물음이 사라져 답을 바꿀 길이 없다. 다른 물음에 매이는 것(물음 안의 물음)은 된다 —
                # 감춰진 물음의 답은 화면이 '해당 없음' 으로 본다(catalog.effective). 다만 그 물음이 nodes 에서 앞에 있어야 한다.
                if isinstance(n.get("when"), dict):
                    if a.get("key") in n["when"]:
                        out.append(f"{w}: 갈림 질문이 제 물음에 매였다")
                    for k in n["when"]:
                        if k in order and order[k] > order.get(a.get("key"), -1):
                            out.append(f"{w}: 물음 '{k}' 가 이 물음보다 뒤에 있다(앞 물음이 먼저 와야 한다)")
                if not isinstance(a, dict) or set(a) != {"key", "multi", "options"} or not isinstance(a.get("multi"), bool) \
                        or not isinstance(opts, list) or not 2 <= len(opts) <= 6:
                    out.append(f"{w}: 갈림 질문 꼴이 다르다(key·multi·options 2~6개)")
                else:
                    vs = [o.get("v") for o in opts]
                    if len(set(vs)) != len(vs) or not all(re.fullmatch(r"[a-z][a-z0-9-]*", str(v or "")) for v in vs):
                        out.append(f"{w}: 선택지 값이 겹치거나 꼴이 다르다")
                    for o in opts:
                        if set(o) - {"v", "label", "hint", "only"} or not _text(o.get("label"), OPT_LABEL_MAX) \
                                or ("hint" in o and not _text(o["hint"], OPT_HINT_MAX)):
                            out.append(f"{w}: 선택지 {o.get('v')} 의 이름({OPT_LABEL_MAX}자)·한 마디({OPT_HINT_MAX}자)가 비었거나 길다")
                    # '혼자만'(only) — 여럿 고르는 물음에서 다른 답과 함께 설 수 없는 선택지('안 써요'). 하나 고르는 물음에는
                    # 뜻이 없고, 둘 이상이면 서로를 지워 '함께 고른다' 가 안 된다.
                    lone = [o.get("v") for o in opts if "only" in o]
                    if lone and (not a["multi"] or len(lone) > 1 or any(o.get("only") is not True for o in opts if "only" in o)):
                        out.append(f"{w}: '혼자만'(only) 선택지는 여럿 고르는 물음에 하나만, true 로 둔다")
                    # 빠뜨리면 조용하다 — '안 써요' 와 '은행 대출' 이 함께 서고 은행 갈래가 남는다. 어느 칸도 가리키지 않는
                    # 선택지는 '나머지가 아니다' 라는 답이니 혼자만이어야 한다(따져 볼 것이 가리키는 것은 괜찮다).
                    if a["multi"]:
                        for o in opts:
                            if o.get("v") not in pointed.get(a.get("key"), set()) and o.get("only") is not True:
                                out.append(f"{w}: 여럿 고르는 물음의 선택지 {o.get('v')} 를 가리키는 칸이 없는데 '혼자만'(only)이 아니다")
            g = n.get("guide", [])
            if not isinstance(g, list) or len(g) > 3 or not all(
                    isinstance(r, list) and len(r) == 2 and _text(r[0], GUIDE_MAX) and _text(r[1], GUIDE_MAX) for r in g):
                out.append(f"{w}: 이럴 땐 이렇게(guide)는 [상황, 이렇게] 3줄까지, 각 {GUIDE_MAX}자까지")
            elif a is not None and len(g) < 2:
                out.append(f"{w}: 갈림 질문에 이럴 땐 이렇게(guide)가 2줄은 있어야 한다")
            cs = n.get("checks", [])
            if not isinstance(cs, list) or len(cs) > 6:
                out.append(f"{w}: 따져 볼 것이 {len(cs) if isinstance(cs, list) else '?'}개(6개까지)")
                cs = []
            for c in cs:
                if isinstance(c, dict):
                    if set(c) != {"t", "when"} or not _text(c.get("t")):
                        out.append(f"{w}: 따져 볼 것의 꼴이 다르다({{t, when}})")
                    else:
                        out += _when_problems(f"{w} 따져 볼 것", c["when"], asks, ask_stage, at)
                        used |= set(c["when"]) if isinstance(c["when"], dict) else set()
                elif not _text(c):
                    out.append(f"{w}: 따져 볼 것이 비었다")
            ds = n.get("docs", [])
            if not isinstance(ds, list) or len(ds) > 4 or not all(
                    isinstance(d, dict) and set(d) == {"name", "where"} and _text(d["name"]) and _text(d["where"]) for d in ds):
                out.append(f"{w}: 서류(docs)는 {{name, where}} 4개까지")
                ds = []
            ls = n.get("links", [])
            if not isinstance(ls, list) or len(ls) > 5:
                out.append(f"{w}: 바깥 자료가 {len(ls) if isinstance(ls, list) else '?'}개(5개까지)")
                ls = []
            for k, l in enumerate(ls):
                lw = f"{w}.links[{k}]"
                if set(l) - {"kind", "title", "by", "url", "why", "when"}:
                    out.append(f"{lw}: 모르는 열쇠")
                if l.get("kind") not in KINDS:
                    out.append(f"{lw}: 종류 {l.get('kind')} 가 KINDS 에 없다")
                for f in ("title", "by", "why"):
                    if not _text(l.get(f)):
                        out.append(f"{lw}: {f} 가 비었다")
                if not str(l.get("url") or "").startswith("https://"):
                    out.append(f"{lw}: 주소가 https 가 아니다 ({l.get('url')})")
                if "when" in l and not re.fullmatch(r"\d{4}-\d{2}", str(l["when"])):
                    out.append(f"{lw}: 날짜가 'YYYY-MM' 이 아니다 ({l['when']})")
            for s in n.get("see", []) if isinstance(n.get("see", []), list) else [{}]:
                href = str(s.get("href") or "") if isinstance(s, dict) else ""
                if not href.startswith("#") or href[1:].split("/")[0] not in tabs or not _text(s.get("label")):
                    out.append(f"{w}: 이 앱에서 {href or s} 가 정적 사이트에도 있는 부동산 탭이 아니다")
            if n.get("post") is not None and not str(n["post"]).startswith(BLOG):
                out.append(f"{w}: 블로그 글 주소가 {BLOG} 가 아니다 ({n['post']})")
            # 숫자 — 화면에 내 말로 나가는 글자 전부. 자료 제목은 원문 그대로라 뺀다.
            said = [n.get("label"), n.get("one"), n.get("tag"), n.get("by")]
            said += [x for r in g if isinstance(r, list) for x in r] if isinstance(g, list) else []
            said += [c["t"] if isinstance(c, dict) else c for c in cs]
            said += [x for d in ds for x in (d["name"], d["where"])] + [l.get("why") for l in ls]
            said += [s.get("label") for s in n.get("see", []) if isinstance(s, dict)] if isinstance(n.get("see", []), list) else []
            if isinstance(a, dict) and isinstance(a.get("options"), list):
                said += [x for o in a["options"] for x in (o.get("label"), o.get("hint"))]
            for x in said:
                if isinstance(x, str) and NUMBER.search(x):
                    out.append(f"{w}: 정책 숫자 '{NUMBER.search(x).group(0)}' — {x[:30]}")
        out += [f"{name}: 갈림 질문 '{k}' 를 가리키는 칸이 없다(죽은 물음)" for k in sorted(set(asks) - used)]
        for s in sids:
            if not any(n.get("stage") == s and n.get("who") == "me" for n in nodes):
                out.append(f"{name}.{s}: 내 칸이 없다")
            for who in WHO:
                k = sum(1 for n in nodes if n.get("stage") == s and n.get("who") == who and n.get("id") not in hung)
                if k > LANE_MAX:
                    out.append(f"{name}.{s} · {who}: 칸이 {k}개({LANE_MAX}개까지)")
        per: dict[tuple[str, str], int] = {}
        for at_ in hung.values():
            per[at_] = per.get(at_, 0) + 1
        out += [f"{name}.{i}: 선택지 {v} 의 가지에 칸이 {k}개({BRANCH_MAX}개까지)" for (i, v), k in per.items() if k > BRANCH_MAX]
        for who in WHO:
            if not any(n.get("who") == who for n in nodes):
                out.append(f"{name}: {who} 갈래가 비었다")
    out += [f"칸 id 겹침 {i}" for i in sorted({i for i in all_ids if i and all_ids.count(i) > 1})]
    # 화면의 treeOf 는 `#buy-guide/<id>` 의 id 를 거래 유형 이름과 칸 id 한 이름 공간에서 찾는다.
    out += [f"칸 id {i} 가 거래 유형 이름과 겹친다" for i in all_ids if i in DEALS]
    buy = {n.get("id"): n for n in trees.get("buy", {}).get("nodes", [])}
    out += [f"buy: 옛 결정 id {i} 가 없다(나간 링크·저장된 체크)" for i in BUY_KEPT if i not in buy]
    # 생애최초 판정(GuideView 의 STAY)이 기대는 것 — 살 기간 물음의 열쇠와 선택지, 조건 없이 늘 보이는 cost 칸.
    stay = next((n["ask"] for n in buy.values() if isinstance(n.get("ask"), dict) and n["ask"].get("key") == "stay"), None)
    if "buy" in trees and (not stay or {o.get("v") for o in stay.get("options", [])} != {"short", "mid", "long"}):
        out.append("buy: 살 기간 물음(stay)의 선택지가 short·mid·long 이 아니다(생애최초 판정이 읽는다)")
    # 선택지 이름이 해 수다('1~2년'). 화면의 STAY 가 같은 경계를 따로 들고 있어서, 한쪽만 고치면 '3~9년' 을 고른 사람에게
    # 추징 경고가 뜨거나 안 뜬다. 이름을 STAY 에서 다시 만들어 견준다 — 맨 위 범위만 위를 연다('10년 이상').
    if stay and (bounds := stay_bounds()):
        top = max(bounds, key=lambda k: bounds[k][0])
        for o in stay.get("options", []):
            if o.get("v") in bounds:
                a, b = bounds[o["v"]]
                want = f"{a}년 이상" if o["v"] == top else f"{a}~{b}년"
                if o.get("label") != want:
                    out.append(f"buy: 살 기간 선택지 {o['v']} 의 이름 '{o.get('label')}' 이 화면의 STAY({want})와 다르다")
    if "when" in buy.get("cost", {}):
        out.append("buy.cost: 생애최초 판정이 매달린 칸에 when 이 있다")
    for i in WAITING:
        if i in buy and (buy[i].get("when") or {}).get("oldkind") != [i]:
            out.append(f"buy.{i}: 매물 유형 {i} 에 매여 있지 않다")
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    trees = load()
    tabs = static_tabs(TABS.read_text(encoding="utf-8"))
    src = CATALOG.read_text(encoding="utf-8")

    print("1~6. 트리 · 칸 · 갈림 · 패널 · 숫자 · 옛 id")
    for name, t in trees.items():
        ns = t.get("nodes", [])
        print(f"      {name}: 단계 {len(t.get('stages', []))} · 칸 {len(ns)} — "
              + " · ".join(f"{w} {sum(n.get('who') == w for n in ns)}" for w in WHO)
              + f" · 갈림 {sum('ask' in n for n in ns)} · 서류 {sum(bool(n.get('doc')) for n in ns)}"
              + f" · 자료 {sum(len(n.get('links', [])) for n in ns)}")
    check({"buy-guide", "regime", "macro"} <= tabs and "map" not in tabs and "compare" not in tabs,
          f"정적 탭 읽기 — {sorted(tabs)}")
    check(set(re.findall(r"\{ id: '([a-z]+)'", src.split("export const WHO", 1)[1].split("]", 1)[0])) == set(WHO)
          and all(re.search(rf"\b{k}: '", src.split("export const KINDS", 1)[1].split("}", 1)[0]) for k in KINDS)
          and all(f"./trees/{d}.json" in src for d in DEALS),
          "catalog.js 의 갈래·자료 종류·트리 셋이 이 검사와 같다")
    p = problems(trees, tabs)
    check(not p, f"세 트리가 온전하다 ({len(p)}건) {p[:6]}")
    fh = FIRST_HOME.read_text(encoding="utf-8")
    fp, notes, said = first_home(fh)
    check(not fp, f"생애최초 판정에 조문·근거·확인한 날·적용 시작·기한 — {said} {fp[:3] if fp else ''}")

    print("7. 걸리는 것까지")
    if not all(d in trees for d in DEALS):
        check(False, "트리가 없어 깨뜨려 볼 수 없다")
        print(f"\nFAIL {len(fails)}")
        return 1

    def broken(why: str, mutate) -> None:
        bad = copy.deepcopy(trees)
        mutate(bad)
        got = [m for m in problems(bad, tabs) if m not in p]
        check(any(why in m for m in got), f"{why} — {got[:1]}")

    def node(t, pred=lambda n: "ask" not in n and "when" not in n):
        return next(n for n in t["nodes"] if pred(n))

    j = "jeonse"
    broken("단계 nope 가 stages 에 없다", lambda b: node(b[j]).update(stage="nope"))
    broken("주체 seller 가 WHO 에 없다", lambda b: node(b[j]).update(who="seller"))
    broken("어디인지(by)가 없", lambda b: node(b[j], lambda n: n["who"] == "inst").pop("by"))
    broken("이름(label)이 비었거나", lambda b: node(b[j]).update(label="가" * (LABEL_MAX + 1)))
    broken("모르는 열쇠 ['whne']", lambda b: node(b[j]).update(whne={"loan": ["bank"]}))
    broken("칸 id 겹침", lambda b: node(b[j]).update(id=b["rent"]["nodes"][0]["id"]))
    broken("when 열쇠 nope 가", lambda b: node(b[j], lambda n: "when" in n).update(when={"nope": ["x"]}))
    broken("의 선택지에 없다", lambda b: (lambda n: n.update(when={k: ["castle"] for k in n["when"]}))(node(b[j], lambda n: "when" in n)))
    broken("꼬리표(tag)가 없거나", lambda b: node(b[j], lambda n: "when" in n).pop("tag"))
    broken("갈림 질문 꼴이 다르다", lambda b: (lambda n: n["ask"].update(options=n["ask"]["options"][:1]))(node(b[j], lambda n: "ask" in n)))
    broken("죽은 물음", lambda b: node(b[j]).update(ask={"key": "ghost", "multi": False, "options": [{"v": "a", "label": "가"}, {"v": "b", "label": "나"}]},
                                              guide=[["가", "나"], ["다", "라"]]))
    broken("뒤 단계에 있다", lambda b: (lambda a: a.update(stage=b[j]["stages"][-1]["id"]))(node(b[j], lambda n: "ask" in n)))
    broken("정책 숫자 '70%'", lambda b: node(b[j]).update(one="보증금은 집값의 70% 까지가 안전해요"))
    broken("정책 숫자 '30일 안'", lambda b: node(b[j]).update(one="계약한 날부터 30일 안에 신고해요"))
    broken("주소가 https 가 아니다", lambda b: node(b[j]).update(links=[{"kind": "official", "title": "가", "by": "나", "why": "다", "url": "http://example.com"}]))
    broken("종류 podcast 가", lambda b: node(b[j]).update(links=[{"kind": "podcast", "title": "가", "by": "나", "why": "다", "url": "https://example.com"}]))
    broken("정적 사이트에도 있는 부동산 탭이 아니다", lambda b: node(b[j]).update(see=[{"href": "#map", "label": "지도"}]))
    broken("블로그 글 주소가", lambda b: node(b[j]).update(post="https://example.com/post"))
    broken("내 칸이 없다", lambda b: b[j].update(nodes=[n for n in b[j]["nodes"] if not (n["stage"] == b[j]["stages"][0]["id"] and n["who"] == "me")]))
    broken(f"칸이 {LANE_MAX + 1}개", lambda b: b[j]["nodes"].extend(
        dict(node(b[j]), id=f"x-{k}") for k in range(LANE_MAX + 1 - sum(
            1 for n in b[j]["nodes"] if n["stage"] == node(b[j])["stage"] and n["who"] == node(b[j])["who"]))))
    broken("옛 결정 id cost 가 없다", lambda b: b["buy"].update(nodes=[n for n in b["buy"]["nodes"] if n["id"] != "cost"]))
    broken("매물 유형 rebuild 에 매여 있지 않다", lambda b: node(b["buy"], lambda n: n["id"] == "rebuild").update(when={"oldkind": ["asis"]}))
    broken("앞 물음이 먼저 와야 한다", lambda b: b["buy"]["nodes"].insert(0, b["buy"]["nodes"].pop(
        next(i for i, n in enumerate(b["buy"]["nodes"]) if n["id"] == "b-old-kind"))))
    broken("트리 rent 가 없다", lambda b: b.pop("rent"))
    broken("갈림 질문이 제 물음에 매였다", lambda b: (lambda n: n.update(when={n["ask"]["key"]: [n["ask"]["options"][0]["v"]]}, tag="가"))(node(b[j], lambda n: "ask" in n)))
    broken("만나는 날(meet)이 글자가 아니다", lambda b: b[j]["stages"][0].update(meet=True))
    broken("거래 유형 이름과 겹친다", lambda b: node(b[j]).update(id="rent"))
    broken("서류 목록(docs)이 비었다", lambda b: (lambda n: (n.update(doc=True), n.pop("docs", None)))(node(b[j])))
    broken("'혼자만'(only) 선택지는", lambda b: next(n for n in b["buy"]["nodes"] if n.get("ask", {}).get("key") == "stay")["ask"]["options"][0].update(only=True))
    broken("'혼자만'(only) 선택지는", lambda b: [o.update(only=True) for o in next(n for n in b["buy"]["nodes"] if n.get("ask", {}).get("key") == "loan")["ask"]["options"][:2]])
    # 가지에 매달린 칸(hung)과 '혼자만'(only) — 월세 트리의 '계약을 갱신하나요?'(r-end) 뒤에 칸을 끼워 본다.
    def put(b, after: str, k: int, **over) -> None:
        ns = b["rent"]["nodes"]
        at_ = next(i for i, n in enumerate(ns) if n["id"] == after) + 1
        ns[at_:at_] = [{**copy.deepcopy(ns[at_]), "id": f"x-probe-{after}-{i}", **over} for i in range(k)]

    broken("의 가지에 칸이 5개", lambda b: put(b, "r-renew", 1))  # r-notice 를 하나 더 — 나갈 때 가지가 넷에서 다섯
    # 물음과 가지 칸 사이에 조건 없는 칸이 끼면 뒤의 칸은 매달리지 않는다(화면도 꼬리표 가지로 처음부터 그린다) — 줄기로 센다.
    broken("rent.end · me: 칸이", lambda b: [put(b, "r-end", 1), b["rent"]["nodes"][next(
        i for i, n in enumerate(b["rent"]["nodes"]) if n["id"] == "x-probe-r-end-0")].pop("when")])
    # 다음 단계의 칸은 물음 바로 뒤에 적혀 있어도 매달리지 않는다 — 화면의 갈래는 단계별이다.
    broken("rent.contract · me: 칸이", lambda b: put(b, "r-owner", LANE_MAX, stage="contract"))
    broken("를 가리키는 칸이 없는데 '혼자만'(only)이 아니다", lambda b: next(
        n for n in b["buy"]["nodes"] if n.get("ask", {}).get("key") == "loan")["ask"]["options"][-1].pop("only"))

    # 생애최초 판정 파일 — 공포 전 꼴과 공포 뒤 꼴을 지금 글에서 만들어, 어느 쪽이 실려 있든 같은 것을 깨뜨려 본다.
    def fh_with(src: str, **kv) -> str:
        for k, v in kv.items():
            src, n = re.subn(rf"^(\s*){k}: '[^']*'", lambda m: f"{m.group(1)}{k}: '{v}'", src, count=1, flags=re.M)
            assert n == 1, k
        return src

    def fh_broken(why: str, bad: str) -> None:
        got = first_home(bad)[0]
        check(any(why in m for m in got), f"{why} — {got[:1]}")

    before = fh_with(fh, promulgated="", basis="국회를 통과한 개정안 원문으로")
    after = fh_with(fh, promulgated="법률 제1호", basis="법제처 원문으로")
    for k, name in (("law", "조문(law)"), ("basis", "근거(basis)"), ("checked", "확인한 날(checked)"),
                    ("from", "적용 시작(from)"), ("until", "기한(until)")):
        fh_broken(f"{name} 이 없다", re.sub(rf"^\s*{k}: '[^']*',", "", after, count=1, flags=re.M))
    fh_broken("공포 번호 칸(promulgated)이 없다", re.sub(r"^\s*promulgated: '[^']*',", "", after, count=1, flags=re.M))
    fh_broken("적용 시작 2999-01-01 가 기한", fh_with(after, **{"from": "2999-01-01"}))
    fh_broken("확인한 날 2999-01-01 가 기한", fh_with(after, checked="2999-01-01"))
    fh_broken("근거(basis)가 아직 개정안이다", fh_with(before, promulgated="법률 제1호"))
    fh_broken("정책 숫자 '500만 원' 가 FIRST_HOME 밖", after + "\nexport const X = '취득세에서 500만 원까지 뺀다'\n")
    fh_broken("정책 숫자 '45세' 가 FIRST_HOME 밖", after + "\nexport const X = '45세 미만이면 더 뺀다'\n")
    fh_broken("정책 숫자 '700만 원' 가 FIRST_HOME 밖", after + "\nexport const X = `${FH.promulgated ? '700만 원까지' : '덜'} 뺀다`\n")
    check(not first_home(after + "\nexport const X = '1세대 1주택이면 덜 낸다'\n")[0], "'1세대' 는 나이로 읽지 않는다")
    old_line = re.sub(r"^(\s*)(from: '[^']*')", r"\1// from: '1999-01-01',\n\1\2", after, count=1, flags=re.M)
    check(first_home(old_line)[2] == first_home(after)[2], "주석으로 남긴 옛 줄의 값은 읽지 않는다")
    check(first_home(after)[:2] == ([], []) and first_home(before)[0] == [] and len(first_home(before)[1]) == 1,
          "공포 번호를 채우면 조용하고 비우면 알린다")
    broken("true 로 둔다", lambda b: next(
        n for n in b["rent"]["nodes"] if n.get("ask", {}).get("key") == "fund")["ask"]["options"][-1].update(only=False))
    broken("when 이 빈 것이거나 객체가 아니다", lambda b: next(n for n in b["rent"]["nodes"] if n["id"] == "r-renew").update(when=["end"]))
    broken("화면의 STAY(3~9년)와 다르다", lambda b: next(o for n in b["buy"]["nodes"] if n.get("ask", {}).get("key") == "stay"
                                                  for o in n["ask"]["options"] if o["v"] == "mid").update(label="3~5년"))
    broken("선택지가 short·mid·long 이 아니다", lambda b: next(n for n in b["buy"]["nodes"] if n.get("ask", {}).get("key") == "stay")["ask"]["options"][0].update(v="soon"))
    broken("정책 숫자 '2년 안'", lambda b: node(b[j]).update(one="2년 안에 팔면 다시 내요"))
    broken("정책 숫자 '14일까지'", lambda b: node(b[j]).update(one="이사한 날부터 14일까지 신고해요"))
    ok = copy.deepcopy(trees)
    node(ok[j]).update(one="두세 곳에서 견적을 받아요 — 3~5개 자료를 견줘요", post=BLOG + "posts/jeonse/")
    check(problems(ok, tabs) == p, "셈 숫자와 블로그 글 주소가 있는 멀쩡한 칸은 안 걸린다")
    # 가지에 넷까지는 된다 — 갱신 가지(r-renew 하나)에 셋을 더 매달아 넷. 전부 걸리게 해 놓고 통과했다고 하지 않게.
    ok = copy.deepcopy(trees)
    put(ok, "r-end", 3)
    check(problems(ok, tabs) == p, f"가지에 칸 {BRANCH_MAX}개까지는 안 걸린다")

    # 줄 머리의 `[!]` 는 검진(checkup)이 '사람이 볼 것' 으로 올린다 — 통과해도 묻히지 않게 맨 끝에 찍는다.
    for t in notes:
        print(f"[!] {t}")
    print(f"\n{'FAIL ' + str(len(fails)) if fails else '모두 통과'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
