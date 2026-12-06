#!/usr/bin/env python3
"""
Verwijdert lopende kopteksten uit de PDF-extractie en zet zinnen die door
een paginagrens in twee alinea's waren geknipt weer aan elkaar.

Koptekst: de hoofdstuktitel die bovenaan elke PDF-pagina stond en aan het
begin van een alinea is beland. Matcht uitsluitend op de exacte
hoofdstuktitels uit het boek zelf (<h3 class="chapter">), met of zonder
spaties, gevolgd door een spatie of het einde van de alinea.
- Alinea's die alleen uit de titel bestaan vervallen.
- Blijft er na de titel alleen tekst in hoofdletters over, dan blijft de
  alinea ongewijzigd (kan een echte tussenkop zijn).

Samenvoegen: begint de tekst na de koptekst met een kleine letter, dan
liep de zin door vanaf de vorige pagina. Die tekst gaat naar de alinea
ervoor (voetnootalinea's van de paginavoet worden overgeslagen en blijven
erna staan). Een afbreekstreepje aan het eind vervalt. Eindigt de alinea
ervoor op . ! ? of :, dan wordt er niet samengevoegd.

Idempotent: na de eerste run zijn er geen kopteksten meer, dus ook geen
samenvoegingen. Run: python3 scripts/remove_running_headers.py [--dry-run]
"""
import re
import sys

REPO = "/home/user/nvhp-syllabus"
PAGES = ["boek1.html", "boek2.html", "boek3.html", "boek4.html"]

CHAPTER_RE = re.compile(r'<h3 class="chapter"[^>]*>(.*?)</h3>')
FOOTNOTE_RE = re.compile(r'\d{1,3}\s')


def is_para(line):
    return line.startswith("<p>") and line.endswith("</p>")


def body_of(line):
    return line[3:-4]


def clean_book(fname, dry_run=False, verbose=False):
    path = f"{REPO}/{fname}"
    with open(path, encoding="utf-8") as f:
        src = f.read()

    titles = {re.sub(r'^\d+\.\s*', '', m.group(1)).strip() for m in CHAPTER_RE.finditer(src)}
    variants = sorted(titles | {t.replace(" ", "") for t in titles}, key=len, reverse=True)
    stats = {"gestript": 0, "verwijderd": 0, "samengevoegd": 0, "overgeslagen": [], "niet_samengevoegd": []}

    out = []
    for line in src.split("\n"):
        variant = None
        if is_para(line):
            body = body_of(line)
            for v in variants:
                if body.startswith(v) and (len(body) == len(v) or body[len(v)] == " "):
                    variant = v
                    break
        if variant is None:
            out.append(line)
            continue

        rest = body[len(variant):].strip()
        if not rest:
            stats["verwijderd"] += 1
            continue
        if not re.search(r'[a-zà-ÿ]', rest):
            stats["overgeslagen"].append(body[:80])
            out.append(line)
            continue

        stats["gestript"] += 1
        if rest[0].islower():
            j = len(out) - 1
            skipped = 0
            while j >= 0 and skipped < 3 and is_para(out[j]) and FOOTNOTE_RE.match(body_of(out[j])):
                j -= 1
                skipped += 1
            target = body_of(out[j]) if j >= 0 and is_para(out[j]) else None
            if target and not re.search(r'[.!?:]$', target) and not FOOTNOTE_RE.match(target):
                if target.endswith("-") and not re.match(r'(en|of)\s', rest):
                    merged = target[:-1] + rest
                else:
                    merged = target + " " + rest
                if verbose:
                    print(f"    {fname} | …{target[-45:]} >< {rest[:35]}")
                out[j] = f"<p>{merged}</p>"
                stats["samengevoegd"] += 1
                continue
            stats["niet_samengevoegd"].append(rest[:60])
        out.append(f"<p>{rest}</p>")

    new_src = "\n".join(out)
    if new_src != src and not dry_run:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_src)
    print(f"{fname}: {stats['gestript']} kopteksten gestript (waarvan {stats['samengevoegd']} samengevoegd "
          f"met de alinea ervoor), {stats['verwijderd']} lege alinea's verwijderd, "
          f"{len(stats['overgeslagen'])} overgeslagen, {len(stats['niet_samengevoegd'])} niet samengevoegd")
    for s in stats["overgeslagen"]:
        print(f"    overgeslagen: {s}")
    for s in stats["niet_samengevoegd"]:
        print(f"    niet samengevoegd: {s}")
    return new_src


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    for p in PAGES:
        clean_book(p, dry_run=dry, verbose="--verbose" in sys.argv)
