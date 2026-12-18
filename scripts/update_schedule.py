#!/usr/bin/env python3
"""Fetch queue 1.1 schedule and cross-check the daily notice from Poltavaoblenergo.

The queue-specific schedule is read from a public mirror because the operator's
public Telegram posts regional queue counts, not the per-subqueue intervals.
We fail closed if the queue page does not clearly contain today's schedule.
"""
import datetime as dt
import html
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Kyiv")
QUEUE_URL = "https://alerts.energy/poltavska-oblast/poltavaoblenergo/1.1"
OFFICIAL_TELEGRAM_URL = "https://t.me/s/poltavaOE"
OUT = Path("app/src/main/assets/schedule.json")

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

def fetch_text(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; SvitloPoltava/3.1; +https://github.com/Sergiys23/svitlo-poltava)"}
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        raw = response.read().decode("utf-8", "replace")
    parser = TextExtractor()
    parser.feed(raw)
    return re.sub(r"\s+", " ", html.unescape(" ".join(parser.parts))).strip()

def intervals_from_section(section):
    # If the mirror shows a before/after change log, use the final "Стало" block.
    changed = list(re.finditer(r"\bСтало\b", section, re.I))
    if changed:
        section = section[changed[-1].end():]
    matches = re.findall(
        r"(?<!\d)([01]\d|2[0-3]):([0-5]\d)\s*[-–—]\s*([01]\d|2[0-3]):([0-5]\d)(?!\d)",
        section
    )
    result, seen = [], set()
    for sh, sm, eh, em in matches:
        start = int(sh) * 60 + int(sm)
        end = int(eh) * 60 + int(em)
        if start == end:
            continue
        key = (start, end)
        if key not in seen:
            seen.add(key)
            result.append({"start": start, "end": end})
    return result

def date_heading(text, label, expected):
    # The mirror uses headings such as "На сьогодні · 18.12.26".
    pattern = re.compile(label + r"\s*[·,:-]?\s*(\d{2}\.\d{2}\.\d{2,4})", re.I)
    for match in pattern.finditer(text):
        raw = match.group(1)
        for fmt in ("%d.%m.%Y", "%d.%m.%y"):
            try:
                found = dt.datetime.strptime(raw, fmt).date()
                if found == expected:
                    return match
            except ValueError:
                pass
    return None

def main():
    now = dt.datetime.now(TZ)
    today = now.date()
    queue_text = fetch_text(QUEUE_URL)

    if not re.search(r"черга\s*1[.,]1|1[.,]1", queue_text, re.I):
        raise RuntimeError("Queue 1.1 label not found; refusing to publish")

    today_heading = date_heading(queue_text, r"На сьогодні", today)
    if not today_heading:
        raise RuntimeError("Today's dated queue 1.1 section not found; refusing to publish stale data")

    today_section = queue_text[today_heading.end():]
    tomorrow_heading = date_heading(queue_text, r"На завтра", today + dt.timedelta(days=1))
    if tomorrow_heading and tomorrow_heading.start() > today_heading.start():
        today_section = queue_text[today_heading.end():tomorrow_heading.start()]
    else:
        today_section = today_section[:2500]

    outages = intervals_from_section(today_section)
    if not outages or len(outages) > 24:
        raise RuntimeError(f"Unexpected interval count for queue 1.1: {len(outages)}")

    # Public official Telegram channel is used as a regional announcement cross-check.
    official_text = fetch_text(OFFICIAL_TELEGRAM_URL)
    months = ["січня", "лютого", "березня", "квітня", "травня", "червня",
              "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"]
    date_phrase = f"{today.day} {months[today.month - 1]}"
    official_notice_seen = date_phrase in official_text and bool(
        re.search(r"застосовується\s+ГПВ|графік\s+погодин", official_text, re.I)
    )

    payload = {
        "schemaVersion": 1,
        "region": "Полтава",
        "queue": "1.1",
        "date": today.isoformat(),
        "source": QUEUE_URL,
        "sourceType": "public-queue-schedule-mirror",
        "officialSource": OFFICIAL_TELEGRAM_URL,
        "officialNoticeSeen": official_notice_seen,
        "fetchedAt": now.isoformat(),
        "confirmed": True,
        "outages": outages,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Published {len(outages)} queue 1.1 intervals for {today}; official notice seen={official_notice_seen}")

if __name__ == "__main__":
    main()
