"""공개 사이트가 묵었는지 **배포하는 컴퓨터 밖에서** 본다.

사용법:
    python -m scripts.probe_site

GitHub Actions 가 하루 두 번 부른다(`.github/workflows/site.yml`). 실패하면 GitHub 이 메일로
알린다. 손으로 돌려도 된다 — 읽기만 한다.

## 왜 따로 있나

배포는 노트북의 작업 스케줄러가 한다. 성공을 적는 것도, 밀렸다고 적는 것도 그 노트북의
로그다. 그래서 다음 셋은 로그를 직접 열기 전에는 아무도 모른다.

- **푸시는 됐는데 공개되지 않았다.** 2026-11-16 06:33 로그는 '배포 완료' 인데 GitHub Pages
  배포가 실패해, 다음 날 06:33 까지 전날 것이 떠 있었다. `sync_static.ps1` 은 푸시까지만 안다.
- **미룸이 길어졌다.** 본 체크아웃이 `main` 이 아니면 배포를 미룬다. 실패가 아니라 종료 코드도
  0 이다. 2026-12-30 14:13 부터 이튿날 12:38 까지 22시간 밀렸다.
- **예약 작업이 시작하지 않았다.** 컴퓨터가 자거나, 켜져 있어도 **배터리면** 그렇다(두 작업 다
  전원이 꽂혀 있어야 시작한다). 로그조차 안 남는다. 2026-12-07 ~ 12 에 108시간 비었다 — 대부분은
  절전이었지만, 깨어 있던 세 시간 남짓도 배터리라 안 돌았다.

검진(`checkup`)에 넣지 않은 것은 네트워크에 기대서다(다른 `probe_*` 와 같다). 게다가 검진은
사람이 부를 때만 돌고, 컴퓨터가 꺼져 있으면 못 돈다.

표준 라이브러리만 쓴다 — Actions 에서 아무것도 설치하지 않고 돈다. 그래서 거기서는 `-m` 이 아니라
**파일로** 부른다(`python scripts/probe_site.py`). `-m` 이면 `scripts/__init__.py` 의 라이브러리
검사가 먼저 걸린다. `verify_guard` 가 site.yml 에 적힌 그대로 라이브러리 없이 불러 본다.
"""

from __future__ import annotations

import datetime as dt
import http.client
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
META_URL = "https://osmin625.github.io/apt-price/snapshot/meta.json"
UA = "apt-price-sitecheck/1.0"

# 스냅샷이 이보다 묵으면 알린다. 매일 06:30 에 새로 올리고, 빠진 날은 `deploy_on_push.ps1` 이
# 26시간 만에 메운다. 거기에 내보내기·재시도 몫을 더한 값이다.
SNAPSHOT_HOURS = 30
# main 에 들어간 것이 이만큼 지나도 안 나갔으면 알린다. 감시는 전원이 꽂혀 있을 때 10분마다 돌고,
# 실패하면 한 시간 쉰다. 저녁 확인(21:17) 뒤에 머지하고 밤새 꺼 둔 것까지는 봐준다. 그보다 일찍
# 머지하고 나가기 전에 끄거나 전원을 뽑으면 아침에 울린다 — 정말로 안 나갔으니 맞는 알림이다.
WAITING_HOURS = 12
# 받다가 겪을 수 있는 것 전부. URLError·TimeoutError 는 OSError 의 하위다. urllib 은 **응답을
# 읽다가** 난 오류는 URLError 로 감싸지 않아서, 처음에 그 둘만 잡았더니 서버가 연결을 닫거나
# (RemoteDisconnected) 본문이 중간에 끊기면(IncompleteRead) 다시 해 보지도 않고 죽었다.
FETCH_ERRORS = (OSError, http.client.HTTPException, ValueError)


def hours(d: dt.timedelta) -> float:
    return d.total_seconds() / 3600


def judge(meta: dict, waiting: list[dt.datetime] | None, now: dt.datetime) -> list[str]:
    """문제를 문장으로. 비었으면 멀쩡하다.

    `waiting` 은 공개된 소스 뒤로 main 에 쌓인 것들의 시각이다. None 이면 공개된 소스가 main 에
    없다는 뜻이다 — 만들다 만 브랜치가 올라간 적이 있다(2026-10-12, docs/engineering/deploy.md).
    """
    out = []
    try:
        made = dt.datetime.fromisoformat(meta["generated_at"])
        age = hours(now - made)
    except (KeyError, TypeError, ValueError):
        out.append("meta.json 의 generated_at 을 읽을 수 없습니다")
    else:
        if age > SNAPSHOT_HOURS:
            out.append(f"스냅샷이 {age:.0f}시간 전 것입니다 (한계 {SNAPSHOT_HOURS}시간)")
    if waiting is None:
        out.append(f"공개된 소스 {meta.get('git_head')!r} 가 main 에 없습니다")
    elif waiting:
        late = hours(now - min(waiting))
        if late > WAITING_HOURS:
            out.append(f"main 의 {len(waiting)}건이 안 나갔습니다 — 가장 오래된 것이 "
                       f"{late:.0f}시간 전에 들어갔습니다 (한계 {WAITING_HOURS}시간)")
    return out


def fetch_meta(tries: int = 3, pause: int = 20) -> dict:
    """한 번 끊긴 것으로 알리지 않는다. 끝내 못 받으면 그것이 문제이므로 그대로 던진다."""
    req = urllib.request.Request(META_URL, headers={"User-Agent": UA})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except FETCH_ERRORS:
            if i == tries - 1:
                raise
            time.sleep(pause)
    raise AssertionError("여기에 오지 않는다")


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")


def waiting_since(head: object, ref: str = "origin/main") -> list[dt.datetime] | None:
    """`head` 뒤로 main 에 들어간 것들의 시각(머지 단위). main 에 없는 소스면 None.

    git 이 main 자체를 못 읽으면 던진다 — '소스가 main 에 없다' 로 읽히면 엉뚱한 것을 고친다.
    """
    if git("rev-parse", "--verify", "--quiet", ref).returncode != 0:
        raise RuntimeError(f"{ref} 를 읽을 수 없습니다 — 이력을 다 받았는지 보세요")
    # 바깥에서 받은 값을 git 인자로 쓴다. 해시가 아니면 넘기지 않는다.
    if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{7,40}", head):
        return None
    if git("merge-base", "--is-ancestor", head, ref).returncode != 0:
        return None
    log = git("log", "--first-parent", "--format=%cI", f"{head}..{ref}")
    if log.returncode != 0:
        raise RuntimeError(f"git log 실패: {log.stderr.strip()[:200]}")
    return [dt.datetime.fromisoformat(t) for t in log.stdout.split()]


def main() -> int:
    try:
        meta = fetch_meta()
    except FETCH_ERRORS as exc:
        print(f"[X] 공개 사이트에서 meta.json 을 받지 못했습니다 — {type(exc).__name__}: {exc}")
        return 1
    waiting = waiting_since(meta.get("git_head"))
    print(f"공개된 스냅샷 {meta.get('generated_at')} · 소스 {meta.get('git_head')} · "
          f"그 뒤 main 에 들어간 것 {'?' if waiting is None else len(waiting)}건")
    bad = judge(meta, waiting, dt.datetime.now(dt.timezone.utc))
    for b in bad:
        print(f"[X] {b}")
    if bad:
        print("\n볼 곳: 노트북의 deploy_on_push.log('미룸' 의 까닭) · sync_static.log · "
              "GitHub Actions 의 pages 배포.\n두 로그에 그 시각의 줄이 아예 없으면 노트북이 "
              "배터리였거나 자고 있던 것입니다")
        return 1
    print("\n공개 사이트는 묵지 않았습니다")
    return 0


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    sys.exit(main())
