"""Testele exercițiului 2: decizia controllerului (next_regime și desired_settings,
în src/sada/p1/controller.py).

    pytest -q tests/test_ex02_controller.py

Pragurile folosite aici sunt cele din config/default.yaml:
enter_dense 30, exit_dense 25, enter_jam 57, exit_jam 48, enter_jam_speed 25, exit_jam_speed 32.
"""
import numpy as np

from sada.p1.controller import TrafficController, desired_settings, next_regime

C = {"enter_dense": 30, "exit_dense": 25, "enter_jam": 57, "exit_jam": 48,
     "enter_jam_speed": 25, "exit_jam_speed": 32}
FARA_VITEZA = {k: C[k] for k in ("enter_dense", "exit_dense", "enter_jam", "exit_jam")}
POLITICA = {"liber": "nasch", "aglomerat": "vdr", "blocat": "sts"}


# ------------------------------------------------------------------ next_regime
def test_liber_ramane_liber_sub_prag():
    assert next_regime("liber", 20, C, v=45) == "liber"


def test_liber_devine_aglomerat_la_enter_dense():
    assert next_regime("liber", 30, C, v=40) == "aglomerat", "de la enter_dense (30) în sus: aglomerat"


def test_histerezis_aglomerat():
    assert next_regime("aglomerat", 27, C, v=40) == "aglomerat", \
        "între exit_dense (25) și enter_dense (30), un tronson aglomerat RĂMÂNE aglomerat"
    assert next_regime("liber", 27, C, v=40) == "liber", \
        "între exit_dense și enter_dense, un tronson liber RĂMÂNE liber"
    assert next_regime("aglomerat", 24, C, v=40) == "liber", "sub exit_dense (25): înapoi la liber"


def test_blocat_dupa_densitate():
    assert next_regime("liber", 60, C, v=40) == "blocat"
    assert next_regime("aglomerat", 57, C, v=40) == "blocat"


def test_histerezis_blocat():
    assert next_regime("blocat", 50, C, v=40) == "blocat", "între exit_jam (48) și enter_jam (57): rămâne blocat"
    assert next_regime("blocat", 40, C, v=40) == "aglomerat", "sub exit_jam, dar peste exit_dense: aglomerat"
    assert next_regime("blocat", 10, C, v=40) == "liber", "sub exit_dense: direct liber"


def test_blocat_dupa_viteza():
    assert next_regime("liber", 10, C, v=20) == "blocat", "viteza <= enter_jam_speed (25) înseamnă blocat"
    assert next_regime("blocat", 10, C, v=30) == "blocat", "cât viteza e <= exit_jam_speed (32), rămâne blocat"
    assert next_regime("blocat", 10, C, v=40) == "liber"


def test_fara_praguri_de_viteza():
    assert next_regime("liber", 10, FARA_VITEZA, v=5) == "liber", \
        "dacă pragurile de viteză lipsesc din config, viteza nu contează"
    assert next_regime("liber", 10, C, v=None) == "liber", "v = None: viteza nu contează"


def test_fara_oscilatii():
    r, seq = "liber", []
    for d in [29, 31, 28, 26, 24, 31]:
        r = next_regime(r, d, C, v=40)
        seq.append(r)
    assert seq == ["liber", "aglomerat", "aglomerat", "aglomerat", "liber", "aglomerat"]


# ------------------------------------------------------------------ desired_settings
def test_regula_dupa_regim():
    rules, vmaxes = desired_settings(["liber", "aglomerat", "blocat"], POLITICA)
    assert rules == ["nasch", "vdr", "sts"]
    assert vmaxes == [None, None, None], "fără vsl_upstream, nicio limitare de viteză"


def test_vsl_in_amonte():
    rules, vmaxes = desired_settings(["liber", "liber", "liber", "blocat", "liber"], POLITICA,
                                     vsl_upstream=2, vsl_vmax=1)
    assert vmaxes == [None, 1, 1, None, None], "doar cele 2 tronsoane DINAINTEA celui blocat"


def test_vsl_la_inceputul_coridorului():
    _, vmaxes = desired_settings(["liber", "blocat", "liber"], POLITICA, vsl_upstream=3, vsl_vmax=1)
    assert vmaxes == [1, None, None], "nu există tronsoane cu indice negativ"


def test_vsl_nu_limiteaza_tronsoane_blocate():
    _, vmaxes = desired_settings(["liber", "blocat", "blocat", "liber"], POLITICA, vsl_upstream=2, vsl_vmax=1)
    assert vmaxes == [1, None, None, None], "un tronson blocat nu primește el însuși limitare"


# ------------------------------------------------------------------ controllerul întreg
def test_controllerul_aplica_deciziile():
    class CoridorDeProba:
        n_segments, vmax = 5, 2

        def __init__(self):
            self.segment_rule, self.segment_vmax = ["nasch"] * 5, [2] * 5

        def segment_measurements(self):
            return {"density_veh_km": np.array([10, 10, 10, 90, 10.]),
                    "speed_km_h": np.array([45, 45, 45, 5, 45.])}

        def set_rule(self, s, r):
            self.segment_rule[s] = r

        def set_vmax(self, s, v):
            self.segment_vmax[s] = v

    cor = CoridorDeProba()
    ctrl = TrafficController({**C, "policy": POLITICA, "vsl_upstream": 2, "vsl_vmax": 1, "window_s": 30})
    ctrl.step(cor, 30)
    assert cor.segment_rule[3] == "sts", "tronsonul 3 e blocat -> regula sts"
    assert cor.segment_vmax[1:3] == [1, 1] and cor.segment_vmax[0] == 2, "VSL pe tronsoanele 1 și 2"
