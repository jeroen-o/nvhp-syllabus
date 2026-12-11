# Bron-PDF's

Drukbestanden van de vier NVHP-leerboeken, **editie maart 2025** (de vorige editie).

De website toont sinds 11 december 2026 de **editie 2026**. De PDF's van die editie staan niet
in deze map. `scripts/build.py`, `scripts/restore_tables.py` en `scripts/restore_figures.py`
lezen ze uit een map buiten de repository:

    pdftotext -layout -x 40 -y 40 -W 500 -H 689 boekN.pdf tekst/boekN.txt
    SYLLABUS_SRC=tekst python3 scripts/build.py
    SYLLABUS_BRON=<map met de vier PDF's, bestandsnamen als hier> python3 scripts/restore_tables.py
    SYLLABUS_BRON=<idem> python3 scripts/restore_figures.py

© NVHP — uitsluitend voor eigen studiegebruik binnen de Leergang Hypothecaire Planning.
