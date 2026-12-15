# Exercițiul 1. Algoritmul genetic

**Unde:** `src/sada/p2/ga.py`, funcțiile marcate „EXERCIȚIUL 1”.
**Verificare:** `pytest -q tests/test_ex01_ga.py` și `python arata.py 1`.

## Problema, pe scurt

Primăria are 40 de intervenții posibile (semafoare, piste de biciclete, treceri la școli, microbuze…), cu un cost total de 17,5 milioane de euro și un buget de doar 6,1 milioane. Fiecare intervenție aduce un beneficiu. Căutați setul cu beneficiul total cel mai mare care încape în buget. E problema rucsacului: cu 40 de intervenții sunt 2⁴⁰, adică peste un trilion de combinații.

Un **individ** e o soluție: un vector de 40 de biți, câte unul pe intervenție (1 = aleasă). **Populația** sunt 80 de indivizi, ținuți ca matrice 80 × 40 în `self.pop`. Algoritmul imită evoluția: indivizii buni au mai multe șanse să devină părinți, copiii amestecă genele părinților și suferă mici mutații, iar după câteva zeci de generații populația ajunge la soluții foarte bune.

Bucla principală e gata (`run`). La fiecare generație:
1. aplică schimbările programate (la exercițiul 2);
2. calculează fitness-ul tuturor indivizilor: **funcția voastră `fitness`**;
3. lasă controllerul să intervină (exercițiul 2);
4. notează statisticile;
5. construiește generația următoare: **funcția voastră `next_generation`**, care folosește turnirul, încrucișarea și mutația voastră.

## Ce scrieți

| Piesa | Ce face | Rânduri |
|---|---|---|
| `fitness(x)` | cât de bun e individul x, ținând cont de buget | 5–6 |
| `_random_individuals(m)` | m indivizi aleatori (populația inițială, imigranții) | 4 |
| `_tournament()` | alege un părinte: cel mai bun din 3 indivizi trași la sorți | 3 |
| `_crossover(a, b)` | încrucișarea uniformă a doi părinți | 4 |
| `_mutate(x)` | inversează câțiva biți la întâmplare | 1 |
| `next_generation()` | elitism + părinți, copii, mutații, până se umple populația | 10 |

### Fitness: ce faceți cu soluțiile prea scumpe

Un individ aleator depășește des bugetul. Două variante, alese în config (`ga.constraint`):

- **Reparare** (implicit): `self.repair(x)` scoate intervențiile cu cel mai prost raport beneficiu/cost până încape în buget, **pe loc**. Fitness-ul e beneficiul individului reparat. Pentru că rândul din populație rămâne reparat, copiii lui moștenesc versiunea care încape.
- **Penalizare**: individul rămâne cum e, dar pierde din fitness proporțional cu cât depășește: `objective(x) − v["budget"] × self.lam − self.big × (celelalte încălcări)`. Un individ peste buget poate supraviețui, dar pierde în fața celor care încap.

### Indivizii aleatori

Fiecare bit e 1 cu probabilitatea `q = buget / costul intervențiilor disponibile` (aici 6,1 / 17,5 ≈ 0,35), limitată între 0,05 și 0,6. De ce nu 0,5: un individ cu jumătate din intervenții ar costa în medie 8,7 milioane, mult peste buget. Cu q ≈ 0,35, un individ aleator costă cam cât bugetul, deci populația pornește aproape de zona bună.

### Turnirul

Trageți la sorți 3 indivizi (`self.k`). Câștigă cel cu fitness-ul cel mai mare și devine părinte. Cu 3, presiunea de selecție e moderată: cei buni sunt aleși des, dar și cei medii mai au șanse, ceea ce păstrează diversitatea.

```
fitness:   [10, 50, 20, 40, 30]
trași:      indicii 0, 2, 4   ->  fitness 10, 20, 30   ->  câștigă indicele 4
```

### Încrucișarea uniformă

Cu probabilitatea 0,9, doi părinți își schimbă genele pe pozițiile alese la întâmplare (50% fiecare poziție):

```
a     = 0 0 0 0          masca = T F T F         a' = 1 0 1 0
b     = 1 1 1 1                                  b' = 0 1 0 1
```

### Mutația

Fiecare bit se inversează cu probabilitatea `self.p_mut` (implicit 1/40 = 0,025, deci în medie un bit pe copil). Folosiți **atributul** `self.p_mut`, nu o constantă: la exercițiul 2, controllerul îl mărește temporar.

### Generația nouă

```
ordine = indicii sortați după fitness, descrescător
nou = copii ale primilor `elitism` (2) indivizi          ← elitismul: cei mai buni nu se pierd
cât timp nou are mai puțin de pop_size (80):
    a, b = două turniruri (cu .copy()!)
    a, b = încrucișare(a, b)
    mutație(a), mutație(b)
    adaugă a; adaugă b dacă mai e loc
self.pop = np.array(nou)
```

## Ordinea apelurilor `rng` (pentru reproductibilitate)

Rezultatele trebuie să depindă doar de seed. Ca testul de referință să treacă, păstrați exact ordinea asta pentru fiecare pereche de copii:

1. turnir pentru `a`: `self.rng.integers(0, len(self.pop), self.k)`
2. turnir pentru `b`: la fel
3. încrucișare: `self.rng.random()`, apoi, doar dacă se încrucișează, `self.rng.random(n)` pentru mască
4. mutația lui `a`: `self.rng.random(n)`
5. mutația lui `b`: `self.rng.random(n)`

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 1`:

- curba verde (cel mai bun) urcă repede în primele 20–30 de generații și se apropie de linia galbenă (optimul exact, 377,49);
- curba gri (media populației) urcă și ea, puțin sub cea verde;
- pe hartă, intervențiile alese se schimbă des la început, apoi se stabilizează. Microbuzul I36, cel mai mare cerc mov, apare aproape mereu ales: aduce de două ori beneficiul oricărei alte intervenții.

Pe seed-ul implicit, deasupra paginii trebuie să vă iasă:

| Comanda | La final | Eroare offline | Evaluări |
|---|---|---|---|
| `python arata.py 1` | 99,4% din optim | 0,94% | 12.000 |
| `python arata.py 1 --penalizare` | 100,0% din optim | 0,89% | 12.000 |
| `python arata.py 1 --cu-schimbari` | 99,8% din optim | 0,35% | 32.000 |

## Capcane

- **Turnir fără `.copy()`.** Turnirul întoarce un rând din populație. Dacă îl modificați direct (încrucișare, mutație), stricați părintele din populația veche. În `next_generation`, faceți `.copy()` imediat după turnir.
- **Mutație cu `1/n` scris de mână.** La exercițiul 2, controllerul schimbă `self.p_mut`. Dacă mutația nu îl citește, hipermutația nu face nimic.
- **Elitism fără copie.** `self.pop[i]` fără `.copy()` e o vedere în matricea veche.
- **Fitness pe individul nereparat.** Cu reparare, fitness-ul se calculează *după* `self.repair(x)`, pe individul care încape.
- **Comparați la același număr de evaluări, nu de generații.** O generație înseamnă 80 de evaluări. Lacomul și căutarea aleatoare se compară cu AG-ul la același număr de evaluări; experimentele fac asta deja.

## Pentru raport

- Cât de departe e algoritmul de optimul exact după 50, 100, 150 de generații? Dar strategia lacomă?
- Reparare sau penalizare: care converge mai repede pe instanța asta? Care revine mai repede după schimbări (`--cu-schimbari`)? De ce?
