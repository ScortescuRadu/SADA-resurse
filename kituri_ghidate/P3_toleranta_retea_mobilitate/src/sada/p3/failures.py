"""Defectele: eliminare aleatoare, țintită după importanță, în grup (GHID.md, pasul 5)."""
from __future__ import annotations

import networkx as nx
import numpy as np

from .graph_io import node_key


def edge_importance(G, k: int | None = 500, weight: str = "length", seed: int = 0) -> dict:
    """Centralitatea de intermediere a muchiilor (edge betweenness).
    Pe grafuri de mii de noduri, k < număr de noduri face calculul aproximativ
    prin eșantionarea a k noduri sursă; k=None face calculul exact (lent)."""
    k = None if (k is None or k >= G.number_of_nodes()) else k
    return nx.edge_betweenness_centrality(G, k=k, weight=weight, seed=seed)


def _n_edges(G, frac: float) -> int:
    return int(round(frac * G.number_of_edges()))


def random_failures(G, frac: float, rng: np.random.Generator) -> list:
    """Lista muchiilor de eliminat, alese uniform fără repetiție (frac din total), în
    ordinea în care se elimină la eliminarea progresivă."""
    edges = list(G.edges(keys=True)) if G.is_multigraph() else list(G.edges())
    idx = rng.choice(len(edges), size=_n_edges(G, frac), replace=False)
    return [edges[i] for i in idx]


def targeted_failures(G, frac: float, importance: dict, recompute: bool = False,
                      k: int | None = 200, every: int = 1, weight: str = "length", seed: int = 0) -> list:
    """Muchiile cele mai importante, în ordine descrescătoare a importanței.

    Cu recompute=True (atac adaptiv), importanța se recalculează pe graful rămas după
    fiecare `every` muchii eliminate, cu eșantionare pe k surse. every=1 e atacul adaptiv
    clasic (Holme et al. 2002); every > 1 îl face fezabil pe mii de muchii."""
    n = _n_edges(G, frac)
    if not recompute:
        return sorted(importance, key=importance.get, reverse=True)[:n]
    H = G.copy()
    out, imp = [], dict(importance)
    while len(out) < n:
        chunk = sorted(imp, key=imp.get, reverse=True)[: min(every, n - len(out))]
        out += chunk
        H.remove_edges_from(chunk)
        if len(out) < n:
            imp = edge_importance(H, k=k, weight=weight, seed=seed + len(out))
    return out


def _as_edges(G, items) -> list:
    """Muchiile date ca [u, v, cheie] sau [u, v] (toate cheile), traduse în cheile grafului."""
    out = []
    for it in items:
        u, v = node_key(G, it[0]), node_key(G, it[1])
        if u is None or v is None or not G.has_edge(u, v):
            continue
        if len(it) > 2 and G.is_multigraph():
            k = it[2] if it[2] in G[u][v] else int(it[2]) if str(it[2]).isdigit() else it[2]
            if k in G[u][v]:
                out.append((u, v, k))
        else:
            out += [(u, v, k) for k in G[u][v]] if G.is_multigraph() else [(u, v)]
    return out


def group_phases(G, scenario) -> list[list]:
    """Fazele unui defect în grup, fiecare ca listă de muchii. Fișierul de sinteză are fie
    `muchii` (o singură fază), fie `faze` (listă de liste, aplicate pe rând, de ex. apa
    care crește); se acceptă și direct o listă de muchii."""
    if isinstance(scenario, dict):
        if "faze" in scenario:
            return [_as_edges(G, ph) for ph in scenario["faze"]]
        items = scenario.get("muchii", scenario.get("edges", []))
    else:
        items = scenario
    return [_as_edges(G, items)]


def group_failure(G, scenario) -> list:
    """Toate muchiile unui scenariu de defect în grup (din fișierul de sinteză)."""
    return [e for ph in group_phases(G, scenario) for e in ph]
