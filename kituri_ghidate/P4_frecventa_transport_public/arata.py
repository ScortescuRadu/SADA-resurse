"""Simulatorul: rulează controllerul vostru pe dimineața 07:00–09:00 și îl arată în browser,
refăcut la fiecare salvare.

    python arata.py 1                            exercițiul 1: regula simplă
    python arata.py 2                            exercițiul 2: alocarea cu algoritm genetic
    python arata.py 2 --scenariu inchidere_linie alt scenariu: inchidere_linie (tramvaiul 2 se închide
                                                 la 07:30), cerere_zona_20 (+20% la Complexul Studențesc)
    python arata.py 1 --varianta orar_fix        pentru comparație: orarul real, fără controller

Lăsați comanda pornită și lucrați în editor: de fiecare dată când salvați un fișier din
src/sada/ sau config/default.yaml, simularea se reface și pagina se reîncarcă singură.
Dacă ceva nu merge (de exemplu exercițiul nu e scris încă), pagina arată eroarea.
Opriți cu Ctrl+C.

Alte opțiuni: --varianta <din config> (regula, alg_genetic, ga_predictiv, optim_exact, oracol,
orar_fix), --seed <n>, --port <n>, --fara-browser, --o-data (rulează o dată, fără server).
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
def text_decizie(act, nume) -> str:
    if not isinstance(act, dict):
        return str(act)
    if "mutari" in act:
        parti = []
        for mv in act["mutari"]:
            src = "buget liber" if mv["de_la"] is None else f"linia {nume.get(mv['de_la'], mv['de_la'])}"
            parti.append(f"{src} -> linia {nume.get(mv['la'], mv['la'])} ({mv['ore_vehicul']:.2f} ore-vehicul)")
        return "; ".join(parti)
    if "curse_pe_ora_delta" in act:
        return ", ".join(f"{nume.get(r, r)} {d:+.2f}" for r, d in act["curse_pe_ora_delta"].items()) + " curse/oră"
    return str(act)


def exporta(a) -> None:
    """Rulează simularea cu codul din src/ și scrie vizualizare/simulator/date.js."""
    import os
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "src"))
    import json as _json
    import numpy as np
    import pandas as pd
    from sada.config import load_config
    from sada.p4.experiments import simulate

    cfg = load_config(ROOT / "config" / "default.yaml")
    varianta = a.varianta or ("regula" if a.exercitiu == 1 else "alg_genetic")
    scen = cfg["scenarios"][a.scenariu]
    out, rec = simulate(cfg, scen, cfg["variants"][varianta], np.random.default_rng(a.seed), seed=a.seed, record=True)
    trace, s, ctrl = rec["trace"], rec["system"], rec["controller"]

    gdir = Path(cfg["gtfs"]["dir"])
    routes_txt = pd.read_csv(gdir / "routes.txt", dtype=str).set_index("route_id")
    nume = {r: routes_txt.loc[r, "route_short_name"] for r in s.routes}
    trips_txt = pd.read_csv(gdir / "trips.txt", dtype=str)
    shapes = pd.read_csv(gdir / "shapes.txt", dtype={"shape_id": str}).sort_values(["shape_id", "shape_pt_sequence"])
    linii = []
    for r in s.routes:
        tr = trips_txt[(trips_txt.route_id == r) & (trips_txt.direction_id == "0")]
        sid = tr.shape_id.value_counts().index[0]
        pts = shapes[shapes.shape_id == sid][["shape_pt_lon", "shape_pt_lat"]].to_numpy()
        pts = pts[:: max(1, len(pts) // 250)]
        linii.append({"id": r, "nume": nume[r], "mod": s.mode[r], "forma": np.round(pts, 5).tolist(),
                      "durata_min": round(30 * s.vh_per_trip[r], 1)})   # o pereche de curse = vh ore; un sens ≈ jumătate
    ora = lambda w: f"{7 + (15 * w) // 60:02d}:{(15 * w) % 60:02d}"     # noqa: E731
    ferestre = [{"w": f["w"], "ora": ora(f["w"]), "curse": {r: round(v, 4) for r, v in f["trips"].items()},
                 "incarcare": {r: (None if v is None else round(v, 4)) for r, v in f["load"].items()},
                 "inchise": list(f["closed"])} for f in trace]
    s0 = {r: round(v, 4) for r, v in trace[0]["trips"].items()}
    decizii = []
    if hasattr(ctrl, "k"):
        for h in ctrl.k.history:
            w = int(h["t"])
            decizii.append({"w": w, "ora": ora(w + 1), "text": text_decizie(h.get("action"), nume)})
    evenimente = []
    if "line_closure" in scen:
        lc = scen["line_closure"]
        w0 = next(f["w"] for f in trace if lc["route"] in f["closed"])
        evenimente.append({"w": w0, "ora": ora(w0), "text": f"linia {nume.get(lc['route'], lc['route'])} se închide"})
    if "demand_increase" in scen:
        di = scen["demand_increase"]
        h, mi, _ = (int(x) for x in di["from"].split(":"))
        w0 = (60 * h + mi - 420) // 15
        evenimente.append({"w": w0, "ora": ora(w0), "text": f"cererea crește cu {round(100 * (di['factor'] - 1))}% în zona {di['zone']}"})
    metrici = {"curse supraaglomerate": f"{out['overcrowded_trip_pct']:.1f}%",
               "pasageri fără loc": f"{out['crowded_pax_pct']:.1f}%",
               "așteptare medie": f"{out['mean_wait_min']:.2f} min",
               "ore-vehicul": f"{out['vehicle_hours']:.1f}",
               "acoperire": f"{out['coverage_pct']:.1f}%",
               "decizii": str(out["decisions"])}
    date = {"descriere": f"Exercițiul {a.exercitiu}: varianta „{varianta}”, scenariul „{a.scenariu}” · "
                         f"{len(s.routes)} linii STPT, 8 ferestre de 15 minute, seed {a.seed}",
            "linii": linii, "ferestre": ferestre, "s0": s0, "decizii": decizii, "evenimente": evenimente,
            "metrici": metrici}
    SIM.mkdir(parents=True, exist_ok=True)
    (SIM / "date.js").write_text("window.P4SIM = " + _json.dumps(date, ensure_ascii=False, separators=(",", ":")) + ";\n",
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
    ap.add_argument("--scenariu", default="s0_normal")
    ap.add_argument("--varianta", default=None)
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
