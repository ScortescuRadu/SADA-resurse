"""Rutele principale și rutele de rezervă (partea „precalculată” a nivelului 2).

EXERCIȚIUL 1 e în acest fișier: `blocked_edges` și `backup_route`. Ghidul complet e în
EXERCITII/01_ruta_de_rezerva.md. Tot restul e gata și le folosește pe ale voastre.

Alegerea pentru ruta de rezervă (GHID.md, pasul 3): implicit e disjunctă pe **străzi**,
nu doar pe muchii orientate. Dacă ruta principală folosește u→v, rezerva nu are voie
nici pe u→v, nici pe v→u, pentru că o inundație sau un pod închis blochează ambele sensuri.
Modul `edge` (doar muchia orientată) rămâne disponibil pentru comparație.

Varianta simplă (elimini ruta principală, cauți din nou drumul minim) ratează perechile
din „topologiile capcană”: drumul minim trece exact prin locul care le-ar separa pe
celelalte două, deși o pereche de drumuri disjuncte există. Pentru acestea, `disjoint_pair`
calculează perechea de drumuri disjuncte de cost total minim (Suurballe, 1974; aici ca
flux de cost minim cu două unități), folosită ca rezerve suplimentare.
"""
from __future__ import annotations

import networkx as nx

from .graph_io import node_key, path_edges


def primary_route(G, o, d, weight: str = "length") -> list:
    """Drumul minim, ca listă de noduri (gata)."""
    return nx.shortest_path(G, o, d, weight=weight)


# =====================================================================================
#  EXERCIȚIUL 1: ruta de rezervă
# =====================================================================================
def blocked_edges(G, routes, mode: str = "street") -> list:
    """Toate muchiile grafului ocupate de rutele date, ca listă de (u, v, cheie).

    G e un MultiDiGraph: între două noduri pot exista MAI MULTE muchii paralele (cheile
    0, 1, ...), de exemplu două benzi descrise separat în OpenStreetMap. Toate trebuie
    blocate, altfel rezerva „scapă” pe o muchie paralelă.

    O rută e o listă de noduri [n0, n1, n2, ...]; tronsoanele ei sunt perechile
    consecutive (n0, n1), (n1, n2), ...

    mode:
      "edge"    blocați doar muchiile pe sensul rutei: u -> v
      "street"  blocați și sensul opus, v -> u (dacă există): o inundație sau un pod închis
                blochează strada întreagă, deci o rezervă pe sensul opus al aceleiași
                străzi n-ar fi de fapt o rezervă

    Pentru fiecare tronson (u, v) și fiecare sens de luat în seamă (a, b):
      - dacă G.has_edge(a, b) e fals, treceți mai departe (strada nu are sensul opus);
      - altfel, adăugați (a, b, k) pentru fiecare cheie k din G[a][b].
    Întoarceți o listă fără dubluri (folosiți un set pe parcurs).
    """
    # ---- de aici scrieți voi ------------------------------------------------------
    # out = set()
    # for r in routes:
    #     for u, v in zip(r[:-1], r[1:]):
    #         sensuri = ...                    # [(u, v), (v, u)] la "street", [(u, v)] la "edge"
    #         for a, b in sensuri:
    #             ...
    # return list(out)
    # -------------------------------------------------------------------------------
    raise NotImplementedError(
        "Exercițiul 1: completați blocked_edges (vedeți EXERCITII/01_ruta_de_rezerva.md)")


def _blocked(G, routes, mode: str) -> list:
    """Nume vechi, folosit în restul modulului (gata)."""
    return blocked_edges(G, routes, mode)


def backup_route(G, o, d, primary: list, weight: str = "length", mode: str = "street",
                 avoid: list | None = None) -> list | None:
    """O rută de rezervă de la o la d, fără nicio muchie (sau stradă, la mode="street")
    comună cu ruta principală `primary` și cu rutele din `avoid`; None dacă nu există.

    Ideea: „ascundeți” din graf tot ce folosește ruta principală, apoi căutați drumul minim
    în ce a rămas. Dacă nu mai există niciun drum, perechea nu are rezervă disjunctă.

      1. muchiile de ascuns: blocked_edges(G, [primary, *avoid], mode)   (avoid poate fi None)
      2. graful fără ele, FĂRĂ copiere (o copie a grafului ar dura mult pentru sute de perechi):
             H = nx.restricted_view(G, nodes=[], edges=muchiile_de_ascuns)
      3. drumul minim în H: nx.shortest_path(H, o, d, weight=weight)
      4. dacă nu există drum, networkx aruncă nx.NetworkXNoPath: prindeți-o și întoarceți None.
    """
    # ---- de aici scrieți voi ------------------------------------------------------
    # ascunse = blocked_edges(G, [primary, *(avoid or [])], mode)
    # H = ...
    # try:
    #     return ...
    # except nx.NetworkXNoPath:
    #     return None
    # -------------------------------------------------------------------------------
    raise NotImplementedError(
        "Exercițiul 1: completați backup_route (vedeți EXERCITII/01_ruta_de_rezerva.md)")


def least_shared_route(G, o, d, avoid: list, weight: str = "length", mode: str = "street") -> list | None:
    """Ruta care are cât mai puține străzi comune cu rutele din `avoid` și, la egalitate, e cea
    mai scurtă (penalizare mare pe străzile comune, în loc să le elimine). Folosită când nu
    există o rezervă complet disjunctă: de obicei, perechea are în comun doar strada de acces
    (un nod cu o singură ieșire pe stradă cu sens unic) și restul rutei e protejat."""
    blocked = set(_blocked(G, avoid, mode))
    big = 1e7

    def w(u, v, dd):
        return min(x.get(weight, 1.0) + (big if (u, v, k) in blocked else 0.0) for k, x in dd.items())
    try:
        return nx.shortest_path(G, o, d, weight=w)
    except nx.NetworkXNoPath:
        return None


def shared_edges(route, others) -> int:
    """Câte tronsoane (u, v) din `route` apar și în rutele `others` (în oricare sens)."""
    occ = {frozenset(e) for r in others for e in zip(r[:-1], r[1:])}
    return sum(frozenset(e) in occ for e in zip(route[:-1], route[1:]))


def disjoint_pair(G, o, d, weight: str = "length") -> list[list] | None:
    """Două drumuri o→d fără muchii orientate comune, de cost total minim (Suurballe),
    calculate ca flux de cost minim de valoare 2. None dacă nu există două."""
    H = nx.DiGraph()
    for u, v, data in G.edges(data=True):
        c = int(round(10 * float(data.get(weight, 1.0))))
        if u != v and (not H.has_edge(u, v) or H[u][v]["weight"] > c):
            H.add_edge(u, v, capacity=1, weight=c)
    src = ("__sursa__",)
    H.add_edge(src, o, capacity=2, weight=0)
    flow = nx.max_flow_min_cost(H, src, d)
    if sum(flow[src].values()) < 2:
        return None
    used = {(u, v) for u in flow for v, f in flow[u].items() if f > 0 and u != src}
    paths = []
    for _ in range(2):
        p, cur = [o], o
        while cur != d:
            nxt = next(v for (u, v) in used if u == cur)
            used.discard((cur, nxt))
            p.append(nxt)
            cur = nxt
        paths.append(_drop_cycles(p))
    return paths


def _drop_cycles(p: list) -> list:
    """Scoate buclele dintr-un drum (pot apărea la descompunerea fluxului)."""
    out, pos = [], {}
    for n in p:
        if n in pos:
            out = out[: pos[n] + 1]
            pos = {x: i for i, x in enumerate(out)}
        else:
            pos[n] = len(out)
            out.append(n)
    return out


def route_cost(G, route, weight: str = "length", failed=frozenset()) -> float:
    """Costul unei rute pe muchiile necăzute (inf dacă un tronson nu mai are nicio muchie)."""
    if not route:
        return float("inf")
    tot = 0.0
    for u, v in zip(route[:-1], route[1:]):
        w = [dd.get(weight, 1.0) for k, dd in G[u][v].items() if (u, v, k) not in failed]
        if not w:
            return float("inf")
        tot += min(w)
    return tot


def precompute(G, pairs, weight: str = "length", n_backups: int = 1, mode: str = "street",
               suurballe: bool = False, partial: bool = False) -> dict:
    """{(o, d): {"primary": [...], "primary_edges": set(...), "backup": [...] | None,
                 "backup_edges": set(...), "alternatives": [[...], ...], "priority": bool}}

    `alternatives` are rutele de rezervă în ordinea în care se încearcă: prima e `backup`,
    fiecare următoare e disjunctă (pe străzi) de principală și de cele dinainte. Cu
    suurballe=True, perechile fără nicio rezervă disjunctă primesc ca alternative perechea
    de drumuri disjuncte de cost minim (care nu sunt disjuncte de ruta principală, dar
    între ele da: o singură muchie căzută nu le poate tăia pe amândouă). Cu partial=True,
    locurile rămase până la n_backups se completează cu rute „maxim disjuncte”
    (`least_shared_route`); `backup_shared` spune câte tronsoane are prima rezervă în comun
    cu ruta principală (0 = complet disjunctă).
    """
    out = {}
    for _, r in pairs.iterrows():
        o, d = node_key(G, r["origin"]), node_key(G, r["destination"])
        if o is None or d is None or o == d or (o, d) in out:
            continue
        p = primary_route(G, o, d, weight)
        alts = []
        for _ in range(n_backups):
            b = backup_route(G, o, d, p, weight, mode, avoid=alts)
            if b is None:
                break
            alts.append(b)
        source = "disjunctă" if alts else None
        if suurballe and not alts:
            pair = disjoint_pair(G, o, d, weight)
            if pair:
                alts = [q for q in pair if q != p]
                source = "suurballe"
        while partial and len(alts) < n_backups:
            q = least_shared_route(G, o, d, [p, *alts], weight, mode)
            if q is None or q == p or q in alts:
                break
            alts.append(q)
            source = source or "parțial disjunctă"
        out[(o, d)] = {"primary": p, "primary_edges": set(path_edges(G, p, weight)),
                       "backup": alts[0] if alts else None,
                       "backup_edges": set(path_edges(G, alts[0], weight)) if alts else set(),
                       "alternatives": alts, "backup_source": source,
                       "backup_shared": shared_edges(alts[0], [p]) if alts else None,
                       "priority": bool(r.get("priority", False))}
    return out


__all__ = ["primary_route", "blocked_edges", "backup_route", "least_shared_route", "shared_edges", "disjoint_pair", "route_cost", "precompute", "path_edges"]
