"""Simulatorul: rulează algoritmul vostru genetic și îl arată în browser, refăcut la fiecare salvare.

    python arata.py 1                      exercițiul 1: AG pe cele 40 de intervenții, fără schimbări
    python arata.py 1 --cu-schimbari       același AG, cu schimbările problemei (fără controller)
    python arata.py 2                      exercițiul 2: schimbările + controllerul vostru (hipermutație)
    python arata.py 2 --raspuns imigranti  alt răspuns: imigranti, repornire, arhiva, niciunul
    python arata.py 2 --scenariu tm_A_40_revenire     bugetul scade, revine, scade (pentru arhivă)

Lăsați comanda pornită și lucrați în editor: de fiecare dată când salvați un fișier din
src/sada/ sau config/default.yaml, rularea se reface și pagina se reîncarcă singură.
Dacă ceva nu merge (de exemplu exercițiul nu e scris încă), pagina arată eroarea.
Opriți cu Ctrl+C.

Alte opțiuni: --seed <n>, --generatii <n>, --penalizare, --port <n>, --fara-browser,
--o-data (rulează o dată, scrie datele și se oprește, fără server).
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
RASPUNSURI = {"hipermutatie": "hypermutation", "imigranti": "immigrants", "repornire": "restart",
              "arhiva": "archive", "niciunul": "none"}


# ---------------------------------------------------------------- o rulare
def text_actiune(act) -> str:
    if not isinstance(act, dict):
        return str(act)
    parti = []
    if "p_mut" in act:
        parti.append(f"p_mut = {act['p_mut']:.4f}" + (f" până la g {act['pana_la']}" if act.get("pana_la") is not None
                                                      else " (revine la normal)"))
    if act.get("imigranti"):
        parti.append(f"imigranți {100 * act['imigranti']:.0f}%")
    if act.get("repornire"):
        parti.append(f"repornire {100 * act['repornire']:.0f}%")
    if act.get("arhiva"):
        parti.append(f"{act['arhiva']} soluții din arhivă")
    return ", ".join(parti) or str(act)


def exporta(a) -> None:
    """Rulează algoritmul genetic cu codul din src/ și scrie vizualizare/simulator/date.js."""
    sys.path.insert(0, str(ROOT / "src"))
    import numpy as np
    from sada.config import load_config
    from sada.p2.dynamic import ChangeSchedule
    from sada.p2.experiments import optima_for, run_ga, summarize_history
    from sada.p2.problem import Problem

    cfg = load_config(ROOT / "config" / "default.yaml")
    scen = dict(cfg["scenarios"][a.scenariu])
    if a.exercitiu == 1 and not a.cu_schimbari:
        scen.pop("changes", None)
        scen.pop("optima", None)
    elif scen.get("optima") and not (ROOT / scen["optima"]).exists():
        scen.pop("optima")                                  # optimul se calculează pe loc (MILP)
    for k in ("instance", "changes", "optima"):
        if scen.get(k):
            scen[k] = str(ROOT / scen[k])
    raspuns = "none" if a.exercitiu == 1 else RASPUNSURI[a.raspuns]
    variant = {"method": "ga", "response": raspuns}
    if a.penalizare:
        variant["constraint"] = "penalty"
    gen = a.generatii or (150 if a.exercitiu == 1 and not a.cu_schimbari else int(cfg["ga"]["generations"]))
    cfg["ga"]["generations"] = gen
    ga, ctrl, hist = run_ga(scen, variant, cfg, np.random.default_rng(a.seed))

    # starea problemei pe generații: optimul, bugetul, intervențiile retrase
    stari = [s for s in optima_for(scen) if s["from_generation"] < gen]
    p = Problem.from_json(scen["instance"])
    buget, indisp, schimbari = [{"de_la": 0, "valoare": p.budget}], [], []
    if scen.get("changes"):
        for c in ChangeSchedule.from_json(scen["changes"]).changes:
            if c["generation"] >= gen:
                continue
            p.apply_change(c)
            buget.append({"de_la": c["generation"], "valoare": p.budget})
            if c["type"] == "remove_item":
                indisp.append({"de_la": c["generation"], "id": c["id"]})
            descr = {"budget_scale": f"bugetul × {c.get('factor')}", "remove_item": f"{c.get('id')} devine imposibilă",
                     "weights": "ponderi noi"}.get(c["type"], c["type"])
            schimbari.append({"gen": c["generation"], "text": f"{descr} ({c.get('motiv', '')})".replace(" ()", "")})

    import json as _json
    raw = _json.loads(Path(scen["instance"]).read_text(encoding="utf-8"))
    interventii = [{"id": it["id"], "tip": it.get("type", ""), "eticheta": it.get("label", it["id"]),
                    "cost": it["cost"], "ben": it.get("benefit", 0), "lon": it.get("lon"), "lat": it.get("lat"),
                    "linie": it.get("line") or []} for it in raw["items"]]
    if any(i["lon"] is None for i in interventii):
        raise SystemExit("Instanța nu are coordonate (lon, lat); simulatorul are nevoie de tm_A_20 sau tm_A_40.")

    decizii, detectii = [], []
    if ctrl is not None:
        detectii = list(ctrl.k.state["detections"])
        for h in ctrl.k.history:
            st = h.get("assessment") or {}
            pre = f"detectat prin {st.get('prin')}: " if st.get("stare") == "schimbare detectată" else f"{st.get('stare', '')}: "
            decizii.append({"gen": int(h["t"]), "text": pre + text_actiune(h.get("action"))})

    rez = summarize_history(hist, stari, gen)
    metrici = {"la final": f"{100 * rez['final_ratio']:.1f}% din optim",
               "eroare offline": f"{rez['offline_error']:.2f}%",
               "evaluări": f"{hist[-1]['evaluations']:,}".replace(",", ".")}
    if len(stari) > 1:
        metrici["revenire la 95%"] = f"{rez['recovery_gen_mean']:.1f} generații"
        metrici["revenire la 99%"] = f"{rez['recovery99_gen_mean']:.1f} generații"
    if ctrl is not None:
        metrici["detecții"] = ", ".join(map(str, detectii)) or "niciuna"
    titlu = (f"Exercițiul 1: algoritmul genetic, {a.scenariu}" + (", cu schimbări, fără controller" if a.cu_schimbari else ", fără schimbări")
             if a.exercitiu == 1 else f"Exercițiul 2: {a.scenariu}, controllerul vostru, răspuns „{a.raspuns}”")
    if a.penalizare:
        titlu += ", cu penalizare"
    date = {
        "descriere": f"{titlu} · {len(interventii)} intervenții, {gen} generații, seed {a.seed}",
        "interventii": interventii,
        "generatii": {
            "best": [round(h["best_objective"] if h["best_feasible"] else 0.0, 4) for h in hist],
            "medie": [round(h["mean_fitness"], 4) for h in hist],
            "pmut": [round(h["p_mut"], 6) for h in hist],
            "ales": ["".join(str(int(v)) for v in h["best_x"]) for h in hist],
        },
        "optim": [{"de_la": s["from_generation"], "valoare": s["optimum"]} for s in stari],
        "buget": buget, "indisponibile": indisp, "schimbari": schimbari,
        "detectii": detectii, "decizii": decizii, "metrici": metrici,
    }
    SIM.mkdir(parents=True, exist_ok=True)
    (SIM / "date.js").write_text("window.P2SIM = " + _json.dumps(date, ensure_ascii=False, separators=(",", ":")) + ";\n",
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
    ap.add_argument("--cu-schimbari", action="store_true")
    ap.add_argument("--raspuns", default="hipermutatie", choices=list(RASPUNSURI))
    ap.add_argument("--scenariu", default="tm_A_40")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--generatii", type=int, default=None)
    ap.add_argument("--penalizare", action="store_true")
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
