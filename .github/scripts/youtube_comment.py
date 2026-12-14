"""본편이 공개로 바뀌면 첫 댓글을 자동으로 단다 (2026-12-14 사용자 요청, 1시간마다 · GitHub Actions).

하오빵언니 채널 업로드 목록에서 '공개'이고 3분이 넘는 영상(본편)을 찾아, 아직 댓글을 달지 않은 영상에
회차 수업 글 링크 댓글을 하오빵언니 이름으로 단다. 고정(pin)은 YouTube API 로 할 수 없어 Studio 에서 따로 한다.
- 처음 실행할 때(.github/state/comments.json 없음)는 이미 공개된 본편을 '끝난 것'으로만 적고 댓글은 달지 않는다.
- 채널이 이미 haobang.live 링크 댓글을 단 영상은 건너뛴다(두 번 달지 않음).
- 비밀: YT_CLIENT_ID · YT_CLIENT_SECRET · YT_REFRESH_TOKEN (저장소 secrets). 없으면 아무것도 하지 않는다.
    python3 .github/scripts/youtube_comment.py [--dry-run]
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".github/state/comments.json"
CHANNEL = "UCsyZ-1PUOSVs5Oo80oV_Deg"
API = "https://www.googleapis.com/youtube/v3/"
TEXT = "📄 오늘 배운 표현, A4 프린트물로 뽑아 두고 복습 게임으로 다시 풀어 보세요 (무료) 👉 {url}"
DRY = "--dry-run" in sys.argv


def call(method, path, token=None, params=None, body=None, form=None):
    url = (API + path if not path.startswith("https://") else path) + ("?" + urllib.parse.urlencode(params) if params else "")
    data, headers = None, {"User-Agent": "haobang-site-check"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    if form is not None:
        data, headers["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=30) as r:
        return json.loads(r.read() or b"{}")


def seconds(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def chapter_url(vid):
    """site.json 에서 이 본편의 회차를 찾고, 수업 글이 열린 회차면 그 주소, 아니면 홈."""
    try:
        site = json.loads((ROOT / "data/site.json").read_text(encoding="utf-8"))
    except Exception:
        return "https://haobang.live"
    for ep in site.get("episodes", []):
        if vid in (ep.get("videoUrl") or "") and ep.get("id") in (site.get("posts") or []):
            return f"https://haobang.live/chapter/{ep['id']}"
    return "https://haobang.live"


def main():
    cid, secret, refresh = (os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        print("댓글: 비밀 없음, 건너뜀")
        return
    token = call("POST", "https://oauth2.googleapis.com/token",
                 form={"client_id": cid, "client_secret": secret, "refresh_token": refresh, "grant_type": "refresh_token"})["access_token"]
    ids = [i["contentDetails"]["videoId"] for i in call("GET", "playlistItems", token, {
        "part": "contentDetails", "playlistId": "UU" + CHANNEL[2:], "maxResults": 50}).get("items", [])]
    vids = call("GET", "videos", token, {"part": "status,contentDetails,snippet", "id": ",".join(ids)}).get("items", []) if ids else []
    mains = [v for v in vids if v["status"]["privacyStatus"] == "public" and seconds(v["contentDetails"]["duration"]) > 180]

    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else None
    if state is None:
        state = {"done": sorted(v["id"] for v in mains)}
        print(f"댓글: 처음 실행 — 이미 공개된 본편 {len(mains)}개는 건너뜀")
    else:
        done = set(state["done"])
        for v in mains:
            if v["id"] in done:
                continue
            title = v["snippet"]["title"]
            mine = call("GET", "commentThreads", token, {"part": "snippet", "videoId": v["id"], "maxResults": 100}).get("items", [])
            if any(t["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value") == CHANNEL
                   and "haobang.live" in t["snippet"]["topLevelComment"]["snippet"].get("textOriginal", "") for t in mine):
                print(f"댓글: 이미 있음 {v['id']} {title}")
            else:
                text = TEXT.format(url=chapter_url(v["id"]))
                if DRY:
                    print(f"댓글(시험): {v['id']} {title} ← {text}")
                    continue
                call("POST", "commentThreads", token, {"part": "snippet"},
                     body={"snippet": {"videoId": v["id"], "topLevelComment": {"snippet": {"textOriginal": text}}}})
                print(f"댓글 달기: {v['id']} {title}")
            done.add(v["id"])
        state["done"] = sorted(done)
    if not DRY:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


main()
