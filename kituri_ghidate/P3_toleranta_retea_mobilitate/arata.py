"""Simulatorul: rulează codul vostru pe rețeaua Timișoarei și îl arată în browser, refăcut la fiecare salvare.

    python arata.py 1                              exercițiul 1: rutele de rezervă ale celor 336 de perechi
    python arata.py 2                              exercițiul 2: inundația pe Bega, cu recuperarea voastră
    python arata.py 2 --scenariu rauri             alt defect: rauri (podurile), central, aleator, tintit
    python arata.py 2 --varianta doar_nivel2       altă variantă: doar_nivel2, nivele_1_3_v2,
                                                   recalculare_totala, fara_recuperare

Lăsați comanda pornită și lucrați în editor: de fiecare dată când salvați un fișier din
src/sada/ sau config/default.yaml, simularea se reface și pagina se reîncarcă singură.
Dacă ceva nu merge (de exemplu exercițiul nu e scris încă), pagina arată eroarea.
Pe hartă: click pe o origine ca să-i vedeți ruta principală și rezerva. Opriți cu Ctrl+C.

Alte opțiuni: --seed <n>, --port <n>, --fara-browser, --o-data (rulează o dată, fără server).
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VIZ = ROOT / "vizualizare"
SIM = VIZ / "simulator"
URMARITE = [ROOT / "src" / "sada", ROOT / "config" / "default.yaml"]


# ---------------------------------------------------------------- o rulare
def exporta(a) -> None:
    """Rulează codul din src/ și scrie vizualizare/simulator/date.js."""
    import os
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "src"))
    import json as _json
    import numpy as np
    from sada.config import load_config
    from sada.p3 import routes
    from sada.p3.experiments import context, failure_schedule, simulate
    from sada.p3.recovery import HierarchicalRecovery, NetworkState

    cfg = load_config(ROOT / "config" / "default.yaml")
    if not Path(cfg["data"]["od_pairs"]).exists():
        raise SystemExit("Lipsește data/od_pairs.csv: rulați întâi python scripts/prepare_od.py")
    harta = (VIZ / "sablon" / "date_harta.js").read_text(encoding="utf-8")
    ids = _json.loads(harta[harta.index("{"):harta.rindex("}") + 1])["ids"]
    idx = {nid: k for k, nid in enumerate(ids)}
    I = lambda r: [idx[str(n)] for n in r] if r else None          # noqa: E731

    variant = cfg["variants"][a.varianta] if a.exercitiu == 2 else {}
    G, pairs, imp, R = context(cfg, variant)
    ods = list(R)
    w = cfg["od"]["weight"]
    perechi = []
    for od in ods:
        r = R[od]
        rez = (r.get("alternatives") or [None])[0] if r.get("alternatives") else r.get("backup")
        perechi.append({"o": idx[str(od[0])], "d": idx[str(od[1])], "prio": bool(r["priority"]),
                        "prim": I(r["primary"]), "rez": I(rez),
                        "lprim": round(routes.route_cost(G, r["primary"], w)),
                        "lrez": round(routes.route_cost(G, rez, w)) if rez else None})
    n_rez = sum(p["rez"] is not None for p in perechi)
    prio = [p for p in perechi if p["prio"]]
    metrici = {"perechi cu rezervă": f"{n_rez} din {len(perechi)} ({100 * n_rez / len(perechi):.0f}%)",
               "spre spitale cu rezervă": f"{sum(p['rez'] is not None for p in prio)} din {len(prio)}"}
    if n_rez:
        lung = [p["lrez"] / p["lprim"] - 1 for p in perechi if p["rez"]]
        metrici["rezerva e mai lungă cu"] = f"{100 * np.median(lung):.0f}% (mediana)"
    cicluri = []

    if a.exercitiu == 1:
        titlu = f"Exercițiul 1: rutele de rezervă (route_mode = {cfg['recovery'].get('route_mode', 'street')})"
        mod = "rezerve"
    else:
        mod = "recuperare"
        scen = cfg["scenarios"][a.scenariu]
        rng = np.random.default_rng(a.seed)
        state = NetworkState(G, pairs, R)
        phases = failure_schedule(cfg, scen, G, imp, rng, a.seed)
        levels = variant.get("levels", "all")
        ctrl = None if levels == "none" else HierarchicalRecovery(cfg, levels=levels, importance=imp)
        F, Hz = len(phases), int(cfg.get("recovery", {}).get("horizon", 10))
        prio_mask = np.array([R[od]["priority"] for od in ods])
        prev_r, prev_l = dict(state.current), dict(state.level)
        for t in range(1, F + Hz + 1):
            new = phases[t - 1] if t <= F else []
            state.fail(new)
            if ctrl is not None:
                ctrl.step(state, t)
            else:
                state.new_failures.clear()
            sch = []
            for k, od in enumerate(ods):
                if state.current[od] is not prev_r[od] or state.level[od] != prev_l[od]:
                    sch.append([k, int(state.level[od]), I(state.current[od])])
            prev_r, prev_l = dict(state.current), dict(state.level)
            served = np.array([state.route_ok(state.current[od]) for od in ods])
            text = "nimic nou"
            if ctrl is not None:
                h = [e for e in ctrl.k.history if e.get("t") == t]
                if h:
                    m, asm, act = h[-1].get("measurements") or {}, h[-1].get("assessment") or {}, h[-1].get("action") or {}
                    text = (f"{asm.get('tip_defect') or 'fără defect nou'}: {m.get('muchii_noi', 0)} muchii noi, "
                            f"{asm.get('rute_verificate', 0)} rute verificate, {asm.get('perechi_afectate', 0)} afectate"
                            f" -> {act.get('nivel2', 0)} pe rezervă, {act.get('nivel3', 0)} recalculate, "
                            f"{act.get('fara_serviciu', 0)} fără serviciu, {act.get('amanate', 0)} amânate")
            elif new:
                text = f"{len(new)} muchii căzute, fără recuperare"
            faza = (f"faza {t}" if scen.get("failure") == "group" and F > 1 else
                    f"treapta {t}" if scen.get("failure") != "group" else "defectul") if t <= F else ""
            cicluri.append({"t": t, "faza": faza, "cazute": [[idx[str(u)], idx[str(v)]] for u, v, *_ in new],
                            "schimbari": sch, "servite": round(100 * served.mean(), 2),
                            "prio": round(100 * served[prio_mask].mean(), 2) if prio_mask.any() else 0.0, "text": text})
        mm, _ = simulate(cfg, scen, variant, np.random.default_rng(a.seed), seed=a.seed)
        metrici = {"perechi servite": f"{mm['od_connected_pct']:.1f}%",
                   "spre spitale": f"{mm['priority_connected_pct']:.1f}%",
                   "plafon (mai există drum)": f"{mm['reachable_pct']:.1f}%",
                   "pe rezervă": str(mm["backup_routes_used"]), "recalculate": str(mm["level3_routes"]),
                   "pași de recuperare": "–" if mm["recovery_steps"] != mm["recovery_steps"] else str(int(mm["recovery_steps"])),
                   "costul rutelor": f"+{mm['cost_increase_pct']:.1f}%"}
        titlu = f"Exercițiul 2: scenariul „{a.scenariu}”, varianta „{a.varianta}”"
    date = {"descriere": f"{titlu} · {len(perechi)} perechi ({len(prio)} spre spitale), {G.number_of_nodes()} intersecții",
            "mod": mod, "perechi": perechi, "cicluri": cicluri, "metrici": metrici}
    SIM.mkdir(parents=True, exist_ok=True)
    (SIM / "date.js").write_text("window.P3SIM = " + _json.dumps(date, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                 encoding="utf-8")
    print("  " + " · ".join(f"{k_}: {v}" for k_, v in metrici.items()))


def scrie_versiune(eroare: str | None = None) -> None:
    (SIM / "versiune.json").write_text(json.dumps({"versiune": time.time(), "eroare": eroare}, ensure_ascii=False),
                                       encoding="utf-8")


def explica(text: str) -> str:
    """Ultima parte a erorii, plus un indiciu pentru cazurile cele mai dese."""
    linii = text.strip().splitlines()
    ultima = linii[-1] if linii else text
    sfat = ""
    if "NotImplementedError" in ultima:
        sfat = "\n\nExercițiul nu e scris încă (sau a rămas `raise NotImplementedError` la final)."
    elif "SyntaxError" in text or "IndentationError" in text:
        sfat = "\n\nO greșeală de scriere în cod: vedeți fișierul și linia de mai sus."
    return "\n".join(linii[-12:]) + sfat


def ruleaza_o_data(argv) -> bool:
    """Rulează exportul într-un proces nou (ca să se încarce codul proaspăt salvat)."""
    t0 = time.time()
    p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--copil", *argv],
                       capture_output=True, text=True, cwd=ROOT)
    if p.returncode == 0:
        print(f"[{time.strftime('%H:%M:%S')}] simulare refăcută în {time.time() - t0:.1f} s")
        print(p.stdout.rstrip())
        scrie_versiune()
        return True
    err = explica(p.stderr or p.stdout)
    print(f"[{time.strftime('%H:%M:%S')}] simularea nu a rulat:\n{err}\n")
    scrie_versiune(err)
    return False


# ---------------------------------------------------------------- serverul și urmărirea
class Tacut(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def amprenta() -> float:
    m = 0.0
    for p in URMARITE:
        files = [p] if p.is_file() else list(p.rglob("*.py"))
        for f in files:
            try:
                m = max(m, f.stat().st_mtime)
            except FileNotFoundError:
                pass
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exercitiu", type=int, choices=[1, 2])
    ap.add_argument("--scenariu", default="inundatie")
    ap.add_argument("--varianta", default="nivele_1_3")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--fara-browser", action="store_true")
    ap.add_argument("--o-data", action="store_true")
    ap.add_argument("--copil", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()

    if a.copil:
        try:
            exporta(a)
        except Exception:                                  # noqa: BLE001
            traceback.print_exc()
            sys.exit(1)
        return

    argv = list(sys.argv[1:])
    SIM.mkdir(parents=True, exist_ok=True)
    ok = ruleaza_o_data(argv)
    if a.o_data:
        sys.exit(0 if ok else 1)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), functools.partial(Tacut, directory=str(VIZ)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{a.port}/simulator/"
    print(f"\nSimulatorul: {url}  (se reface la fiecare salvare; Ctrl+C ca să opriți)\n")
    if not a.fara_browser:
        webbrowser.open(url)
    ultima = amprenta()
    try:
        while True:
            time.sleep(1)
            acum = amprenta()
            if acum != ultima:
                ultima = acum
                time.sleep(0.3)                             # editorul poate salva în doi pași
                ruleaza_o_data(argv)
    except KeyboardInterrupt:
        print("\nOprit.")
        srv.shutdown()


if __name__ == "__main__":
    main()
