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
