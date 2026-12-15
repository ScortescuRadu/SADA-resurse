"""Testele exercițiului 2: detecția schimbării și hipermutația (src/sada/p2/controller.py).

    pytest -q tests/test_ex02_detectie.py

Au nevoie și de exercițiul 1 (ultimele două rulează algoritmul întreg).
"""
import numpy as np
import pytest

from sada.config import load_config
from sada.p2.controller import DynamicGAController
from sada.p2.experiments import run_ga

CFG = load_config("config/default.yaml")


def controller(**extra):
    c = DynamicGAController({**CFG["controller"], "response": "hypermutation", **extra})
    st = c.k.state
    st.update(sent_fit=np.array([10., 20., 30.]), elite_fit=None, last_best=50.0, last_improve=0)

    class GA:
        base_p_mut = 0.025
    c._ga = GA()
    return c


def m(sent=(10., 20., 30.), elite=None, best=50.0):
    return {"best": best, "diversity": 0.2, "_sent_new": np.array(sent), "_elite_new": elite,
            "_best_x": np.array([1, 0, 1])}


# ------------------------------------------------------------------ analyze
def test_normal_cand_nimic_nu_se_schimba():
    c = controller()
    a = c.analyze(m(), 5)
    assert a["stare"] == "normal" and a["prin"] is None


def test_schimbare_detectata_prin_santinele():
    c = controller()
    a = c.analyze(m(sent=(10., 18., 30.)), 7)
    assert a["stare"] == "schimbare detectată" and a["prin"] == "santinele"
    st = c.k.state
    assert st["detections"] == [7] and st["last_change"] == 7, "notați generația detecției"
    assert st["sent_fit"].tolist() == [10., 18., 30.], "valorile noi devin referința pentru data viitoare"


def test_schimbare_detectata_prin_elita():
    c = controller()
    c.k.state["elite_fit"] = 50.0
    a = c.analyze(m(elite=44.0), 8)
    assert a["stare"] == "schimbare detectată" and a["prin"] == "elită"


def test_elita_cu_acelasi_fitness_nu_e_schimbare():
    c = controller()
    c.k.state["elite_fit"] = 50.0
    assert c.analyze(m(elite=50.0), 8)["stare"] == "normal"


def test_elita_tine_minte_cel_mai_bun_de_acum():
    c = controller()
    c.analyze(m(best=61.0), 3)
    assert c.k.state["elite_fit"] == 61.0 and c.k.state["elite_x"].tolist() == [1, 0, 1]


def test_stagnare():
    c = controller()
    prag = int(CFG["controller"]["stagnation_generations"])
    assert c.analyze(m(), prag - 1)["stare"] == "normal"
    assert c.analyze(m(), prag)["stare"] == "stagnare", f"fără îmbunătățire de {prag} generații: stagnare"


def test_imbunatatirea_reseteaza_stagnarea():
    c = controller()
    prag = int(CFG["controller"]["stagnation_generations"])
    c.analyze(m(best=55.0), prag)
    assert c.k.state["last_improve"] == prag and c.k.state["last_best"] == 55.0


# ------------------------------------------------------------------ hypermutation_action
def test_porneste_hipermutatia():
    c = controller()
    act = c.hypermutation_action("schimbare detectată", 100)
    f, d = CFG["controller"]["hypermutation_factor"], CFG["controller"]["hypermutation_generations"]
    assert act == {"p_mut": pytest.approx(0.025 * f), "pana_la": 100 + d}


def test_opreste_hipermutatia_la_timp():
    c = controller()
    c.k.state["hyper_until"] = 110
    assert c.hypermutation_action("normal", 109) is None, "încă nu a expirat"
    assert c.hypermutation_action("normal", 110) == {"p_mut": 0.025, "pana_la": None}


def test_nimic_fara_hipermutatie_pornita():
    c = controller()
    c.k.state["hyper_until"] = None
    assert c.hypermutation_action("normal", 50) is None


# ------------------------------------------------------------------ cu algoritmul întreg
def test_detecteaza_cele_trei_schimbari_pe_tm_A_40():
    ga, ctrl, h = run_ga(CFG["scenarios"]["tm_A_40"], CFG["variants"]["ag_hipermut"], CFG, np.random.default_rng(1))
    assert ctrl.k.state["detections"] == [100, 200, 300], "o detecție la fiecare schimbare, fără alarme false"
    assert h[-1]["evaluations"] == 34000, "evaluările santinelelor se adună la total"


def test_mutatia_creste_si_revine():
    ga, ctrl, h = run_ga(CFG["scenarios"]["tm_A_40"], CFG["variants"]["ag_hipermut"], CFG, np.random.default_rng(1))
    pm = [round(h[g]["p_mut"], 4) for g in (99, 100, 105, 110)]
    assert pm == [0.025, 0.125, 0.125, 0.025], "1/40 înainte, ×5 timp de 10 generații după schimbare, apoi înapoi"
