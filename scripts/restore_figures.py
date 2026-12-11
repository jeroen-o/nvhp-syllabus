#!/usr/bin/env python3
"""Tweede herstelronde voor tabellen en schema's, op basis van exacte posities in de bron-PDF.

Voor elk blok platgeslagen alinea's (kolomwit of een reeks losse fragmenten) wordt de plek in
de PDF opgezocht (cijfers gemaskeerd, zodat geactualiseerde bedragen matchen). Daarna:
  1. regelmatige tabel  -> HTML-tabel; kolommen uit de x-posities van de woorden,
                           celinhoud uit de HTML (dus inclusief actualisaties);
  2. anders, als er op die plek een tekening staat (lijnen/vlakken/krommen)
                        -> uitsnede van de PDF als afbeelding in figuren/, met de oorspronkelijke
                           tekst inklapbaar eronder. Alleen als de cijfers in de HTML gelijk zijn
                           aan die in de PDF (anders zou de afbeelding verouderde bedragen tonen).
Er verdwijnt geen tekst. Idempotent. Vereist pdfplumber en pdftoppm.
Draaien ná restore_tables.py; daarna build_search_index.py en build_woordenlijst.py.
"""
import html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Bron-PDF's: standaard bron/ in de repository; met SYLLABUS_BRON een map buiten de repository
BRON = os.environ.get("SYLLABUS_BRON")


def bron(rel):
    return os.path.join(BRON, os.path.basename(rel)) if BRON else os.path.join(ROOT, rel)


CACHE = os.path.join(ROOT, "scripts", ".cache")
FIG_DIR = os.path.join(ROOT, "figuren")
BOOKS = {
    1: "bron/boek1-recht-en-fiscaliteit.pdf",
    2: "bron/boek2-planning.pdf",
    3: "bron/boek3-financieren.pdf",
    4: "bron/boek4-de-klant-in-beeld.pdf",
}
DPI = 170
VERBOSE = "--verbose" in sys.argv
COL_GAP = 8.0     # punten: minimale witruimte tussen kolommen
WORD_GAP = 6.0    # punten: woorden dichter bij elkaar horen in dezelfde cel


def norm(s):
    return re.sub(r"\s+", "", html.unescape(s).replace("﻿", ""))


def key(s):
    return re.sub(r"\d", "#", norm(s))


def load_pages(num):
    # cache hoort bij precies deze PDF (grootte in de naam), zodat een nieuwe editie niet de oude posities gebruikt
    path = os.path.join(CACHE, f"words{num}-{os.path.getsize(bron(BOOKS[num]))}.json")
    if os.path.exists(path):
        return json.load(open(path))
    import pdfplumber
    pages = []
    with pdfplumber.open(bron(BOOKS[num])) as pdf:
        for pg in pdf.pages:
            W, H = pg.width, pg.height
            words = [w for w in pg.extract_words(x_tolerance=1.5, y_tolerance=2)
                     if w.get("upright", True) and 30 < w["top"] < H - 30]
            lines = []
            for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
                item = [round(w["x0"], 1), round(w["x1"], 1), w["text"]]
                if lines and abs(lines[-1]["top"] - w["top"]) < 3.5:
                    lines[-1]["w"].append(item)
                    lines[-1]["bottom"] = max(lines[-1]["bottom"], round(w["bottom"], 1))
                else:
                    lines.append({"top": round(w["top"], 1), "bottom": round(w["bottom"], 1), "w": [item]})
            for l in lines:
                l["w"].sort()
            draw = []
            for kind in ("lines", "rects", "curves"):
                for o in getattr(pg, kind):
                    small = o["x1"] - o["x0"] < 20 and o["bottom"] - o["top"] < 20
                    edge = o["x0"] < 35 or o["x1"] > W - 35 or o["top"] < 35 or o["bottom"] > H - 35
                    if small and edge:
                        continue  # snijtekens
                    draw.append([round(o["x0"], 1), round(o["top"], 1), round(o["x1"], 1), round(o["bottom"], 1)])
            imgs = [[round(i["x0"], 1), round(i["top"], 1), round(i["x1"], 1), round(i["bottom"], 1)] for i in pg.images]
            pages.append({"W": W, "H": H, "lines": lines, "draw": draw, "img": imgs})
    os.makedirs(CACHE, exist_ok=True)
    json.dump(pages, open(path, "w"))
    return pages


def fragment(text):
    """Alinea die eruitziet als een stuk tabel of figuur."""
    t = html.unescape(text).rstrip()
    if "•" in t or re.match(r"\d+(\.\d+){2,}\s", t):
        return False  # opsomming of subkop
    t2 = re.sub(r" {3,}\d{1,3}$", "", t)
    if re.match(r"\d{1,3} [A-Z]", t2) and len(t2) < 200 and not re.search(r"\S {3,}\S", t2):
        return False  # voetnoot
    if re.search(r"\S {3,}\S", t2):
        return True
    return len(t) <= 48 and not re.search(r"[.;:?!]$", t)


def split_cells(row, pos, size=None):
    """Woorden van één regel groeperen tot cellen: [x0, x1, beginpositie in de tekst zonder spaties]."""
    cells = []
    prev = ""
    for x0, x1, text in row:
        glue = prev in ("€", "-/-") and re.match(r"[\d€]", text) and x0 - cells[-1][1] < 60
        prev = text
        if cells and (x0 - cells[-1][1] < WORD_GAP or glue):
            cells[-1][1] = max(cells[-1][1], x1)
        else:
            cells.append([x0, x1, pos])
        pos += size(text) if size else len(norm(text))
    return cells, pos


def columns(rows_cells):
    """Kolommen opbouwen vanuit de smalste cellen; een cel die twee kolommen raakt, overspant ze."""
    cols = []
    for x0, x1 in sorted(((c[0], c[1]) for r in rows_cells for c in r), key=lambda c: c[1] - c[0]):
        hit = [k for k, (a, b) in enumerate(cols) if x0 < b - 1 and x1 > a + 1]
        if not hit:
            cols.append([x0, x1])
        elif len(hit) == 1:
            cols[hit[0]] = [min(cols[hit[0]][0], x0), max(cols[hit[0]][1], x1)]
    return sorted(cols)


WHY = [0]


def why(code):
    WHY[0] = code
    return None


def build_table(rows, tokens, size=None):
    """Geeft rijen van cellen (tekst, colspan) of None. Met size: tokens lopen één-op-één met de PDF-woorden."""
    rows_cells, pos = [], 0
    for r in rows:
        cells, pos = split_cells(r, pos, size)
        rows_cells.append(cells)
    # HTML-woorden aan cellen koppelen via hun positie in de tekst zonder spaties
    starts = sorted(c[2] for r in rows_cells for c in r)
    bucket, tpos, k = {st: [] for st in starts}, 0, 0
    for tok in tokens:
        while k + 1 < len(starts) and starts[k + 1] <= tpos:
            k += 1
        bucket[starts[k]].append(tok)
        tpos += size(tok) if size else len(norm(tok))
    if tpos != pos:
        return why(1)
    cols = columns(rows_cells)
    if not 2 <= len(cols) <= 9:
        return why(2)
    table = []
    for r in rows_cells:
        line = [["", 1] for _ in cols]
        for x0, x1, st in r:
            hit = [k for k, (a, b) in enumerate(cols) if x0 < b - 1 and x1 > a + 1]
            if not hit:
                return why(3)
            text = " ".join(bucket[st])
            cell = line[hit[0]]
            cell[0] = (cell[0] + " " + text).strip()
            cell[1] = max(cell[1], hit[-1] - hit[0] + 1)
        table.append(line)
    # kolommen samenvoegen die nooit tegelijk gevuld zijn en door een cel worden overspannen
    k = 0
    while k + 1 < len(cols):
        both = any(r[k][0] and r[k][1] == 1 and r[k + 1][0] for r in table)
        bridged = any(r[k][0] and r[k][1] > 1 for r in table)
        if bridged and not both:
            for r in table:
                a, b = r[k], r.pop(k + 1)
                r[k] = [(a[0] + " " + b[0]).strip(), max(1, max(a[1] - 1, 1) if a[0] else b[1])]
            cols.pop(k + 1)
        else:
            k += 1
    if len(cols) < 2:
        return why(13)
    # vervolgregel van één cel hoort bij de cel erboven
    merged = []
    for r in table:
        filled = [k for k, c in enumerate(r) if c[0]]
        if merged and len(filled) == 1 and filled[0] > 0 and merged[-1][filled[0]][0] and r[filled[0]][1] == 1 \
                and not re.fullmatch(r"[€\u00a0 ]*-?[\d.,]+ ?%?( ?[+-]|-/-)?", r[filled[0]][0]):
            merged[-1][filled[0]][0] += " " + r[filled[0]][0]
        else:
            merged.append(r)
    table = merged
    for r in table:  # een overspanning stopt bij de eerstvolgende gevulde cel
        for k, c in enumerate(r):
            n = 1
            while n < c[1] and k + n < len(r) and not r[k + n][0]:
                n += 1
            c[1] = n if c[0] else 1
    plain = [[c[0] for c in row] for row in table]
    cells = [c for row in plain for c in row]
    data = [row for row in plain if sum(1 for c in row if c) >= 2]
    if len(data) < 2 or len(data) < 0.5 * len(plain):
        return why(4)
    covered = sum(c[1] if c[0] else 0 for row in table for c in row)
    empty = 1 - covered / len(cells)
    digit_rows = sum(1 for row in data if any(re.search(r"\d", c) for c in row)) / len(data)
    if digit_rows < 0.5:
        return why(5)  # schema of tekstkolommen, geen cijfertabel
    if sum(1 for c in cells if re.search(r"\d (€ )?\d", re.sub(r"\d{1,2} [a-z]+ \d{4}", "", c))) >= 2:
        return why(6)  # samengevallen cijferkolommen
    if len(data) == 2 and not re.search(r"[€%]", " ".join(cells)):
        return why(7)
    if len(cols) >= 4 and any(re.search(r"[a-z] \d[\d.]*$", c) for c in cells):
        return why(14)  # label en bedrag in één cel: kolommen niet zuiver
    if any(re.fullmatch(r"[€ ]*[\d.,]+", row[0]) and not any(row[1:]) for row in plain[1:]) and len(cols) >= 3:
        return why(15)  # los bedrag zonder kolom: positie in de PDF onbetrouwbaar
    if len(cols) >= 5 and empty > 0.45:
        return why(8)
    if max(len(c) for c in cells) > 90:
        return why(9)
    if all(re.fullmatch(r"[a-z0-9–-]{1,2}\.?", row[0]) for row in data):
        return why(10)
    for k in range(len(cols)):
        col = [row[k] for row in plain if row[k]]
        if len(col) == 1 and re.fullmatch(r"\d{1,3}", col[0]):
            return why(11)  # paginanummer
    if sum(1 for row in plain if re.match(r"\d{1,3}$", row[0]) and re.match(r"(A ?rt\.|Zie|HR|Kamerstukken|Besluit|Wet|Stb)", row[1])) >= 2:
        return why(12)  # voetnoten
    return table


def render_table(table):
    def td(tag, cell):
        text = re.sub(r"€ (?=\d)", "€\u00a0", cell[0])
        num = ' class="num"' if re.fullmatch(r"[€\u00a0 ]*-?[\d.,]+ ?%?( ?[+-]|-/-)?", text) else ""
        span = f' colspan="{cell[1]}"' if cell[1] > 1 else ""
        return f"<{tag}{span}{num}>{text}</{tag}>"

    def skip(row):  # cellen onder een colspan weglaten
        out, hide = [], 0
        for cell in row:
            if hide:
                hide -= 1
                continue
            out.append(cell)
            hide = cell[1] - 1
        return out

    lead = []
    while len(table) > 2 and sum(1 for c in table[0] if c[0]) == 1 and re.search(r"[.:]$", "".join(c[0] for c in table[0])):
        lead.append("<p>" + "".join(c[0] for c in table.pop(0)) + "</p>")
    tail = []
    while len(table) > 2 and sum(1 for c in table[-1] if c[0]) == 1 and len("".join(c[0] for c in table[-1])) > 50:
        tail.insert(0, "<p>" + "".join(c[0] for c in table.pop()) + "</p>")
    out = lead + ['<div class="tbl-wrap"><table class="tbl">', "<tbody>"]
    for row in table:
        filled = [c for c in row if c[0]]
        if len(filled) == 1 and not re.search(r"\d{3}", filled[0][0]):
            out.append(f'<tr><th colspan="{len(row)}">{filled[0][0]}</th></tr>')
        else:
            out.append("<tr>" + "".join(td("td", c) for c in skip(row)) + "</tr>")
    out.append("</tbody></table></div>")
    return "\n".join(out + tail)


def figure_box(page, lines):
    """Uitsnede: de tekstregels plus de tekeningen die eraan raken en de korte bijschriften daarbinnen."""
    x0 = min(w[0] for l in lines for w in l["w"])
    x1 = max(w[1] for l in lines for w in l["w"])
    top, bottom = min(l["top"] for l in lines), max(l["bottom"] for l in lines)
    H, W = page["H"], page["W"]
    objs = [[o[0], max(o[1], 40), o[2], min(o[3], H - 62)] for o in page["draw"] + page["img"]
            if o[3] > 40 and o[1] < H - 62
            # paginavullende achtergrondvlakken (web-editie) zijn geen onderdeel van een figuur
            and not (o[3] - o[1] > 0.6 * H and o[2] - o[0] > 0.8 * W)]
    body = max((l["w"][-1][1] - l["w"][0][0] for l in page["lines"]), default=0)
    labels = [(l["w"][0][0], l["top"], l["w"][-1][1], l["bottom"]) for l in page["lines"]
              if l["w"][-1][1] - l["w"][0][0] < 0.6 * body and 40 < l["top"] < H - 62]
    used, used_l, changed = set(), set(), True
    while changed:
        changed = False
        for k, (a, t, b, u) in enumerate(objs):
            if k not in used and t <= bottom + 14 and u >= top - 14 and a <= x1 + 14 and b >= x0 - 14:
                used.add(k)
                x0, x1, top, bottom = min(x0, a), max(x1, b), min(top, t), max(bottom, u)
                changed = True
        if used:
            for k, (a, t, b, u) in enumerate(labels):
                if k not in used_l and t <= bottom + 12 and u >= top - 12 and a >= x0 - 30 and b <= x1 + 30:
                    used_l.add(k)
                    x0, x1, top, bottom = min(x0, a), max(x1, b), min(top, t), max(bottom, u)
                    changed = True
    return len(used), (max(x0 - 6, 0), max(top - 6, 0), min(x1 + 6, W), min(bottom + 6, H))


def crop(num, pno, box, name):
    os.makedirs(FIG_DIR, exist_ok=True)
    s = DPI / 72
    x, y, w, h = (int(box[0] * s), int(box[1] * s), int((box[2] - box[0]) * s), int((box[3] - box[1]) * s))
    base = os.path.join(FIG_DIR, name)
    subprocess.run(["pdftoppm", "-r", str(DPI), "-f", str(pno + 1), "-l", str(pno + 1), "-x", str(x), "-y", str(y),
                    "-W", str(w), "-H", str(h), "-png", "-singlefile", bron(BOOKS[num]), base],
                   check=True, capture_output=True)
    return w, h


def process(num, dry):
    path = os.path.join(ROOT, f"boek{num}.html")
    src = open(path, encoding="utf-8").read().split("\n")
    pages = load_pages(num)
    flat = [(p, l) for p, pg in enumerate(pages) for l in pg["lines"]]
    keys = [key("".join(w[2] for w in l["w"])) for _, l in flat]
    first = {}
    for i, k in enumerate(keys):
        first.setdefault(k[:10], []).append(i)

    uniq = {}
    for n, k in enumerate(keys):
        if len(k) >= 30:
            uniq[k[:30]] = -1 if k[:30] in uniq else n
    pairs = []
    for r, line in enumerate(src):
        m = re.match(r"<(p|li|h\d)[^>]*>(.*)", line)
        if m:
            n = uniq.get(key(re.sub(r"<[^>]+>", "", m.group(2)))[:30], -1)
            if n >= 0:
                pairs.append((r, n))
    # langste oplopende reeks: (regel in HTML, regel in PDF)
    import bisect
    tails, idx, back = [], [], [None] * len(pairs)
    for q, (_, n) in enumerate(pairs):
        pos = bisect.bisect_left(tails, n)
        if pos == len(tails):
            tails.append(n)
            idx.append(q)
        else:
            tails[pos], idx[pos] = n, q
        back[q] = idx[pos - 1] if pos else None
    sync, q = [], idx[-1] if idx else None
    while q is not None:
        sync.append(pairs[q])
        q = back[q]
    sync.reverse()
    if VERBOSE:
        print(f"  synchronisatiepunten: {len(sync)} van {len(pairs)}")

    def window(r0, r1):
        before = [n for r, n in sync if r < r0]
        after = [n for r, n in sync if r > r1]
        return (before[-1] if before else 0) - 80, (after[0] if after else len(keys)) + 80

    def hits_for(text):
        target = key(text)
        if not target:
            return []
        starts = first.get(target[:10], []) if len(target) >= 10 else [i for i, k in enumerate(keys) if k and target.startswith(k)]
        found = []
        for i in starts:
            acc, n = "", i
            while n < len(keys) and n - i < 60 and keys[n] and target.startswith(acc + keys[n]):
                acc += keys[n]
                n += 1
                if acc == target:
                    found.append((i, n))
                    break
        return found

    stats = {"blokken": 0, "tabellen": 0, "afbeeldingen": 0, "cijfers gewijzigd": 0, "geen tekening": 0, "niet gevonden": 0, "vervolg": 0}
    out, i = [], 0
    boxes = [(int(a) - 1, (0, int(b), 0, int(c)))
             for a, b, c in re.findall(rf"figuren/boek{num}-p(\d+)-y(\d+)-(\d+)\.png", "\n".join(src))]
    is_p = lambda s: s.startswith("<p>") and s.endswith("</p>")
    inside = False  # binnen een eerder geplaatste figuur niets meer aanraken
    while i < len(src):
        if "<details" in src[i]:
            inside = True
        if "</details>" in src[i]:
            inside = False
        if inside or not (is_p(src[i]) and fragment(src[i][3:-4])):
            out.append(src[i])
            i += 1
            continue
        j = i
        while j < len(src) and is_p(src[j]) and fragment(src[j][3:-4]):
            j += 1
        block = list(range(i, j))
        multi = any(re.search(r"\S {3,}\S", html.unescape(src[k][3:-4])) for k in block)
        if not multi and len(block) < 3:
            out.extend(src[i:j])
            i = j
            continue
        stats["blokken"] += 1
        # keten van opeenvolgende PDF-regels zoeken, te beginnen bij de alinea met de minste kandidaten
        w_lo, w_hi = window(i, j)
        cand = {k: [h for h in hits_for(src[k][3:-4]) if w_lo <= h[0] <= w_hi] for k in block}
        anchors = [k for k in block if cand[k]]
        if not anchors:
            stats["niet gevonden"] += 1
            out.extend(src[i:j])
            i = j
            continue
        a = min(anchors, key=lambda k: (not re.search(r"\S {3,}\S", html.unescape(src[k])), len(cand[k]), -len(src[k])))
        chain = {a: cand[a][0]}
        for k in range(a + 1, j):  # vooruit
            prev = chain.get(k - 1)
            nxt = next((h for h in cand[k] if prev and 0 <= h[0] - prev[1] <= 2), None)
            if not nxt:
                break
            chain[k] = nxt
        for k in range(a - 1, i - 1, -1):  # achteruit
            nxt = chain.get(k + 1)
            prv = next((h for h in cand[k] if nxt and 0 <= nxt[0] - h[1] <= 2), None)
            if not prv:
                break
            chain[k] = prv
        ks = sorted(chain)
        lo, hi = chain[ks[0]][0], chain[ks[-1]][1]
        idx = [n for k in ks for n in range(*chain[k])]
        pset = {flat[n][0] for n in idx}
        out.extend(src[i:ks[0]])
        done = False
        if len(pset) == 1 and (len(ks) >= 2 or multi):
            pno = flat[lo][0]
            lines = [flat[n][1] for n in idx]
            texts = [html.unescape(src[k][3:-4]) for k in ks]
            tokens = [html.escape(t, quote=False) for text in texts for t in text.split()]
            WHY[0] = 0
            table = build_table([l["w"] for l in lines], tokens)
            if table:
                out.append(render_table(table))
                stats["tabellen"] += 1
                done = True
            else:
                n_draw, box = figure_box(pages[pno], lines)
                same = norm("".join(texts)) == norm("".join(w[2] for l in lines for w in l["w"]))
                size = box[3] - box[1]
                if n_draw < 3 or size < 45:
                    stats["geen tekening"] += 1
                elif not same:
                    stats["cijfers gewijzigd"] += 1
                elif any(q == pno and min(box[3], b[3]) - max(box[1], b[1]) > 0.5 * (box[3] - box[1]) for q, b in boxes):
                    # zelfde figuur als de vorige uitsnede: alleen de tekst inklapbaar maken
                    out.append('<details class="fig-more"><summary>Tekst van de figuur hierboven (vervolg)</summary>\n'
                               + "\n".join(src[k] for k in ks) + "\n</details>")
                    stats["vervolg"] += 1
                    done = True
                else:
                    boxes.append((pno, box))
                    name = f"boek{num}-p{pno + 1:03d}-y{int(box[1]):03d}-{int(box[3]):03d}"
                    w, h = (0, 0) if dry else crop(num, pno, box, name)
                    alt = html.escape(re.sub(r"\s+", " ", " ".join(texts))[:140], quote=True)
                    paras = "\n".join(src[k] for k in ks)
                    out.append(f'<figure class="fig fig-img"><img src="figuren/{name}.png" width="{w}" height="{h}" '
                               f'loading="lazy" alt="Figuur uit de syllabus: {alt}">\n'
                               f'<details><summary>Tekst van deze figuur</summary>\n{paras}\n</details></figure>')
                    stats["afbeeldingen"] += 1
                    done = True
        if VERBOSE:
            print(f"  [{'ok' if done else 'x' + str(WHY[0])}] r{ks[0] + 1} n={len(ks)}/{j - i} p={sorted(pset)} multi={multi} | "
                  + " ¶ ".join(html.unescape(src[k][3:-4])[:60] for k in ks[:4]))
        if not done:
            out.extend(src[k] for k in ks)
        out.extend(src[ks[-1] + 1:j])
        i = j
    if not dry:
        open(path, "w", encoding="utf-8").write("\n".join(out))
    return stats


def bn(text):
    """Alleen letters, cijfers, € en %, zonder accenten: ongevoelig voor PDF-eigenaardigheden."""
    import unicodedata
    t = unicodedata.normalize("NFKD", html.unescape(text))
    return "".join(c for c in t if c.isalnum() or c in "€%")


def mask(text):
    return re.sub(r"\d", "#", text)


FOOTNOTE = re.compile(r"\d{1,3}\s+([A-Z] ?[a-z]+\.?\s|[a-z]{2,}\.? .*\b[A-Z] \d)")


def table_like(text):
    """Alinea met meerdere kolomwitruimtes die geen voetnoot of opsomming is."""
    t = html.unescape(text)
    gaps = len(re.findall(r"\S[ \t]{3,}\S", t))
    if gaps < 2 or "•" in t or re.match(r"[–-]\s", t) or re.match(r"\d+(\.\d+){2,}\s", t):
        return False
    if re.match(r"\d{1,3}\s+\S", t) and not re.search(r"[€%]", t) and re.search(r"(BW|Wft|IB|SW|AWR|WIA|AOW|BGfo|ECLI|nr\.|art\.|blz\.)", t):
        return False  # voetnoten
    return gaps / max(1, len(t.split())) > 0.08


def process_bag(num, dry):
    """Tweede slag: alinea's waarvan de woordvolgorde afwijkt van de PDF-regels.

    De plek wordt gezocht op exact dezelfde tekens (inclusief cijfers); de tabel wordt daarna
    volledig uit de PDF-woorden opgebouwd, zodat er geen bedrag kan verschuiven.
    """
    from collections import Counter
    path = os.path.join(ROOT, f"boek{num}.html")
    src = open(path, encoding="utf-8").read().split("\n")
    pages = load_pages(num)
    flat = [(p, l) for p, pg in enumerate(pages) for l in pg["lines"]]
    texts = [bn("".join(w[2] for w in l["w"])) for _, l in flat]
    masked = [mask(t) for t in texts]
    uniq = {}
    for n, t in enumerate(masked):
        if len(t) >= 30:
            uniq[t[:30]] = -1 if t[:30] in uniq else n
    sync = []
    for r, line in enumerate(src):
        m = re.match(r"<(p|li|h\d)[^>]*>(.*)", line)
        if m:
            n = uniq.get(mask(bn(re.sub(r"<[^>]+>", "", m.group(2))))[:30], -1)
            if n >= 0:
                sync.append((r, n))
    stats = {"tabellen": 0, "afbeeldingen": 0, "kandidaten": 0, "niet gevonden": 0, "geen tabel": 0, "waarvan cijfers geactualiseerd": 0}
    boxes = [(int(a) - 1, (0, int(b), 0, int(c)))
             for a, b, c in re.findall(rf"figuren/boek{num}-p(\d+)-y(\d+)-(\d+)\.png", "\n".join(src))]
    out, inside = [], False
    for r, line in enumerate(src):
        if "<details" in line:
            inside = True
        if "</details>" in line:
            inside = False
        if inside or not (line.startswith("<p>") and line.endswith("</p>") and table_like(line[3:-4])):
            out.append(line)
            continue
        stats["kandidaten"] += 1
        hit, exact = None, True
        before = [n for q, n in sync if q < r]
        after = [n for q, n in sync if q > r]
        lo = max(0, (sorted(before)[-min(len(before), 3)] if before else 0) - 120)
        hi = min(len(flat), (after[min(len(after) - 1, 2)] if after else len(flat)) + 120)
        if hi <= lo:
            lo, hi = 0, len(flat)
        for source in (texts, masked):  # eerst exact, dan met gemaskeerde cijfers (geactualiseerde bedragen)
            target = bn(line[3:-4]) if source is texts else mask(bn(line[3:-4]))
            want, size = Counter(target), len(target)
            for a in range(lo, hi):
                if source[a][:1] not in want:
                    continue
                got, n, b = Counter(), 0, a
                while b < hi and n < size and flat[b][0] == flat[a][0]:
                    got.update(source[b])
                    n += len(source[b])
                    b += 1
                if n == size and got == want:
                    hit = (a, b)
                    break
            if hit:
                exact = source is texts
                break
        if not hit:
            stats["niet gevonden"] += 1
            if VERBOSE:
                print("  [bag nf]", r + 1, html.unescape(line[3:90]))
            out.append(line)
            continue
        pno = flat[hit[0]][0]
        lines = [flat[n][1] for n in range(*hit)]
        rows = []  # regels op (bijna) dezelfde hoogte horen bij één tabelrij
        for l in lines:
            if rows and abs(l["top"] - rows[-1][0]) < 6:
                rows[-1][1].extend(l["w"])
                rows[-1][1].sort()
            else:
                rows.append([l["top"], list(l["w"])])
        rows = [r_[1] for r_ in rows]
        # elk PDF-woord krijgt de tekst van het overeenkomstige woord op de website
        pool = {}
        for tok in html.unescape(line[3:-4]).split():
            pool.setdefault(mask(bn(tok)), []).append(html.escape(tok, quote=False))
        tokens, ok = [], True
        for r_ in rows:
            for w in r_:
                k = mask(bn(w[2]))
                if pool.get(k):
                    tokens.append(pool[k].pop(0))
                elif not k:
                    tokens.append("")
                elif exact and "\ufffd" not in w[2]:
                    tokens.append(html.escape(w[2], quote=False))
                else:
                    ok = False
        left = "".join(bn(t) for v in pool.values() for t in v)
        built = Counter("".join(bn(t) for t in tokens))
        if not ok or built != Counter(bn(line[3:-4])):
            stats["geen tabel"] += 1
            if VERBOSE:
                print("  [bag woorden]", r + 1, html.unescape(line[3:90]), "| rest:", left[:40])
            out.append(line)
            continue
        WHY[0] = 0
        table = build_table(rows, tokens, size=lambda _t: 1)
        if table and figure_box(pages[pno], lines)[0] >= 10:
            table = None  # veel tekenwerk op deze plek: het is een figuur
        if table and any(re.search(r"\d[\d.,]* (-/- ?)?\d[\d.]{3,}", c[0]) for row in table for c in row):
            table = None  # twee bedragen in één cel
        if table:
            out.append(render_table(table))
            stats["tabellen"] += 1
            stats["waarvan cijfers geactualiseerd"] += 0 if exact else 1
            continue
        n_draw, box = figure_box(pages[pno], lines)
        dup = any(q == pno and min(box[3], b[3]) - max(box[1], b[1]) > 0.5 * (box[3] - box[1]) for q, b in boxes)
        if n_draw >= 3 and box[3] - box[1] >= 45 and not dup and exact:
            boxes.append((pno, box))
            name = f"boek{num}-p{pno + 1:03d}-y{int(box[1]):03d}-{int(box[3]):03d}"
            w, h = (0, 0) if dry else crop(num, pno, box, name)
            alt = html.escape(re.sub(r"\s+", " ", html.unescape(line[3:-4]))[:140], quote=True)
            out.append(f'<figure class="fig fig-img"><img src="figuren/{name}.png" width="{w}" height="{h}" '
                       f'loading="lazy" alt="Figuur uit de syllabus: {alt}">\n'
                       f'<details><summary>Tekst van deze figuur</summary>\n{line}\n</details></figure>')
            stats["afbeeldingen"] += 1
            continue
        stats["geen tabel"] += 1
        if VERBOSE:
            print(f"  [bag x{WHY[0]} draw={n_draw}]", r + 1, html.unescape(line[3:90]))
        out.append(line)
    if not dry:
        open(path, "w", encoding="utf-8").write("\n".join(out))
    return stats


def main():
    dry = "--dry-run" in sys.argv
    for num in BOOKS:
        total = {}
        for _ in range(1 if dry else 4):  # herhalen tot er niets meer verandert
            stats = process(num, dry)
            for k in ("tabellen", "afbeeldingen"):
                total[k] = total.get(k, 0) + stats[k]
            if not stats["tabellen"] + stats["afbeeldingen"] + stats["vervolg"]:
                break
        print(f"boek{num}", total, {k: v for k, v in stats.items() if k not in total})
        print(f"boek{num} tweede slag", process_bag(num, dry))


if __name__ == "__main__":
    main()
