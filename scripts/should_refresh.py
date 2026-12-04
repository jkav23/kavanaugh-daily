#!/usr/bin/env python3
"""Skip expensive scheduled news builds when this local-time edition is already published.

Workflow pushes and manual dispatches always rebuild. Scheduled runs use the
hosted news.json timestamp so subsequent retry opportunities are inexpensive.
"""
import json
import os
import urllib.request
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("America/Halifax")
URL = "https://jkav23.github.io/kavanaugh-daily/news.json"
MORNING_HOUR = 8
EVENING_HOUR = 19
PUBLISHED_STATES = {"live", "partial"}

def edition_window(now):
    local = now.astimezone(ZONE)
    if local.hour < MORNING_HOUR:
        return None
    start = EVENING_HOUR if local.hour >= EVENING_HOUR else MORNING_HOUR
    return datetime.combine(local.date(), time(start), tzinfo=ZONE)

def edition_is_current(edition, window_start, now):
    if edition.get("edition_status") not in PUBLISHED_STATES:
        return False
    published = datetime.fromisoformat(edition["updated_at"].replace("Z", "+00:00"))
    if published.tzinfo is None:
        raise ValueError("Missing timezone on feed timestamp")
    return window_start <= published <= now

def needs_refresh():
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    if event != "schedule":
        print("Push or manual run: always publish.")
        return True

    now = datetime.now(timezone.utc)
    window_start = edition_window(now)
    if window_start is None:
        print("Before today's morning publishing window.")
        return False
    try:
        req = urllib.request.Request(
            URL + "?check=" + str(int(datetime.now(timezone.utc).timestamp())),
            headers={"User-Agent": "The-Kavanaugh-Daily-GitHub-Actions/1.0", "Cache-Control": "no-cache"}
        )
        with urllib.request.urlopen(req, timeout=20) as response:
            edition = json.load(response)
        # A published headlines edition counts even if optional feeds or audio fail,
        # so retries do not keep replacing the same morning or evening edition.
        if edition_is_current(edition, window_start, now):
            print("Edition already published for this window:", edition["updated_at"])
            return False
        print("No published edition in this window; retrying:", edition.get("updated_at"))
    except Exception as exc:
        print("Could not verify published edition; refresh as a precaution:", exc)
    return True

def main():
    refresh = needs_refresh()
    print("Should refresh:", refresh)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write("refresh=" + ("true" if refresh else "false") + "\n")

if __name__ == "__main__":
    main()
