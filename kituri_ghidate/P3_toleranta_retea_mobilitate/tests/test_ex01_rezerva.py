"""Testele exercițiului 1: ruta de rezervă (blocked_edges și backup_route, în src/sada/p3/routes.py).

    pytest -q tests/test_ex01_rezerva.py

Primele teste folosesc grafuri mici, pe care le puteți desena pe hârtie. Ultimul rulează pe
rețeaua reală a Timișoarei și compară cu rezultatul de referință.
"""
import networkx as nx
import pytest

from sada.config import load_config
from sada.p3 import routes
from sada.p3.graph_io import load_graph
from sada.p3.od import load_pairs
from sada.p3.routes import backup_route, blocked_edges


def graf(muchii):
    """MultiDiGraph din (u, v, lungime); aceeași pereche de două ori = două muchii paralele."""
    G = nx.MultiDiGraph()
    for u, v, L in muchii:
        G.add_edge(u, v, length=L)
    return G


# ------------------------------------------------------------------ blocked_edges
def test_blocheaza_muchiile_rutei():
    G = graf([("A", "B", 1), ("B", "C", 1), ("C", "D", 1)])
    assert sorted(blocked_edges(G, [["A", "B", "C"]], "edge")) == [("A", "B", 0), ("B", "C", 0)]


def test_strada_blocheaza_si_sensul_opus():
    G = graf([("A", "B", 1), ("B", "A", 1), ("B", "C", 1)])
    got = sorted(blocked_edges(G, [["A", "B", "C"]], "street"))
    assert got == [("A", "B", 0), ("B", "A", 0), ("B", "C", 0)], \
        "la mode='street', blocați și v -> u când există (B -> A); C -> B nu există, deci nu apare"


def test_muchii_paralele():
    G = graf([("A", "B", 1), ("A", "B", 2)])
    assert sorted(blocked_edges(G, [["A", "B"]], "edge")) == [("A", "B", 0), ("A", "B", 1)], \
        "toate muchiile paralele dintre A și B (cheile 0 și 1)"


def test_fara_dubluri_si_mai_multe_rute():
    G = graf([("A", "B", 1), ("B", "C", 1), ("A", "C", 5)])
    got = blocked_edges(G, [["A", "B", "C"], ["A", "B"]], "edge")
    assert sorted(got) == [("A", "B", 0), ("B", "C", 0)] and len(got) == 2, "fiecare muchie o singură dată"


# ------------------------------------------------------------------ backup_route
ROMB = [("A", "B", 1), ("B", "D", 1), ("A", "C", 2), ("C", "D", 2)]


def test_rezerva_ocoleste_ruta_principala():
    G = graf(ROMB)
    assert backup_route(G, "A", "D", ["A", "B", "D"]) == ["A", "C", "D"]


def test_fara_rezerva():
    G = graf([("A", "B", 1), ("B", "D", 1)])
    assert backup_route(G, "A", "D", ["A", "B", "D"]) is None, "fără alt drum: None (prindeți nx.NetworkXNoPath)"


def test_rezerva_nu_foloseste_sensul_opus_al_aceleiasi_strazi():
    # ruta principală A -> B -> C -> D. Rezerva scurtă A -> C -> B -> D trece pe C -> B,
    # sensul opus al străzii B–C din ruta principală; cea lungă e A -> D direct (20 m).
    G = graf([("A", "B", 1), ("B", "C", 1), ("C", "D", 1), ("C", "B", 1), ("A", "C", 1), ("B", "D", 5), ("A", "D", 20)])
    principala = ["A", "B", "C", "D"]
    assert backup_route(G, "A", "D", principala, mode="edge") == ["A", "C", "B", "D"], \
        "la mode='edge', sensul opus C -> B e permis"
    assert backup_route(G, "A", "D", principala, mode="street") == ["A", "D"], \
        "la mode='street', C -> B e aceeași stradă cu B -> C: nu e voie, deci rămâne drumul lung"


def test_avoid():
    G = graf(ROMB + [("A", "E", 3), ("E", "D", 3)])
    assert backup_route(G, "A", "D", ["A", "B", "D"], avoid=[["A", "C", "D"]]) == ["A", "E", "D"], \
        "cu avoid, rezerva ocolește și celelalte rute date"


def test_graful_original_nu_se_schimba():
    G = graf(ROMB)
    backup_route(G, "A", "D", ["A", "B", "D"])
    assert G.number_of_edges() == 4, "nu ștergeți muchii din G: folosiți nx.restricted_view"


# ------------------------------------------------------------------ pe rețeaua reală
@pytest.mark.parametrize("mode,cu_rezerva,lungime", [("street", 199, 910120.1), ("edge", 202, 921277.4)])
def test_referinta_timisoara(mode, cu_rezerva, lungime):
    cfg = load_config("config/default.yaml")
    G = load_graph(cfg["data"]["graph"])
    R = routes.precompute(G, load_pairs(cfg["data"]["od_pairs"]), mode=mode)
    nb = sum(r["backup"] is not None for r in R.values())
    L = round(sum(routes.route_cost(G, r["backup"]) for r in R.values() if r["backup"]), 1)
    assert (len(R), nb, L) == (336, cu_rezerva, lungime), \
        f"pe cele 336 de perechi, {cu_rezerva} au rezervă (mode={mode}), cu lungimea totală {lungime} m"
