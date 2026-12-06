#!/usr/bin/env python3
"""
Voegt een "Hypothecairplanner.nl"-link toe aan de header-navigatie op
alle pagina's (opent in nieuw tabblad). De footer linkt al naar
hypothecairplanner.nl (via het NVHP-contactblok), dus daar wordt niets
aan toegevoegd.

Idempotent. Run: python3 scripts/apply_hypothecairplanner_nav.py
"""
REPO = "/home/user/nvhp-syllabus"
NORMAL_PAGES = ["index.html", "boek1.html", "boek2.html", "boek3.html", "boek4.html",
                 "bijlagen.html", "wijzigingen.html", "masterclasses.html", "opleiding.html"]

NAV_OLD = '<a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht ↗</a>\n    </nav>'
NAV_NEW = ('<a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht ↗</a>\n'
           '      <a href="https://www.hypothecairplanner.nl/" target="_blank" rel="noopener">Hypothecairplanner.nl ↗</a>\n'
           '    </nav>')


def apply_to(fname, nav_old, nav_new):
    path = f"{REPO}/{fname}"
    with open(path, encoding="utf-8") as f:
        html = f.read()

    if "Hypothecairplanner.nl ↗" in html:
        print(f"skip (al toegepast): {fname}")
        return

    if nav_old not in html:
        print(f"WAARSCHUWING: nav-anker niet gevonden in {fname}")
        return

    html = html.replace(nav_old, nav_new, 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"toegepast: {fname}")


if __name__ == "__main__":
    for p in NORMAL_PAGES:
        apply_to(p, NAV_OLD, NAV_NEW)
    apply_to(
        "404.html",
        '<a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht ↗</a>\n    </nav>',
        '<a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht ↗</a>\n'
        '      <a href="https://www.hypothecairplanner.nl/" target="_blank" rel="noopener">Hypothecairplanner.nl ↗</a>\n'
        '    </nav>',
    )
