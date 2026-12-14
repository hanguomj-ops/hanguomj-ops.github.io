"""유튜브에서 공개로 바뀐 영상을 홈페이지에 바로 보이게 한다 (2026-12-14, 1시간마다 · GitHub Actions).

data/site.json 과 data/chapters/<회차>.json 에서 '공개 예정'(open: false)인 본편 · 쇼츠만 골라
YouTube oEmbed 로 공개 여부를 묻고(공개 · 일부 공개만 200), 공개됐으면 open 을 true 로 바꾼다.
수업 노트 · 프린트물 · 복습 게임을 새로 여는 일(회차 자료 새로 만들기)은 하지 않는다 — 그건 컴퓨터에서 npm run data · build 후 배포.
"""
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "data/site.json"
CHAP = ROOT / "data/chapters"
cache = {}


def is_public(vid: str) -> bool:
    if vid not in cache:
        url = f"https://www.youtube.com/oembed?url=https://youtu.be/{vid}&format=json"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "haobang-site-check"}), timeout=20) as r:
                cache[vid] = r.status == 200
        except urllib.error.HTTPError:
            cache[vid] = False
        except Exception:
            cache[vid] = None  # 네트워크 문제: 바꾸지 않는다
    return cache[vid] is True


def vid_of(url: str):
    m = re.search(r"(?:youtu\.be/|shorts/|v=)([\w-]{11})", url or "")
    return m.group(1) if m else None


def dump(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


changed = []
site = json.loads(SITE.read_text(encoding="utf-8"))
site_dirty = False
for ep in site.get("episodes", []):
    v = vid_of(ep.get("videoUrl", ""))
    if ep.get("video") and v and ep.get("videoOpen") is False and is_public(v):
        ep["videoOpen"] = True; site_dirty = True; changed.append(f"{ep['id']} 본편 {v}")
    for s in ep.get("videoShorts") or []:
        if s.get("open") is False and s.get("id") and is_public(s["id"]):
            s["open"] = True; site_dirty = True; changed.append(f"{ep['id']} 쇼츠 {s.get('n')} {s['id']}")
if site_dirty:
    dump(SITE, site)

for f in sorted(CHAP.glob("*.json")):
    ch = json.loads(f.read_text(encoding="utf-8"))
    video = ch.get("video") or {}
    dirty = False
    main = video.get("main") or {}
    if main.get("open") is False and main.get("id") and is_public(main["id"]):
        main["open"] = True; dirty = True
    for s in video.get("shorts") or []:
        if s.get("open") is False and s.get("id") and is_public(s["id"]):
            s["open"] = True; dirty = True
    if dirty:
        dump(f, ch); changed.append(f"{f.stem} 수업 노트 영상 표시")

print("\n".join(changed) if changed else "바뀐 것 없음")
