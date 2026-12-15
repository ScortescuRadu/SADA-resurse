"""Testele exercițiului 2: decizia pentru o pereche afectată (HierarchicalRecovery.decide_pair,
în src/sada/p3/recovery.py). Au nevoie și de exercițiul 1.

    pytest -q tests/test_ex02_recuperare.py

Rețeaua de probă are trei drumuri de la 1 la 3:
    scurt:  1 -> 2 -> 3          (100 + 100 m)   ruta principală
    mediu:  1 -> 4 -> 3          (150 + 150 m)   rezerva precalculată
    lung:   1 -> 5 -> 6 -> 3     (200 × 3 m)     drumul pe care îl găsește nivelul 3
"""
from collections import Counter

import networkx as nx
import numpy as np
import pandas as pd
import pytest

from sada.config import load_config
from sada.p3 import routes
from sada.p3.experiments import simulate
from sada.p3.recovery import HierarchicalRecovery, NetworkState

CFG = load_config("config/default.yaml")


def retea(prioritara=False, levels="all", budget=30):
    G = nx.MultiDiGraph()
    for u, v, L in [(1, 2, 100), (2, 3, 100), (1, 4, 150), (4, 3, 150), (1, 5, 200), (5, 6, 200), (6, 3, 200)]:
        G.add_edge(u, v, length=L, lanes="1")
    pairs = pd.DataFrame({"origin": [1], "destination": [3], "priority": [prioritara]})
    R = routes.precompute(G, pairs)
    net = NetworkState(G, pairs, R)
    cfg = {**CFG, "recovery": {**CFG["recovery"], "level3_budget": budget}}
    ctrl = HierarchicalRecovery(cfg, levels=levels)
    ctrl._net = net
    ctrl._init_knowledge(net)
    return net, ctrl


def cade(net, *muchii):
    net.fail([(u, v, 0) for u, v in muchii])


def test_nivel2_rezerva_intacta():
    net, ctrl = retea()
    cade(net, (2, 3))
    assert ctrl.decide_pair((1, 3), Counter(), 30) == (2, [1, 4, 3], 30), \
        "ruta principală a căzut, rezerva e întreagă: nivelul 2, fără să consume din buget"


def test_nivel3_cand_a_cazut_si_rezerva():
    net, ctrl = retea()
    cade(net, (2, 3), (4, 3))
    assert ctrl.decide_pair((1, 3), Counter(), 30) == (3, [1, 5, 6, 3], 29), \
        "rezerva a căzut și ea: drum nou pe graful avariat (nivelul 3); o recalculare din buget"


def test_fara_drum():
    net, ctrl = retea()
    cade(net, (2, 3), (4, 3), (6, 3))
    assert ctrl.decide_pair((1, 3), Counter(), 30) == (-1, None, 29), \
        "niciun drum: fără serviciu; bugetul rămâne consumat (s-a încercat)"


def test_buget_epuizat_asteapta():
    net, ctrl = retea()
    cade(net, (2, 3), (4, 3))
    assert ctrl.decide_pair((1, 3), Counter(), 0) == ("asteapta", None, 0), \
        "fără buget, o pereche neprioritară așteaptă ciclul următor"


def test_prioritara_nu_consuma_buget():
    net, ctrl = retea(prioritara=True)
    cade(net, (2, 3), (4, 3))
    assert ctrl.decide_pair((1, 3), Counter(), 0) == (3, [1, 5, 6, 3], 0), \
        "o pereche prioritară (spre spital) se recalculează chiar fără buget"


def test_varianta_doar_nivel2():
    net, ctrl = retea(levels="level2")
    cade(net, (2, 3), (4, 3))
    assert ctrl.decide_pair((1, 3), Counter(), 30) == (-1, None, 30), "la varianta level2 nu există nivelul 3"


def test_rezerva_plina_trece_la_nivel3():
    net, ctrl = retea()
    cade(net, (2, 3))
    plin = Counter({(1, 4): 10, (4, 3): 10})          # 10 perechi deviate pe bandă: strada e plină
    lvl, ruta, _ = ctrl.decide_pair((1, 3), plin, 30)
    assert (lvl, ruta) == (3, [1, 5, 6, 3]), "rezerva nu mai încape (self._fits): se caută alt drum"


def test_prioritara_nu_e_oprita_de_capacitate():
    net, ctrl = retea(prioritara=True)
    cade(net, (2, 3))
    plin = Counter({(1, 4): 10, (4, 3): 10})
    assert ctrl.decide_pair((1, 3), plin, 30)[:2] == (2, [1, 4, 3]), "urgențele trec chiar pe străzi pline"


# ------------------------------------------------------------------ pe rețeaua reală
@pytest.mark.parametrize("varianta,servite,prio,rezerva,nivel3", [
    ("doar_nivel2", 72.321429, 83.333333, 14, 0),
    ("nivele_1_3", 88.690476, 97.222222, 10, 59),
])
def test_inundatia_ca_referinta(varianta, servite, prio, rezerva, nivel3):
    m, _ = simulate(CFG, CFG["scenarios"]["inundatie"], CFG["variants"][varianta], np.random.default_rng(3), seed=3)
    got = (round(m["od_connected_pct"], 6), round(m["priority_connected_pct"], 6), m["backup_routes_used"], m["level3_routes"])
    assert got == (servite, prio, rezerva, nivel3), "inundația pe Bega, după toate fazele și ciclurile de recuperare"
