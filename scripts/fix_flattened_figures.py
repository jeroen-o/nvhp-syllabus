#!/usr/bin/env python3
"""Herstelt figuren die bij de PDF-conversie tot losse alinea's zijn platgeslagen.

Vervangt exacte alineareeksen door een HTML-weergave van de figuur. Idempotent
(de oude reeks bestaat na vervanging niet meer). Opnieuw draaien na build.py.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def p(*lines):
    return "\n".join(f"<p>{t}</p>" for t in lines)


def flow(label, direction, caption):
    steps = ["Assetmix", "Geografisch", "Sectoren/thema's", "Best of sector"]
    items = "\n".join(f"    <li>{s}</li>" for s in steps)
    return (f'<figure class="fig fig-flow fig-flow-{direction}">\n  <figcaption>{label}</figcaption>\n'
            f'  <ol>\n{items}\n  </ol>\n  <p class="fig-note">{caption}</p>\n</figure>')


FIXES = {
    "boek1.html": [(
        p("In een schema: relatieve rechten",
          "vermogensrechten                                      op eigendom",
          "absolute rechten",
          "op ideeën: • octrooirecht • merkenrecht • auteursrecht • recht op handelsnaam",
          "op goederen: • op alle goederen: - pand - hypotheek - vruchtgebruik • alleen op zaken: - erfpacht - erfdienstbaarheid - opstal - appartementsrecht"),
        '''<p>In een schema:</p>
<figure class="fig fig-tree">
  <figcaption>Onderverdeling van de vermogensrechten</figcaption>
  <ul>
    <li><span>vermogensrechten</span>
      <ul>
        <li><span>relatieve rechten</span></li>
        <li><span>absolute rechten</span>
          <ul>
            <li><span>op eigendom</span></li>
            <li><span>op ideeën</span>
              <ul><li><span>octrooirecht</span></li><li><span>merkenrecht</span></li><li><span>auteursrecht</span></li><li><span>recht op handelsnaam</span></li></ul>
            </li>
            <li><span>op goederen</span>
              <ul>
                <li><span>op alle goederen</span>
                  <ul><li><span>pand</span></li><li><span>hypotheek</span></li><li><span>vruchtgebruik</span></li></ul>
                </li>
                <li><span>alleen op zaken</span>
                  <ul><li><span>erfpacht</span></li><li><span>erfdienstbaarheid</span></li><li><span>opstal</span></li><li><span>appartementsrecht</span></li></ul>
                </li>
              </ul>
            </li>
          </ul>
        </li>
      </ul>
    </li>
  </ul>
</figure>'''), (
        p("roerend", "zaken", "onroerend", "goederen", "relatief",
          "(vermogens) vermogen                                 rechten", "absoluut", "schulden"),
        '''<figure class="fig fig-tree">
  <figcaption>Onderverdeling van het vermogen</figcaption>
  <ul>
    <li><span>vermogen</span>
      <ul>
        <li><span>goederen</span>
          <ul>
            <li><span>zaken</span>
              <ul><li><span>roerend</span></li><li><span>onroerend</span></li></ul>
            </li>
            <li><span>(vermogens)rechten</span>
              <ul><li><span>relatief</span></li><li><span>absoluut</span></li></ul>
            </li>
          </ul>
        </li>
        <li><span>schulden</span></li>
      </ul>
    </li>
  </ul>
</figure>'''),
    ],
    "boek3.html": [
        (p("hoog", "Aandelen", "Vastgoed Risico", "Obligaties", "Liquiditeiten",
           "laag laag   Verwacht rendement                              hoog                   61"),
         '''<figure class="fig fig-ladder">
  <figcaption>Verband tussen risico en verwacht rendement</figcaption>
  <p class="fig-note">Hoog risico · hoog verwacht rendement</p>
  <ol>
    <li style="--w:100%">Aandelen</li>
    <li style="--w:78%">Vastgoed</li>
    <li style="--w:56%">Obligaties</li>
    <li style="--w:34%">Liquiditeiten</li>
  </ol>
  <p class="fig-note">Laag risico · laag verwacht rendement</p>
</figure>'''),
        (p("Top down", "Assetmix", "Geografisch", "Sectoren/thema's", "Best of sector"),
         flow("Top-down", "down", "De selectie verloopt van boven naar beneden.")),
        (p("Bottom up", "Assetmix", "Geografisch", "Sectoren/thema's", "Best of sector"),
         flow("Bottom-up", "up", "De selectie verloopt van beneden naar boven.")),
    ],
}


def main():
    for fname, fixes in FIXES.items():
        path = os.path.join(ROOT, fname)
        html = open(path, encoding="utf-8").read()
        n = 0
        for old, new in fixes:
            if old in html:
                html = html.replace(old, new, 1)
                n += 1
        if n:
            open(path, "w", encoding="utf-8").write(html)
        print(f"{fname}: {n} figuur/figuren hersteld")


if __name__ == "__main__":
    main()
