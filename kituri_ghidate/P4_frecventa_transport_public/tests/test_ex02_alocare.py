"""Testele exercițiului 2: costul alocării și repararea la buget (src/sada/p4/ga_alloc.py).

    pytest -q tests/test_ex02_alocare.py

Unitatea: x = 16 înseamnă o cursă pe sens în fereastra de 15 minute (interval 15 minute).
"""
import numpy as np
import pytest

from sada.config import load_config
from sada.p4.experiments import simulate
from sada.p4.ga_alloc import UNIT, Problem, cost_terms, genetic, lognormal_excess

CFG = load_config("config/default.yaml")
P = {"cv": 0.25, "w_crowd": 15.0, "window_min": 15, "change_penalty": 0.0}


# ------------------------------------------------------------------ cost_terms
def test_asteptarea():
    w, _ = cost_terms([16], np.array([100.]), np.array([100.]), 0.25)
    assert w[0] == pytest.approx(750.0), "o cursă la 15 minute: 100 de pasageri × 15/2 minute = 750"


def test_asteptarea_scade_cu_mai_multe_curse():
    w, _ = cost_terms([[16], [32]], np.array([100.]), np.array([100.]), 0.25)
    assert w.tolist() == pytest.approx([750.0, 375.0]), "dublul curselor = jumătate din interval; un rând pe individ"


def test_aglomeratia():
    _, c = cost_terms([16], np.array([100.]), np.array([100.]), 0.25)
    asteptat = lognormal_excess(np.array([100.]), np.array([100.]), 0.25)[0][0]
    assert c[0] == pytest.approx(asteptat) and c[0] == pytest.approx(9.798, abs=1e-3), \
        "media e plină ochi (100 la 100 de locuri), dar unele curse au mai mult: în medie ~9,8 pasageri rămân afară"


def test_linie_fara_curse():
    w, c = cost_terms([0], np.array([50.]), np.array([100.]), 0.25)
    assert np.isinf(w[0]) and c[0] == pytest.approx(50.0), "0 curse: așteptare infinită, toți cei 50 rămân pe dinafară"


def test_linie_fara_pasageri():
    w, c = cost_terms([16], np.array([0.]), np.array([100.]), 0.25)
    assert w[0] == 0 and c[0] == pytest.approx(0.0, abs=1e-6)


def test_mai_multe_linii_se_aduna():
    w, c = cost_terms([16, 0], np.array([100., 50.]), np.array([100., 100.]), 0.25)
    assert c[0] == pytest.approx(9.798 + 50, abs=1e-3)


# ------------------------------------------------------------------ repair
def problema(buget=3.0):
    return Problem([120, 40, 80], [100, 100, 100], [1.0, 2.0, 1.5], [4, 4, 4], [48, 48, 48], buget, P)


def test_repara_in_buget_si_in_limite():
    prob = problema()
    x = prob.repair([40, 40, 40])
    assert prob.used(x) <= 3.0 + 1e-9, "după reparare, alocarea încape în buget"
    assert (x >= 4).all() and (x <= 48).all(), "și rămâne între limite"


def test_referinta_reparare():
    prob = problema()
    assert prob.repair([40, 40, 40]).tolist() == [19, 6, 11], "de sus: scade unde pierde cel mai puțin"
    assert prob.repair([0, 0, 0]).tolist() == [19, 6, 11], "de jos: urcă la limite, apoi umple bugetul unde câștigă cel mai mult"


def test_foloseste_bugetul():
    prob = problema()
    x = prob.repair([4, 4, 4])
    assert 3.0 - prob.used(x) < min(prob.uvh), "nu rămâne buget din care s-ar mai putea adăuga o unitate"


def test_nu_modifica_intrarea():
    prob = problema()
    x0 = np.array([40, 40, 40])
    prob.repair(x0)
    assert x0.tolist() == [40, 40, 40]


# ------------------------------------------------------------------ algoritmul genetic (gata) cu piesele voastre
def test_algoritmul_genetic_bate_repararea():
    prob = problema()
    xg, cg, _ = genetic(prob, np.random.default_rng(1), pop=20, gens=15, seeds=[np.array([16, 16, 16])])
    assert xg.tolist() == [18, 6, 12] and cg == pytest.approx(2865.8141, abs=1e-3), \
        "GA găsește o alocare mai bună (2865,8) decât repararea singură (2906,8)"


@pytest.mark.parametrize("scenariu,aglomerate,asteptare", [("s0_normal", 11.829682, 7.060411),
                                                            ("inchidere_linie", 12.605335, 6.734317)])
def test_referinta(scenariu, aglomerate, asteptare):
    m, _ = simulate(CFG, CFG["scenarios"][scenariu], CFG["variants"]["alg_genetic"], np.random.default_rng(1), seed=1)
    assert (round(m["overcrowded_trip_pct"], 6), round(m["mean_wait_min"], 6)) == (aglomerate, asteptare)
