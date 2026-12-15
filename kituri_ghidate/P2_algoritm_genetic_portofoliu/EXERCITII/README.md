# Exercițiile P2

În versiunea asta a kitului, aproape tot proiectul e gata: problema portofoliului (40 de intervenții reale din Timișoara, cu interacțiuni), optimul exact (MILP), schimbările din timpul rulării, strategia lacomă și căutarea aleatoare, celelalte răspunsuri ale controllerului (imigranți, repornire, arhivă), NSGA-II cu frontul Pareto exact, experimentele, statistica și vizualizarea. Rămân **două exerciții**, care sunt chiar inima temei:

| | Exercițiul | Fișierul | Ce scrieți | Durata estimată |
|---|---|---|---|---|
| 1 | [Algoritmul genetic](01_algoritmul_genetic.md) | `src/sada/p2/ga.py` | fitness-ul și operatorii: indivizi aleatori, turnir, încrucișare, mutație, generația nouă | 3–4 ore |
| 2 | [Detecția schimbării](02_detectia_schimbarii.md) | `src/sada/p2/controller.py` | `analyze` (algoritmul observă singur că problema s-a schimbat) și hipermutația | 2–3 ore |

Faceți-le în ordine: fără exercițiul 1 nu există algoritm, deci nici ce să controleze controllerul.

## Cum lucrați

Fiecare funcție de scris are deja semnătura, o descriere a ce primește și ce întoarce, și comentarii pas cu pas acolo unde scrieți codul. Ștergeți linia `raise NotImplementedError(...)` de la final și scrieți în locul ei.

**1. Porniți simulatorul și lăsați-l pornit** (cu mediul activat, din folderul proiectului):

```bash
python arata.py 1
```

Se deschide o pagină în browser cu harta Timișoarei. Până scrieți exercițiul, pagina arată un mesaj roșu cu eroarea. De fiecare dată când salvați un fișier din `src/sada/`, algoritmul rulează din nou (1–2 secunde) și pagina se reîncarcă singură.

**2. Verificați cu testele:**

```bash
pytest -q tests/test_ex01_ga.py
pytest -q tests/test_ex02_detectie.py
```

Fiecare test verifică o singură piesă și spune, când pică, ce anume nu merge. Exercițiul e gata când trec toate testele lui.

**3. Rulați restul proiectului.** Când trec ambele exerciții, merge tot:

```bash
pytest -q                                   # toate testele kitului
python scripts/solve_optima.py data/p2_portofoliu/tm_A_40.json data/p2_portofoliu/changes_tm_A_40.json
python scripts/run_all.py                   # experimentele: 30 de rulări pe fiecare variantă (~10 minute)
python scripts/make_figures.py              # figurile și tabelele din results/
python scripts/moo_analysis.py              # NSGA-II, frontul Pareto și hipervolumul
```

Din rezultatele astea scrieți raportul (vedeți `raport/`).

## Comenzile simulatorului

| Comanda | Ce arată |
|---|---|
| `python arata.py 1` | algoritmul vostru pe cele 40 de intervenții, fără schimbări, 150 de generații |
| `python arata.py 1 --cu-schimbari` | același algoritm, cu bugetul tăiat, o intervenție retrasă și ponderi noi, fără controller |
| `python arata.py 1 --penalizare` | cu penalizare în loc de reparare |
| `python arata.py 2` | schimbările + controllerul vostru, cu hipermutație |
| `python arata.py 2 --penalizare` | la fel, cu penalizare: schimbările lovesc mai tare și revenirea se vede mai bine |
| `python arata.py 2 --raspuns imigranti` | alt răspuns la schimbare: `imigranti`, `repornire`, `arhiva`, `niciunul` |
| `python arata.py 2 --raspuns arhiva --scenariu tm_A_40_revenire` | bugetul scade, revine, scade din nou: memoria (arhiva) ar trebui să ajute |
| `python arata.py 2 --seed 2` | altă rulare |

Pe pagină: harta cu intervențiile (plin = alese de cel mai bun individ, gol = nealese, × = retrase), convergența față de optimul exact, mutația în timp, bugetul folosit și jurnalul. Butonul ▶ pornește și oprește animația, bara „generația” mută timpul.

## Cum e construit proiectul

Nu trebuie să citiți tot codul ca să scrieți exercițiile. Pentru raport și prezentare trebuie însă să puteți explica cum merge proiectul cap-coadă. Harta de mai jos vă spune unde să vă uitați.

**O rulare** (`DynamicGA.run` din `src/sada/p2/ga.py`), generație cu generație:

```mermaid
flowchart LR
    S["ChangeSchedule.apply<br/>bugetul sau valorile<br/>se schimbă (dynamic.py)"] --> EV["evaluate_population<br/>fitness = EX. 1"]
    EV --> M["M: monitor<br/>cel mai bun, diversitatea,<br/>santinelele, elita"]
    M --> A["A: analyze<br/>schimbare / stagnare / normal<br/>= EX. 2"]
    A --> P["P: plan<br/>hipermutație = EX. 2<br/>sau imigranți, repornire"]
    P --> E["E: execute<br/>p_mut, imigranți"]
    E --> G["next_generation<br/>turnir, încrucișare,<br/>mutație, elitism = EX. 1"]
    G -->|generația următoare| S
```

La fiecare generație, programul de schimbări poate modifica problema (de exemplu la generațiile 100, 200, 300). Algoritmul genetic **nu e anunțat**: populația se reevaluează, controllerul observă singur dacă s-a schimbat ceva și decide cum răspunde, apoi se formează generația următoare.

**Fișierele temei** (`src/sada/p2/`):

| Fișierul | Ce face | Unde stă în MAPE-K |
|---|---|---|
| `problem.py` | `Problem`: intervențiile, costurile, beneficiile, bugetul, interacțiunile. Calculează obiectivul, costul total, încălcările și aplică o schimbare (`apply_change`) | datele problemei |
| `dynamic.py` | `ChangeSchedule`: când și cum se schimbă problema în timpul rulării | perturbările |
| `ga.py` | `DynamicGA`, algoritmul genetic, care e sistemul gestionat. **Exercițiul 1: `fitness`, `_random_individuals` (partea binară), `_tournament`, `_crossover`, `_mutate` (partea binară) și `next_generation`.** `repair`, `evaluate_population`, `best_feasible`, `diversity`, `replace_random` și `run` sunt gata | sistemul gestionat; senzorii și actuatorii |
| `controller.py` | `DynamicGAController`: `monitor`, `plan`, `execute` sunt gata. **Exercițiul 2: `analyze` (detecția prin santinele și elită) și `hypermutation_action`.** `plan` alege răspunsul din config: hipermutație, imigranți, repornire, arhivă | M, **A**, **P**, E, K |
| `exact.py` | optimul exact (căutare exhaustivă, MILP, programare dinamică), cu care se compară algoritmul genetic | referință |
| `baselines.py` | referințele simple: strategia lacomă și căutarea aleatoare | referință |
| `moo.py`, `front_exact.py` | varianta cu două obiective (beneficiu și echitate): NSGA-II din pymoo și frontul Pareto exact | extensie |
| `experiments.py` | o rulare: construiește problema, algoritmul și controllerul variantei, rulează și calculează metricile (procentul din optim, eroarea offline, timpul de revenire) | bucla din diagramă |

Variantele din config aleg răspunsul: `greedy` și `aleator` (referințe), `ag_static` (algoritmul genetic fără controller, deci doar exercițiul 1), `ag_hipermut`, `ag_arhiva`, `ag_penalizare` (cu ambele exerciții), `ag_imigranti`, `ag_repornire` (exercițiul 1 și `analyze` din exercițiul 2).

**Fișierele comune** (aceleași la toate temele, în `src/sada/`):

| Fișierul | Ce face |
|---|---|
| `mapek.py` | clasa de bază `Controller`: `step()` apelează, în ordine, `monitor` → `analyze` → `plan` → `execute`. Ce întoarce o etapă primește următoarea. Dacă `plan` întoarce `None`, nu se execută nimic. `self.k` e cunoașterea (K): `k.config` (parametrii), `k.state` (memoria între pași), `k.history` (deciziile luate), scrise și în jurnalul `results/logs/*.jsonl` |
| `config.py` | citește `config/default.yaml`, cu suprascrieri din linia de comandă |
| `experiment.py` | rulează grila scenarii × variante × seed-uri (o folosește `scripts/run_all.py`) |
| `stats.py`, `statistica_pereche.py` | statistica pentru raport: medii, intervale de încredere, comparații pe seed, corecția Holm |
| `plotting.py`, `timeline.py` | stilul figurilor și figura „adaptarea în timp” din jurnalul controllerului |
