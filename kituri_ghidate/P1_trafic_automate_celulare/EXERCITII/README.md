# Exercițiile P1

În versiunea asta a kitului, aproape tot proiectul e gata: coridorul cu mai multe benzi, intrarea și ieșirea, schimbarea benzii, incidentul, măsurătorile pe tronsoane, bucla MAPE-K, referința SUMO, experimentele, statistica și vizualizarea. Rămân **două exerciții**, care sunt chiar inima temei:

| | Exercițiul | Fișierul | Ce scrieți | Durata estimată |
|---|---|---|---|---|
| 1 | [Regulile de mișcare](01_regulile_de_miscare.md) | `src/sada/p1/nasch.py` | `nasch_velocities`: cum își alege fiecare mașină viteza la pasul următor | 2–3 ore |
| 2 | [Decizia controllerului](02_decizia_controllerului.md) | `src/sada/p1/controller.py` | `next_regime` și `desired_settings`: când e un tronson aglomerat și ce regulă primește | 2–3 ore |

Faceți-le în ordine: fără exercițiul 1, mașinile nu se mișcă, deci nici controllerul n-are ce controla.

## Cum lucrați

Fiecare funcție de scris are deja semnătura, o descriere lungă a ce primește și ce întoarce, și comentarii pas cu pas acolo unde scrieți codul. Ștergeți linia `raise NotImplementedError(...)` de la final și scrieți în locul ei.

**1. Porniți simulatorul și lăsați-l pornit** (cu mediul activat, din folderul proiectului):

```bash
python arata.py 1
```

Se deschide o pagină în browser. Până scrieți exercițiul, pagina arată un mesaj roșu cu eroarea. De fiecare dată când salvați un fișier din `src/sada/`, simularea se reface (cam o secundă) și pagina se reîncarcă singură. Dacă ați greșit ceva, vedeți eroarea în pagină și în terminal, cu fișierul și linia.

**2. Verificați cu testele:**

```bash
pytest -q tests/test_ex01_miscare.py
pytest -q tests/test_ex02_controller.py
```

Fiecare test verifică o singură regulă și spune, când pică, ce anume nu merge. Exercițiul e gata când trec toate testele lui.

**3. Rulați restul proiectului.** Când trec ambele exerciții, merge tot:

```bash
pytest -q                                   # toate testele kitului
python scripts/run_all.py                   # experimentele: toate scenariile × variantele × seed-urile
python scripts/make_figures.py              # figurile și tabelele din results/
python scripts/sumo_coridor_drept.py --runs 10   # referința SUMO
```

Din rezultatele astea scrieți raportul (vedeți `raport/`).

## Comenzile simulatorului

| Comanda | Ce arată |
|---|---|
| `python arata.py 1` | regula NaSch pe tot coridorul, cu un incident de 120 s pe banda 0 |
| `python arata.py 1 --regula vdr` | aceeași rulare cu VDR (sau `--regula sts`) |
| `python arata.py 2` | același incident, cu controllerul vostru, care schimbă regula pe tronsoane și limitează viteza în amonte |
| `python arata.py 2 --fara-vsl` | controllerul fără limitarea vitezei |
| `python arata.py 2 --seed 6` | altă rulare (alt seed = altă cerere aleatoare) |

Pe pagină: drumul văzut de sus (fiecare dreptunghi e o mașină, colorată după viteză), banda colorată de sub drum cu regula de pe fiecare tronson, diagrama spațiu-timp, densitatea și viteza pe tronsoane și jurnalul cu deciziile controllerului. Butonul ▶ pornește și oprește animația, bara „pas” mută timpul.
