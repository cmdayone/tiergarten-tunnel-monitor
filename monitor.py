#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import urllib.request
import urllib.parse
from pathlib import Path

ACTOR = "vizberlin.bsky.social"
BSKY_API = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
FEED_LIMIT = 100
FEED_FILTER = "posts_no_replies"
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
NTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"
NTFY_TOKEN = os.environ.get("NTFY_TOKEN", "").strip()
STATE_FILE = Path(__file__).resolve().parent / "last_seen.json"

TUNNEL_KEYWORDS = ["tiergartentunnel", "tiergarten spreebogen", "tunnel tiergarten"]

NTFY_TITLE = "Tiergartentunnel B96"
NTFY_PRIORITY = "high"

def load_state():
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return {"last_post_id": None}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"State saved: last_post_id = {state.get('last_post_id')}")

def fetch_feed():
    url = f"{BSKY_API}?actor={ACTOR}&limit={FEED_LIMIT}&filter={FEED_FILTER}"
    req = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.loads(response.read())
    except Exception as e:
        raise

def is_tunnel_related(text_lower):
    return any(kw in text_lower for kw in TUNNEL_KEYWORDS)

def send_notification(post_text, title=NTFY_TITLE):
    if not NTFY_TOPIC:
        print("  -> NTFY_TOPIC not set - skipping notification")
        return
    try:
        req = urllib.request.Request(
            NTFY_URL,
            data=post_text.encode("utf-8"),
            headers=build_headers(title),
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            print(f"  -> ntfy.sh response: {response.status}")
    except Exception as exc:
        print(f"  -> ntfy.sh error: {exc}")

def build_headers(title):
    headers = {
        "Title": title,
        "Priority": NTFY_PRIORITY,
        "Content-Type": "text/plain",
    }
    if NTFY_TOKEN:
        headers["Authorization"] = f"Bearer {NTFY_TOKEN}"
    return headers

def git_commit_and_push():
    repo_dir = str(STATE_FILE.parent)
    env = {**os.environ, "GIT_AUTHOR_NAME": "github-actions[bot]", "GIT_AUTHOR_EMAIL": "github-actions[bot]@users.noreply.github.com", "GIT_COMMITTER_NAME": "github-actions[bot]", "GIT_COMMITTER_EMAIL": "github-actions[bot]@users.noreply.github.com"}
    result = subprocess.run(["git", "diff", "--quiet", "last_seen.json"], cwd=repo_dir, capture_output=True)
    if result.returncode == 0:
        print("last_seen.json unchanged - nothing to commit.")
        return
    subprocess.run(["git", "add", "last_seen.json"], cwd=repo_dir, check=True, env=env)
    subprocess.run(["git", "commit", "-m", "chore: update last_seen.json"], cwd=repo_dir, check=True, env=env)
    subprocess.run(["git", "push"], cwd=repo_dir, check=True, env=env)
    print("Committed and pushed last_seen.json.")

def main():
    print("=" * 60)
    print("Tiergartentunnel Monitor - starting run")
    print("=" * 60)
    state = load_state()
    last_id = state.get("last_post_id")
    print(f"Last seen post ID: {last_id or '(none - first run)'}")
    try:
        data = fetch_feed()
    except Exception as exc:
        print(f"Error fetching Bluesky feed: {exc}")
        sys.exit(0)
    feed_items = data.get("feed", [])
    print(f"Fetched {len(feed_items)} posts from @{ACTOR}")
    if not feed_items:
        print("No posts found. Done.")
        return
    posts = []
    for item in feed_items:
        post_obj = item.get("post", {})
        record = post_obj.get("record", {})
        posts.append({"uri": post_obj.get("uri", ""), "indexed_at": post_obj.get("indexedAt", ""), "text": record.get("text", "")})
    newest_id = posts[0]["uri"]
    if os.environ.get("TEST_LATEST") == "true":
        latest = next((p for p in posts if is_tunnel_related(p["text"].lower())), None)
        if latest:
            print(f"[TEST] Sending latest tunnel post from {latest['indexed_at']}")
            send_notification(latest["text"], title=f"{NTFY_TITLE} (Test)")
        else:
            print("[TEST] No tunnel post in feed.")
        return
    posts.reverse()
    if last_id is not None:
        new_posts = []
        seen_last = False
        for p in posts:
            if seen_last:
                new_posts.append(p)
            elif p["uri"] == last_id:
                seen_last = True
        if not seen_last:
            print(f"Warning: last_post_id not found. Processing all {len(posts)} posts.")
            new_posts = posts
    else:
        new_posts = posts
    print(f"New posts to process: {len(new_posts)}")
    matched = 0
    for p in new_posts:
        text_lower = p["text"].lower()
        if not is_tunnel_related(text_lower):
            continue
        matched += 1
        print(f"\n  [MATCH] {p['indexed_at']}")
        print(f"  Text: {p['text'][:120]}...")
        send_notification(p["text"])
    print(f"\nSummary: {len(new_posts)} new posts checked, {matched} notifications sent.")
    state["last_post_id"] = newest_id
    save_state(state)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        git_commit_and_push()
    else:
        print("Not running in GitHub Actions - skipping git commit/push.")
    print("Done.")

if __name__ == "__main__":
    main()
