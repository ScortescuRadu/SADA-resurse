"""Alocarea curselor pe linii: funcția de cost, algoritmul genetic și optimul exact (GHID.md, pasul 5).

EXERCIȚIUL 2 e în acest fișier: `cost_terms` (ce minimizează algoritmul) și `Problem.repair`
(încadrarea în bugetul de ore-vehicul). Ghidul complet e în EXERCITII/02_alocarea_genetica.md.
Algoritmul genetic (`genetic`), optimul exact (`exact`) și interfața (`allocate`) sunt gata.

Individ: vector întreg x, câte un element pe linie. Unitatea e 1/16 dintr-o cursă pe sens în
fereastra de 15 minute, adică 0,25 curse pe oră și pe sens: orarul S0 se scrie exact în
unitățile acestea (x = numărul de curse pe sens în 2 ore × 2).

Constrângere: pe fiecare mod (tramvai, troleibuz, autobuz), Σ curse_i × ore_vehicul_per_cursă_i
≤ bugetul modului (flota nu se mută între moduri).

Costul (de minimizat), pe cererea prognozată D_i (pasageri în secțiunea de vârf, pe fereastră):
    Σ_i  D_i · h_i / 2                         așteptarea totală [pasager·min], h_i = 15 / curse_i
  + w_crowd · Σ_i curse_i · E[(L_i − c_i)+]    pasagerii peste capacitate, ponderați [pasager·min]
  + λ · Σ_i |x_i − x_curent_i|                 schimbările față de alocarea curentă (opțional)
unde L_i e încărcarea unei curse: lognormală, cu media D_i / curse_i și coeficientul de
variație `cv` (încărcarea diferă între curse din cauza grupării vehiculelor). w_crowd = cât
„costă” un pasager rămas peste capacitate, în minute de așteptare echivalente.

Limite pe linie: x ≥ min(x_S0, numărul care respectă intervalul maxim); x ≤ `max_factor` · x_S0.
Reparare: cât timp bugetul e depășit, se scade o unitate de pe linia unde costul crește cel
mai puțin pe ora-vehicul economisită; apoi, cât încape, se adaugă pe linia cu cel mai mare
câștig pe ora-vehicul (o cursă în plus nu strică niciodată costul de mai sus).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.special import ndtr

UNIT = 16.0          # x / UNIT = curse pe sens în fereastra de 15 minute


def lognormal_excess(mean_load, cap, cv):
    """E[(L − cap)+] și P(L > cap) pentru L lognormal cu media `mean_load` și CV `cv`."""
    m = np.maximum(np.asarray(mean_load, float), 1e-9)
    s2 = math.log(1 + cv * cv)
    s = math.sqrt(s2)
    mu = np.log(m) - s2 / 2
    z = (np.log(cap) - mu) / s
    p_over = ndtr(-z)
    excess = m * ndtr(-(z - s)) - cap * p_over
    return np.maximum(excess, 0.0), p_over


# =====================================================================================
#  EXERCIȚIUL 2a: costul unei alocări
# =====================================================================================
def cost_terms(x, D, cap, cv, window_min=15.0):
    """Cele două părți ale costului, pentru una sau mai multe alocări deodată.

    Primiți:
      x          alocările: o matrice (n_indivizi, n_linii) sau un vector (n_linii,), în UNITĂȚI:
                 x / UNIT = curse pe sens în fereastra de 15 minute (UNIT = 16)
      D          cererea prognozată pe fiecare linie: pasageri în secțiunea de vârf (vector n_linii)
      cap        locurile dintr-un vehicul, pe fiecare linie (vector n_linii)
      cv         cât variază încărcarea între cursele aceleiași ferestre (0,25)
      window_min lungimea ferestrei, 15 minute
    Întoarceți (asteptare, aglomeratie): doi vectori de lungime n_indivizi.

    Pentru fiecare individ și fiecare linie i:
      curse_i = x_i / UNIT
      interval_i = window_min / curse_i                (inf dacă curse_i == 0)
      ASTEPTARE  = Σ_i  D_i · interval_i / 2           (pasageri × minute; doar unde D_i > 0)
         un pasager care vine la întâmplare așteaptă în medie jumătate din interval
      AGLOMERATIE = Σ_i curse_i · E[(L_i − cap_i)+]    (pasageri peste capacitate)
         L_i e încărcarea unei curse, aleatoare în jurul mediei D_i / curse_i;
         E[(L − cap)+] = câți pasageri rămân în medie pe dinafară, la o cursă:
             exces, _ = lognormal_excess(media, cap, cv)    (gata, mai sus)
         dacă o linie are 0 curse, toți cei D_i pasageri sunt pe dinafară.

    Lucrați vectorizat (fără bucle pe linii): x devine matrice cu np.atleast_2d, iar operațiile
    pe vectorii D și cap se aplică automat pe fiecare rând.
    """
    x = np.atleast_2d(np.asarray(x, float))
    trips = x / UNIT
    # ---- de aici scrieți voi ------------------------------------------------------
    # with np.errstate(divide="ignore"):
    #     hw = np.where(trips > 0, window_min / np.maximum(trips, 1e-12), np.inf)
    # wait = np.where(D > 0, ..., 0.0).sum(1)
    # media = np.where(trips > 0, D / np.maximum(trips, 1e-12), 1e-9)
    # exc, _ = lognormal_excess(media, cap, cv)
    # crowd = np.where(trips > 0, ..., D).sum(1)
    # return wait, crowd
    # -------------------------------------------------------------------------------
    raise NotImplementedError(
        "Exercițiul 2: completați cost_terms (vedeți EXERCITII/02_alocarea_genetica.md)")


def total_cost(x, D, cap, p, x_cur=None):
    wait, crowd = cost_terms(x, D, cap, p["cv"], p["window_min"])
    c = wait + p["w_crowd"] * crowd
    if x_cur is not None and p.get("change_penalty", 0):
        c = c + p["change_penalty"] * np.abs(np.atleast_2d(x) - x_cur).sum(1)
    return c


class Problem:
    """Alocarea pentru UN mod: liniile, cererea prognozată, limitele, bugetul."""

    def __init__(self, D, cap, vh, lo, hi, budget, params, x_cur=None):
        self.D, self.cap, self.vh = (np.asarray(a, float) for a in (D, cap, vh))
        self.lo, self.hi = np.asarray(lo, int), np.asarray(hi, int)
        self.budget, self.p = float(budget), params
        self.x_cur = None if x_cur is None else np.asarray(x_cur, int)
        self.uvh = self.vh / UNIT          # ore-vehicul pe unitate

    def cost(self, X):
        return total_cost(X, self.D, self.cap, self.p, self.x_cur)

    def used(self, x):
        return float(np.dot(x, self.uvh))

    # ===================================================================================
    #  EXERCIȚIUL 2b: repararea la buget
    # ===================================================================================
    def repair(self, x):
        """Face alocarea x validă: între limite, în buget, și cu bugetul folosit cât se poate de bine.

        Aveți (gata):
          self.lo, self.hi        limitele pe linie (în unități)
          self.uvh                ore-vehicul consumate de O unitate pe fiecare linie
          self.used(x)            orele-vehicul folosite de x
          self.budget             orele-vehicul disponibile pe modul ăsta
          self.cost(X)            costul fiecărui rând din matricea X (vector)

        Pașii:
          1. x = np.clip(np.asarray(x, int), self.lo, self.hi)          între limite
          2. CÂT TIMP self.used(x) > self.budget + eps: scădeți o unitate de pe linia unde costul
             crește CEL MAI PUȚIN pe ora-vehicul economisită:
               cand = liniile cu x > self.lo (de unde se mai poate lua); dacă nu sunt, ieșiți
               pentru fiecare linie din cand, x cu o unitate mai puțin pe linia aceea
                  (o matrice X, câte un rând pe candidat: X = np.repeat(x[None], len(cand), 0);
                   X[np.arange(len(cand)), cand] -= 1)
               dc = (self.cost(X) - self.cost(x)[0]) / self.uvh[cand]
               x[cand[np.argmin(dc)]] -= 1
          3. APOI, cât încape: adăugați o unitate pe linia cu cel mai mare CÂȘTIG pe ora-vehicul:
               room = self.budget - self.used(x)
               cand = liniile cu x < self.hi și self.uvh <= room + eps; dacă nu sunt, ieșiți
               X la fel, cu += 1;  gain = (self.cost(x)[0] - self.cost(X)) / self.uvh[cand]
               dacă gain.max() <= 0, ieșiți (o cursă în plus nu mai ajută)
               x[cand[np.argmax(gain)]] += 1
          4. return x
        eps = 1e-9 (toleranță pentru comparațiile cu numere reale).
        """
        eps = 1e-9
        # ---- de aici scrieți voi ------------------------------------------------------
        # x = np.clip(np.asarray(x, int), self.lo, self.hi)
        # while self.used(x) > self.budget + eps:
        #     ...
        # while True:
        #     ...
        # return x
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 2: completați Problem.repair (vedeți EXERCITII/02_alocarea_genetica.md)")


def genetic(prob: Problem, rng, pop=50, gens=60, tour=3, p_mut=0.3, elite=2, seeds=()):
    """Algoritmul genetic: turnir, încrucișare uniformă, mutație care mută unități între linii,
    reparare după fiecare operator. Populația inițială: alocarea curentă, soluțiile date în
    `seeds` și variații aleatoare ale lor. Întoarce (cel mai bun x, costul lui, istoria costului)."""
    n = len(prob.D)
    base = [prob.repair(s) for s in seeds] or [prob.repair(prob.lo)]
    P = []
    while len(P) < pop:
        x = base[len(P) % len(base)].copy()
        if len(P) >= len(base):
            for _ in range(rng.integers(1, 4)):
                i, j = rng.integers(0, n, 2)
                k = int(rng.integers(1, 4))
                x[i] += k
                x[j] -= k
        P.append(prob.repair(x))
    P = np.array(P)
    f = prob.cost(P)
    hist = [float(f.min())]
    for _ in range(gens):
        order = np.argsort(f)
        new = [P[i].copy() for i in order[:elite]]
        while len(new) < pop:
            a = P[min(rng.integers(0, pop, tour), key=lambda i: f[i])]
            b = P[min(rng.integers(0, pop, tour), key=lambda i: f[i])]
            child = np.where(rng.random(n) < 0.5, a, b)
            if rng.random() < p_mut:
                i, j = rng.integers(0, n, 2)
                k = int(rng.integers(1, 3))
                child = child.copy()
                child[i] += k
                child[j] -= max(1, round(k * prob.uvh[i] / prob.uvh[j]))
            new.append(prob.repair(child))
        P = np.array(new)
        f = prob.cost(P)
        hist.append(float(f.min()))
    i = int(np.argmin(f))
    return P[i], float(f[i]), hist


def exact(prob: Problem):
    """Optimul exact: fiecare linie alege o singură valoare x_i din [lo_i, hi_i] (rucsac cu
    alegere multiplă), rezolvat ca program liniar în numere întregi (scipy.optimize.milp, HiGHS).
    Costul e separabil pe linii, deci se poate tabela. Întoarce (x, cost)."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    opts, cost, use, owner = [], [], [], []
    for i in range(len(prob.D)):
        vals = np.arange(prob.lo[i], prob.hi[i] + 1)
        X = np.zeros((len(vals), len(prob.D)))
        X[:, i] = vals
        sub = Problem(prob.D[i:i + 1], prob.cap[i:i + 1], prob.vh[i:i + 1], [prob.lo[i]], [prob.hi[i]],
                      prob.budget, prob.p, None if prob.x_cur is None else prob.x_cur[i:i + 1])
        c = sub.cost(vals[:, None])
        opts += list(vals)
        cost += list(c)
        use += list(vals * prob.uvh[i])
        owner += [i] * len(vals)
    m, k = len(prob.D), len(opts)
    A_one = np.zeros((m, k))
    A_one[owner, np.arange(k)] = 1
    cons = [LinearConstraint(A_one, 1, 1), LinearConstraint(np.array(use)[None], -np.inf, prob.budget + 1e-9)]
    res = milp(np.array(cost), constraints=cons, integrality=np.ones(k), bounds=Bounds(0, 1))
    if not res.success:
        return prob.repair(prob.lo), float("inf")
    pick = np.array(opts)[res.x > 0.5]
    x = np.zeros(m, int)
    x[np.array(owner)[res.x > 0.5]] = pick
    return x, float(prob.cost(x)[0])


def allocate(state: dict, cfg: dict, rng) -> dict:
    """Interfața din kit: {route_id: curse pe sens în fereastra următoare}.

    state: {"routes", "D" (cerere prognozată), "cap", "vh", "mode", "lo", "hi", "x_cur", "budget_mode"};
    cfg: parametrii (secțiunea controller + ga). Rulează algoritmul genetic separat pe fiecare mod."""
    p = {"cv": cfg.get("load_cv", 0.25), "w_crowd": cfg.get("w_crowd", 15.0), "window_min": cfg.get("window_min", 15),
         "change_penalty": cfg.get("change_penalty", 0.0)}
    ga = cfg.get("ga", {})
    out, info = {}, {}
    routes = state["routes"]
    for m in sorted(set(state["mode"][r] for r in routes)):
        idx = [i for i, r in enumerate(routes) if state["mode"][r] == m]
        if not idx:
            continue
        sel = lambda k: np.array([state[k][routes[i]] for i in idx])
        prob = Problem(sel("D"), sel("cap"), sel("vh"), sel("lo"), sel("hi"), state["budget_mode"][m], p,
                       sel("x_cur") if p["change_penalty"] else None)
        if cfg.get("solver") == "exact":
            x, c = exact(prob)
        else:
            x, c, _ = genetic(prob, rng, pop=ga.get("pop", 50), gens=ga.get("gens", 60), tour=ga.get("tournament", 3),
                              p_mut=ga.get("p_mut", 0.3), seeds=[sel("x_cur"), sel("x_s0")])
        info[m] = c
        for i, v in zip(idx, x):
            out[routes[i]] = int(v)
    allocate.last_cost = info
    return out
