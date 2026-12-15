# Exercițiul 2. Recuperarea pe niveluri

**Unde:** `src/sada/p3/recovery.py`, metoda `decide_pair` a clasei `HierarchicalRecovery`.
**Verificare:** `pytest -q tests/test_ex02_recuperare.py` și `python arata.py 2`.
**Înainte:** exercițiul 1 trebuie să meargă.

## Ideea: trei niveluri, ca la codurile corectoare de erori

| Nivel | Ce face | Cât costă | Cine îl scrie |
|---|---|---|---|
| 1, detecție | găsește perechile ale căror rute trec pe străzile căzute, printr-un index stradă → perechi | aproape nimic | gata |
| 2, corecție | trece perechea pe ruta de rezervă calculată dinainte | nimic | **voi** |
| 3, degradare controlată | caută un drum nou pe rețeaua avariată (Dijkstra), întâi pentru perechile spre spitale | scump: un Dijkstra pe pereche | **voi** |

Ideea: rezolvi tot ce poți cu soluția cea mai ieftină și urci la nivelul următor doar când trebuie. La un defect mare (o inundație), sute de perechi sunt afectate deodată. Dacă ai recalcula drumul pentru toate, bucla ar dura mult, iar într-o situație reală controllerul trebuie să răspundă repede.

## Ce face bucla, la fiecare ciclu

1. **Monitor** (gata): ce străzi au căzut de la ciclul trecut.
2. **Analyze** (gata, nivelul 1): ce perechi au acum ruta curentă întreruptă, plus cele rămase în așteptare de data trecută. Perechile spre spitale vin primele.
3. **Plan**: pentru fiecare pereche afectată, **funcția voastră `decide_pair`** spune ce se face cu ea. Bucla din jurul ei (gata) ține evidența încărcării străzilor și a bugetului.
4. **Execute** (gata): aplică deciziile și actualizează indexul.

## `decide_pair(od, load, budget)`: decizia pentru o pereche

Întoarce `(nivel, ruta, buget_ramas)`:

| nivel | înseamnă | ruta |
|---|---|---|
| `2` | perechea trece pe o rezervă precalculată | rezerva |
| `3` | perechea primește un drum nou, calculat pe rețeaua avariată | drumul nou |
| `-1` | fără serviciu | `None` |
| `"asteapta"` | nu mai e buget în ciclul ăsta; perechea se reia la ciclul următor | `None` |

Logica, în ordine (ordinea e ierarhia):

```
1. NIVELUL 2: prima rezervă din r["alternatives"] care
       e altceva decât ruta curentă,
       e întreagă (net.route_ok),
       și încape în capacitatea străzilor (self._fits) SAU perechea e prioritară
   -> (2, rezerva, budget)

2. dacă varianta n-are nivelul 3 (self.levels == "level2"),
   sau nivelul 3 e doar pentru prioritare (self.scope == "priority") și perechea nu e prioritară
   -> (-1, None, budget)

3. BUGETUL (doar perechile NEprioritare):
       dacă budget <= 0  -> ("asteapta", None, budget)
       altfel budget -= 1

4. NIVELUL 3: Dijkstra pe rețeaua avariată
       fn = self._weight_fn(net.failed, load, own, use_cap=not prio)
       p = nx.dijkstra_path(net.G, o, d, weight=fn)       (NetworkXNoPath -> p = None)
   -> (3, p, budget) dacă p există, altfel (-1, None, budget)
```

Câteva lucruri gata pe care le folosiți:

- **`self._fits(load, od, ruta)`**: pe o stradă pot fi deviate cel mult 10 perechi pe bandă (o presupunere despre capacitate, în config: `recovery.edge_capacity`). Dacă rezerva ar trece pe o stradă deja plină, nu încape.
- **`self._weight_fn(...)`**: funcția de cost pentru Dijkstra. Întoarce lungimea muchiei, sau `None` pentru muchiile căzute și pentru străzile pline. Pentru networkx, `None` înseamnă „muchia nu există”.
- **Bugetul**: cel mult 30 de recalculări pe ciclu (`recovery.level3_budget`) pentru perechile obișnuite. Perechile spre spitale nu consumă din buget și nu sunt oprite de capacitate: sunt urgențe.

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 2` (inundația pe Bega, apa crește în 3 faze):

- **ciclul 1:** cad 43 de străzi lângă albie. Câteva perechi trec pe rezervă (verde), multe primesc un drum nou (portocaliu), altele așteaptă bugetul ciclului următor;
- **ciclurile 2–3:** apa crește și cad încă 38, apoi 31 de străzi;
- **ciclurile 4+:** fără defecte noi; perechile amânate se recuperează pe rând, până nu se mai schimbă nimic;
- în jurnal, la fiecare ciclu: câte rute au fost verificate, câte afectate, câte rezolvate pe fiecare nivel;
- graficul: perechile servite scad la defect și urcă la loc; cele spre spitale (portocaliu) rămân aproape de 100%.

Cifrele, la final:

| Comanda | Servite | Spre spitale | Pe rezervă | Recalculate |
|---|---|---|---|---|
| `python arata.py 2 --varianta fara_recuperare` | 68,2% | 77,8% | 0 | 0 |
| `python arata.py 2 --varianta doar_nivel2` | 72,3% | 83,3% | 14 | 0 |
| `python arata.py 2` | 88,7% | 97,2% | 10 | 59 |
| `python arata.py 2 --varianta recalculare_totala` | 95,5% | 97,2% | 0 | 92 |

Plafonul („mai există drum”) e 95,5%: restul perechilor sunt deconectate de apă și nicio metodă nu le poate servi. Recalcularea totală ajunge la plafon, dar fără buget și fără limită de capacitate: toate perechile deviate s-ar înghesui pe aceleași poduri.

## Capcane

- **Nivelul 3 înainte de 2.** Dacă recalculați direct, rezultatul poate arăta bine, dar ați pierdut ierarhia: fiecare pereche consumă un Dijkstra, iar bugetul se termină după 30.
- **Bugetul consumat de prioritare.** Perechile spre spitale nu scad bugetul; altfel, într-o inundație, ambulanțele ar ocupa locurile perechilor obișnuite.
- **Bugetul nu se dă înapoi.** Dacă Dijkstra nu găsește drum, recalcularea s-a făcut totuși: bugetul rămâne scăzut.
- **Rezerva = ruta curentă.** După ce o pereche a trecut pe rezervă și cade și aceea, rezerva *e* ruta curentă. Sariți peste ea (`x is not net.current[od]`), altfel o alegeți iar, deși e căzută.

## Pentru raport

- Comparați variantele (`fara_recuperare`, `doar_nivel2`, `nivele_1_3`, `nivele_1_3_v2`, `recalculare_totala`) pe toate scenariile, pe perechile servite, timpul de recuperare și costul rutelor.
- Ce perechi nu poate salva niciun nivel? (Comparați cu plafonul.)
- Timpul de calcul al buclei (`ctrl_time_ms` în `results/results.csv`): cât economisește ierarhia față de recalcularea totală?
- Ce se schimbă dacă bugetul de recalculări e 10 sau 100? Dar capacitatea străzilor?
