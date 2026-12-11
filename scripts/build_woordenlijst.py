#!/usr/bin/env python3
"""Bouwt de woordenlijst: woordenlijst.html (A-Z), woordenlijst/<slug>.html per begrip
en woordenlijst.json (voor de zoekfunctie).

Bron: scripts/woordenlijst/*.txt, één begrip per regel:
    Begrip | alias1;alias2 | toelichting
Een '!' vóór het begrip betekent: alleen op de aliassen zoeken (begrip zelf is te algemeen).
De vindplaatsen ("waar komt het voor") worden uit de vier boeken afgeleid.
Draaien ná apply_lists.py; daarna apply_seo_geo.py voor de sitemap.
"""
import glob
import html
import json
import os
import re
import shutil
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOMAIN = "https://nvhp-syllabus.nl"
MAX_TERMS = 10000  # geen bovengrens: alle begrippen die in de syllabus voorkomen
THEMES = {
    "01": "Vermogens- en goederenrecht",
    "02": "Familie- en erfrecht",
    "03": "Fiscaliteit",
    "04": "Sociale zekerheid, pensioen en verzekeringen",
    "05": "Hypotheken en financieren",
    "06": "Toezicht en advies",
    "07": "Fiscaliteit",
    "08": "Hypotheken en financieren",
}
BOOKS = {
    1: "Recht en fiscaliteit",
    2: "Planning",
    3: "Financieren",
    4: "De klant in beeld",
}
HEADING_RE = re.compile(
    r'<h2 id="([^"]+)" class="deel">(.*?)</h2>'
    r'|<h3 class="chapter" id="([^"]+)">(.*?)</h3>'
    r'|<h3 id="([^"]+)">(.*?)</h3>'
    r'|<h4 id="([^"]+)">(.*?)</h4>'
)
DEF_HINTS = (" is ", " zijn ", "noemen we", "wordt verstaan", "houdt in", "betekent", "spreken van", "verstaan we")


def esc(s):
    return html.escape(s, quote=True)


def slugify(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def text_of(fragment):
    t = re.sub(r"<figure.*?</figure>", " ", fragment, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t).strip()


def load_sections():
    sections = []
    for num in BOOKS:
        page = open(os.path.join(ROOT, f"boek{num}.html"), encoding="utf-8").read()
        i = page.find('<main class="content">')
        body = page[i:page.find("</main>", i)]
        matches = list(HEADING_RE.finditer(body))
        for k, m in enumerate(matches):
            anchor = m.group(1) or m.group(3) or m.group(5) or m.group(7)
            title = text_of(m.group(2) or m.group(4) or m.group(6) or m.group(8))
            end = matches[k + 1].start() if k + 1 < len(matches) else len(body)
            sections.append({"b": num, "a": anchor, "t": title, "x": text_of(body[m.end():end])})
    return sections


def load_terms():
    terms = []
    for path in sorted(glob.glob(os.path.join(ROOT, "scripts", "woordenlijst", "*.txt"))):
        theme = THEMES[os.path.basename(path)[:2]]
        for line in open(path, encoding="utf-8"):
            if not line.strip():
                continue
            name, aliases, definition = [x.strip() for x in line.rstrip("\n").split("|")]
            bare = not name.startswith("!")
            name = name.lstrip("!")
            names = ([name] if bare else []) + [a for a in aliases.split(";") if a]
            # "Loongerelateerde uitkering (LGU)" -> ook zonder haakjes zoeken
            names += [re.sub(r"\s*\(.*?\)", "", n) for n in names if "(" in n]
            terms.append({"t": name, "names": names, "d": definition, "s": slugify(name), "theme": theme})
    return terms


def pattern(names):
    parts = []
    for n in sorted(set(names), key=len, reverse=True):
        p = re.escape(n)
        if not (n.isupper() or (len(n) <= 4 and n != n.lower())):
            p = "(?i:" + p + ")"
        parts.append(p)
    return re.compile(r"(?<![\w-])(?:" + "|".join(parts) + r")(?![\w])")


def excerpt(term, hits, sections):
    """Kies een zin uit de syllabus waarin het begrip voorkomt, bij voorkeur een omschrijving."""
    best = None
    for idx, _ in hits[:6]:
        sec = sections[idx]
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý‘“])", sec["x"]):
            if not (70 <= len(sent) <= 330) or not term["re"].search(sent):
                continue
            if sum(c.isdigit() for c in sent) > 0.08 * len(sent) or "•" in sent or re.search(r"\d\.\d+\.\d|- \d{1,3} |[a-z]\d{2,3} [a-z]", sent):
                continue
            score = sum(3 for h in DEF_HINTS if h in sent) + (4 if term["re"].search(sent[:60]) else 0)
            if term["t"].lower() in sent.lower():
                score += 6  # het begrip zelf, niet alleen een verwante schrijfwijze
            if best is None or score > best[0]:
                best = (score, sent.strip(), sec)
    return best


def page(title, description, canonical, body, jsonld, crumbs_html):
    tpl = open(os.path.join(ROOT, "404.html"), encoding="utf-8").read()
    head = f"""<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{canonical}">
<meta name="robots" content="index, follow">
<meta name="author" content="Nederlandse Vereniging van Hypothecair Planners (NVHP)">
<meta property="og:type" content="article">
<meta property="og:site_name" content="NVHP · Leergang Hypothecaire Planning">
<meta property="og:locale" content="nl_NL">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{DOMAIN}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>"""
    tpl = re.sub(r"<title>.*?</title>\s*<meta name=\"robots\" content=\"noindex\">", lambda m: head, tpl, flags=re.S)
    search = """    <div class="header-search">
      <form class="header-search-form" id="site-search-form" role="search">
        <input type="search" id="site-search" placeholder="Zoek in alle boeken…" autocomplete="off" aria-label="Zoek in alle boeken">
        <button type="submit" class="header-search-btn">Zoeken</button>
      </form>
      <div id="search-results" class="search-results" hidden></div>
    </div>
"""
    tpl = tpl.replace("    </nav>\n  </div>\n</header>", "    </nav>\n" + search + "  </div>\n</header>", 1)
    main = f'<main class="wl-page">\n<nav class="wl-crumbs" aria-label="Kruimelpad">{crumbs_html}</nav>\n{body}\n</main>\n'
    return re.sub(r'<section class="hero">.*?</section>\n', lambda m: main, tpl, flags=re.S)


def crumbs(items):
    ld = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": DOMAIN + u} for i, (n, u) in enumerate(items)]}
    parts = [f'<a href="{u}">{esc(n)}</a>' for n, u in items[:-1]] + [f"<span>{esc(items[-1][0])}</span>"]
    return ld, " › ".join(parts)


def main():
    sections = load_sections()
    terms = load_terms()
    for t in terms:
        t["re"] = pattern(t["names"])
        hits = [(i, len(t["re"].findall(s["x"])) + 3 * len(t["re"].findall(s["t"]))) for i, s in enumerate(sections)]
        t["hits"] = sorted([h for h in hits if h[1]], key=lambda h: -h[1])
        t["total"] = sum(len(t["re"].findall(s["x"])) for s in sections)
    found = [t for t in terms if t["hits"]]
    dropped = [t["t"] for t in terms if not t["hits"]]
    found.sort(key=lambda t: (-len(t["hits"]), -t["total"]))
    dropped += [t["t"] for t in found[MAX_TERMS:]]
    terms = sorted(found[:MAX_TERMS], key=lambda t: slugify(t["t"]))
    assert len({t["s"] for t in terms}) == len(terms), "dubbele slug"

    # verwante begrippen: overlap in de belangrijkste vindplaatsen
    top = {t["s"]: {i for i, _ in t["hits"][:8]} for t in terms}
    for t in terms:
        rel = sorted(((len(top[t["s"]] & top[o["s"]]), o) for o in terms if o is not t), key=lambda r: -r[0])
        t["rel"] = [o for n, o in rel[:8] if n >= 2]

    out_dir = os.path.join(ROOT, "woordenlijst")
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir)

    for k, t in enumerate(terms):
        url = f"/woordenlijst/{t['s']}.html"
        per_book = {b: 0 for b in BOOKS}
        for i, _ in t["hits"]:
            per_book[sections[i]["b"]] += len(t["re"].findall(sections[i]["x"]))
        books_txt = ", ".join(f"boek {b} ({n}×)" for b, n in per_book.items() if n)
        rows = "\n".join(
            f'  <li><a href="/boek{sections[i]["b"]}.html#{sections[i]["a"]}">{esc(sections[i]["t"])}</a>'
            f'<span class="wl-where">Boek {sections[i]["b"]} — {esc(BOOKS[sections[i]["b"]])}</span></li>'
            for i, _ in t["hits"][:10])
        ex = excerpt(t, t["hits"], sections)
        ex_html = ""
        if ex:
            _, sent, sec = ex
            ex_html = (f'<section class="wl-block"><h2>Zo staat het in de syllabus</h2>\n<blockquote class="wl-quote">'
                       f'<p>{esc(sent)}</p>\n<footer>Boek {sec["b"]} — <a href="/boek{sec["b"]}.html#{sec["a"]}">'
                       f'{esc(sec["t"])}</a></footer></blockquote></section>\n')
        rel_html = ""
        if t["rel"]:
            links = "".join(f'<li><a href="/woordenlijst/{o["s"]}.html">{esc(o["t"])}</a></li>' for o in t["rel"])
            rel_html = f'<section class="wl-block"><h2>Verwante begrippen</h2>\n<ul class="wl-chips">{links}</ul></section>\n'
        prev_t, next_t = terms[k - 1], terms[(k + 1) % len(terms)]
        n_sec = len(t["hits"])
        body = f"""<article class="wl-term">
<p class="wl-kicker">Woordenlijst Hypothecair Planner · <a href="/woordenlijst.html#thema-{slugify(t["theme"])}">{esc(t["theme"])}</a></p>
<h1>{esc(t["t"])}</h1>
<h2 class="wl-q">Wat betekent {esc(t["t"])}?</h2>
<p class="wl-def">{esc(t["d"])}</p>
{ex_html}<section class="wl-block"><h2>Waar komt “{esc(t["t"])}” voor in de syllabus?</h2>
<p>Het begrip komt voor in {n_sec} {'paragraaf' if n_sec == 1 else 'paragrafen'} van de syllabus Leergang Hypothecaire Planning: {books_txt}. De belangrijkste vindplaatsen:</p>
<ol class="wl-places">
{rows}
</ol></section>
{rel_html}<p class="wl-note">De toelichting is een korte, algemene omschrijving bij de syllabus (editie 2025). Bedragen, percentages en voorwaarden wijzigen regelmatig; de tekst van de syllabus en de actuele wet- en regelgeving zijn leidend.</p>
<nav class="wl-prevnext" aria-label="Vorige en volgende begrip">
<a href="/woordenlijst/{prev_t["s"]}.html">← {esc(prev_t["t"])}</a>
<a href="/woordenlijst.html">Alle begrippen A–Z</a>
<a href="/woordenlijst/{next_t["s"]}.html">{esc(next_t["t"])} →</a>
</nav>
</article>"""
        bc, bc_html = crumbs([("Syllabus", "/"), ("Woordenlijst", "/woordenlijst.html"), (t["t"], url)])
        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "DefinedTerm", "@id": DOMAIN + url, "name": t["t"], "description": t["d"], "url": DOMAIN + url,
             "inLanguage": "nl", "inDefinedTermSet": {"@type": "DefinedTermSet", "@id": DOMAIN + "/woordenlijst.html",
                                                       "name": "Woordenlijst Hypothecair Planner"}},
            bc]}
        desc = f"{t['t']}: {t['d']}"
        if len(desc) < 120:
            desc += " Met vindplaatsen in de NVHP-syllabus Leergang Hypothecaire Planning."
        html_page = page(f"{t['t']}: betekenis en uitleg | Woordenlijst hypotheken (NVHP)", desc[:300], DOMAIN + url, body, ld, bc_html)
        open(os.path.join(out_dir, t["s"] + ".html"), "w", encoding="utf-8").write(html_page)

    # A-Z-overzicht
    letters = {}
    for t in terms:
        c = slugify(t["t"])[0].upper()
        letters.setdefault("0–9" if c.isdigit() else c, []).append(t)
    az = "".join(f'<a href="#letter-{slugify(L) or "0-9"}">{L}</a>' for L in letters)
    groups = ""
    for L, items in letters.items():
        lis = "\n".join(f'  <div class="wl-item"><dt><a href="/woordenlijst/{t["s"]}.html">{esc(t["t"])}</a></dt>'
                        f'<dd>{esc(t["d"])}</dd></div>' for t in items)
        groups += f'<section class="wl-letter" id="letter-{slugify(L) or "0-9"}"><h2>{L}</h2>\n<dl>\n{lis}\n</dl></section>\n'
    themes = {}
    for t in terms:
        themes.setdefault(t["theme"], []).append(t)
    theme_nav = "".join(f'<a href="#thema-{slugify(n)}">{esc(n)} ({len(v)})</a>' for n, v in themes.items())
    theme_html = "".join(
        f'<section class="wl-theme" id="thema-{slugify(n)}"><h3>{esc(n)}</h3>\n<ul class="wl-chips">'
        + "".join(f'<li><a href="/woordenlijst/{t["s"]}.html">{esc(t["t"])}</a></li>' for t in v) + "</ul></section>\n"
        for n, v in themes.items())
    body = f"""<header class="wl-head">
<h1>Woordenlijst hypotheken en financiële planning</h1>
<p>De {len(terms)} belangrijkste begrippen uit de syllabus Leergang Hypothecaire Planning (NVHP, editie 2025), van A tot Z. Elk begrip heeft een eigen pagina met een korte toelichting en de plaatsen waar het in de vier boeken wordt behandeld.</p>
<nav class="wl-az" aria-label="Ga naar letter">{az}</nav>
<nav class="wl-themes" aria-label="Ga naar thema">{theme_nav}</nav>
</header>
{groups}
<section class="wl-themes-block"><h2>Begrippen per thema</h2>
{theme_html}</section>"""
    bc, bc_html = crumbs([("Syllabus", "/"), ("Woordenlijst", "/woordenlijst.html")])
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "DefinedTermSet", "@id": DOMAIN + "/woordenlijst.html", "name": "Woordenlijst Hypothecair Planner",
         "description": f"{len(terms)} begrippen uit de syllabus Leergang Hypothecaire Planning (NVHP) met toelichting en vindplaatsen.",
         "inLanguage": "nl", "url": DOMAIN + "/woordenlijst.html",
         "publisher": {"@type": "Organization", "name": "Nederlandse Vereniging van Hypothecair Planners (NVHP)"},
         "hasDefinedTerm": [{"@type": "DefinedTerm", "name": t["t"], "url": f"{DOMAIN}/woordenlijst/{t['s']}.html"} for t in terms]},
        bc]}
    index_html = page(f"Woordenlijst hypotheken en financiële planning — {len(terms)} begrippen A–Z | NVHP",
                      f"Hypotheekbegrippen uitgelegd: {len(terms)} begrippen over hypotheken, fiscaliteit eigen woning, erfrecht, pensioen en Wft, van A tot Z. Per begrip de betekenis en de vindplaatsen in de NVHP-syllabus voor de Hypothecair Planner.",
                      DOMAIN + "/woordenlijst.html", body, ld, bc_html)
    open(os.path.join(ROOT, "woordenlijst.html"), "w", encoding="utf-8").write(index_html)

    with open(os.path.join(ROOT, "woordenlijst.json"), "w", encoding="utf-8") as f:
        json.dump([{"t": t["t"], "s": t["s"], "d": t["d"]} for t in terms], f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(terms)} begrippen geschreven; niet opgenomen ({len(dropped)}): {', '.join(dropped)}")


if __name__ == "__main__":
    main()
