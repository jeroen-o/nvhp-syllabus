#!/bin/sh
# Bouwt de vier boeken opnieuw op uit de bron-PDF's van een editie en draait alle opmaakstappen.
#
#   SYLLABUS_SRC   map met boek1.txt .. boek4.txt, gemaakt met
#                  pdftotext -layout -x 40 -y 40 -W 500 -H 689 boekN.pdf boekN.txt
#   SYLLABUS_BRON  map met de vier PDF's (bestandsnamen als in bron/)
#   AANPASSINGEN_PW  wachtwoord van de pagina Aanpassingen (optioneel: hertoets van het log)
#
# De navigatie, footer en SEO-blokken van de bestaande pagina's blijven staan; alleen de
# inhoudsopgave en de tekst worden vervangen.
set -e
cd "$(dirname "$0")/.."
python3 scripts/build.py
python3 scripts/remove_art_captions.py
python3 scripts/fix_flattened_figures.py
python3 scripts/restore_tables.py
git rm -q --cached --ignore-unmatch figuren/*.png; rm -f figuren/*.png
python3 scripts/restore_figures.py
python3 scripts/apply_lists.py
python3 scripts/build_search_index.py
python3 scripts/build_woordenlijst.py
python3 scripts/apply_woordenlijst_promo.py
python3 scripts/apply_seo_geo.py
if [ -n "$AANPASSINGEN_PW" ]; then python3 scripts/build_aanpassingen.py --hertoets; fi
python3 scripts/apply_home_nav.py
python3 scripts/apply_footer_woordenlijst.py
