#!/usr/bin/env python3
"""Fetch the published schedule for Poltavaoblenergo queue 1.1.

The upstream page is a third-party mirror. Never publish an empty or malformed
schedule as a confirmed all-clear state.
"""
import datetime as dt
import html
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://alerts.energy/poltavska-oblast/poltavaoblenergo/1.1"
OUT = Path("app/src/main/assets/schedule.json")

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden += 1
    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.hidden:
            self.hidden -= 1
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "SvitloPoltava/3.0 (+schedule updater)"})
    with urllib.request.urlopen(req, timeout=25) as response:
        raw = response.read().decode("utf-8", "replace")
    parser = TextExtractor()
    parser.feed(raw)
    text = re.sub(r"\s+", " ", html.unescape(" ".join(parser.parts))).strip()

    # Limit extraction to the queue's schedule block, not navigation or suggestions.
    anchors = [m.start() for m in re.finditer(r"Відключення за графіком", text, re.I)]
    if not anchors:
        raise RuntimeError("Schedule heading not found; refusing to publish unverified data")
    section = text[anchors[0]:anchors[0] + 2500]
    matches = re.findall(r"(?<!\d)([01]\d|2[0-3]):([0-5]\d)\s*[-–—]\s*([01]\d|2[0-3]):([0-5]\d)(?!\d)", section)
    intervals = []
    for sh, sm, eh, em in matches:
        start = int(sh) * 60 + int(sm)
        end = int(eh) * 60 + int(em)
        if start == end:
            continue
        intervals.append({"start": start, "end": end})
    if not intervals or len(intervals) > 24:
        raise RuntimeError(f"Unexpected interval count: {len(intervals)}; refusing to publish")

    # Remove duplicates while preserving order.
    unique = []
    seen = set()
    for item in intervals:
        key = (item["start"], item["end"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    today = dt.datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()
    payload = {
        "schemaVersion": 1,
        "region": "Полтава",
        "queue": "1.1",
        "date": today,
        "source": URL,
        "sourceType": "third-party-mirror",
        "fetchedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "confirmed": True,
        "outages": unique,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Published {len(unique)} outage intervals for {today}")

if __name__ == "__main__":
    main()
