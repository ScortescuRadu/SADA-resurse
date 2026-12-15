# Exercițiile P4

În versiunea asta a kitului, aproape tot proiectul e gata: orarul real STPT din GTFS (15 linii, 07:00–09:00), orarul de referință S0 cu întoarcerea la capăt măsurată, încărcările, capacitățile, acoperirea populației, perturbările (o linie închisă, +20% cerere într-o zonă), bucla MAPE-K, algoritmul genetic și optimul exact pentru alocare, experimentele, statistica și vizualizarea. Rămân **două exerciții**, care sunt chiar inima temei:

| | Exercițiul | Fișierul | Ce scrieți | Durata estimată |
|---|---|---|---|---|
| 1 | [Regula simplă](01_regula_simpla.md) | `src/sada/p4/controller.py` | `SimpleRuleController.plan`: mută curse de pe liniile goale pe cele pline, în bugetul de ore-vehicul | 2–3 ore |
| 2 | [Alocarea genetică](02_alocarea_genetica.md) | `src/sada/p4/ga_alloc.py` | `cost_terms` (ce minimizează algoritmul genetic) și `Problem.repair` (încadrarea în buget) | 3–4 ore |

## Cum lucrați

Fiecare funcție de scris are deja semnătura, o descriere a ce primește și ce întoarce, și comentarii pas cu pas acolo unde scrieți codul. Ștergeți linia `raise NotImplementedError(...)` de la final și scrieți în locul ei.

**1. Porniți simulatorul și lăsați-l pornit** (cu mediul activat, din folderul proiectului):

```bash
python arata.py 1
```

Se deschide harta cu cele 15 linii pe traseele lor reale și vehiculele care circulă pe ele. Până scrieți exercițiul, pagina arată un mesaj roșu cu eroarea. De fiecare dată când salvați un fișier din `src/sada/`, simularea se reface (2–3 secunde) și pagina se reîncarcă singură.

**2. Verificați cu testele:**

```bash
pytest -q tests/test_ex01_regula.py
pytest -q tests/test_ex02_alocare.py
```

Fiecare test verifică o singură regulă și spune, când pică, ce anume nu merge. Exercițiul e gata când trec toate testele lui.

**3. Rulați restul proiectului.** Când trec ambele exerciții, merge tot:

```bash
pytest -q                                   # toate testele kitului
python scripts/run_all.py                   # experimentele: scenariile × variantele × 20 de seed-uri (~5 minute)
python scripts/make_figures.py              # figurile și tabelele din results/
python scripts/p4_figures.py                # harta încărcărilor, bugetul pe mod, GA față de optimul exact
```

Orarul S0 (`data/s0.csv`) e deja refăcut pentru cele 15 linii. Dacă îl refaceți cu `python scripts/baseline_s0.py`, iese același.

## Comenzile simulatorului

| Comanda | Ce arată |
|---|---|
| `python arata.py 1` | dimineața cu regula voastră simplă |
| `python arata.py 1 --varianta orar_fix` | pentru comparație: orarul real, fără controller |
| `python arata.py 2` | dimineața cu alocarea prin algoritm genetic |
| `python arata.py 2 --varianta optim_exact` | alocarea optimă (MILP); comparați-o cu `--varianta ga_predictiv`, care are aceeași prognoză |
| `python arata.py 2 --scenariu inchidere_linie` | tramvaiul 2 se închide la 07:30; vehiculele lui trec pe celelalte linii de tramvai |
| `python arata.py 1 --scenariu cerere_zona_20` | cererea crește cu 20% în zona Complexului Studențesc de la 07:45 |

Pe pagină: liniile colorate după gradul de încărcare (albastru sub 30%, verde 30–85%, galben 85–100%, roșu peste 100%), vehiculele distanțate după intervalul din fiecare fereastră, barele de încărcare pe linie, cursele față de orarul real și jurnalul cu deciziile.
