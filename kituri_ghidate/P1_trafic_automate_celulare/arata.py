"""Simulatorul: rulează codul vostru și îl arată în browser, refăcut la fiecare salvare.

    python arata.py 1                    exercițiul 1: coridorul cu regula fixă, incident pe banda 0
    python arata.py 1 --regula vdr       aceeași rulare, cu VDR (sau sts)
    python arata.py 2                    exercițiul 2: același incident, cu controllerul vostru
    python arata.py 2 --fara-vsl         controllerul fără limitarea de viteză din amonte

Lăsați comanda pornită și lucrați în editor: de fiecare dată când salvați un fișier din
src/sada/ sau config/default.yaml, simularea se reface și pagina se reîncarcă singură.
Dacă ceva nu merge (de exemplu exercițiul nu e scris încă), pagina arată eroarea.
Opriți cu Ctrl+C.

Alte opțiuni: --scenariu <nume din config>, --seed <n>, --port <n>, --fara-browser, --o-data
(rulează o dată, scrie datele și se oprește, fără server).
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
SIM = ROOT / "vizualizare" / "simulator"
URMARITE = [ROOT / "src" / "sada", ROOT / "config" / "default.yaml"]


# ---------------------------------------------------------------- o rulare
def exporta(a) -> None:
    """Rulează simularea cu codul din src/ și scrie vizualizare/simulator/date.js."""
    sys.path.insert(0, str(ROOT / "src"))
    import numpy as np
    from sada.config import load_config
    from sada.p1.controller import action_text
    from sada.p1.experiments import simulate

    cfg = load_config(ROOT / "config" / "default.yaml")
    scen = {**cfg["scenarios"][a.scenariu], "_cfg": cfg}
    if a.exercitiu == 1:
        variant = {"rule": a.regula}
        titlu = f"Exercițiul 1: regula {a.regula} pe tot coridorul, scenariul „{a.scenariu}”"
    else:
        variant = {"controller": "adaptive", "controller_cfg": {"vsl_upstream": 0 if a.fara_vsl else 2}}
        titlu = (f"Exercițiul 2: controllerul vostru{' fără VSL' if a.fara_vsl else ' cu VSL'}, "
                 f"scenariul „{a.scenariu}”")
    dt = cfg["model"]["dt_s"]
    k = a.la_fiecare
    metrics, rec, corridor, ctrl = simulate(scen, variant, np.random.default_rng(a.seed), cfg,
                                            record="grid", record_every=k)

    def rand(grid):
        return "".join("." if v < 0 else str(v) for v in grid.ravel())

    cod = {"nasch": "n", "vdr": "v", "sts": "s"}
    inc = scen.get("incident")
    date = {
        "descriere": titlu,
        "benzi": corridor.lanes, "celule": corridor.cells, "vmax": corridor.vmax,
        "cell_m": corridor.cell_m, "dt_s": dt * k,
        "tronson_celule": corridor.segment_cells, "n_tronsoane": corridor.n_segments,
        "pasi": [rand(g) for g in rec["grid"]],
        "reguli": ["".join(cod[r] for r in rr) for rr in rec["rules"]],
        "vsl": ["".join("1" if v < corridor.vmax else "0" for v in vv) for vv in rec["vmax"]],
        "evenimente": [{"pas": int(round(h["t"] / dt / k)), "text": f"t = {h['t']:.0f} s: {action_text(h['action'])}"}
                       for h in ctrl.k.history],
        "metrici": {
            "timp de parcurs": f"{metrics['travel_time_mean']:.1f} s",
            "debit la ieșire": f"{metrics['throughput']:.0f} veh/h",
            "revenire după incident": ("–" if metrics["recovery_time"] != metrics["recovery_time"]
                                       else f"{metrics['recovery_time']:.0f} s"),
            "decizii ale controllerului": str(metrics["n_decisions"]),
        },
    }
    if inc:
        date["incident"] = {"banda": inc["lane"], "celula": int(inc["position_m"] / corridor.cell_m),
                            "de_la": int(inc["start_s"] / dt / k), "pana_la": int((inc["start_s"] + inc["duration_s"]) / dt / k)}
        date["evenimente"].insert(0, {"pas": date["incident"]["de_la"],
                                      "text": f"t = {inc['start_s']} s: incident pe banda {inc['lane']}, {inc['duration_s']} s"})
    SIM.mkdir(parents=True, exist_ok=True)
    (SIM / "date.js").write_text("window.CORIDOR = " + json.dumps(date, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                 encoding="utf-8")
    print("  " + " · ".join(f"{k_}: {v}" for k_, v in date["metrici"].items()))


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
    ap.add_argument("--regula", default="nasch", choices=["nasch", "vdr", "sts"])
    ap.add_argument("--fara-vsl", action="store_true")
    ap.add_argument("--scenariu", default="incident")
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--la-fiecare", type=int, default=2, help="câți pași de simulare între două cadre")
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

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), functools.partial(Tacut, directory=str(SIM)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{a.port}/"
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
