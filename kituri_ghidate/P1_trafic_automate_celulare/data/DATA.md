# DATA.md

Câte o intrare pentru fiecare fișier din `data/`. Completați-l pe măsură ce adăugați date;
la predare trebuie să fie complet (sursă, data obținerii, licență).

| Fișier | Sursă | Obținut la | Licență | Prelucrări |
|---|---|---|---|---|
| `exemplu.csv` | pachetul de date al disciplinei, folderul `common/` | 2026-10-05 | vezi DATA.md din pachet | niciuna |

Note:
- Datele din OpenStreetMap se citează ca „© OpenStreetMap contributors”, licența ODbL.
- Valorile care provin dintr-un model (cerere, beneficii, încărcări) nu sunt măsurători; spuneți asta și aici, și în raport.
- Nu puneți în depozit date personale, chei de acces sau parole.

<!-- resurse SADA: provenienta datelor -->
## Date din resursele SADA

| Fișier | Sursă | Obținut la | Licență | Prelucrări |
|---|---|---|---|---|
| `p1_coridor/coridor.osm` | OpenStreetMap, prin Overpass API (`scripts/download_osm.py`, `osm.bbox` din config) | 2026-10-06 | ODbL, © OpenStreetMap contributors | niciuna |
| `p1_coridor/coordonate.json` | dreptunghiul `osm.bbox` și dimensiunile coridorului automatului din config | 2026-11-10 | – | – |
| `p1_coridor/profil_flux.csv` | **model**, nu numărătoare: aceeași formă ca `make_flows.py --synthetic` (bază 400 veh/h, vârf la 08:00) | 2026-11-10 | – | debit orar pe sens, 05:00–12:00 |

Profilul orar e o cerere sintetică cu vârf de dimineață, aleasă după capacitatea modelului, nu o măsurătoare din trafic. Scrieți asta în raport. Nivelurile lui (400–1635 veh/h) acoperă scenariile din config (600, 1200, 1800 veh/h).
