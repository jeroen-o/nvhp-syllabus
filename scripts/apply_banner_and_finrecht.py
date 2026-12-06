#!/usr/bin/env python3
"""
Voegt op alle pagina's toe:
1. De roulerende "Binnenkort"-banner met aankomende masterclasses
   (direct na de header, voor banner.js om te vullen).
2. Een "FinRecht"-link in de header-navigatie en footer, die doorlinkt
   naar https://finrecht.nl/ (NVHP-site met wetgeving, syllabus en
   masterclass-planning).

Idempotent. Run: python3 scripts/apply_banner_and_finrecht.py
"""
REPO = "/home/user/nvhp-syllabus"

NORMAL_PAGES = ["index.html", "boek1.html", "boek2.html", "boek3.html", "boek4.html",
                 "bijlagen.html", "wijzigingen.html", "masterclasses.html", "opleiding.html"]

BANNER_HTML = '<div id="mc-banner" class="mc-banner no-print" hidden></div>\n'
BANNER_SCRIPT = '<script src="banner.js" defer></script>\n'

NAV_OLD = '      <a href="wijzigingen.html">Wijzigingen</a>\n    </nav>'
NAV_NEW = ('      <a href="wijzigingen.html">Wijzigingen</a>\n'
           '      <a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht ↗</a>\n'
           '    </nav>')

FOOTER_OLD = '        <li><a href="wijzigingen.html">Wijzigingenlog</a></li>\n'
FOOTER_NEW = ('        <li><a href="wijzigingen.html">Wijzigingenlog</a></li>\n'
              '        <li><a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht.nl</a></li>\n')


def apply_normal(fname):
    path = f"{REPO}/{fname}"
    with open(path, encoding="utf-8") as f:
        html = f.read()
    changed = False

    if 'id="mc-banner"' not in html:
        if "</header>" not in html:
            print(f"WAARSCHUWING: </header> niet gevonden in {fname}")
        else:
            html = html.replace("</header>", "</header>\n" + BANNER_HTML, 1)
            changed = True

    if 'src="banner.js"' not in html:
        if '<script src="search.js" defer></script>' not in html:
            print(f"WAARSCHUWING: search.js-script-anker niet gevonden in {fname}")
        else:
            html = html.replace(
                '<script src="search.js" defer></script>',
                BANNER_SCRIPT + '<script src="search.js" defer></script>',
                1,
            )
            changed = True

    if 'target="_blank" rel="noopener">FinRecht ↗</a>' not in html:
        if NAV_OLD not in html:
            print(f"WAARSCHUWING: nav-anker niet gevonden in {fname}")
        else:
            html = html.replace(NAV_OLD, NAV_NEW, 1)
            changed = True
        if FOOTER_OLD not in html:
            print(f"WAARSCHUWING: footer-anker niet gevonden in {fname}")
        else:
            html = html.replace(FOOTER_OLD, FOOTER_NEW, 1)
            changed = True

    if changed:
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"toegepast: {fname}")
    else:
        print(f"skip (al toegepast): {fname}")


def apply_404():
    path = f"{REPO}/404.html"
    with open(path, encoding="utf-8") as f:
        html = f.read()
    changed = False

    if 'id="mc-banner"' not in html:
        html = html.replace("<body>", '<body data-root="1">', 1)
        html = html.replace("</header>", '</header>\n<div id="mc-banner" class="mc-banner no-print" hidden></div>\n', 1)
        changed = True

    if 'src="/banner.js"' not in html:
        html = html.replace(
            '<script src="/search.js" defer></script>',
            '<script src="/banner.js" defer></script>\n<script src="/search.js" defer></script>',
            1,
        )
        changed = True

    if "finrecht.nl" not in html:
        html = html.replace(
            '      <a href="/wijzigingen.html">Wijzigingen</a>\n    </nav>',
            '      <a href="/wijzigingen.html">Wijzigingen</a>\n'
            '      <a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht ↗</a>\n'
            '    </nav>',
            1,
        )
        html = html.replace(
            '        <li><a href="/wijzigingen.html">Wijzigingenlog</a></li>\n',
            '        <li><a href="/wijzigingen.html">Wijzigingenlog</a></li>\n'
            '        <li><a href="https://finrecht.nl/" target="_blank" rel="noopener">FinRecht.nl</a></li>\n',
            1,
        )
        changed = True

    if changed:
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print("toegepast: 404.html")
    else:
        print("skip (al toegepast): 404.html")


if __name__ == "__main__":
    for p in NORMAL_PAGES:
        apply_normal(p)
    apply_404()
