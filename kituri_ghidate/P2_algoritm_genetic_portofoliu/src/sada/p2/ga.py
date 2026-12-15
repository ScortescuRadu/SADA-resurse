"""Algoritmul genetic pentru portofoliu, cu cârlige pentru bucla MAPE-K.

EXERCIȚIUL 1 e în acest fișier: funcțiile marcate „EXERCIȚIUL 1” (fitness-ul și operatorii
genetici). Ghidul complet e în EXERCITII/01_algoritmul_genetic.md. Restul e gata: bucla
principală (`run`), repararea soluțiilor care depășesc bugetul, ramura cu numere întregi
(ramura B), statisticile și tot ce folosește controllerul.

Un individ e un vector de 0 și 1, câte un bit pe intervenție (1 = intervenția e aleasă).
Populația e o matrice pop_size × n: fiecare rând e un individ.

Parametrii pe care controllerul îi poate modifica în timpul rulării sunt atribute ale
obiectului: self.p_mut (probabilitatea de mutație) și altele.
"""
from __future__ import annotations

import numpy as np

from .problem import Problem


class DynamicGA:
    def __init__(self, problem: Problem, cfg: dict, rng: np.random.Generator):
        self.problem = problem
        self.rng = rng
        self.pop_size = int(cfg["pop_size"])
        self.k = int(cfg["tournament_k"])
        self.p_cx = float(cfg["p_crossover"])
        self.base_p_mut = float(cfg["p_mut"]) if cfg.get("p_mut") else 1.0 / problem.n
        self.p_mut = self.base_p_mut
        self.elitism = int(cfg["elitism"])
        self.constraint = cfg.get("constraint", "repair")      # repair | penalty
        self._idx = {k: i for i, k in enumerate(problem.ids)}
        self.pop: np.ndarray | None = None        # matrice pop_size × n
        self.fit: np.ndarray | None = None
        self.evaluations = 0
        self.generation = 0
        self.history: list[dict] = []

    # ===================================================================================
    #  EXERCIȚIUL 1a: fitness-ul
    # ===================================================================================
    def fitness(self, x: np.ndarray) -> float:
        """Cât de bun e individul x: valoarea portofoliului, ținând cont de buget.

        Două variante, după self.constraint (din config: ga.constraint, implicit "repair"):

          "repair" (reparare, implicit):
              1. self.repair(x) face x fezabil, PE LOC: scoate intervențiile cu cel mai mic
                 raport valoare/cost până încape în buget (funcția e gata, mai jos);
              2. fitness = self.problem.objective(x)
             Pentru că x e modificat pe loc, individul din populație rămâne reparat: copiii
             lui moștenesc versiunea care încape în buget („reparare lamarckiană”).

          "penalty" (penalizare):
              fitness = objective(x) − penalizarea, unde
                v = self.problem.violations(x)       un dicționar cu cât depășește x fiecare
                                                     constrângere; v["budget"] = euro peste buget
                penalizarea = v["budget"] * self.lam
                              + self.big * (suma celorlalte valori din v, în afară de "budget")
             self.lam și self.big sunt gata (mai jos): lam e cât de scump e un euro peste buget,
             big pedepsește tot ce e imposibil (de exemplu o intervenție retrasă).

        Întoarceți un număr (float). Mai mare = mai bun.
        """
        p = self.problem
        # ---- de aici scrieți voi ------------------------------------------------------
        # if self.constraint == "penalty":
        #     v = p.violations(x)
        #     peste = v["budget"] * self.lam + self.big * sum(val for k, val in v.items() if k != "budget")
        #     return ...
        # self.repair(x)          # x devine fezabil, pe loc
        # return ...
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 1: completați fitness (vedeți EXERCITII/01_algoritmul_genetic.md)")

    def _ratio(self) -> np.ndarray:
        p = self.problem
        w = p.w_benefit * p.benefit + p.w_equity * p.equity
        return w / np.maximum(p.cost, 1e-12)

    @property
    def lam(self) -> float:
        """Penalizarea pe unitatea de depășire: 1,5 × cel mai bun raport valoare/cost (o depășire
        nu poate fi niciodată „plătită” de beneficiul elementului care a produs-o)."""
        if self.problem.kind == "integer":
            return 1.5 * float(np.max(self.problem.benefit / self.problem.saturation))
        return 1.5 * float(self._ratio().max())

    @property
    def big(self) -> float:
        return 10.0 * float(np.abs(self.problem.benefit).sum() + np.abs(self.problem.equity).sum())

    def repair(self, x: np.ndarray) -> np.ndarray:
        """Face x fezabil, pe loc. Binar: scoate elementele indisponibile și pe cele cu dependența
        lipsă, apoi, cât timp bugetul e depășit, elementul cu cel mai mic raport valoare/cost.
        Întreg: aduce fiecare linie între limite, apoi scade câte o oră-vehicul de pe linia unde
        pierderea marginală e cea mai mică, până intră în buget."""
        p = self.problem
        if p.kind == "binary":
            x[~p.available] = 0
            if p.requires:
                idx = self._idx
                changed = True
                while changed:
                    changed = False
                    for a, b in p.requires.items():
                        if x[idx[a]] and not x[idx[b]]:
                            x[idx[a]] = 0
                            changed = True
            over = float(p.cost @ x) - p.budget
            if over > 1e-9:
                ratio = self._ratio()
                sel = np.where(x == 1)[0]
                for i in sel[np.argsort(ratio[sel])]:
                    if over <= 1e-9:
                        break
                    if p.requires and any(x[self._idx[a]] for a, b in p.requires.items() if b == p.ids[i]):
                        continue                     # nu scoatem o fază de care depinde alta aleasă
                    x[i] = 0
                    over -= p.cost[i]
                if over > 1e-9:                      # rămase doar perechi dependente: scoatem tot ce trebuie
                    for i in sel[np.argsort(ratio[sel])]:
                        if over <= 1e-9:
                            break
                        if x[i]:
                            x[i] = 0
                            over -= p.cost[i]
                            for a, b in p.requires.items():
                                if b == p.ids[i] and x[self._idx[a]]:
                                    x[self._idx[a]] = 0
                                    over -= p.cost[self._idx[a]]
            return x
        lo = np.where(p.available, p.lower, 0)
        hi = np.where(p.available, p.upper, 0)
        np.clip(x, lo, hi, out=x)
        excess = int(x.sum() - p.budget)
        while excess > 0:
            cand = np.where(x > lo)[0]
            if not len(cand):
                break
            gain = p.benefit * (np.exp(-(x - 1) / p.saturation) - np.exp(-x / p.saturation))
            w = p.w_benefit + p.w_equity * p.equity
            loss = (gain * w)[cand]
            i = cand[int(np.argmin(loss))]
            k = min(excess, int(x[i] - lo[i]))
            x[i] -= max(1, k // 4) if k > 4 else 1
            excess = int(x.sum() - p.budget)
        return x

    # ===================================================================================
    #  EXERCIȚIUL 1b: operatorii genetici
    # ===================================================================================
    def _random_individuals(self, m: int) -> np.ndarray:
        """m indivizi aleatori, ca matrice m × n.

        Ramura binară (portofoliul, ramura A) o scrieți voi:
          - fiecare bit e 1 cu probabilitatea q = buget / costul total al intervențiilor
            DISPONIBILE, limitată între 0,05 și 0,6. Așa, un individ aleator alege cam atâtea
            intervenții cât încap în buget, iar o parte din populație e fezabilă de la început;
          - intervențiile indisponibile (p.available == False) rămân 0.
        Un singur apel: self.rng.random((m, p.n)) dă o matrice de numere între 0 și 1;
        bitul e 1 unde numărul e sub q.

        Ramura cu numere întregi (ramura B) e gata, mai jos.
        """
        p = self.problem
        if p.kind == "binary":
            # ---- de aici scrieți voi --------------------------------------------------
            # cost_disponibil = ...                 # suma costurilor, doar unde p.available
            # q = ...                               # buget / cost_disponibil, între 0,05 și 0,6
            #                                       # (atenție la împărțirea la 0: max(..., 1e-12))
            # biti = ...                            # 1 unde self.rng.random((m, p.n)) < q, ca întregi
            # return biti & p.available.astype(int) # indisponibilele rămân 0
            # ---------------------------------------------------------------------------
            raise NotImplementedError(
                "Exercițiul 1: completați _random_individuals (vedeți EXERCITII/01_algoritmul_genetic.md)")
        lo = np.where(p.available, p.lower, 0)
        hi = np.where(p.available, p.upper, 0)
        share = self.rng.dirichlet(np.ones(p.n), size=m)
        X = np.floor(lo + share * max(p.budget - lo.sum(), 0)).astype(int)
        return np.clip(X, lo, hi)

    def init_population(self) -> None:
        """Populația inițială: pop_size indivizi aleatori (gata)."""
        self.pop = self._random_individuals(self.pop_size)

    def _tournament(self) -> np.ndarray:
        """Selecția prin turnir: întoarce un PĂRINTE.

        Alegeți self.k indivizi la întâmplare din populație (pot să se repete) și întoarceți-l
        pe cel cu fitness-ul cel mai mare. self.fit[i] e fitness-ul individului self.pop[i].
          - indicii la întâmplare: self.rng.integers(0, len(self.pop), self.k)
          - câștigătorul: indicele cu fitness maxim dintre cei aleși (np.argmax)
        Întoarceți rândul din self.pop (fără copie; apelantul face .copy()).
        """
        # ---- de aici scrieți voi ------------------------------------------------------
        # idx = ...                    # self.k indici la întâmplare
        # castigator = ...             # dintre ei, cel cu fitness maxim
        # return self.pop[castigator]
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 1: completați _tournament (vedeți EXERCITII/01_algoritmul_genetic.md)")

    def _crossover(self, a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Încrucișarea uniformă a doi părinți (vectori deja copiați; îi puteți modifica).

        Cu probabilitatea self.p_cx (0,9), cei doi își schimbă între ei genele de pe pozițiile
        alese la întâmplare: fiecare poziție are 50% șanse să fie schimbată. Altfel rămân la fel.
          1. un număr: self.rng.random() < self.p_cx   ->  încrucișăm?
          2. dacă da, o mască: self.rng.random(n) < 0.5  ->  pozițiile de schimbat
             și schimbul: a[masca], b[masca] = b[masca], a[masca].copy()
        Ordinea apelurilor rng contează (reproductibilitate): întâi random(), apoi random(n),
        și al doilea doar dacă se face încrucișarea.
        Întoarceți perechea (a, b).
        """
        # ---- de aici scrieți voi ------------------------------------------------------
        # if ...:                       # încrucișăm cu probabilitatea p_cx
        #     masca = ...              # True pe pozițiile de schimbat (50% fiecare)
        #     a[masca], b[masca] = b[masca], a[masca].copy()
        # return a, b
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 1: completați _crossover (vedeți EXERCITII/01_algoritmul_genetic.md)")

    def _mutate(self, x: np.ndarray) -> None:
        """Mutația, PE LOC (nu întoarce nimic).

        Fiecare genă e atinsă cu probabilitatea self.p_mut (implicit 1/n; controllerul o
        mărește temporar după o schimbare: hipermutația). Folosiți atributul, nu o constantă.
          flip = self.rng.random(p.n) < self.p_mut     -> care gene se modifică
        Ramura binară o scrieți voi: bitul se inversează, 0 -> 1 și 1 -> 0.
        Ramura cu numere întregi e gata, mai jos.
        """
        p = self.problem
        flip = self.rng.random(p.n) < self.p_mut
        if not flip.any():
            return
        if p.kind == "binary":
            # ---- de aici scrieți voi --------------------------------------------------
            # x[flip] = ...              # inversați biții de pe pozițiile flip
            # return
            # ---------------------------------------------------------------------------
            raise NotImplementedError(
                "Exercițiul 1: completați _mutate (vedeți EXERCITII/01_algoritmul_genetic.md)")
        for i in np.where(flip)[0]:          # ramura B: mută câteva ore-vehicul de pe o linie pe alta
            j = int(self.rng.integers(0, p.n))
            d = int(self.rng.integers(1, 4))
            x[i] += d
            x[j] -= d

    def next_generation(self) -> None:
        """Generația următoare, în self.pop (matrice pop_size × n).

          1. elitismul: cei mai buni self.elitism indivizi trec NESCHIMBAȚI (copii ale lor);
             ordinea după fitness, descrescător: np.argsort(-self.fit)
          2. cât timp populația nouă nu e plină:
               a = self._tournament().copy()       primul părinte
               b = self._tournament().copy()       al doilea părinte
               a, b = self._crossover(a, b)
               self._mutate(a); self._mutate(b)
               adăugați a; adăugați și b, dacă mai e loc
          3. self.pop = np.array(populația_nouă)
        Fitness-ul NU se calculează aici: îl calculează bucla (`run`) la generația următoare.
        """
        # ---- de aici scrieți voi ------------------------------------------------------
        # ordine = np.argsort(-self.fit)
        # nou = [self.pop[i].copy() for i in ordine[: self.elitism]]
        # while len(nou) < self.pop_size:
        #     ...
        # self.pop = np.array(nou)
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 1: completați next_generation (vedeți EXERCITII/01_algoritmul_genetic.md)")

    def best_feasible(self) -> tuple[np.ndarray | None, float]:
        """Cel mai bun individ FEZABIL (cu penalizare, nu e neapărat cel cu fitness maxim)."""
        ok = [i for i in np.argsort(-self.fit) if self.problem.is_feasible(self.pop[i])]
        if not ok:
            return None, float("nan")
        return self.pop[ok[0]].copy(), self.problem.objective(self.pop[ok[0]])

    # ------------------------------------------------------------ gata
    def evaluate_population(self) -> None:
        self.fit = np.array([self.fitness(ind) for ind in self.pop])
        self.evaluations += len(self.pop)

    def best(self) -> tuple[np.ndarray, float]:
        i = int(np.argmax(self.fit))
        return self.pop[i].copy(), float(self.fit[i])

    def diversity(self) -> float:
        """Distanța Hamming medie normalizată față de individul mediu (0 = populație identică)."""
        return float(np.abs(self.pop - self.pop.mean(axis=0)).mean())

    def replace_random(self, frac: float) -> None:
        """Înlocuiește o fracțiune din cei mai slabi indivizi cu indivizi aleatori (imigranți)."""
        m = int(round(frac * self.pop_size))
        if m <= 0:
            return
        worst = np.argsort(self.fit)[:m]
        saved_pop = self.pop
        self.init_population()                      # refolosește generatorul vostru
        fresh = self.pop[:m].copy()
        self.pop = saved_pop
        self.pop[worst] = fresh
        self.fit[worst] = [self.fitness(ind) for ind in fresh]
        self.evaluations += m

    def record(self, events=()) -> None:
        x, f = self.best()
        xf, vf = self.best_feasible() if not self.problem.is_feasible(x) else (x, self.problem.objective(x))
        self.history.append({
            "generation": self.generation, "evaluations": self.evaluations,
            "best_fitness": f, "best_objective": vf if xf is not None else self.problem.objective(x),
            "best_feasible": xf is not None, "mean_fitness": float(self.fit.mean()),
            "diversity": self.diversity(), "p_mut": self.p_mut, "events": list(events),
            "best_x": (xf if xf is not None else x).tolist()})

    def run(self, n_generations: int, schedule=None, controller=None) -> list[dict]:
        self.init_population()
        for g in range(n_generations):
            self.generation = g
            changes = schedule.apply(self.problem, g) if schedule else []
            self.evaluate_population()
            if controller is not None:
                controller.step(self, g)
            self.record(events=[c["type"] for c in changes])
            self.next_generation()
        return self.history
