#!/usr/bin/env python3
"""
Tiergartentunnel (B96) Monitor
Checks the Bluesky feed of VIZ Berlin for posts about the Tiergartentunnel
and sends push notifications via ntfy.sh.

State is tracked in last_seen.json so each post is only processed once.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
ACTOR = "vizberlin.bsky.social"
BSKY_API = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
FEED_LIMIT = 20
FEED_FILTER = "posts_no_replies"

NTFY_URL = "https://ntfy.sh/tiergartentunnel-berlin"

STATE_FILE = Path(__file__).resolve().parent / "last_seen.json"

# ---------------------------------------------------------------------------
# Keyword sets
# ---------------------------------------------------------------------------
TUNNEL_KEYWORDS = ["tiergartentunnel", "b96", "tunnel"]

SPERRUNG_AKTIV_KW = [
    "gesperrt", "sperrung", "vollsperrung",
    "gesperrt seit", "seit", "uhr gesperrt",
]
SPERRUNG_GEPLANT_KW = [
    "geplant", "wird gesperrt", "angekündigt", "ab",
]
OEFFNUNG_KW = [
    "freigegeben", "wieder frei", "geöffnet", "aufgehoben",
]

CATEGORY_CONFIG = {
    "SPERRUNG_AKTIV": {
        "title": "\U0001f6a7 Tiergartentunnel gesperrt",
        "priority": "high",
        "tags": "construction,car",
    },
    "SPERRUNG_GEPLANT": {
        "title": "\u26a0\ufe0f Sperrung angekündigt",
        "priority": "default",
        "tags": "warning,car",
    },
    "ÖFFNUNG": {
        "title": "\u2705 Tiergartentunnel wieder frei",
        "priority": "default",
        "tags": "white_check_mark,car",
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_state() -> dict:
    """Load last_seen.json or return a fresh state dict."""
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as exc:
            print(f"Warning: could not read state file, starting fresh: {exc}")
    return {"last_post_id": None}


def save_state(state: dict) -> None:
    """Write state back to last_seen.json."""
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"State saved: last_post_id = {state.get('last_post_id')}")


def fetch_feed() -> list:
    """Fetch the latest posts from the Bluesky public API."""
    params = {
        "actor": ACTOR,
        "limit": FEED_LIMIT,
        "filter": FEED_FILTER,
    }
    resp = requests.get(BSKY_API, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    return data.get("feed", [])


def is_tunnel_related(text_lower: str) -> bool:
    """Check whether the post mentions the Tiergartentunnel."""
    return any(kw in text_lower for kw in TUNNEL_KEYWORDS)


def classify(text_lower: str):
    """
    Classify a tunnel-related post into one of three categories.
    Returns None if no category matches.
    Priority: ÖFFNUNG > SPERRUNG_AKTIV > SPERRUNG_GEPLANT
    """
    if any(kw in text_lower for kw in OEFFNUNG_KW):
        return "ÖFFNUNG"
    if any(kw in text_lower for kw in SPERRUNG_AKTIV_KW):
        return "SPERRUNG_AKTIV"
    if any(kw in text_lower for kw in SPERRUNG_GEPLANT_KW):
        return "SPERRUNG_GEPLANT"
    return None


def send_notification(category: str, post_text: str) -> None:
    """Send a push notification via ntfy.sh."""
    cfg = CATEGORY_CONFIG[category]
    try:
        resp = requests.post(
            NTFY_URL,
            data=post_text.encode("utf-8"),
            headers={
                "Title": cfg["title"],
                "Priority": cfg["priority"],
                "Tags": cfg["tags"],
                "Content-Type": "text/plain; charset=utf-8",
            },
            timeout=10,
        )
        print(f"  -> ntfy.sh response: {resp.status_code}")
    except requests.RequestException as exc:
        print(f"  -> ntfy.sh error: {exc}")


def git_commit_and_push() -> None:
    """Commit and push last_seen.json if it changed."""
    repo_dir = str(STATE_FILE.parent)
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "github-actions[bot]",
        "GIT_AUTHOR_EMAIL": "github-actions[bot]@users.noreply.github.com",
        "GIT_COMMITTER_NAME": "github-actions[bot]",
        "GIT_COMMITTER_EMAIL": "github-actions[bot]@users.noreply.github.com",
    }

    result = subprocess.run(
        ["git", "diff", "--quiet", "last_seen.json"],
        cwd=repo_dir, capture_output=True,
    )
    if result.returncode == 0:
        print("last_seen.json unchanged - nothing to commit.")
        return

    subprocess.run(["git", "add", "last_seen.json"], cwd=repo_dir, check=True, env=env)
    subprocess.run(
        ["git", "commit", "-m", "chore: update last_seen.json"],
        cwd=repo_dir, check=True, env=env,
    )
    subprocess.run(["git", "push"], cwd=repo_dir, check=True, env=env)
    print("Committed and pushed last_seen.json.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print("=" * 60)
    print("Tiergartentunnel Monitor - starting run")
    print("=" * 60)

    # 1. Load state.
    state = load_state()
    last_id = state.get("last_post_id")
    print(f"Last seen post ID: {last_id or '(none - first run)'}")

    # 2. Fetch feed (exit gracefully on error).
    try:
        feed_items = fetch_feed()
    except requests.RequestException as exc:
        print(f"Error fetching Bluesky feed: {exc}")
        print("Exiting gracefully (exit 0) so the workflow does not fail.")
        sys.exit(0)

    print(f"Fetched {len(feed_items)} posts from @{ACTOR}")

    if not feed_items:
        print("No posts found. Done.")
        return

    # 3. Extract post data. API returns newest first.
    posts = []
    for item in feed_items:
        post_obj = item.get("post", {})
        record = post_obj.get("record", {})
        posts.append({
            "uri": post_obj.get("uri", ""),
            "cid": post_obj.get("cid", ""),
            "indexed_at": post_obj.get("indexedAt", ""),
            "text": record.get("text", ""),
        })

    # Newest post URI becomes the new last_post_id (regardless of match).
    newest_id = posts[0]["uri"]

    # Reverse to process oldest first.
    posts.reverse()

    # 4. Filter to posts newer than last_id.
    if last_id is not None:
        new_posts = []
        seen_last = False
        for p in posts:
            if seen_last:
                new_posts.append(p)
            elif p["uri"] == last_id:
                seen_last = True
        if not seen_last:
            # last_id not in current batch - process all
            print(f"Warning: last_post_id not found in batch. Processing all {len(posts)} posts.")
            new_posts = posts
    else:
        new_posts = posts

    print(f"New posts to process: {len(new_posts)}")

    # 5. Classify and notify.
    matched = 0
    for p in new_posts:
        text_lower = p["text"].lower()
        if not is_tunnel_related(text_lower):
            continue

        category = classify(text_lower)
        if category is None:
            print(f"  [INFO] Tunnel mention but no category: {p['text'][:80]}...")
            continue

        matched += 1
        print(f"\n  [{category}] {p['indexed_at']}")
        print(f"  Text: {p['text'][:120]}...")
        send_notification(category, p["text"])

    print(f"\nSummary: {len(new_posts)} new posts checked, {matched} notifications sent.")

    # 6. Update state.
    state["last_post_id"] = newest_id
    save_state(state)

    # 7. Commit & push (only in CI).
    if os.environ.get("GITHUB_ACTIONS") == "true":
        git_commit_and_push()
    else:
        print("Not running in GitHub Actions - skipping git commit/push.")

    print("Done.")


if __name__ == "__main__":
    main()
