#!/usr/bin/env python3
"""
Bakt de masterclass-kaarten statisch in masterclasses.html (i.p.v. een
lege placeholder die pas via JavaScript wordt gevuld). Belangrijk voor
GEO: crawlers van AI-zoekmachines (GPTBot, ClaudeBot, PerplexityBot e.d.)
voeren doorgaans geen JavaScript uit en zouden anders alleen "Masterclasses
laden…" zien in plaats van de 29 echte kaarten.

De client-side fetch in masterclasses.html blijft bestaan: zodra de
pagina laadt, vervangt die dezelfde markup met de meest actuele data en
zorgt hij voor de live filterfunctie. Dit script levert alleen de
eerste, statische weergave (en daarmee de door crawlers geziene inhoud).

Idempotent: vervangt alles tussen de MARKER-commentaren.

Run: python3 scripts/apply_mc_static.py
(Hoort te draaien na scripts/fetch_masterclasses.py, dus ook onderdeel
van de dagelijkse update.)
"""
import json
import re

REPO = "/home/user/nvhp-syllabus"
START = "<!-- mc-static:start -->"
END = "<!-- mc-static:end -->"

with open(f"{REPO}/scripts/masterclasses_data.json", encoding="utf-8") as f:
    DATA = json.load(f)


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def card_html(m):
    badge_cls = "opleiding" if m.get("type") == "opleiding" else ""
    badge_txt = "Opleiding" if m.get("type") == "opleiding" else "Masterclass"
    points = f'<span class="mc-card-points">PE {esc(m["punten"])}</span>' if m.get("punten") else ""
    return f'''      <div class="mc-card">
        <div class="mc-card-top">
          <span class="mc-card-badge {badge_cls}">{badge_txt}</span>
          {points}
        </div>
        <h3>{esc(m["titel"])}</h3>
        <p>{esc(m.get("omschrijving", ""))}</p>
        {instances_html(m.get("instances", []))}
        <div class="mc-card-foot">
          <span class="mc-card-price">{esc(m.get("prijs", ""))}</span>
          <a class="mc-card-link" href="{esc(m["url"])}" target="_blank" rel="noopener">Bekijk &amp; inschrijven →</a>
        </div>
      </div>'''


def open_instances(m):
    """Alleen sessies waar nog plaats is."""
    return [i for i in (m.get("instances") or []) if i.get("beschikbaar", True)]


def visible_items():
    """Masterclasses waarvan alle geplande sessies vol zijn, worden niet getoond."""
    return [m for m in DATA["items"] if not m.get("instances") or open_instances(m)]


def instances_html(instances):
    instances = [i for i in (instances or []) if i.get("beschikbaar", True)]
    if not instances:
        return ''
    rows = []
    for i in instances[:3]:
        status = '' if i.get("beschikbaar", True) else ' mc-date-full'
        label = '' if i.get("beschikbaar", True) else '<span class="mc-date-tag">vol</span>'
        rows.append(
            f'<li class="mc-date{status}">{esc(i.get("datum",""))} · {esc(i.get("locatie",""))}'
            f'{label}</li>'
        )
    extra = len(instances) - 3
    more = f'<li class="mc-date-more">+{extra} meer</li>' if extra > 0 else ''
    return f'<ul class="mc-dates">{"".join(rows)}{more}</ul>'


def build_grid():
    cards = "\n".join(card_html(m) for m in visible_items())
    return f'{START}\n{cards}\n      {END}'


DOMAIN = "https://nvhp-syllabus.nl"
NVHP = {"@type": "Organization", "name": "Nederlandse Vereniging van Hypothecair Planners (NVHP)",
        "alternateName": "NVHP", "url": "https://www.hypothecairplanner.nl"}


def price_number(prijs):
    digits = re.sub(r"[^0-9.,]", "", prijs or "")
    if not digits:
        return None
    if "," in digits:
        digits = digits.replace(".", "").replace(",", ".")
    elif re.search(r"\.\d{2}$", digits):
        pass
    else:
        digits = digits.replace(".", "")
    return digits


def build_jsonld():
    """schema.org-data voor zoekmachines en AI: elke masterclass als Course,
    met de geplande sessies als CourseInstance. Wordt bij elke run opnieuw
    geschreven, zodat het gelijk loopt met de kaarten op de pagina."""
    title = "Masterclasses — NVHP Syllabus Hypothecair Planner"
    desc = ("Overzicht van alle actuele NVHP-Masterclasses voor hypotheekadviseurs en Erkend Hypothecair "
            "Planners: korte omschrijving, data, locaties, PE-punten en prijs per masterclass.")
    courses = []
    for pos, m in enumerate(visible_items(), start=1):
        course = {"@type": "Course", "name": m["titel"], "url": m["url"], "inLanguage": "nl",
                  "description": m.get("omschrijving") or m["titel"], "provider": NVHP}
        price = price_number(m.get("prijs"))
        if price:
            course["offers"] = {"@type": "Offer", "price": price, "priceCurrency": "EUR",
                                "category": "Paid", "url": m["url"]}
        instances = []
        for i in open_instances(m):
            inst = {"@type": "CourseInstance", "courseMode": "onsite", "startDate": i["start_iso"]}
            if i.get("locatie"):
                inst["location"] = {"@type": "Place", "name": i["locatie"],
                                    "address": {"@type": "PostalAddress", "addressCountry": "NL"}}
            if i.get("docent"):
                inst["instructor"] = {"@type": "Person", "name": i["docent"]}
            instances.append(inst)
        if instances:
            course["hasCourseInstance"] = instances
        courses.append({"@type": "ListItem", "position": pos, "item": course})
    graph = [
        {"@type": "CollectionPage", "name": title, "url": DOMAIN + "/masterclasses.html", "description": desc,
         "inLanguage": "nl-NL", "dateModified": DATA.get("updated_on", ""),
         "isPartOf": {"@type": "WebSite", "url": DOMAIN + "/"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Alle boeken", "item": DOMAIN + "/"},
            {"@type": "ListItem", "position": 2, "name": "Masterclasses", "item": DOMAIN + "/masterclasses.html"}]},
        {"@type": "ItemList", "name": "NVHP-Masterclasses", "numberOfItems": len(courses),
         "itemListElement": courses},
    ]
    payload = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    return payload.replace("</", "<\\/")


def apply():
    path = f"{REPO}/masterclasses.html"
    with open(path, encoding="utf-8") as f:
        html = f.read()

    grid_re = re.compile(
        r'<div id="mc-grid" class="mc-grid">.*?</div>\s*\n\s*(?=<p id="mc-stamp")',
        re.DOTALL,
    )
    if START in html:
        block_re = re.compile(re.escape(START) + r'.*?' + re.escape(END), re.DOTALL)
        new_inner = build_grid()
        new_html = block_re.sub(lambda m: new_inner, html)
    else:
        if not grid_re.search(html):
            print("WAARSCHUWING: #mc-grid anker niet gevonden")
            return
        replacement = f'<div id="mc-grid" class="mc-grid">\n{build_grid()}\n    </div>\n\n    '
        new_html = grid_re.sub(replacement, html, count=1)

    jsonld_re = re.compile(r'<script type="application/ld\+json">.*?</script>', re.DOTALL)
    if jsonld_re.search(new_html):
        block = '<script type="application/ld+json">' + build_jsonld() + '</script>'
        new_html = jsonld_re.sub(lambda m: block, new_html, count=1)
    else:
        print("WAARSCHUWING: JSON-LD-blok niet gevonden in masterclasses.html")

    if new_html == html:
        print("geen wijziging (al actueel)")
        return

    with open(path, "w", encoding="utf-8") as f:
        f.write(new_html)
    print(f"masterclasses.html bijgewerkt met {len(DATA['items'])} statische kaarten")


if __name__ == "__main__":
    apply()
