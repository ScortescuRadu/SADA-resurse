# Exercițiile P3

În versiunea asta a kitului, aproape tot proiectul e gata: rețeaua reală a Timișoarei (1141 de intersecții), cele 336 de perechi origine–destinație (36 spre spitale), defectele (aleatoare, țintite, în grup), detecția (nivelul 1), capacitatea străzilor, metricile, bucla Langton cu verificarea față de Golly, experimentele, statistica și vizualizarea. Rămân **două exerciții**, care sunt chiar inima temei:

| | Exercițiul | Fișierul | Ce scrieți | Durata estimată |
|---|---|---|---|---|
| 1 | [Ruta de rezervă](01_ruta_de_rezerva.md) | `src/sada/p3/routes.py` | `blocked_edges` și `backup_route`: un drum care nu folosește nicio stradă a drumului principal | 2–3 ore |
| 2 | [Recuperarea pe niveluri](02_recuperarea_pe_niveluri.md) | `src/sada/p3/recovery.py` | `decide_pair`: ce face controllerul cu o pereche a cărei rută a căzut | 2–3 ore |

Faceți-le în ordine: nivelul 2 al recuperării folosește rutele de rezervă din exercițiul 1.

## Cum lucrați

Fiecare funcție de scris are deja semnătura, o descriere a ce primește și ce întoarce, și comentarii pas cu pas acolo unde scrieți codul. Ștergeți linia `raise NotImplementedError(...)` de la final și scrieți în locul ei.

**1. Porniți simulatorul și lăsați-l pornit** (cu mediul activat, din folderul proiectului):

```bash
python arata.py 1
```

Se deschide harta Timișoarei. Până scrieți exercițiul, pagina arată un mesaj roșu cu eroarea. De fiecare dată când salvați un fișier din `src/sada/`, simularea se reface (2–5 secunde) și pagina se reîncarcă singură. Click pe o origine (un punct) ca să-i vedeți ruta principală și rezerva.

**2. Verificați cu testele:**

```bash
pytest -q tests/test_ex01_rezerva.py
pytest -q tests/test_ex02_recuperare.py
```

Fiecare test verifică o singură regulă și spune, când pică, ce anume nu merge. Exercițiul e gata când trec toate testele lui.

**3. Rulați restul proiectului.** Când trec ambele exerciții, merge tot:

```bash
pytest -q                                   # toate testele kitului
python scripts/run_all.py                   # experimentele: toate defectele × variantele × seed-urile (~6 minute)
python scripts/make_figures.py              # figurile și tabelele din results/
python scripts/p3_figures.py                # hărțile de recuperare, curba de robustețe
python scripts/loops_analysis.py            # bucla Langton și Byl: replicări, perturbări
```

Lista perechilor (`data/od_pairs.csv`) e deja făcută. Dacă o refaceți cu `python scripts/prepare_od.py`, iese aceeași.

## Comenzile simulatorului

| Comanda | Ce arată |
|---|---|
| `python arata.py 1` | toate perechile: verde = au rută de rezervă, roșu = nu au; click pe o pereche: ruta principală și rezerva |
| `python arata.py 2` | inundația pe Bega, ciclu cu ciclu, cu recuperarea voastră pe niveluri |
| `python arata.py 2 --varianta doar_nivel2` | doar rezervele, fără nivelul 3 |
| `python arata.py 2 --varianta fara_recuperare` | ce se întâmplă fără controller |
| `python arata.py 2 --varianta recalculare_totala` | referința: drum nou pentru toți, fără limite (cel mai bun caz posibil) |
| `python arata.py 2 --scenariu rauri` | alt defect: `rauri` (podurile), `central`, `aleator`, `tintit` |

Pe pagină: străzile căzute cu roșu, rutele perechilor afectate colorate după nivelul care le-a salvat, originile rămase fără serviciu cu ×, graficul perechilor servite pe cicluri și jurnalul buclei MAPE-K.

## Cum e construit proiectul

Nu trebuie să citiți tot codul ca să scrieți exercițiile. Pentru raport și prezentare trebuie însă să puteți explica cum merge proiectul cap-coadă. Harta de mai jos vă spune unde să vă uitați.

**O rulare** (`simulate` din `src/sada/p3/experiments.py`): întâi se pregătesc rutele, apoi rețeaua se avariază ciclu cu ciclu.

```mermaid
flowchart LR
    PRE["înainte de defecte:<br/>ruta principală + rezerva<br/>pentru fiecare pereche<br/>routes.precompute = EX. 1"] --> F
    F["NetworkState.fail<br/>cad străzile din<br/>faza curentă"] --> M["M: monitor<br/>străzile căzute nou,<br/>componentele"]
    M --> A["A: analyze<br/>nivelul 1: ce perechi<br/>trec pe ele (index invers)"]
    A --> P["P: plan<br/>decide_pair = EX. 2:<br/>rezervă, drum nou, așteptare"]
    P --> E["E: execute<br/>rutele noi, încărcarea<br/>străzilor, indexul"]
    E -->|ciclul următor| F
```

Rutele de rezervă se calculează o singură dată, înainte de defecte, cu funcțiile din exercițiul 1. Apoi, la fiecare ciclu, cade o fază a defectului (de exemplu, zona inundată se extinde), iar controllerul găsește perechile afectate și decide, pereche cu pereche, cum le repară. După fiecare ciclu se numără perechile care mai au un drum valid.

**Fișierele temei** (`src/sada/p3/`):

| Fișierul | Ce face | Unde stă în MAPE-K |
|---|---|---|
| `graph_io.py` | citește rețeaua de străzi (GraphML), o verifică, păstrează componenta cea mai mare | datele de intrare |
| `od.py` | perechile origine–destinație (eșantionare, salvare, citire), cu cele spre spitale marcate prioritare | datele de intrare |
| `routes.py` | **`blocked_edges` și `backup_route` sunt exercițiul 1.** `primary_route`, `least_shared_route`, `disjoint_pair` (Suurballe) și `precompute` (care cheamă `backup_route` pentru fiecare pereche) sunt gata | K: rutele precalculate |
| `failures.py` | defectele: aleatoare, țintite după importanța străzii, în grup (inundația, podurile), pe faze | perturbările |
| `recovery.py` | `NetworkState`: rețeaua cu străzile căzute marcate și ruta curentă a fiecărei perechi. `HierarchicalRecovery`: `monitor`, `analyze`, `plan`, `execute` sunt gata. **`decide_pair` e exercițiul 2**, iar `plan` îl cheamă pentru fiecare pereche afectată | sistemul gestionat; M, A, **P**, E, K |
| `metrics.py` | conectivitatea și costul de parcurs pe perechi | metrică |
| `experiments.py` | o rulare: rețeaua, perechile, rutele precalculate, programul defectelor, controllerul variantei, ciclurile și metricile (perechi servite, spre spitale, timpul de revenire) | bucla din diagramă |
| `ca.py`, `loops.py`, `verificare_golly.py` | partea a doua a temei (GHID.md, pasul 7): automatul celular cu bucla Langton sau Byl, care se autoreplică, și perturbările ei | separat de bucla MAPE-K |

Variantele din config aleg controllerul: `fara_recuperare` (fără controller, dar cu rutele din exercițiul 1), `doar_nivel2`, `nivele_1_3` și `nivele_1_3_v2` (cu ambele exerciții), `recalculare_totala` (referința: drum minim pentru toți, fără `decide_pair`).

**Fișierele comune** (aceleași la toate temele, în `src/sada/`):

| Fișierul | Ce face |
|---|---|
| `mapek.py` | clasa de bază `Controller`: `step()` apelează, în ordine, `monitor` → `analyze` → `plan` → `execute`. Ce întoarce o etapă primește următoarea. Dacă `plan` întoarce `None`, nu se execută nimic. `self.k` e cunoașterea (K): `k.config` (parametrii), `k.state` (memoria între pași), `k.history` (deciziile luate), scrise și în jurnalul `results/logs/*.jsonl` |
| `config.py` | citește `config/default.yaml`, cu suprascrieri din linia de comandă |
| `experiment.py` | rulează grila scenarii × variante × seed-uri (o folosește `scripts/run_all.py`) |
| `stats.py`, `statistica_pereche.py` | statistica pentru raport: medii, intervale de încredere, comparații pe seed, corecția Holm |
| `plotting.py`, `timeline.py` | stilul figurilor și figura „adaptarea în timp” din jurnalul controllerului |
