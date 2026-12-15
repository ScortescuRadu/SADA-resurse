"""Testele exercițiului 1: regula simplă (SimpleRuleController.plan, în src/sada/p4/controller.py).

    pytest -q tests/test_ex01_regula.py

Sistemul de probă: trei tramvaie (A, B, D) și un autobuz (C), toate cu 100 de locuri și o
oră-vehicul pe cursă. Regula mută 0,25 curse (o cursă pe oră și pe sens) pe decizie.
"""
import numpy as np
import pytest

from sada.config import load_config
from sada.p4.controller import SimpleRuleController
from sada.p4.experiments import simulate
from sada.p4.system import TransitSystem

CFG = load_config("config/default.yaml")
REG = {**CFG["controller"], **CFG["allocation"]}


def sistem(pax, trips=None):
    trips = trips or {"A": 1.0, "B": 2.0, "C": 1.0, "D": 1.0}
    routes = list(trips)
    mode = {"A": "tramvai", "B": "tramvai", "D": "tramvai", "C": "autobuz"}
    return TransitSystem(routes=routes, trips=dict(trips), vh_per_trip={r: 1.0 for r in routes},
                         capacity={r: 100.0 for r in routes}, demand={(r, 0): pax.get(r, 0.0) for r in routes},
                         mode={r: mode[r] for r in routes})


def plan(s, pregatire=None):
    ctrl = SimpleRuleController(REG)
    a = ctrl.analyze(ctrl.monitor(s, 0), 0)
    if pregatire:
        pregatire(ctrl, s)
    return ctrl.plan(a, 0)


def test_muta_de_pe_linia_goala_pe_cea_plina():
    p = plan(sistem({"A": 100, "B": 40, "C": 10, "D": 50}))
    assert p == {"mutari": [{"de_la": "B", "la": "A", "ore_vehicul": pytest.approx(0.25)}]}, \
        "A e plină (100%), B e cea mai goală dintre tramvaie (20%): se mută 0,25 curse × 1 oră-vehicul"


def test_nu_ia_de_pe_alt_mod():
    p = plan(sistem({"A": 100, "B": 60, "C": 0, "D": 80}))
    assert p["mutari"][0]["de_la"] == "B", "autobuzul C e gol, dar un autobuz nu poate deveni tramvai"


def test_nu_coboara_sub_intervalul_maxim():
    s = sistem({"A": 100, "B": 10, "C": 10, "D": 50}, trips={"A": 1.0, "B": 0.75, "C": 1.0, "D": 0.75})
    assert plan(s) is None, "B și D au 0,75 curse = un vehicul la 20 de minute, minimul permis: n-au ce da"


def test_buget_liber_pe_mod():
    def bani_in_plus(ctrl, s):
        s.budget_mode["tramvai"] += 0.5            # de exemplu de la o linie închisă
    p = plan(sistem({"A": 100, "B": 40, "C": 10, "D": 50}), bani_in_plus)
    assert p == {"mutari": [{"de_la": None, "la": "A", "ore_vehicul": pytest.approx(0.25)}]}, \
        "cu ore-vehicul libere pe mod, linia plină le primește direct (de_la = None)"


def test_linie_la_maxim():
    def plafon(ctrl, s):
        ctrl.k.state["hi"]["A"] = 1.0                 # A are deja numărul maxim de curse
    assert plan(sistem({"A": 100, "B": 40, "C": 10, "D": 50}), plafon) is None


def test_doua_linii_pline_in_ordine():
    p = plan(sistem({"A": 100, "B": 40, "C": 10, "D": 95}))
    assert [(m["de_la"], m["la"]) for m in p["mutari"]] == [("B", "A"), ("B", "D")], \
        "întâi cea mai plină (A, 100%), apoi D (95%); B rămâne cea mai goală și după prima mutare"


def test_fara_linii_pline():
    assert plan(sistem({"A": 50, "B": 40, "C": 10, "D": 50})) is None


def test_bugetul_ramane_acelasi():
    s = sistem({"A": 100, "B": 40, "C": 10, "D": 95})
    ctrl = SimpleRuleController(REG)
    inainte = {m: s.used_vehicle_hours(m) for m in ("tramvai", "autobuz")}
    a = ctrl.analyze(ctrl.monitor(s, 0), 0)
    ctrl.execute(s, ctrl.plan(a, 0), 0)
    assert {m: round(s.used_vehicle_hours(m), 9) for m in inainte} == {m: round(v, 9) for m, v in inainte.items()}, \
        "mutările nu schimbă totalul de ore-vehicul pe mod"


@pytest.mark.parametrize("scenariu,aglomerate,asteptare", [("s0_normal", 13.667671, 7.208114),
                                                            ("inchidere_linie", 15.474872, 7.097586)])
def test_referinta(scenariu, aglomerate, asteptare):
    m, _ = simulate(CFG, CFG["scenarios"][scenariu], CFG["variants"]["regula"], np.random.default_rng(1), seed=1)
    assert (round(m["overcrowded_trip_pct"], 6), round(m["mean_wait_min"], 6)) == (aglomerate, asteptare)
