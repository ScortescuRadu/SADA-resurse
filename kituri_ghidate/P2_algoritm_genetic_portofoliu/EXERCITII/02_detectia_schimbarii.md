# Exercițiul 2. Detecția schimbării

**Unde:** `src/sada/p2/controller.py`, funcțiile `analyze` și `hypermutation_action`.
**Verificare:** `pytest -q tests/test_ex02_detectie.py` și `python arata.py 2`.
**Înainte:** exercițiul 1 trebuie să meargă.

## Problema

În timpul rulării, problema se schimbă de trei ori:

| Generația | Ce se întâmplă | Optimul exact devine |
|---|---|---|
| 0 | starea inițială | 377,49 |
| 100 | bugetul scade cu 30% (rectificare bugetară) | 324,61 |
| 200 | I36, cea mai valoroasă intervenție, devine imposibilă (aviz refuzat) | 243,16 |
| 300 | ponderile devin 50% beneficiu, 50% echitate | 172,58 |

**Algoritmul nu e anunțat.** Nimeni nu-i spune „bugetul tocmai a scăzut”. Soluția cea mai bună de până atunci poate deveni prea scumpă sau poate conține o intervenție care nu mai există. Controllerul trebuie să *observe* singur că s-a întâmplat ceva și să reacționeze.

## Bucla de control

| Etapă | Ce face | Cine o scrie |
|---|---|---|
| **M**onitor | reevaluează santinelele, citește fitness-ul elitei de data trecută, cel mai bun, media, diversitatea | gata |
| **A**nalyze | decide: „schimbare detectată”, „stagnare” sau „normal” | **voi: `analyze`** |
| **P**lan | alege răspunsul: hipermutație, imigranți, repornire, arhivă | **voi: hipermutația** (`hypermutation_action`); restul e gata |
| **E**xecute | aplică răspunsul în algoritm | gata |

## Partea 1: `analyze`, cum observi o schimbare

Ideea de bază: **un individ fix are mereu același fitness, cât timp problema e aceeași.** Dacă același individ are brusc alt fitness, s-a schimbat problema. Controllerul se uită la două lucruri:

- **Santinelele:** 5 indivizi aleși la început și păstrați deoparte. Unul e „toate intervențiile”, care după reparare reacționează la orice: buget, intervenții retrase, ponderi. Sunt reevaluați la fiecare generație: costă 5 evaluări pe generație, pe care le numărați.
- **Elita:** cel mai bun individ de data trecută trece neschimbat în generația asta (elitism). Dacă are acum alt fitness, problema s-a schimbat. Nu costă nimic: fitness-ul lui e oricum calculat.

Comparația „s-a schimbat?” o face `sentinel_changed(vechi, nou)`, care e gata. Ea tolerează diferențele de rotunjire, deci nu comparați numere reale cu `==`.

Pe lângă schimbare, `analyze` detectează și **stagnarea**: cel mai bun nu s-a îmbunătățit de 30 de generații. Unele răspunsuri o folosesc.

Pașii exacți sunt în comentariile funcției. Esențial: după comparație, valorile **de acum** devin referința pentru generația următoare (`st["sent_fit"]`, `st["elite_fit"]`).

## Partea 2: hipermutația

După o schimbare, populația e strânsă în jurul soluției vechi: indivizii seamănă între ei, iar o mutație de 1/40 îi mișcă foarte puțin. **Hipermutația** mărește mutația de 5 ori (de la 0,025 la 0,125) timp de 10 generații, ca populația să exploreze din nou. Apoi mutația revine la normal.

`hypermutation_action(stare, g)` întoarce:

| Situația | Ce întoarceți |
|---|---|
| `stare == "schimbare detectată"` | `{"p_mut": baza × 5, "pana_la": g + 10}` |
| hipermutația e pornită și `g >= st["hyper_until"]` | `{"p_mut": baza, "pana_la": None}` |
| altfel | `None` |

Factorul (5) și durata (10) se citesc din config, ca să le puteți schimba în experimente.

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 2`:

- liniile portocalii (schimbările) la generațiile 100, 200 și 300, iar **chiar peste ele, liniile mov** (detecțiile voastre). O detecție întârziată sau o linie mov fără una portocalie (alarmă falsă) înseamnă că `analyze` greșește;
- în graficul „Mutația”, trei salturi la 0,125, fiecare de 10 generații;
- în jurnal: „detectat prin santinele: p_mut = 0.1250 până la g 110”, apoi „normal: p_mut = 0.0250 (revine la normal)”;
- pe hartă, la generația 200, I36 apare tăiat cu × (retras).

Pe seed-ul implicit trebuie să vă iasă:

| Comanda | La final | Eroare offline | Revenire la 99% | Detecții |
|---|---|---|---|---|
| `python arata.py 2` | 100,0% | 0,40% | 3,3 generații | 100, 200, 300 |
| `python arata.py 2 --raspuns niciunul` | 99,8% | 0,35% | 1,0 generații | – |
| `python arata.py 2 --penalizare` | 100,0% | 1,71% | 20,3 generații | 100, 200, 300 |
| `python arata.py 2 --penalizare --raspuns niciunul` | 100,0% | 1,02% | 14,7 generații | – |
| `python arata.py 2 --penalizare --raspuns imigranti` | 100,0% | 0,90% | 7,3 generații | 100, 200, 300 |

## Surpriza: hipermutația nu ajută mereu

Uitați-vă la tabel: pe portofoliul ăsta, hipermutația revine *mai încet* decât algoritmul fără controller, iar imigranții revin cel mai repede. Nu e o greșeală în codul vostru: e un rezultat. De ce s-ar întâmpla asta?

- Cu **reparare**, un individ care depășește noul buget e reparat imediat: populația rămâne mereu fezabilă, aproape de noul optim. Algoritmul își revine practic singur, iar hipermutația doar strică indivizii buni.
- Cu **penalizare**, după tăierea bugetului mulți indivizi devin nefezabili. Mutația mai mare îi împrăștie în toate direcțiile; imigranții aduc în schimb indivizi noi, generați *pentru bugetul nou*.

Asta e o întrebare foarte bună pentru raport. Verificați-o pe toate cele 30 de rulări (`scripts/run_all.py`), nu pe un singur seed.

## Capcane

- **Comparați fitness-uri reale cu `==`.** Folosiți `sentinel_changed`; o diferență de 1e-12 din rotunjiri nu e o schimbare.
- **Uitați să actualizați referința.** Dacă `st["sent_fit"]` rămâne vechi, după prima schimbare detectați „schimbare” la fiecare generație.
- **Elita la prima generație.** Atunci `st["elite_fit"]` e `None`: nu aveți cu ce compara, deci nu e schimbare.
- **Hipermutația nu se oprește.** Dacă nu întoarceți acțiunea de revenire, mutația rămâne la 0,125 până la final, iar algoritmul nu mai converge.

## Pentru raport

- Întârzierea detecției: în câte generații observă controllerul fiecare schimbare? Ce se întâmplă cu mai puține santinele (`controller.n_sentinels` în config)?
- Comparați răspunsurile (`ag_static`, `ag_hipermut`, `ag_imigranti`, `ag_repornire`, `ag_arhiva`) pe eroarea offline și pe revenire, pe 30 de rulări, cu testele statistice pe perechi.
- Scenariul `tm_A_40_revenire` (bugetul scade, revine, scade): ajută arhiva când problema revine la o stare cunoscută?
