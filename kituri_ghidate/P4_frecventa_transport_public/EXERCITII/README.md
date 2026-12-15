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

## Cum e construit proiectul

Nu trebuie să citiți tot codul ca să scrieți exercițiile. Pentru raport și prezentare trebuie însă să puteți explica cum merge proiectul cap-coadă. Harta de mai jos vă spune unde să vă uitați.

**O dimineață simulată** (`simulate` din `src/sada/p4/experiments.py`), fereastră cu fereastră:

```mermaid
flowchart LR
    S["TransitSystem<br/>curse, cerere, capacități<br/>(system.py)"] --> MET["metricile ferestrei<br/>încărcare, așteptare, acoperire"]
    MET --> M["M: monitor<br/>pasageri, încărcare, curse"]
    M --> A["A: analyze<br/>linii pline / goale, buget liber"]
    A --> P["P: plan<br/>regula simplă = EX. 1<br/>sau alocarea genetică = EX. 2"]
    P --> E["E: execute<br/>schimbă cursele"]
    E -->|fereastra următoare| S
```

La fiecare 15 minute: perturbările (închiderea liniei, cererea în plus) se aplică la ora lor, se măsoară fereastra, apoi controllerul decide pentru fereastra *următoare*.

**Fișierele temei** (`src/sada/p4/`):

| Fișierul | Ce face | Unde stă în MAPE-K |
|---|---|---|
| `gtfs_io.py` | citește feed-ul GTFS (`data/raw/gtfs/`): stații, curse, ore, modul fiecărei linii | datele de intrare |
| `baseline.py`, `layover.py` | orarul de referință S0: cursele pe fereastră, intervalele, orele-vehicul, întoarcerea la capăt măsurată | K: bugetul și punctul de plecare |
| `system.py` | `TransitSystem`: starea pe care o gestionează controllerul (curse pe linie, cerere, capacități, ore-vehicul pe mod). Are metodele `load_factor`, `move_trip`, `close_route` | sistemul gestionat |
| `coverage.py` | acoperirea: populația la cel mult 400 m de o stație cu interval de cel mult 20 de minute | metrică |
| `controller.py` | `SimpleRuleController`: `monitor`, `analyze`, `execute` sunt gata. **`plan` e exercițiul 1.** `GAController` moștenește tot și înlocuiește doar `plan` (cheamă `ga_alloc.allocate`) și `execute` | M, A, **P**, E, K |
| `ga_alloc.py` | alocarea curselor: **`cost_terms` și `Problem.repair` sunt exercițiul 2**. `lognormal_excess`, `total_cost`, `genetic` (bucla algoritmului genetic), `exact` (optimul MILP) și `allocate` sunt gata | P, pentru `GAController` |
| `experiments.py` | o rulare: aplică scenariul, construiește controllerul variantei (`make_controller`), simulează dimineața și calculează metricile din raport | bucla din diagramă |

Variantele din config aleg controllerul: `orar_fix` (fără controller), `regula` (exercițiul 1), `alg_genetic` și `ga_predictiv` (cu algoritmul genetic), `optim_exact` și `oracol` (cu optimul exact). Toate patru folosesc `GAController` și funcția de cost din exercițiul 2.

**Fișierele comune** (aceleași la toate temele, în `src/sada/`):

| Fișierul | Ce face |
|---|---|
| `mapek.py` | clasa de bază `Controller`: `step()` apelează, în ordine, `monitor` → `analyze` → `plan` → `execute`. Ce întoarce o etapă primește următoarea. Dacă `plan` întoarce `None`, nu se execută nimic. `self.k` e cunoașterea (K): `k.config` (parametrii), `k.state` (memoria între pași), `k.history` (deciziile luate), scrise și în jurnalul `results/logs/*.jsonl` |
| `config.py` | citește `config/default.yaml`, cu suprascrieri din linia de comandă |
| `experiment.py` | rulează grila scenarii × variante × seed-uri (o folosește `scripts/run_all.py`) |
| `stats.py`, `statistica_pereche.py` | statistica pentru raport: medii, intervale de încredere, comparații pe seed, corecția Holm |
| `plotting.py`, `timeline.py` | stilul figurilor și figura „adaptarea în timp” din jurnalul controllerului |
