# Exercițiul 1. Regulile de mișcare

**Unde:** `src/sada/p1/nasch.py`, funcția `nasch_velocities`.
**Verificare:** `pytest -q tests/test_ex01_miscare.py` și `python arata.py 1`.

## Ce face funcția

Drumul e împărțit în celule de 7,5 m. Fiecare celulă e goală sau are o mașină cu o viteză între 0 și `vmax` (2 celule pe secundă ≈ 54 km/h). La fiecare secundă, toate mașinile își aleg viteza nouă după patru reguli. Funcția voastră face exact asta: primește vitezele de acum și distanțele până la mașina din față și întoarce vitezele noi.

Deplasarea (fiecare mașină înaintează cu viteza ei) o fac inelul și coridorul, după ce le dă funcția voastră vitezele. Același cod rulează în trei locuri: pe inelul din teste, pe coridorul din simulator și în toate experimentele.

## Regulile

Pentru fiecare mașină, în ordinea asta:

1. **Accelerează:** `v ← min(v + 1, vmax)`. Dacă poate, merge mai repede cu o treaptă.
2. **Frânează:** `v ← min(v, gap)`. Nu poate înainta mai mult decât are loc liber în față, altfel ar intra în mașina din față.
3. **Încetinește la întâmplare:** cu probabilitatea `p`, `v ← max(v − 1, 0)`. Așa se modelează șoferul neatent sau prudent. Din regula asta apar ambuteiajele „din senin”.
4. **Se mișcă:** poziția crește cu `v`. Asta nu o scrieți voi.

Două variante schimbă regulile 1 și 3. Coridorul le folosește pe tronsoanele unde controllerul le alege:

- **VDR** (*velocity-dependent randomization*): la regula 3, mașinile care **erau oprite** (viteza veche 0) încetinesc cu probabilitatea `p0` (0,6), mai mare decât `p` (0,3). Pornirea din coloană devine mai lentă, ca în realitate.
- **Slow-to-start** (`"sts"`): după regula 1, o mașină care la pasul trecut **a stat blocată** (`blocked_before`) și acum are loc în față mai stă un pas pe loc (`v = 0`). Abia la pasul următor pornește.

## Cel mai important lucru: totul deodată

Toate mașinile își calculează viteza nouă **din starea veche, în același timp**. Nu mutați mașinile una câte una. Dacă ați face asta, a doua mașină ar vedea noua poziție a primei și ar putea înainta mai mult decât trebuie. Cu vectori NumPy și `np.minimum`, `np.maximum`, `np.where`, toate mașinile se calculează dintr-o singură operație și nu există problema asta.

Un exemplu cu trei mașini, `vmax = 2`, fără încetinire aleatoare:

| | mașina A | mașina B | mașina C |
|---|---|---|---|
| viteza veche `v` | 0 | 2 | 1 |
| celule libere în față `gaps` | 5 | 1 | 0 |
| după regula 1: `min(v + 1, 2)` | 1 | 2 | 2 |
| după regula 2: `min(v, gaps)` | 1 | 1 | 0 |
| blocată acum? (`v == 0` și `gaps == 0`) | nu | nu | da |

## Pas cu pas

În funcție aveți deja pregătite `v_old`, `gaps`, `vmax`, `rule`, `blocked_before` (toate vectori de lungime `n`) și comentarii pentru fiecare regulă.

```python
v = np.minimum(v_old + 1, vmax)                        # 1. accelerare
v = np.where((rule == "sts") & blocked_before & (gaps > 0), 0, v)   # slow-to-start
v = np.minimum(v, gaps)                                # 2. frânare
prob = np.where(..., p0, p)                            # 3. VDR: p0 pentru cine ERA oprit
incetineste = rng.random(n) < prob
v = np.where(incetineste, ..., v)
blocat = ...                                           # viteză 0 și nicio celulă liberă în față
return v, blocat
```

Completați părțile cu `...`. Fiecare rând e o regulă.

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 1`:

- mașinile pornesc de la intrare (stânga) și ies la dreapta, majoritatea verzi (viteză mare);
- în diagrama spațiu-timp apar **dungi care coboară spre stânga**: ambuteiajele mici se mișcă înapoi, contra sensului de mers, cu aproximativ o celulă pe secundă. Dacă nu vedeți dungi deloc, încetinirea aleatoare nu merge;
- la minutul 30 apare incidentul (pătratul roșu pe banda 0). În spatele lui se formează o coadă roșie care crește înapoi, iar după 2 minute se dizolvă.

Pe seed-ul implicit, deasupra paginii trebuie să vă iasă:

| Comanda | Timp de parcurs | Debit | Revenire după incident |
|---|---|---|---|
| `python arata.py 1` | 334,4 s | 2053 veh/h | 184 s |
| `python arata.py 1 --regula vdr` | 382,0 s | 1926 veh/h | 235 s |
| `python arata.py 1 --regula sts` | 334,3 s | 2018 veh/h | 172 s |

Dacă cifrele voastre diferă puțin, dar imaginea arată bine, citiți „Capcane”.

## Capcane

- **Mutați mașinile una câte una** (o buclă `for` care modifică `v` pe parcurs). Testele trec uneori, dar ambuteiajele arată ciudat. Calculați totul din `v_old`.
- **Mai multe apeluri `rng.random`**, de exemplu câte unul pe mașină sau unul separat pentru VDR. Imaginea arată bine, dar cifrele nu se potrivesc cu tabelul, iar testul de referință pică. Folosiți **un singur** `rng.random(n)`.
- **VDR după viteza nouă.** „Era oprită” înseamnă viteza **veche** (`v_old == 0`), nu cea de după accelerare, care nu mai e niciodată 0.
- **`and` în loc de `&`.** Pe vectori NumPy, condițiile se combină cu `&` și `|`, iar fiecare condiție stă între paranteze: `(rule == "sts") & (gaps > 0)`.
- **Frânare înainte de accelerare.** Ordinea contează: întâi regula 1, apoi regula 2.

## Pentru raport

- Rulați `python scripts/space_time.py` și `python scripts/fundamental_diagram.py`. Diagrama fundamentală (fluxul în funcție de densitate) arată capacitatea drumului pentru fiecare regulă. Ce regulă dă cea mai mare capacitate și de ce?
- De ce coada stă mai mult cu VDR decât cu NaSch, deși diferă doar regula de pornire?
