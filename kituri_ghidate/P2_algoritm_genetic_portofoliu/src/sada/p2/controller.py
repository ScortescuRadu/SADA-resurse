"""Controllerul MAPE-K pentru algoritmul genetic dinamic (GHID.md, pasul 6).

Detecția nu primește niciun semnal din afară; se sprijină pe două măsurători:
  1. santinelele: câțiva indivizi fixați, păstrați separat de populație și reevaluați la
     fiecare generație (evaluările se adună la ga.evaluations). Una dintre ele e soluția
     „toate intervențiile”: după reparare, valoarea ei depinde de buget, de ce intervenții
     mai sunt disponibile și de ponderi, deci reacționează la toate cele trei tipuri de
     schimbare. Celelalte sunt cel mai bun individ inițial și indivizi aleatori;
  2. elita: cel mai bun individ din generația trecută trece neschimbat (elitism); dacă
     același genotip are acum alt fitness, problema s-a schimbat (fără evaluări în plus).

| Etapă | Concret |
|---|---|
| M | cel mai bun, media, diversitatea; fitness-ul santinelelor reevaluate; fitness-ul elitei de data trecută |
| A (EXERCIȚIUL 2) | „schimbare detectată” dacă o santinelă sau elita și-a schimbat fitness-ul; „stagnare” dacă cel mai bun nu a crescut de `stagnation_generations`; altfel „normal” |
| P | la schimbare, răspunsul configurat (hipermutație, imigranți, repornire parțială, arhivă); la sfârșitul hipermutației, revenirea la p_mut de bază; la stagnare, imigranți (opțional) |
| E | ga.p_mut, ga.replace_random(...), reintroducerea soluțiilor din arhivă |
| K | santinelele și fitness-ul lor, elita anterioară, arhiva soluțiilor bune pe stări, momentul ultimei schimbări, jurnalul |
"""
from __future__ import annotations

import numpy as np

from sada.mapek import Controller

RESPONSES = ("hypermutation", "immigrants", "restart", "archive", "full_restart")


class DynamicGAController(Controller):
    """Răspunsuri (config["response"]):
      hypermutation  p_mut × hypermutation_factor pentru hypermutation_generations generații;
      immigrants     înlocuiește immigrants_frac din cei mai slabi cu indivizi aleatori;
      restart        repornire parțială: restart_frac din populație reinițializată (elita rămâne);
      archive        hipermutație + reintroducerea soluțiilor din arhivă (memorie pentru
                     stările care revin, de exemplu bugetul care crește la loc);
      full_restart   repornire completă (referința „uităm tot”).
    """

    def __init__(self, config: dict | None = None, log_path=None, log_every_step: bool = False):
        super().__init__(config, log_path, log_every_step)
        c = self.k.config
        self.response = c.get("response", "hypermutation")
        if self.response not in RESPONSES:
            raise ValueError(f"răspuns necunoscut: {self.response}")
        self.k.state.update(sentinels=None, sent_fit=None, elite_x=None, elite_fit=None, last_best=-np.inf,
                            last_improve=0, hyper_until=None, last_change=None, archive=[], detections=[])
        self._ga = None

    # ---- M ----------------------------------------------------------------------------
    def _pick_sentinels(self, ga):
        n = int(self.k.config.get("n_sentinels", 5))
        S = [np.ones(ga.problem.n, dtype=int) if ga.problem.kind == "binary"
             else np.asarray(ga.problem.upper, int).copy()]
        S.append(ga.pop[int(np.argmax(ga.fit))].copy())
        idx = ga.rng.choice(len(ga.pop), size=max(0, n - 2), replace=False)
        S += [ga.pop[i].copy() for i in idx]
        return np.array(S[:n])

    def _eval_sentinels(self, ga):
        vals = np.array([ga.fitness(s.copy()) for s in self.k.state["sentinels"]])
        ga.evaluations += len(vals)
        return vals

    def monitor(self, ga, g):
        self._ga = ga
        st = self.k.state
        if st["sentinels"] is None:
            st["sentinels"] = self._pick_sentinels(ga)
            st["sent_fit"] = self._eval_sentinels(ga)
            sent_new = st["sent_fit"]
        else:
            sent_new = self._eval_sentinels(ga)
        elite_new = None
        if st["elite_x"] is not None:
            hit = np.where((ga.pop == st["elite_x"]).all(axis=1))[0]
            if len(hit):
                elite_new = float(ga.fit[hit[0]])
        bx, bf = ga.best()
        return {"best": bf, "mean": float(ga.fit.mean()), "diversity": round(ga.diversity(), 4),
                "_sent_new": sent_new, "_elite_new": elite_new, "_best_x": bx}

    # ===================================================================================
    #  EXERCIȚIUL 2a: ANALYZE, s-a schimbat problema?
    #  Ghidul complet: EXERCITII/02_detectia_schimbarii.md
    # ===================================================================================
    def analyze(self, m, g):
        """Decide starea algoritmului la generația g: „schimbare detectată”, „stagnare” sau „normal”.

        Algoritmul genetic NU e anunțat când se schimbă problema. O observă singur, așa:
          - SANTINELELE: câțiva indivizi fixați, păstrați deoparte și reevaluați la fiecare
            generație. Un individ fix are mereu același fitness, CÂT TIMP problema e aceeași.
            Dacă fitness-ul unei santinele s-a schimbat, s-a schimbat problema;
          - ELITA: cel mai bun individ de data trecută trece neschimbat în generația asta
            (elitism). Dacă același individ are acum alt fitness, la fel: problema s-a schimbat.

        Primiți m (de la monitor, gata) cu:
          m["best"]        fitness-ul celui mai bun individ acum
          m["diversity"]   diversitatea populației
          m["_sent_new"]   fitness-ul santinelelor ACUM (vector numpy)
          m["_elite_new"]  fitness-ul ACUM al elitei de data trecută, sau None dacă nu mai e în populație
          m["_best_x"]     cel mai bun individ acum (devine elita pentru generația următoare)

        Memoria (Knowledge) e st = self.k.state, un dicționar cu:
          st["sent_fit"]      fitness-ul santinelelor de DATA TRECUTĂ
          st["elite_fit"]     fitness-ul elitei de data trecută (None la prima generație)
          st["last_best"]     cel mai bun fitness văzut de la ultima îmbunătățire
          st["last_improve"]  generația ultimei îmbunătățiri
          st["last_change"]   generația ultimei schimbări detectate
          st["detections"]    lista generațiilor cu schimbare detectată
        Pragul de stagnare: self.k.config.get("stagnation_generations", 30).

        Ce faceți, în ordine:
          1. changed_s = sentinel_changed(st["sent_fit"], m["_sent_new"])    (funcția e gata, jos)
          2. changed_e = True dacă AMBELE m["_elite_new"] și st["elite_fit"] nu sunt None și
             sentinel_changed(np.array([st["elite_fit"]]), np.array([m["_elite_new"]]))
          3. st["sent_fit"] = m["_sent_new"]            (referința pentru generația următoare)
          4. dacă changed_s sau changed_e:
                stare = "schimbare detectată"
                st["last_change"] = g; st["last_best"] = m["best"]; st["last_improve"] = g
                st["detections"].append(g)
             altfel:
                dacă m["best"] > st["last_best"] + 1e-9: st["last_best"], st["last_improve"] = m["best"], g
                stare = "stagnare" dacă g - st["last_improve"] >= pragul de stagnare, altfel "normal"
          5. st["elite_x"], st["elite_fit"] = m["_best_x"], m["best"]   (elita pentru data viitoare)
          6. întoarceți {"stare": stare,
                         "prin": "santinele" / "elită" / None   (cine a detectat; None dacă nu e schimbare),
                         "diversitate": m["diversity"]}
             "prin" e "santinele" dacă changed_s, altfel "elită" (doar la schimbare detectată).
        """
        st = self.k.state
        # ---- de aici scrieți voi ------------------------------------------------------
        # changed_s = ...
        # changed_e = ...
        # st["sent_fit"] = m["_sent_new"]
        # if changed_s or changed_e:
        #     ...
        # else:
        #     ...
        # st["elite_x"], st["elite_fit"] = m["_best_x"], m["best"]
        # return {"stare": ..., "prin": ..., "diversitate": m["diversity"]}
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 2: completați analyze (vedeți EXERCITII/02_detectia_schimbarii.md)")

    # ===================================================================================
    #  EXERCIȚIUL 2b: PLAN, hipermutația
    # ===================================================================================
    def hypermutation_action(self, stare: str, g: int):
        """Răspunsul „hipermutație”: după o schimbare, mutația crește de câteva ori pentru câteva
        generații, ca populația (care se strânsese în jurul soluției vechi) să exploreze din nou.

          - dacă stare == "schimbare detectată": PORNIȚI hipermutația:
                întoarceți {"p_mut": baza * factor, "pana_la": g + durata}
            unde baza = self._ga.base_p_mut (mutația normală, 1/n),
                 factor = float(self.k.config.get("hypermutation_factor", 5)),
                 durata = int(self.k.config.get("hypermutation_generations", 10));
          - altfel, dacă hipermutația e pornită și i-a expirat timpul
            (self.k.state["hyper_until"] nu e None și g >= el): OPRIȚI-o:
                întoarceți {"p_mut": baza, "pana_la": None};
          - altfel: întoarceți None (nimic de făcut).
        Execute (gata) pune p_mut în algoritm și ține minte "pana_la" în st["hyper_until"].
        """
        # ---- de aici scrieți voi ------------------------------------------------------
        # baza = self._ga.base_p_mut
        # if stare == "schimbare detectată":
        #     return {...}
        # if ...:
        #     return {...}
        # return None
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 2: completați hypermutation_action (vedeți EXERCITII/02_detectia_schimbarii.md)")

    # ---- P (gata: alege răspunsul; hipermutația vine din funcția voastră) ---------------
    def plan(self, a, g):
        c, st = self.k.config, self.k.state
        if a["stare"] == "schimbare detectată":
            r = self.response
            if r in ("hypermutation", "archive"):
                act = self.hypermutation_action(a["stare"], g)
                if r == "archive":
                    act["arhiva"] = min(len(st["archive"]), int(c.get("archive_reinsert", 4)))
                return act
            if r == "immigrants":
                return {"imigranti": float(c.get("immigrants_frac", 0.2))}
            if r == "restart":
                return {"repornire": float(c.get("restart_frac", 0.5))}
            if r == "full_restart":
                return {"repornire": 1.0}
        if st["hyper_until"] is not None:
            act = self.hypermutation_action(a["stare"], g)
            if act is not None:
                return act
        if a["stare"] == "stagnare" and c.get("stagnation_immigrants", 0) > 0 and g - st["last_improve"] == int(
                c.get("stagnation_generations", 30)):
            return {"imigranti": float(c["stagnation_immigrants"])}
        return None

    # ---- E ----------------------------------------------------------------------------
    def execute(self, ga, action, g):
        st = self.k.state
        if "p_mut" in action:
            ga.p_mut = action["p_mut"]
            st["hyper_until"] = action["pana_la"]
        if action.get("imigranti"):
            ga.replace_random(action["imigranti"])
        if action.get("repornire"):
            frac = action["repornire"]
            keep = ga.elitism if frac < 1 else 0
            m = int(round(frac * ga.pop_size))
            order = np.argsort(ga.fit)                 # cei mai slabi primii
            idx = [i for i in order if i not in set(np.argsort(-ga.fit)[:keep])][:m]
            fresh = ga._random_individuals(len(idx))
            ga.pop[idx] = fresh
            ga.fit[idx] = [ga.fitness(ind) for ind in ga.pop[idx]]
            ga.evaluations += len(idx)
        if action.get("arhiva"):
            worst = np.argsort(ga.fit)[: action["arhiva"]]
            for i, x in zip(worst, st["archive"][-action["arhiva"]:]):
                ga.pop[i] = x.copy()
                ga.fit[i] = ga.fitness(ga.pop[i])
                ga.evaluations += 1

    def step(self, ga, g):
        act = super().step(ga, g)
        self._update_archive(ga, g)
        return act

    def _update_archive(self, ga, g):
        """Arhiva: cel mai bun individ fezabil, salvat chiar înainte de fiecare schimbare detectată
        (adică cel mai bun al stării care tocmai s-a încheiat). Cel mult `archive_size` soluții."""
        st = self.k.state
        x, v = ga.best_feasible()
        if x is None:
            return
        if st["detections"] and st["detections"][-1] == g and st.get("_prev_cand") is not None:
            st["archive"].append(st["_prev_cand"])
            st["archive"] = st["archive"][-int(self.k.config.get("archive_size", 6)):]
        st["_prev_cand"] = x

    def log(self, **entry):
        super().log(**{k: ({kk: vv for kk, vv in v.items() if not kk.startswith("_")} if isinstance(v, dict) else v)
                       for k, v in entry.items()})


def sentinel_changed(old: np.ndarray, new: np.ndarray, rel_tol: float = 1e-9) -> bool:
    """Adevărat dacă fitness-ul vreunei santinele s-a schimbat (gata de folosit)."""
    return bool(np.any(np.abs(new - old) > rel_tol * np.maximum(1.0, np.abs(old))))
