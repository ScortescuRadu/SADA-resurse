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
