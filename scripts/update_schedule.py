#!/usr/bin/env python3
"""Fetch daily Poltava outage schedules for all subqueues 1.1–6.2."""
import datetime as dt
import html
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Kyiv")
OFFICIAL_TELEGRAM_URL = "https://t.me/s/poltavaOE"
ENERGY_URL = "https://energy.ks.ua/grafik/poltava_obl/"
OUT = Path("app/src/main/assets/schedule.json")
QUEUES = [f"{group}.{sub}" for group in range(1, 7) for sub in (1, 2)]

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
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml"
    })
    with urllib.request.urlopen(req, timeout=25) as response:
        raw = response.read().decode("utf-8", "replace")
    parser = TextExtractor()
    parser.feed(raw)
    return re.sub(r"\s+", " ", html.unescape(" ".join(parser.parts))).strip()

def parse_intervals(text):
    matches = re.findall(
        r"(?<!\d)([01]\d|2[0-3]):([0-5]\d)\s*[-–—]\s*([01]\d|2[0-3]):([0-5]\d)(?!\d)",
        text
    )
    result, seen = [], set()
    for sh, sm, eh, em in matches:
        start, end = int(sh) * 60 + int(sm), int(eh) * 60 + int(em)
        if start != end and (start, end) not in seen:
            seen.add((start, end))
            result.append({"start": start, "end": end})
    # Collapse duplicated/overlapping spans produced by flattened source markup.
    result.sort(key=lambda p: (p["start"], p["end"]))
    merged = []
    for item in result:
        if merged and item["start"] <= merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], item["end"])
        else:
            merged.append(dict(item))
    return merged

def date_is_present(text, day):
    return any(v in text for v in (day.strftime("%d.%m.%Y"), day.strftime("%d.%m.%y")))

def extract_all_queues(text, today):
    if not date_is_present(text, today):
        raise RuntimeError("Source does not show today's date")
    labels = list(re.finditer(r"(?:Група|Черга|Підчерга)\s*([1-6][.,][12])\s*:?\s*", text, re.I))
    if not labels:
        labels = list(re.finditer(r"(?<![\d.])([1-6][.,][12])\s*[:：]\s*", text))
    found = {}
    for i, match in enumerate(labels):
        queue = match.group(1).replace(",", ".")
        if queue not in QUEUES:
            continue
        end = labels[i + 1].start() if i + 1 < len(labels) else min(len(text), match.end() + 1800)
        intervals = parse_intervals(text[match.end():end])
        if intervals and len(intervals) <= 24:
            found[queue] = intervals
    if not found:
        raise RuntimeError("No queue sections with valid intervals found")
    return found

def extract_latest_corrections(text):
    """Apply the newest 'Стало' correction per queue from Alerts Energy."""
    marker = "Оновлення графіків на сьогодні"
    if marker not in text:
        raise RuntimeError("No live schedule corrections section found")
    section = text.split(marker, 1)[1].split("Часті запитання", 1)[0]
    headings = list(re.finditer(r"Черга\s*([1-6][.,][12])", section, re.I))
    overrides = {}
    for index, heading in enumerate(headings):
        queue = heading.group(1).replace(",", ".")
        if queue in overrides:
            continue
        stop = headings[index + 1].start() if index + 1 < len(headings) else len(section)
        block = section[heading.end():stop]
        changed = re.search(r"Стало\s+(.+?)(?=\s+\d+\.\s+\d{2}:\d{2}|$)", block, re.I)
        if changed:
            intervals = parse_intervals(changed.group(1))
            if intervals:
                overrides[queue] = intervals
    return overrides

def main():
    now = dt.datetime.now(TZ)
    today = now.date()
    queues = extract_all_queues(fetch_text(ENERGY_URL), today)
    try:
        corrections_text = fetch_text("https://alerts.energy/poltavska-oblast/poltavaoblenergo")
        corrections = extract_latest_corrections(corrections_text)
        for queue, intervals in corrections.items():
            if queue in queues:
                queues[queue] = intervals
        print(f"Applied live corrections for {len(corrections)} queues from Alerts Energy")
    except Exception as exc:
        print(f"Live correction feed unavailable; keeping base schedules: {exc}")
    official_notice_seen = False
    try:
        official_text = fetch_text(OFFICIAL_TELEGRAM_URL)
        months = ["січня", "лютого", "березня", "квітня", "травня", "червня",
                  "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"]
        date_phrase = f"{today.day} {months[today.month - 1]}"
        official_notice_seen = date_phrase in official_text and bool(
            re.search(r"застосовується\s+ГПВ|графік\s+погодин", official_text, re.I)
        )
    except Exception as exc:
        print(f"Official Telegram cross-check unavailable: {exc}")

    payload = {
        "schemaVersion": 2,
        "region": "Полтава",
        "date": today.isoformat(),
        "source": ENERGY_URL,
        "sourceType": "public-queue-schedule-mirror",
        "officialSource": OFFICIAL_TELEGRAM_URL,
        "officialNoticeSeen": official_notice_seen,
        "fetchedAt": now.isoformat(),
        "confirmed": bool(queues),
        "queues": {q: {"confirmed": q in queues, "outages": queues.get(q, [])} for q in QUEUES},
        "queue": "1.1",
        "outages": queues.get("1.1", []),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Published {len(queues)} of {len(QUEUES)} queues for {today}; official notice seen={official_notice_seen}")

if __name__ == "__main__":
    main()
