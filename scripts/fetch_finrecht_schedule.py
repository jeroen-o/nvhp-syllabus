#!/usr/bin/env python3
"""
Haalt de geplande sessies (datum, locatie, docent, beschikbaarheid) per
masterclass op van finrecht.nl/masterclasses.html, dat dezelfde
catalogus als mc.hypothecairplanner.nl toont maar met gestructureerde
schema.org Course/CourseInstance JSON-LD — veel betrouwbaarder te
parsen dan los HTML.

Matcht op de cursus-URL (mc.hypothecairplanner.nl/cursus-nvhp/...) en
voegt een "instances"-lijst toe aan het bijbehorende item in
scripts/masterclasses_data.json. Masterclasses zonder geplande data
(nog niet ingepland) krijgen een lege lijst — dat is geen fout, de bron
toont dan simpelweg geen CourseInstance voor die cursus.

Hoort te draaien NA scripts/fetch_masterclasses.py en VOOR
scripts/apply_mc_descriptions.py / apply_mc_static.py, zodat die de
nieuwe planninggegevens meenemen.

Run: python3 scripts/fetch_finrecht_schedule.py
"""
import json
import re
import subprocess
import sys
from datetime import datetime, timezone

REPO = "/home/user/nvhp-syllabus"
SOURCE_URL = "https://finrecht.nl/masterclasses.html"

MONTHS_NL = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
             "augustus", "september", "oktober", "november", "december"]


def fetch_html(url):
    result = subprocess.run(
        ["curl", "-sS", "-L", "--max-time", "30", url],
        capture_output=True, text=True, check=True,
    )
    return result.stdout


def parse_iso(s):
    # bv. "2026-12-11T13:15:00+01:00"
    return datetime.fromisoformat(s)


def fmt_datum(dt):
    return f"{dt.day} {MONTHS_NL[dt.month - 1]} {dt.year}"


def fmt_tijd(start, end):
    return f"{start.strftime('%H:%M')}–{end.strftime('%H:%M')}"


def main():
    html = fetch_html(SOURCE_URL)
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    if not blocks:
        print("WAARSCHUWING: geen JSON-LD gevonden op finrecht.nl, niets bijgewerkt")
        sys.exit(1)

    graph = None
    for b in blocks:
        try:
            d = json.loads(b)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict) and "@graph" in d:
            graph = d["@graph"]
            break
    if graph is None:
        print("WAARSCHUWING: geen @graph in JSON-LD gevonden, niets bijgewerkt")
        sys.exit(1)

    courses = [g for g in graph if g.get("@type") == "Course"]
    now = datetime.now(timezone.utc)

    by_url = {}
    for c in courses:
        url = c.get("url", "")
        instances = []
        for inst in c.get("hasCourseInstance", []):
            start_raw = inst.get("startDate")
            end_raw = inst.get("endDate")
            if not start_raw:
                continue
            try:
                start = parse_iso(start_raw)
                end = parse_iso(end_raw) if end_raw else start
            except ValueError:
                continue
            if start < now:
                continue  # alleen toekomstige sessies
            loc = (inst.get("location") or {}).get("name", "")
            instr = (inst.get("instructor") or {}).get("name", "")
            offer = inst.get("offers") or {}
            beschikbaar = offer.get("availability") != "https://schema.org/SoldOut"
            instances.append({
                "datum": fmt_datum(start),
                "tijd": fmt_tijd(start, end),
                "locatie": loc,
                "docent": instr,
                "beschikbaar": beschikbaar,
                "start_iso": start_raw,
            })
        instances.sort(key=lambda x: x["start_iso"])
        by_url[url] = instances

    data_path = f"{REPO}/scripts/masterclasses_data.json"
    with open(data_path, encoding="utf-8") as f:
        data = json.load(f)

    updated = 0
    for item in data["items"]:
        instances = by_url.get(item["url"], [])
        item["instances"] = instances
        if instances:
            updated += 1

    data["schedule_source"] = SOURCE_URL
    data["schedule_checked_on"] = datetime.now().strftime("%Y-%m-%d")

    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    print(f"Planning bijgewerkt: {updated} van de {len(data['items'])} masterclasses hebben geplande sessies "
          f"({sum(len(i['instances']) for i in data['items'])} sessies totaal).")


if __name__ == "__main__":
    main()
