# Bron-PDF's

Deze map bevat de vier NVHP-leerboeken, **editie 2026** (© NVHP, april 2026, webversie), waarop de
website sinds 11 december 2026 is gebaseerd. `scripts/restore_tables.py` en
`scripts/restore_figures.py` lezen ze standaard uit deze map. De tekst voor `scripts/build.py`
wordt er zo uit gehaald (zie ook `scripts/rebuild_boeken.sh`):

    pdftotext -layout -x 40 -y 40 -W 500 -H 689 bron/boekN-….pdf tekst/boekN.txt
    SYLLABUS_SRC=tekst python3 scripts/build.py

In `editie-2025/` staan de drukbestanden van de vorige editie (maart 2025).

De map is in `robots.txt` uitgesloten voor zoekmachines.

© NVHP — uitsluitend voor eigen studiegebruik binnen de Leergang Hypothecaire Planning.
