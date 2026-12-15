# Exercițiul 2. Decizia controllerului

**Unde:** `src/sada/p1/controller.py`, funcțiile `next_regime` și `desired_settings`.
**Verificare:** `pytest -q tests/test_ex02_controller.py` și `python arata.py 2`.
**Înainte:** exercițiul 1 trebuie să meargă.

## Ce face controllerul

Coridorul are 10 tronsoane de câte 400 m. La fiecare 30 de secunde, controllerul MAPE-K trece prin patru etape:

| Etapă | Ce face | Cine o scrie |
|---|---|---|
| **M**onitor | citește densitatea medie [veh/km/bandă] și viteza medie [km/h] pe fiecare tronson | gata |
| **A**nalyze | decide regimul fiecărui tronson: „liber”, „aglomerat” sau „blocat” | **voi: `next_regime`** |
| **P**lan | alege regula de mers și, eventual, o viteză maximă redusă pe fiecare tronson | **voi: `desired_settings`** |
| **E**xecute | aplică regulile pe coridor și scrie deciziile în jurnal | gata |

Ideea: pe un tronson liber, NaSch e suficient. Pe unul aglomerat sau blocat, regulile care descriu mai realist pornirea din coloană (VDR, slow-to-start) dau predicții mai bune. În plus, dacă mașinile care vin spre o coadă sunt încetinite din timp, nu se mai înghesuie în ea, iar coada se dizolvă mai repede. Asta e limitarea variabilă a vitezei, VSL (*variable speed limit*).

## Partea 1: `next_regime` (Analyze)

Primește regimul de data trecută (`prev`), densitatea `d`, pragurile `c` și viteza `v`, și întoarce regimul nou.

**De ce două praguri.** Cu un singur prag, de exemplu 30 veh/km, un tronson cu densitatea care oscilează 29, 31, 29, 31 ar sări liber → aglomerat → liber la fiecare fereastră, iar controllerul ar schimba regula încontinuu. Se rezolvă cu **histerezis**: intri în „aglomerat” de la 30 (`enter_dense`), dar ieși abia sub 25 (`exit_dense`). Între 25 și 30, tronsonul rămâne în regimul pe care îl avea.

```
                 enter_dense = 30
liber ──────────────────────────────▶ aglomerat
liber ◀────────────────────────────── aglomerat
                 exit_dense = 25
```

La fel între „aglomerat” și „blocat”, cu `enter_jam = 57` și `exit_jam = 48`. În plus, un tronson e „blocat” și dacă viteza scade sub `enter_jam_speed` (25 km/h). Viteza scade imediat, pe când densitatea medie pe 400 m crește încet când coada ocupă doar o parte din tronson.

Tabelul complet:

| Regimul de acum (`prev`) | Condiție | Regimul nou |
|---|---|---|
| blocat | `d >= exit_jam` sau viteza `<= exit_jam_speed` | blocat |
| blocat | altfel, `d >= exit_dense` | aglomerat |
| blocat | altfel | liber |
| liber sau aglomerat | `d >= enter_jam` sau viteza `<= enter_jam_speed` | blocat |
| aglomerat | altfel, `d >= exit_dense` | aglomerat |
| aglomerat | altfel | liber |
| liber | altfel, `d >= enter_dense` | aglomerat |
| liber | altfel | liber |

Pragurile de viteză pot lipsi din config, iar `v` poate fi `None`. În funcție aveți deja calculate `slow_in` și `slow_stay`, care sunt `True` doar când există și viteza, și pragul. Folosiți-le direct în condiții.

## Partea 2: `desired_settings` (Plan)

Primește lista regimurilor (câte unul pe tronson, de la intrare spre ieșire) și întoarce două liste:

- `rules[s]`: regula pentru tronsonul `s`, adică `policy[regimes[s]]`. Politica implicită din config: liber → `nasch`, aglomerat → `vdr`, blocat → `sts`.
- `vmaxes[s]`: viteza maximă redusă (`vsl_vmax`) pe tronsoanele de limitat, `None` în rest (`None` înseamnă viteza normală).

**Ce tronsoane se limitează:** pentru fiecare tronson `s` blocat, tronsoanele `s−1, …, s−vsl_upstream` din fața lui, adică cele prin care trec mașinile *înainte* să ajungă la coadă. Doar cele care există (indice ≥ 0) și care nu sunt ele însele blocate.

```
tronsoane:   0       1       2       3        4
regim:     liber   liber   liber  BLOCAT    liber
vsl_upstream = 2:          ^^^^^   ^^^^^
vmaxes:    None      1       1     None     None
```

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 2`:

- banda colorată de sub drum își schimbă culorile: albastru (nasch) pe tronsoanele libere, mov (vdr) unde se aglomerează, portocaliu (sts) pe tronsonul incidentului, hașurat alb (VSL) pe cele două tronsoane din amonte;
- în jurnal, deciziile apar în ordine, de exemplu `T4 blocat->sts` și `T2 liber->vmax=1` imediat după incident;
- coada din spatele incidentului rămâne mică și se dizolvă repede.

Pe seed-ul implicit (5) trebuie să vă iasă:

| Comanda | Revenire după incident | Decizii |
|---|---|---|
| `python arata.py 1` (regulă fixă, pentru comparație) | 184 s | 0 |
| `python arata.py 2 --fara-vsl` | 176 s | 25 |
| `python arata.py 2` | 35 s | 30 |

## Nu trageți concluzii dintr-o singură rulare

Încercați `python arata.py 2 --seed 6`: aici varianta adaptivă revine *mai încet* decât regula fixă. Pe un singur seed, norocul (cererea aleatoare, încetinirile) contează cât controllerul. De aceea experimentele (`scripts/run_all.py`) rulează fiecare variantă pe 20 de seed-uri, iar comparația se face cu teste statistice pe perechi (`src/sada/statistica_pereche.py`). Că un controller „pare” mai bun într-o animație nu e un rezultat; un test Wilcoxon pe 20 de perechi este.

## Capcane

- **Un singur prag.** Testul `test_fara_oscilatii` pică, iar în jurnal apar zeci de decizii care se anulează una pe alta.
- **Ordinea condițiilor.** Verificarea „blocat” vine înaintea celei „aglomerat”: un tronson cu densitatea 60 e blocat, chiar dacă e și peste 30.
- **VSL pe tronsoanele de după coadă.** Mașinile de după incident au drum liber; nu le încetiniți.
- **Indicii negativi.** În Python, `regimes[-1]` e *ultimul* tronson, nu o eroare. Când tronsonul blocat e la intrare, nu există nimic în amonte de limitat.

## Pentru raport

- Rulați experimentele (`python scripts/run_all.py`) și comparați `fix_nasch`, `adaptiv` și `adaptiv_vsl` pe timpul de parcurs și timpul de revenire, pe toate seed-urile. E diferența semnificativă statistic?
- Încercați alte praguri (în `config/default.yaml`, secțiunea `controller`) sau altă politică. Ce se întâmplă dacă `exit_dense` e egal cu `enter_dense`?
