#!/usr/bin/env python3
"""Fetch public queue 1.1 outage intervals for Poltava.

The official Poltavaoblenergo Telegram channel is checked for the daily regional
GVP notice. Per-subqueue times are read from a public schedule mirror because
the public channel usually announces regional queue counts, not each subqueue.
No address, personal account, or Telegram login is used.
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
OFFICIAL_TELEGRAM_URL = "https://t.me/s/poltavaOE"
SOURCES = [
    ("https://energy.ks.ua/grafik/poltava_obl/", "energy.ks.ua"),
    (None, "gpv-ua.com"),
    ("https://alerts.energy/poltavska-oblast/poltavaoblenergo/1.1", "alerts.energy"),
]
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
        if start == end:
            continue
        if (start, end) not in seen:
            seen.add((start, end))
            result.append({"start": start, "end": end})
    return result

def date_is_present(text, day):
    variants = {day.strftime("%d.%m.%Y"), day.strftime("%d.%m.%y")}
    return any(v in text for v in variants)

def extract_energy_ks(text, today):
    if not date_is_present(text, today):
        raise RuntimeError("energy.ks.ua page does not show today's date")
    m = re.search(r"(?:Група|Черга)\s*1[.,]1\s*:?\s*(.{0,700})", text, re.I)
    if not m:
        raise RuntimeError("Queue 1.1 not found on energy.ks.ua")
    section = re.split(r"(?:Група|Черга)\s*[1-6][.,][12]", m.group(1), maxsplit=1, flags=re.I)[0]
    intervals = parse_intervals(section)
    if not intervals:
        raise RuntimeError("No intervals found for queue 1.1 on energy.ks.ua")
    return intervals, "https://energy.ks.ua/grafik/poltava_obl/"

def extract_gpv_ua(text, today):
    if not date_is_present(text, today):
        raise RuntimeError("gpv-ua.com page does not show today's date")
    m = re.search(r"(?:^|\s)1[.,]1\s+(.{0,700})", text)
    if not m:
        raise RuntimeError("Queue 1.1 not found on gpv-ua.com")
    section = re.split(r"(?:^|\s)[1-6][.,][12]\s+", m.group(1), maxsplit=1)[0]
    intervals = parse_intervals(section)
    if not intervals:
        raise RuntimeError("No intervals found for queue 1.1 on gpv-ua.com")
    url = f"https://gpv-ua.com/novyny/grafik/{today.isoformat()}/poltavska-oblast"
    return intervals, url

def extract_alerts_energy(text, today):
    if not re.search(r"черга\s*1[.,]1|1[.,]1", text, re.I):
        raise RuntimeError("Queue 1.1 label not found on alerts.energy")
    m = re.search(r"На сьогодні\s*[·,:-]?\s*(\d{2}\.\d{2}\.\d{2,4})", text, re.I)
    if not m:
        raise RuntimeError("Today's dated section not found on alerts.energy")
    parsed = None
    for fmt in ("%d.%m.%Y", "%d.%m.%y"):
        try:
            parsed = dt.datetime.strptime(m.group(1), fmt).date()
            break
        except ValueError:
            pass
    if parsed != today:
        raise RuntimeError("alerts.energy data is not for today")
    section = text[m.end():m.end() + 2500]
    changes = list(re.finditer(r"\bСтало\b", section, re.I))
    if changes:
        section = section[changes[-1].end():]
    intervals = parse_intervals(section)
    if not intervals:
        raise RuntimeError("No intervals found on alerts.energy")
    return intervals, "https://alerts.energy/poltavska-oblast/poltavaoblenergo/1.1"

def main():
    now = dt.datetime.now(TZ)
    today = now.date()
    errors = []
    outages = None
    source_url = None

    for url, source in SOURCES:
        try:
            if source == "gpv-ua.com":
                url = f"https://gpv-ua.com/novyny/grafik/{today.isoformat()}/poltavska-oblast"
            text = fetch_text(url)
            if source == "energy.ks.ua":
                outages, source_url = extract_energy_ks(text, today)
            elif source == "gpv-ua.com":
                outages, source_url = extract_gpv_ua(text, today)
            else:
                outages, source_url = extract_alerts_energy(text, today)
            if not outages or len(outages) > 24:
                raise RuntimeError("Unexpected number of intervals")
            print(f"Schedule source selected: {source}")
            break
        except Exception as exc:
            errors.append(f"{source}: {type(exc).__name__}: {exc}")

    if not outages:
        raise RuntimeError("All public schedule sources failed: " + " | ".join(errors))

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
        "schemaVersion": 1,
        "region": "Полтава",
        "queue": "1.1",
        "date": today.isoformat(),
        "source": source_url,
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
