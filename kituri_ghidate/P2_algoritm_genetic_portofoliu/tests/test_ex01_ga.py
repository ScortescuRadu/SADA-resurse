"""Testele exercițiului 1: algoritmul genetic (src/sada/p2/ga.py).

    pytest -q tests/test_ex01_ga.py

Fiecare test verifică o singură piesă. Ultimele teste rulează algoritmul întreg pe instanța
mică dev_A_20 și compară cu rezultatul de referință: dacă trec toate piesele, dar pică doar
acelea, ordinea apelurilor rng diferă de cea din ghid (vedeți „Capcane”).
"""
import numpy as np
import pytest

from sada.config import load_config
from sada.p2.exact import solve
from sada.p2.ga import DynamicGA
from sada.p2.problem import Problem

CFG = load_config("config/default.yaml")


def ga_pe(instanta="data/dev/dev_A_20.json", seed=0, **extra):
    p = Problem.from_json(instanta)
    return DynamicGA(p, {**CFG["ga"], **extra}, np.random.default_rng(seed)), p


class RngFix:
    """Un generator „păpușă”: întoarce valorile date, ca testele să fie exacte."""

    def __init__(self, random=None, integers=None):
        self._r, self._i = list(random or []), list(integers or [])

    def random(self, size=None):
        v = self._r.pop(0)
        return np.asarray(v) if size is not None else v

    def integers(self, lo, hi, size=None):
        return np.asarray(self._i.pop(0))


# ------------------------------------------------------------------ fitness
def test_fitness_cu_reparare_e_fezabil_si_modifica_individul():
    ga, p = ga_pe()
    x = np.ones(p.n, dtype=int)                    # toate intervențiile: mult peste buget
    f = ga.fitness(x)
    assert p.is_feasible(x), "cu reparare, x trebuie să devină fezabil (self.repair(x), pe loc)"
    assert f == pytest.approx(p.objective(x)), "fitness-ul e valoarea individului REPARAT"


def test_fitness_cu_penalizare_e_sub_valoare():
    ga, p = ga_pe(constraint="penalty")
    x = np.ones(p.n, dtype=int)
    f = ga.fitness(x.copy())
    assert f < p.objective(x), "un individ peste buget e penalizat"
    y = np.zeros(p.n, dtype=int)
    assert ga.fitness(y) == pytest.approx(p.objective(y)), "fără depășire, fără penalizare"


# ------------------------------------------------------------------ indivizii aleatori
def test_indivizi_aleatori():
    ga, p = ga_pe(seed=1)
    p.available[0] = False
    X = ga._random_individuals(500)
    assert X.shape == (500, p.n), "o matrice m × n"
    assert set(np.unique(X)) <= {0, 1}, "doar 0 și 1"
    assert X[:, 0].sum() == 0, "intervențiile indisponibile rămân 0"
    q = min(0.6, max(0.05, p.budget / p.cost[p.available].sum()))
    assert abs(X[:, 1:].mean() - q) < 0.03, f"proporția de 1 trebuie să fie aproape de q = {q:.3f}"


# ------------------------------------------------------------------ turnirul
def test_turnir_alege_cel_mai_bun_dintre_cei_trasi():
    ga, p = ga_pe()
    ga.pop = np.arange(5)[:, None] * np.ones((5, p.n), dtype=int)   # rândul i plin cu valoarea i
    ga.fit = np.array([10., 50., 20., 40., 30.])
    ga.rng = RngFix(integers=[[0, 2, 4]])
    assert ga._tournament()[0] == 4, "dintre indicii 0, 2, 4 (fitness 10, 20, 30) câștigă 4"


# ------------------------------------------------------------------ încrucișarea
def test_incrucisare_schimba_pozitiile_din_masca():
    ga, _ = ga_pe()
    a, b = np.array([0, 0, 0, 0]), np.array([1, 1, 1, 1])
    ga.rng = RngFix(random=[0.0, [0.1, 0.9, 0.2, 0.8]])      # încrucișăm; masca = [T, F, T, F]
    a2, b2 = ga._crossover(a, b)
    assert a2.tolist() == [1, 0, 1, 0] and b2.tolist() == [0, 1, 0, 1]


def test_fara_incrucisare_cu_probabilitatea_1_minus_p_cx():
    ga, _ = ga_pe()
    a, b = np.array([0, 0]), np.array([1, 1])
    ga.rng = RngFix(random=[0.95])                          # 0,95 >= p_cx = 0,9: nu încrucișăm
    a2, b2 = ga._crossover(a, b)
    assert a2.tolist() == [0, 0] and b2.tolist() == [1, 1], \
        "fără încrucișare, părinții rămân la fel (și nu se mai trage nicio mască)"


# ------------------------------------------------------------------ mutația
def test_mutatia_inverseaza_bitii_alesi():
    ga, p = ga_pe()
    ga.p_mut = 0.5
    r = np.full(p.n, 0.9)
    r[[0, 3]] = 0.1                                         # doar genele 0 și 3 sub p_mut
    ga.rng = RngFix(random=[r])
    x = np.zeros(p.n, dtype=int)
    x[3] = 1
    ga._mutate(x)
    assert x[0] == 1 and x[3] == 0 and x[1:3].sum() == 0, "doar genele 0 și 3 se inversează"


def test_mutatia_foloseste_p_mut_curent():
    ga, p = ga_pe(seed=5)
    ga.p_mut = 0.0
    x = np.zeros(p.n, dtype=int)
    for _ in range(50):
        ga._mutate(x)
    assert x.sum() == 0, "cu p_mut = 0 nu se schimbă nimic (folosiți self.p_mut, nu 1/n)"


# ------------------------------------------------------------------ generația nouă
def test_generatia_noua_pastreaza_elita_si_marimea():
    ga, p = ga_pe(seed=2)
    ga.init_population()
    ga.evaluate_population()
    elita = ga.pop[np.argsort(-ga.fit)[: ga.elitism]].copy()
    ga.next_generation()
    assert ga.pop.shape == (ga.pop_size, p.n), "populația rămâne pop_size × n"
    assert (ga.pop[: ga.elitism] == elita).all(), "primii `elitism` indivizi sunt elita, neschimbată"


# ------------------------------------------------------------------ algoritmul întreg
def test_ajunge_la_optim_pe_dev_A_20():
    ga, p = ga_pe(seed=3, generations=60)
    h = ga.run(60)
    assert h[-1]["best_objective"] == pytest.approx(solve(p)[1]), "pe 20 de intervenții, 60 de generații ajung până la optim"


@pytest.mark.parametrize("constraint,pop_sum", [("repair", 436), ("penalty", 464)])
def test_referinta(constraint, pop_sum):
    ga, _ = ga_pe(seed=3, generations=60, constraint=constraint)
    h = ga.run(60)
    assert (round(h[-1]["best_objective"], 4), h[-1]["evaluations"], int(ga.pop.sum())) == (5715.3, 4800, pop_sum), (
        "Algoritmul diferă de referință (seed 3). Dacă testele de mai sus trec, verificați ordinea "
        "apelurilor rng din ghid: turnir, turnir, încrucișare (random, apoi masca), mutație a, mutație b.")
