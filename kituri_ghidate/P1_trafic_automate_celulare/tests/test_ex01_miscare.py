"""Testele exercițiului 1: regulile de mișcare (nasch_velocities, în src/sada/p1/nasch.py).

    pytest -q tests/test_ex01_miscare.py

Fiecare test verifică o singură regulă, pe câteva vehicule, ca să vedeți exact ce nu merge.
Ultimul test compară inelul vostru cu rezultatul de referință pe un seed fix: dacă toate
celelalte trec și doar el pică, aproape sigur folosiți rng altfel decât un singur
rng.random(n) (vedeți EXERCITII/01_regulile_de_miscare.md, „Capcane”).
"""
import numpy as np
import pytest

from sada.p1.nasch import RingRoad, nasch_velocities


class FaraNoroc:
    """Generator „fără noroc”: nimeni nu încetinește aleator (toate numerele sunt 0,99)."""

    def random(self, n):
        return np.full(n, 0.99)


class CuNoroc:
    """Generator „toți încetinesc”: toate numerele sunt 0,0 (sub orice p > 0)."""

    def random(self, n):
        return np.zeros(n)


def calc(v, gaps, rule="nasch", blocked=None, rng=None, vmax=2, p=0.3, p0=0.6):
    blocked = np.zeros(len(v), dtype=bool) if blocked is None else np.asarray(blocked)
    vn, b = nasch_velocities(np.array(v), np.array(gaps), vmax, p, p0, rule, blocked, rng or FaraNoroc())
    return np.asarray(vn).tolist(), np.asarray(b).tolist()


def test_accelerare_pana_la_vmax():
    v, _ = calc([0, 1, 2], [10, 10, 10])
    assert v == [1, 2, 2], "Regula 1: v + 1, dar nu peste vmax = 2"


def test_frana_la_distanta_din_fata():
    v, _ = calc([2, 2, 1], [0, 1, 5])
    assert v == [0, 1, 2], "Regula 2: viteza nouă nu poate depăși gaps (celulele libere din față)"


def test_vmax_pe_vehicul():
    vn, _ = nasch_velocities(np.array([0, 2]), np.array([10, 10]), np.array([1, 1]), 0.3, 0.6,
                             "nasch", np.zeros(2, dtype=bool), FaraNoroc())
    assert np.asarray(vn).tolist() == [1, 1], "vmax poate fi un vector (un vmax pe vehicul)"


def test_incetinire_aleatoare():
    v, _ = calc([1, 2, 0], [10, 10, 10], rng=CuNoroc())
    assert v == [1, 1, 0], "Regula 3: cine încetinește scade cu 1 (după accelerare), dar nu sub 0"


def test_un_singur_apel_rng():
    class Numara:
        apeluri = 0

        def random(self, n):
            Numara.apeluri += 1
            return np.full(n, 0.99)
    nasch_velocities(np.array([0, 1, 2]), np.array([5, 5, 5]), 2, 0.3, 0.6, "nasch",
                     np.zeros(3, dtype=bool), Numara())
    assert Numara.apeluri == 1, "Folosiți exact un apel rng.random(n), nu câte unul pe vehicul"


def test_vdr_foloseste_p0_pentru_cei_opriti():
    class Prag:
        def random(self, n):
            return np.full(n, 0.5)      # 0,5 e sub p0 = 0,6, dar peste p = 0,3
    v, _ = calc([0, 1], [10, 10], rule="vdr", rng=Prag())
    assert v == [0, 2], ("VDR: vehiculul care ERA oprit folosește p0 = 0,6 (încetinește), "
                         "cel în mișcare folosește p = 0,3 (nu încetinește)")


def test_nasch_nu_foloseste_p0():
    class Prag:
        def random(self, n):
            return np.full(n, 0.5)
    v, _ = calc([0, 1], [10, 10], rule="nasch", rng=Prag())
    assert v == [1, 2], "La regula nasch toți folosesc p, nu p0"


def test_slow_to_start():
    v, _ = calc([0, 0, 0], [3, 3, 0], rule="sts", blocked=[True, False, True])
    assert v == [0, 1, 0], ("STS: primul era blocat și acum are loc -> mai stă un pas (0); "
                            "al doilea n-a fost blocat -> pornește; al treilea nu are loc oricum")


def test_reguli_diferite_pe_vehicul():
    v, _ = calc([0, 0], [3, 3], rule=np.array(["sts", "nasch"]), blocked=[True, True])
    assert v == [0, 1], "rule poate fi un vector: fiecare vehicul cu regula lui"


def test_blocat():
    _, b = calc([1, 0, 2], [0, 4, 0])
    assert b == [True, False, True], "blocat = viteza nouă 0 ȘI gaps 0"


def test_nu_modifica_intrarea():
    v = np.array([0, 1, 2])
    nasch_velocities(v, np.array([5, 5, 5]), 2, 0.3, 0.6, "nasch", np.zeros(3, dtype=bool), FaraNoroc())
    assert v.tolist() == [0, 1, 2], "Nu modificați vectorul primit; calculați unul nou"


@pytest.mark.parametrize("rule,pos_sum,vel_sum", [("nasch", 5920, 70), ("vdr", 6653, 49), ("sts", 5062, 62)])
def test_referinta_pe_inel(rule, pos_sum, vel_sum):
    r = RingRoad(length=200, density=0.3, vmax=2, p=0.3, p0=0.6, rule=rule, rng=np.random.default_rng(42))
    for _ in range(300):
        r.step()
    assert (int(r.pos.sum()), int(r.vel.sum())) == (pos_sum, vel_sum), (
        f"Inelul ({rule}, seed 42, 300 de pași) diferă de referință. Dacă testele de mai sus trec, "
        "verificați că apelați rng.random(n) o singură dată și că VDR se uită la viteza VECHE.")
