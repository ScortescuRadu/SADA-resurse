# Exercițiul 1. Regula simplă

**Unde:** `src/sada/p4/controller.py`, metoda `plan` a clasei `SimpleRuleController`.
**Verificare:** `pytest -q tests/test_ex01_regula.py` și `python arata.py 1`.

## Problema

Dimineața, între 07:00 și 09:00, unele linii STPT sunt pline ochi (13, E1, 33), iar altele merg aproape goale (14, 11). Orarul e fix. Controllerul vostru îl schimbă din mers: la fiecare 15 minute se uită cât de pline au fost liniile și mută curse de pe cele goale pe cele pline.

**Constrângerea:** flota nu crește. Bugetul e numărul de **ore-vehicul** (câte ore stau vehiculele pe traseu) din orarul real, socotit **separat pe fiecare mod**: un tramvai nu poate circula pe o linie de autobuz.

## Câteva noțiuni

| | Ce înseamnă |
|---|---|
| `trips[r]` | curse pe sens ale liniei r într-o fereastră de 15 minute (1 cursă = un vehicul la 15 minute; 0,75 = la 20 de minute) |
| grad de încărcare | pasageri / (curse × locuri pe vehicul); peste 85% = supraaglomerat |
| `vh_per_trip[r]` | ore-vehicul consumate de o cursă pe linia r (dus-întors, plus întoarcerile la capăt). O linie lungă consumă mai mult |
| `st["lo"][r]` | cel mai mic număr de curse permis: un vehicul la cel mult 20 de minute (0,75), sau cât avea S0, dacă era deja mai puțin |
| `st["hi"][r]` | cel mai mare: de 3 ori S0 (capetele de linie nu încap oricât de multe vehicule) |
| `self.step_trips` | cât se mută la o decizie: o cursă pe oră și pe sens = 0,25 curse pe fereastră |

## Bucla de control

| Etapă | Ce face | Cine o scrie |
|---|---|---|
| **M**onitor | pasagerii, gradul de încărcare și cursele fiecărei linii în fereastra care s-a încheiat | gata |
| **A**nalyze | liniile peste 85% (de la cea mai plină) și cele sub 30% | gata |
| **P**lan | ce curse se mută, de unde și unde | **voi** |
| **E**xecute | aplică mutările, păstrând orele-vehicul | gata |

**Ordinea contează:** controllerul vede încărcarea ferestrei care tocmai s-a încheiat și decide pentru fereastra *următoare*. Nu vede viitorul. Bucla de simulare (gata) respectă asta.

## Regula, pas cu pas

Pentru fiecare linie plină `dst`, de la cea mai plină în jos:

```
1. loc = hi[dst] − trips[dst]; dacă nu mai e loc, treceți la următoarea
2. need = min(step_trips, loc) × vh_per_trip[dst]           ore-vehicul de care e nevoie

3. dacă modul are ore-vehicul NEFOLOSITE (de exemplu de la o linie închisă):
       le dați direct liniei dst                           mutare de_la = None

4. altfel, SURSA = linia aceluiași mod, diferită de dst, care:
       nu e plină (încărcare < 85%),
       are curse de dat (trips − lo > 0),
       și are încărcarea cea mai mică dintre ele
   dacă nu există, treceți mai departe

5. give = min(step_trips, trips[src] − lo[src])              nu sub intervalul maxim
   vh   = min(give × vh_per_trip[src], loc × vh_per_trip[dst])
   mutare {"de_la": src, "la": dst, "ore_vehicul": vh}

6. actualizați copiile locale trips și load (ale lui src și dst), ca linia plină
   următoare să vadă situația de după mutare
```

**De ce prin ore-vehicul:** o cursă pe linia 13 nu e la fel de „scumpă” ca una pe linia 40. Dacă luați o cursă de pe o linie scurtă și o puneți pe una lungă, depășiți bugetul. Socotind în ore-vehicul și convertind la cursele fiecărei linii, totalul rămâne exact același.

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 1`:

- la 07:00, liniile 13 și E1 sunt roșii (peste 100%), iar câteva linii albastre;
- în jurnal, la fiecare fereastră: „linia E7 -> linia 13 (0.18 ore-vehicul); linia 40 -> linia E1 (0.19 ore-vehicul)”, adică de pe cea mai goală pe cea mai plină, între autobuze. Troleibuzul 14 e și el gol, dar nu poate da curse unui autobuz;
- în bare, numărul din dreapta arată cursele față de orarul real: liniile pline câștigă (+), cele goale pierd (−), iar niciuna nu coboară sub 0,75.

Pe seed-ul implicit:

| Comanda | Curse supraaglomerate | Pasageri fără loc | Așteptare medie | Ore-vehicul |
|---|---|---|---|---|
| `python arata.py 1 --varianta orar_fix` | 10,3% | 11,7% | 7,72 min | 139,7 |
| `python arata.py 1` | 13,7% | 5,9% | 7,21 min | 139,7 |
| `python arata.py 1 --scenariu inchidere_linie --varianta orar_fix` | 12,1% | 12,3% | 7,69 min | 131,6 |
| `python arata.py 1 --scenariu inchidere_linie` | 15,5% | 6,4% | 7,10 min | 133,2 |

Orele-vehicul rămân aceleași ca la orarul fix: regula doar mută cursele. (La închiderea liniei, tramvaiele ei rămân disponibile, iar regula le pune pe celelalte linii de tramvai.)

## Paradoxul din tabel

Uitați-vă la primele două rânduri: cu regula voastră, ponderea **curselor supraaglomerate crește** (de la 10,3% la 13,7%), dar **pasagerii fără loc scad la jumătate** (de la 11,7% la 5,9%). Nu e o greșeală.

Regula adaugă curse pe liniile cele mai pline. Multe dintre ele rămân pline și după (cererea e mult peste capacitate), deci apar *mai multe* curse supraaglomerate. Fiecare cursă în plus duce însă zeci de pasageri care altfel ar fi rămas în stație. Metrica din fișă („ponderea curselor supraaglomerate”) și metrica pe pasageri spun povești opuse. Pe asta merită construită discuția din raport.

## Capcane

- **Mutări între moduri.** Un tramvai nu poate deveni autobuz: sursa trebuie să fie din același mod.
- **Sub intervalul maxim.** Fără `lo`, liniile goale ajung la un vehicul la o oră.
- **Copiile locale nu se actualizează.** Dacă după o mutare nu schimbați `trips` și `load`, a doua linie plină ia din aceeași sursă ca și cum nimic nu s-ar fi întâmplat și o golește sub minim.
- **Curse în loc de ore-vehicul.** Testul `test_bugetul_ramane_acelasi` pică: mutați o cursă de pe o linie scurtă pe una lungă, iar totalul crește.

## Pentru raport

- Comparați orarul fix și regula pe toate cele trei scenarii, pe 20 de seed-uri (`scripts/run_all.py`): curse supraaglomerate, pasageri fără loc, așteptare, acoperire.
- Cât de repede reacționează regula la închiderea liniei 2 (în câte ferestre se rezolvă)? Dar la creșterea cererii?
- Ce se întâmplă dacă regula mută două curse pe oră în loc de una (`allocation.rule_step_per_hour` în config)?
