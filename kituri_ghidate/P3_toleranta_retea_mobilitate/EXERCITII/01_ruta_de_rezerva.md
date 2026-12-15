# Exercițiul 1. Ruta de rezervă

**Unde:** `src/sada/p3/routes.py`, funcțiile `blocked_edges` și `backup_route`.
**Verificare:** `pytest -q tests/test_ex01_rezerva.py` și `python arata.py 1`.

## Ideea

Pentru fiecare pereche origine–destinație (de exemplu dintr-un cartier spre un spital), controllerul știe dinainte **două drumuri**:

- **ruta principală:** drumul cel mai scurt (gata, `primary_route`);
- **ruta de rezervă:** un al doilea drum, care nu folosește **nicio stradă** a primului.

Când cade o stradă de pe ruta principală, perechea trece instantaneu pe rezervă, fără niciun calcul. E nivelul 2 al recuperării (exercițiul 2). De aceea rezerva trebuie calculată dinainte, pentru toate perechile: aici scrieți cum.

## Rețeaua, ca graf

Rețeaua e un `networkx.MultiDiGraph`:

- **nodurile** sunt intersecțiile (1141);
- **muchiile** sunt sensuri de stradă: o stradă cu dublu sens are două muchii, u → v și v → u;
- între aceleași două noduri pot exista **mai multe muchii paralele**, cu cheile 0, 1, … (de exemplu benzi descrise separat în OpenStreetMap). O muchie se identifică deci prin `(u, v, cheie)`;
- fiecare muchie are lungimea în metri, `length`.

```python
G.has_edge(u, v)          # există cel puțin o muchie u -> v?
G[u][v]                   # dicționarul muchiilor paralele u -> v: {0: {...}, 1: {...}}
list(G[u][v])             # cheile lor: [0] sau [0, 1]
```

O rută e o listă de noduri, `[n0, n1, n2, ...]`. Tronsoanele ei sunt perechile consecutive: `zip(r[:-1], r[1:])`.

## Partea 1: `blocked_edges`, ce ocupă o rută

Întoarce toate muchiile pe care trebuie să le evite rezerva, ca listă de `(u, v, cheie)`:

- pentru fiecare tronson `(u, v)` al fiecărei rute;
- toate muchiile paralele `u → v` (toate cheile);
- **în modul `"street"`, și toate muchiile `v → u`**, dacă există.

De ce și sensul opus: o inundație sau un pod închis blochează strada întreagă, în ambele sensuri. O „rezervă” care merge pe aceeași stradă, doar în sens invers, ar cădea odată cu ruta principală, deci nu e o rezervă.

```
principala:   A ──▶ B ──▶ C ──▶ D
                    ◀──
                 (C ▶ B există)

"edge":    blocate A▶B, B▶C, C▶D             (C ▶ B rămâne liberă)
"street":  blocate A▶B, B▶C, C▶B, C▶D        (și sensul opus al străzii B–C)
```

## Partea 2: `backup_route`, drumul care ocolește

1. Calculați muchiile de ascuns: `blocked_edges(G, [primary, *avoid], mode)` (`avoid` poate fi `None`; tratați-l ca listă goală).
2. Faceți o **vedere** a grafului fără ele: `H = nx.restricted_view(G, nodes=[], edges=ascunse)`. Nu copiați graful și nu ștergeți muchii din `G`: pentru 336 de perechi, copiile ar dura mult, iar ștergerea ar strica graful pentru toți ceilalți.
3. Drumul minim în `H`: `nx.shortest_path(H, o, d, weight=weight)`.
4. Dacă nu există, networkx aruncă `nx.NetworkXNoPath`: prindeți excepția și întoarceți `None`.

## Ce trebuie să vedeți

În pagina deschisă de `python arata.py 1`:

- fiecare origine e un punct: **verde** dacă are rezervă, **roșu** dacă nu are;
- la click pe o origine apar ruta principală (alb) și rezerva (verde, punctat). Rezerva nu atinge nicio stradă albă, nici în sens invers;
- deasupra:

| | |
|---|---|
| perechi cu rezervă | **199 din 336 (59%)** |
| spre spitale cu rezervă | **26 din 36** |
| rezerva e mai lungă cu | **28% (mediana)** |

Dacă în `config/default.yaml` puneți `recovery.route_mode: edge`, trebuie să iasă 202 perechi cu rezervă: câteva perechi „câștigă” o rezervă pe sensul opus al aceleiași străzi. E o rezervă care, la o inundație, ar cădea odată cu ruta principală.

## De ce 41% din perechi nu au rezervă

Nu e o greșeală: e una dintre cele mai bune observații pentru raport. Dați click pe câteva origini roșii și uitați-vă de unde pleacă:

- **un nod cu o singură ieșire**, de exemplu o stradă cu sens unic care iese dintr-o fundătură. Orice drum care pleacă de acolo trece pe aceeași primă stradă, deci nu pot exista două drumuri fără străzi comune;
- **o singură legătură peste Bega** pe direcția aceea;
- destinații cu o singură intrare (unele spitale).

Numărați-le și clasificați-le în raport („puncte vulnerabile ale rețelei”).

## Capcane

- **Doar cheia 0.** Între două noduri pot exista două muchii paralele. Dacă o blocați doar pe prima, rezerva „scapă” pe a doua și pare disjunctă, deși folosește aceeași stradă.
- **`G.remove_edge`.** Modifică graful pentru toate perechile de după. Folosiți `restricted_view`.
- **Sensul opus fără `has_edge`.** Pe o stradă cu sens unic, `G[v][u]` aruncă `KeyError`. Verificați întâi.
- **Excepția prinsă prea larg.** Prindeți `nx.NetworkXNoPath`, nu `Exception`: o greșeală de cod ar fi ascunsă și ar arăta ca „fără rezervă”.

## Pentru raport

- Câte perechi nu au rezervă și din ce cauze (vedeți mai sus)? Arătați 2–3 exemple pe hartă.
- Cu cât e mai lungă rezerva decât ruta principală? Contează pentru perechile spre spitale?
- Extensiile din kit (gata): `n_backups: 2` (două rezerve), `suurballe: true` (perechea de drumuri disjuncte de cost minim) și `partial: true` (rezervă „cât mai disjunctă”). Varianta `nivele_1_3_v2` le folosește. Câte perechi în plus primesc o rezervă?
