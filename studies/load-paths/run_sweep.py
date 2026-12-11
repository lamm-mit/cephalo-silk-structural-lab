"""Generate the pressure, wind-direction and roof-patch cases from the Studio."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ROOT = HERE.parents[1]


def solve(series, value, prestress=None):
    args = ["node", str(HERE / "solve_case.mjs"), series, str(value)]
    if prestress is not None:
        args.append(str(prestress))
    answer = subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE, cwd=ROOT)
    return json.loads(answer.stdout)


def midspan_rise_mm(record):
    return 1000 * sum(record["u_m"][i][1] for i in record["midspan_ids"]) / len(record["midspan_ids"])


def match_camber(target, original):
    low, high = 20.0, original["reference_prestress_MPa"]
    f_low = midspan_rise_mm(solve("h0-matched", 0, low)) - target
    f_high = midspan_rise_mm(original) - target
    if not f_low < 0 < f_high:
        raise ValueError("The planned 20–80 MPa calibration interval does not bracket the target rise.")
    attempts = []
    for _ in range(20):
        prestress = low - f_low * (high - low) / (f_high - f_low)
        state = solve("h0-matched", 0, prestress)
        residual = midspan_rise_mm(state) - target
        attempts.append({"prestress_MPa": prestress, "error_mm": residual})
        if abs(residual) <= 0.01:
            return state, attempts
        if residual < 0:
            low, f_low = prestress, residual
        else:
            high, f_high = prestress, residual
    raise ValueError("Could not match midspan rise to within 0.01 mm.")


def main():
    # ZIP distributions carry the archived solver revision in the run metadata.
    run_path = DATA / "run.json"
    if (ROOT / ".git").exists():
        source_revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    elif run_path.is_file():
        source_revision = json.loads(run_path.read_text()).get("studio_source_commit")
    else:
        source_revision = None
    DATA.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        h0_job = pool.submit(solve, "h0", 0)
        h3_job = pool.submit(solve, "h3", 0)
        h0, h3 = h0_job.result(), h3_job.result()
        print("Prestress-only midspan rise (mm)", midspan_rise_mm(h0), midspan_rise_mm(h3), flush=True)
        calibration = pool.submit(match_camber, midspan_rise_mm(h3), h0)
        tasks = [(s, i/2) for s in ("h0", "h3") for i in range(1, 21)]
        tasks += [("tower-gravity", 0), ("tower-depth-control", 90)]
        tasks += [("tower-wind", i) for i in range(0, 360, 15)]
        tasks += [(s, p) for s in ("roof-full", "roof-half") for p in range(0, 601, 25)]
        pending = [pool.submit(solve, *task) for task in tasks]
        matched, attempts = calibration.result()
        sigma = matched["reference_prestress_MPa"]
        print("Matched H0 prestress (MPa)", sigma, "rise (mm)", midspan_rise_mm(matched), flush=True)
        pending += [pool.submit(solve, "h0-matched", i/2, sigma) for i in range(1, 21)]
        results = [h0, h3, matched]
        for index, task in enumerate(pending, 1):
            results.append(task.result())
            if index % 20 == 0:
                print(f"{index}/{len(pending)} grid and control solves collected", flush=True)

    # Bracket the first sign change on the prescribed grid and check the interpolated load with a new solve.
    for series in ("roof-full", "roof-half"):
        rows = sorted((r for r in results if r["series"] == series), key=lambda r: r["pressure_equiv_Pa"])
        crossing = next((i for i, r in enumerate(rows) if r["min_net_kN"] <= 0), None)
        if crossing is None or crossing == 0:
            raise ValueError(f"Unbracketed net-tension threshold in {series}")
        a, b = rows[crossing-1:crossing+1]
        p = a["pressure_equiv_Pa"] + (b["pressure_equiv_Pa"] - a["pressure_equiv_Pa"]) * a["min_net_kN"] / (a["min_net_kN"] - b["min_net_kN"])
        onset = solve(series, p)
        if abs(onset["min_net_kN"]) > 0.001:
            raise ValueError("Zero-tension check exceeds 1 N")
        onset["onset_check"] = True
        results.append(onset)
    for row in results:
        limit_N = max(0.1, 1e-6 * math.hypot(*row["applied_N"]))
        if row["force_imbalance_N"] > limit_N:
            raise ValueError(f"Global force balance failed for {row['series']}: {row['force_imbalance_N']} N")
    # One line per solve. Arrays follow the native model's zero-based node and member IDs.
    tmp = DATA / "fields.jsonl.gz.tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
        for row in results:
            f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
    tmp.replace(DATA / "fields.jsonl.gz")
    meta = {
        "studio_source_commit": source_revision,
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "archived_states": len(results), "camber_target_mm": midspan_rise_mm(h3),
        "camber_tolerance_mm": 0.01, "matched_prestress_MPa": sigma, "calibration_trials": attempts,
        "calibration_bracket_MPa": [20, 80], "independent_process_per_state": True,
        "wind_force_MN": 6.24, "gravity_force_MN": 79.832,
    }
    run_path.write_text(json.dumps(meta, indent=2) + "\n")
    print(f"Wrote {len(results)} equilibrium states", flush=True)


if __name__ == "__main__":
    main()
