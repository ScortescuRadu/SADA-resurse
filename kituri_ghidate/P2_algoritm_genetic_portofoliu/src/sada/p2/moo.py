"""Varianta cu două obiective (beneficiu și echitate), cu NSGA-II din pymoo.
GHID.md, pasul 8.

Ce e gata: rularea NSGA-II și calculul hipervolumului.
Ce faceți voi: clasa problemei (TODO în _evaluate) și alegerea punctului de referință.

pymoo minimizează, deci obiectivele se dau cu minus: F = [-beneficiu, -echitate].
Constrângerea de buget se dă ca G <= 0: G = [cost_total - buget].
"""
from __future__ import annotations

import numpy as np

from .problem import Problem


def make_pymoo_problem(problem: Problem):
    from pymoo.core.problem import ElementwiseProblem

    class PortfolioProblem(ElementwiseProblem):
        def __init__(self):
            super().__init__(n_var=problem.n, n_obj=2, n_ieq_constr=1, xl=0, xu=1, vtype=bool)

        def _evaluate(self, x, out, *args, **kwargs):
            x = x.astype(int)
            b, e = problem.objectives(x)
            out["F"] = [-b, -e]                                  # pymoo minimizează
            v = problem.violations(x)
            # bugetul ca G ≤ 0; intervențiile indisponibile și dependențele lipsă, tot ca încălcări
            out["G"] = [problem.total_cost(x) - problem.budget + 1e9 * sum(val for k, val in v.items() if k != "budget")]

    return PortfolioProblem()


def run_nsga2(problem: Problem, pop_size: int = 100, n_gen: int = 200, seed: int = 0):
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.operators.crossover.pntx import TwoPointCrossover
    from pymoo.operators.mutation.bitflip import BitflipMutation
    from pymoo.operators.sampling.rnd import BinaryRandomSampling
    from pymoo.optimize import minimize

    algo = NSGA2(pop_size=pop_size, sampling=BinaryRandomSampling(), crossover=TwoPointCrossover(),
                 mutation=BitflipMutation(), eliminate_duplicates=True)
    res = minimize(make_pymoo_problem(problem), algo, ("n_gen", n_gen), seed=seed, verbose=False)
    return res          # res.X = soluțiile nedominate, res.F = obiectivele lor (cu minus)


def hypervolume(F: np.ndarray, ref_point) -> float:
    """Hipervolumul frontului F (obiective minimizate) față de un punct de referință FIX.
    Folosiți același ref_point pentru toate rulările, altfel valorile nu se pot compara."""
    from pymoo.indicators.hv import HV
    return float(HV(ref_point=np.asarray(ref_point, float))(np.asarray(F, float)))


def exact_front(problem: Problem, chunk_bits: int = 16) -> np.ndarray:
    """Frontul Pareto EXACT (beneficiu, echitate) al unei probleme binare cu n ≤ 24, prin
    enumerarea tuturor soluțiilor fezabile. Întoarce punctele nedominate, sortate după beneficiu.
    Servește ca reper pentru hipervolumul obținut de NSGA-II."""
    n = problem.n
    if n > 24:
        raise ValueError("frontul exact doar pentru n ≤ 24")
    bits = np.arange(n)
    idx = {k: i for i, k in enumerate(problem.ids)}
    req = [(idx[a], idx[b]) for a, b in problem.requires.items()]
    pts = []
    for start in range(0, 1 << n, 1 << min(chunk_bits, n)):
        codes = np.arange(start, min(start + (1 << min(chunk_bits, n)), 1 << n), dtype=np.int64)
        X = ((codes[:, None] >> bits) & 1).astype(np.int8)
        ok = (X @ problem.cost <= problem.budget + 1e-9) & ~(X[:, ~problem.available].any(axis=1))
        for a, b in req:
            ok &= ~((X[:, a] == 1) & (X[:, b] == 0))
        Xo = X[ok].astype(float)
        bb, ee = Xo @ problem.benefit, Xo @ problem.equity
        if problem.has_interactions:
            bb = bb - 0.5 * np.einsum("ij,ij->i", Xo @ problem.red_b, Xo)
            ee = ee - 0.5 * np.einsum("ij,ij->i", Xo @ problem.red_e, Xo)
        P = np.column_stack([bb, ee])
        pts.append(_nondominated(P))
    return _nondominated(np.vstack(pts))


def _nondominated(P: np.ndarray) -> np.ndarray:
    """Punctele nedominate (maximizare pe ambele coloane)."""
    if not len(P):
        return P
    P = P[np.lexsort((-P[:, 1], -P[:, 0]))]          # beneficiu descrescător, apoi echitate
    keep, best_e = [], -np.inf
    for b, e in P:
        if e > best_e + 1e-9:
            keep.append((b, e))
            best_e = e
    return np.array(keep)[::-1]
