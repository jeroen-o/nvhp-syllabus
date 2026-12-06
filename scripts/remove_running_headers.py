#!/usr/bin/env python3
"""
Verwijdert lopende kopteksten uit de PDF-extractie: de hoofdstuktitel die
bovenaan elke PDF-pagina stond en aan het begin van een alinea is beland.

Matcht uitsluitend op de exacte hoofdstuktitels uit het boek zelf
(<h3 class="chapter">), met of zonder spaties, gevolgd door een spatie of
het einde van de alinea. Alinea's die alleen uit de titel bestaan vervallen.
Blijft er na de titel alleen tekst in hoofdletters over, dan blijft de
alinea ongewijzigd (kan een echte tussenkop zijn).

Idempotent. Run: python3 scripts/remove_running_headers.py
"""
import re

REPO = "/home/user/nvhp-syllabus"
PAGES = ["boek1.html", "boek2.html", "boek3.html", "boek4.html"]

CHAPTER_RE = re.compile(r'<h3 class="chapter"[^>]*>(.*?)</h3>')
PARA_RE = re.compile(r'<p>(.*?)</p>\n?', re.S)


def clean_book(fname):
    path = f"{REPO}/{fname}"
    with open(path, encoding="utf-8") as f:
        src = f.read()

    titles = {re.sub(r'^\d+\.\s*', '', m.group(1)).strip() for m in CHAPTER_RE.finditer(src)}
    variants = sorted(titles | {t.replace(" ", "") for t in titles}, key=len, reverse=True)
    stats = {"gestript": 0, "verwijderd": 0, "overgeslagen": []}

    def repl(m):
        body = m.group(1)
        for v in variants:
            if body.startswith(v) and (len(body) == len(v) or body[len(v)] == " "):
                rest = body[len(v):].strip()
                if not rest:
                    stats["verwijderd"] += 1
                    return ""
                if not re.search(r'[a-zà-ÿ]', rest):
                    stats["overgeslagen"].append(body[:80])
                    return m.group(0)
                stats["gestript"] += 1
                return m.group(0).replace(body, rest, 1)
        return m.group(0)

    new_src = PARA_RE.sub(repl, src)
    if new_src != src:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_src)
    print(f"{fname}: {stats['gestript']} gestript, {stats['verwijderd']} lege alinea's verwijderd, "
          f"{len(stats['overgeslagen'])} overgeslagen")
    for s in stats["overgeslagen"]:
        print(f"    overgeslagen: {s}")


if __name__ == "__main__":
    for p in PAGES:
        clean_book(p)
