#!/usr/bin/env python3
"""Zet op de homepage een blok met veelgezochte begrippen uit de woordenlijst (interne links). Idempotent."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = "<!-- wl-promo:start -->", "<!-- wl-promo:end -->"
POPULAIR = ["hypotheek", "hypotheekrente", "annuiteitenhypotheek", "lineaire-hypotheek", "aflossingsvrije-hypotheek",
            "nationale-hypotheek-garantie", "hypotheekrenteaftrek", "eigenwoningforfait", "bijleenregeling",
            "eigenwoningschuld", "rentevaste-periode", "boeterente", "oversluiten", "overbruggingskrediet",
            "leencapaciteit", "loan-to-value", "taxatierapport", "kosten-koper", "erfpacht", "restschuld",
            "starterslening", "overwaarde", "energielabel", "box-3", "erfbelasting", "schenkingsvrijstelling",
            "lijfrente", "pensioen", "zorgplicht", "erkend-hypothecair-planner"]


def main():
    terms = {t["s"]: t["t"] for t in json.load(open(os.path.join(ROOT, "woordenlijst.json"), encoding="utf-8"))}
    links = "".join(f'<li><a href="woordenlijst/{s}.html">{terms[s]}</a></li>' for s in POPULAIR if s in terms)
    block = f'''{START}
<section class="wl-promo" style="max-width:900px; margin:0 auto 32px;">
  <h2>Woordenlijst hypotheken</h2>
  <p>Van annuïteitenhypotheek tot zorgplicht: {len(terms)} begrippen uit de syllabus kort uitgelegd, met per begrip de plaatsen waar het in de boeken wordt behandeld.</p>
  <ul class="wl-chips">{links}</ul>
  <p><a class="wl-promo-all" href="woordenlijst.html">Alle {len(terms)} begrippen A–Z →</a></p>
</section>
{END}
'''
    path = os.path.join(ROOT, "index.html")
    html = open(path, encoding="utf-8").read()
    new = re.sub(re.escape(START) + r".*?" + re.escape(END) + r"\n?", "", html, flags=re.S)
    new = new.replace('<section class="faq-section"', block + '<section class="faq-section"', 1)
    if new != html:
        open(path, "w", encoding="utf-8").write(new)
        print("index.html bijgewerkt")


if __name__ == "__main__":
    main()
