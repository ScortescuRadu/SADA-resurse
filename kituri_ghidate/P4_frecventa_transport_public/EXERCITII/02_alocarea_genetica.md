# Exercițiul 2. Alocarea cu algoritm genetic

**Unde:** `src/sada/p4/ga_alloc.py`, funcțiile `cost_terms` și `Problem.repair`.
**Verificare:** `pytest -q tests/test_ex02_alocare.py` și `python arata.py 2`.

## Ideea

Regula simplă (exercițiul 1) mută câte o cursă, de pe linia cea mai goală pe cea mai plină. Algoritmul genetic caută, la fiecare fereastră, **toată alocarea deodată**: câte curse să aibă fiecare linie, astfel încât costul total să fie cât mai mic și bugetul de ore-vehicul să fie respectat. Bucla algoritmului genetic e gata (`genetic`: turnir, încrucișare, mutație, elitism). Voi scrieți cele două piese care spun *ce e bun* și *ce e permis*:

- **`cost_terms`**: cât costă o alocare (așteptare + pasageri fără loc);
- **`Problem.repair`**: cum faceți o alocare oarecare să încapă în buget, folosindu-l bine.

## Unitățile

Algoritmul lucrează cu numere întregi. Unitatea e 1/16 dintr-o cursă pe sens pe fereastră: `x = 16` înseamnă o cursă la 15 minute, `x = 32` una la 7,5 minute. Așa, orarul real se scrie exact în numere întregi. În cod: `curse = x / UNIT`, cu `UNIT = 16`.

## Partea 1: costul

Pentru fiecare linie `i`, cu cererea prognozată `D_i` (pasageri în secțiunea cea mai încărcată) și `cap_i` locuri pe vehicul:

```math
\text{cost} = \underbrace{\sum_i D_i \cdot \frac{h_i}{2}}_{\text{așteptare}} \;+\; w_{\text{crowd}} \cdot \underbrace{\sum_i \text{curse}_i \cdot E\left[(L_i - \text{cap}_i)^+\right]}_{\text{pasageri fără loc}}
```

- **Așteptarea:** intervalul e `h_i = 15 / curse_i` minute. Un pasager care vine la întâmplare așteaptă în medie jumătate din interval. Înmulțit cu numărul de pasageri dă pasageri × minute.
- **Pasagerii fără loc:** încărcarea unei curse, `L_i`, nu e mereu media `D_i / curse_i`. Vehiculele se grupează, iar unele curse sunt mai pline decât altele. `E[(L − cap)⁺]` e câți pasageri rămân în medie pe dinafară la o cursă. O calculează `lognormal_excess` (gata), pentru o încărcare lognormală cu variația `cv = 0,25`.
- **`w_crowd = 15`:** un pasager care nu încape „costă” cât 15 minute de așteptare. E o presupunere, pe care o puteți schimba în config (`allocation.w_crowd`) și discuta în raport.

`cost_terms` întoarce cele două sume separat. `total_cost` (gata) le combină.

**Cazuri de margine:** o linie cu 0 curse are interval infinit, deci așteptarea e infinită și toți pasagerii ei rămân pe dinafară. O linie fără pasageri nu adaugă nimic.

**Vectorizat:** algoritmul genetic evaluează toată populația deodată. `x` e o matrice cu un rând pe individ, iar voi întoarceți un cost pe rând (`.sum(1)` adună pe linii).

Exemplu: o linie cu 100 de pasageri și o cursă la 15 minute, cu 100 de locuri:

| | |
|---|---|
| așteptare | 100 × 15 / 2 = **750** pasager·minute |
| media pe cursă | 100 = exact capacitatea |
| fără loc | ≈ **9,8** pasageri (unele curse au peste 100) |

## Partea 2: repararea la buget

Mutațiile și încrucișarea produc alocări care depășesc bugetul sau îl lasă nefolosit. `repair` le îndreaptă, în trei pași:

1. **Între limite:** `np.clip` la `[lo, hi]`.
2. **În buget:** cât timp orele-vehicul depășesc bugetul, scădeți o unitate de pe linia unde **costul crește cel mai puțin pe ora-vehicul economisită**. Încercați toate liniile odată, ca matrice cu un rând pe candidat, și alegeți minimul.
3. **Folosiți ce a rămas:** cât încape o unitate, adăugați-o pe linia unde **costul scade cel mai mult pe ora-vehicul**. Vă opriți când nu mai încape nimic sau când nicio unitate în plus nu mai ajută.

E o euristică lacomă. Singură dă deja o alocare bună; algoritmul genetic o îmbunătățește, pentru că explorează combinații la care un pas lacom nu ajunge. În testul `test_algoritmul_genetic_bate_repararea`, repararea singură dă un cost de 2906,8, iar algoritmul genetic coboară la 2865,8.

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 2`:

- alocarea se schimbă mai mult la fiecare fereastră decât la regula simplă: jurnalul arată toate liniile care primesc sau pierd curse („13 +3.75, 33 -1.25, …”);
- liniile roșii devin mai puține, mai repede.

Pe seed-ul implicit:

| Comanda | Curse supraaglomerate | Pasageri fără loc | Așteptare medie |
|---|---|---|---|
| `python arata.py 1` (regula simplă, pentru comparație) | 13,7% | 5,9% | 7,21 min |
| `python arata.py 2` | 11,8% | 4,8% | 7,06 min |
| `python arata.py 2 --varianta ga_predictiv` | 12,0% | 4,8% | 7,07 min |
| `python arata.py 2 --varianta optim_exact` | 12,0% | 4,8% | 7,07 min |
| `python arata.py 2 --scenariu inchidere_linie` | 12,6% | 5,3% | 6,73 min |

`ga_predictiv` și `optim_exact` folosesc aceeași prognoză (profilul istoric) și aceeași penalizare pe schimbări; diferă doar metoda: algoritmul genetic față de optimul exact (MILP). Dau aceleași cifre, deci algoritmul genetic își găsește optimul. Diferența față de `alg_genetic` vine din prognoză, nu din algoritm.

## Capcane

- **Bucle pe linii și pe indivizi.** Merge, dar algoritmul genetic evaluează mii de alocări pe fereastră și devine lent. Folosiți operații pe matrice.
- **`D / 0`.** Pentru liniile fără curse, folosiți `np.where` cu un numitor sigur (`np.maximum(trips, 1e-12)`), altfel apar avertismente și NaN.
- **Repararea modifică intrarea.** `np.clip` face o copie; lucrați pe ea, nu pe vectorul primit.
- **Bugetul la egalitate.** Comparați cu o toleranță (`+ eps`): 2,9999999 ore-vehicul încap într-un buget de 3.

## Pentru raport

- Regula simplă față de algoritmul genetic față de optimul exact, pe 20 de seed-uri și pe toate scenariile. Merită complexitatea?
- Sensibilitatea la `w_crowd`: cum se schimbă alocarea dacă un pasager fără loc „costă” 5 minute? Dar 60? (`python scripts/sensitivity.py`)
- Variantele `ga_predictiv` (prognoză din profilul istoric + penalizare pe schimbări) și `oracol` (cererea viitoare cunoscută): cât câștigă o prognoză mai bună?
