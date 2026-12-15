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

## Cum e construit proiectul

Nu trebuie să citiți tot codul ca să scrieți exercițiile. Pentru raport și prezentare trebuie însă să puteți explica cum merge proiectul cap-coadă. Harta de mai jos vă spune unde să vă uitați.

**O rulare** (`simulate` din `src/sada/p1/experiments.py`), pas cu pas:

```mermaid
flowchart LR
    C["Corridor.step()<br/>schimbarea benzii, apoi<br/>vitezele din EX. 1, mișcarea<br/>(corridor.py, nasch.py)"] -->|la fiecare 30 s| M["M: monitor<br/>densitate și viteză<br/>pe tronsoane"]
    M --> A["A: analyze<br/>regimul fiecărui tronson<br/>next_regime = EX. 2"]
    A --> P["P: plan<br/>regula și vmax pe tronson<br/>desired_settings = EX. 2"]
    P --> E["E: execute<br/>set_rule, set_vmax"]
    E --> C
```

La fiecare pas de timp, (o secundă simulată), coridorul avansează: intră mașini, incidentul blochează o bandă cât e activ, mașinile schimbă banda și se mișcă după regula tronsonului lor. La fiecare 30 de secunde simulate, controllerul se uită la ultima fereastră și poate schimba regula sau limita de viteză pe tronsoane, fără să oprească simularea.

**Fișierele temei** (`src/sada/p1/`):

| Fișierul | Ce face | Unde stă în MAPE-K |
|---|---|---|
| `nasch.py` | **`nasch_velocities` e exercițiul 1**: vitezele noi după regula NaSch, VDR sau slow-to-start. `RingRoad` e un inel închis pe care se testează regulile și se face diagrama fundamentală | sistemul gestionat |
| `corridor.py` | `Corridor`: coridorul deschis cu 2–3 benzi, intrarea și ieșirea, schimbarea benzii, incidentul (`block`), tronsoanele de măsurare. Cheamă `nasch_velocities` o dată pe pas, pentru toate mașinile deodată, fiecare cu regula și `vmax` ale tronsonului pe care se află. `set_rule` și `set_vmax` sunt „mânerele” prin care controllerul îl schimbă | sistemul gestionat; senzorii (`segment_measurements`) și actuatorii |
| `controller.py` | **`next_regime` și `desired_settings` sunt exercițiul 2**. `TrafficController` le folosește: `monitor`, `analyze`, `plan`, `execute` sunt gata. În `k.state` ține regimul, regula și `vmax` curente ale fiecărui tronson | M, **A**, **P**, E, K |
| `fundamental.py` | diagrama fundamentală (debit în funcție de densitate) pe `RingRoad` | analiză |
| `experiments.py` | o rulare: construiește coridorul și controllerul variantei (`make_controller`), aplică incidentul sau creșterea fluxului, simulează și calculează metricile (timp de parcurs, debit, timpul de revenire) | bucla din diagramă |
| `sumo_tools.py` | referința SUMO: găsește programele, scrie detectoarele, rulează prin TraCI | validare |

Variantele din config aleg controllerul: `fix_nasch`, `fix_vdr`, `fix_sts` (aceeași regulă peste tot, fără controller, deci doar exercițiul 1), `adaptiv` și `adaptiv_vsl` (cu `TrafficController`, deci cu ambele exerciții).

**Fișierele comune** (aceleași la toate temele, în `src/sada/`):

| Fișierul | Ce face |
|---|---|
| `mapek.py` | clasa de bază `Controller`: `step()` apelează, în ordine, `monitor` → `analyze` → `plan` → `execute`. Ce întoarce o etapă primește următoarea. Dacă `plan` întoarce `None`, nu se execută nimic. `self.k` e cunoașterea (K): `k.config` (parametrii), `k.state` (memoria între pași), `k.history` (deciziile luate), scrise și în jurnalul `results/logs/*.jsonl` |
| `config.py` | citește `config/default.yaml`, cu suprascrieri din linia de comandă |
| `experiment.py` | rulează grila scenarii × variante × seed-uri (o folosește `scripts/run_all.py`) |
| `stats.py`, `statistica_pereche.py` | statistica pentru raport: medii, intervale de încredere, comparații pe seed, corecția Holm |
| `plotting.py`, `timeline.py` | stilul figurilor și figura „adaptarea în timp” din jurnalul controllerului |
