"""Verify equilibrium states against the Studio archive and write the plotted physical quantities."""
import csv
import gzip
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = HERE / "data"
BRIDGE = ROOT / "public/research/evidence/H0_H3"


def read_json(path):
    return json.loads(path.read_text())


def write_table(name, rows):
    with (DATA / name).open("w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def compare(record, reference_u, reference_n):
    u, forces = record["u_m"], record["axial_N"]
    assert len(u) == len(reference_u) and len(forces) == len(reference_n)
    du = max(math.dist(a, b) for a, b in zip(u, reference_u))
    rel_n = math.sqrt(sum((a-b)**2 for a, b in zip(forces, reference_n)) / sum(v*v for v in reference_n))
    if du > 1e-8 or rel_n > 1e-7:
        raise ValueError(f"Baseline discrepancy in {record['series']}: {du} m, force relative L2 {rel_n}")
    return {"max_nodal_vector_difference_m": du, "relative_axial_force_L2": rel_n}


def bridge_tables(records):
    cases = {s: sorted((r for r in records if r["series"] == s), key=lambda r: r["pressure_kPa"])
             for s in ("h0", "h3", "h0-matched")}
    summaries, profiles, slopes = [], [], {}
    for series, rows in cases.items():
        assert [r["pressure_kPa"] for r in rows] == [i/2 for i in range(21)]
        model = read_json(BRIDGE / "models" / ("H3" if series == "h3" else "H0") / "model.v1.json")
        base = rows[0]["u_m"]
        series_summaries = []
        for r in rows:
            u, p = r["u_m"], r["pressure_kPa"]
            mid = r["midspan_ids"]
            y = 1000 * sum(u[i][1] for i in mid) / len(mid)
            down = 1000 * sum(base[i][1] - u[i][1] for i in mid) / len(mid)
            increment = max(1000 * math.dist(base[i],u[i]) for i in r["deck_ids"])
            summary = dict(series=series, pressure_kPa=p, reference_prestress_MPa=r["reference_prestress_MPa"],
                           midspan_y_mm=y, midspan_down_from_prestress_mm=down,
                           peak_deck_increment_mm=increment, peak_total_deck_mm=r["max_deck_total_mm"],
                           taut_count=len(r["taut_ids"]), cable_count=r["cable_count"],
                           taut_percent=100*len(r["taut_ids"])/r["cable_count"],
                           peak_frame_euler=r["max_euler"],
                           vertical_reaction_MN=sum(x["force"][1] for x in r["reactions"])/1e6)
            assert math.isclose(summary["vertical_reaction_MN"], 1.68*p, abs_tol=1e-6)
            series_summaries.append(summary)
            for side, edge in enumerate(model["topology"]["deck"]):
                for node in edge:
                    profiles.append(dict(series=series, pressure_kPa=p, side=side, node=node,
                                         x_m=model["nodes"][node]["position"][0], y_mm=1000*u[node][1]))
        def slope(a, b):
            return (series_summaries[b]["midspan_down_from_prestress_mm"]-series_summaries[a]["midspan_down_from_prestress_mm"])/((b-a)*0.5)
        slopes[series] = {"low_mm_per_kPa": slope(0,5), "high_mm_per_kPa": slope(15,20),
                          "half_kPa_slopes": [slope(i,i+1) for i in range(20)]}
        summaries.extend(series_summaries)
    write_table("bridge.csv",summaries)
    write_table("deck_profiles.csv",profiles)
    width = [abs(a-b) for a,b in zip(slopes["h0"]["half_kPa_slopes"],slopes["h3"]["half_kPa_slopes"])]
    i = max(range(20),key=width.__getitem__)
    recruitment = {"p0_kPa":i/2, "p1_kPa":(i+1)/2}
    for s in cases:
        start,end=(set(row["taut_ids"]) for row in cases[s][i:i+2])
        recruitment[s]={"gained": sorted(end-start), "lost":sorted(start-end)}
    return cases, {"slopes":slopes,"recruitment":recruitment,
                   "at_5_kPa":{r["series"]:r for r in summaries if r["pressure_kPa"]==5}}


def tower_table(records):
    gravity = next(r for r in records if r["series"]=="tower-gravity")
    wind = sorted((r for r in records if r["series"]=="tower-wind"),key=lambda r:r["angle_deg"])
    assert [r["angle_deg"] for r in wind]==list(range(0,360,15))
    g, x, z = gravity["u_m"], wind[0]["u_m"], wind[6]["u_m"]
    summaries=[]
    for r in wind:
        angle = math.radians(r["angle_deg"])
        assert math.isclose(r["applied_N"][1],-79832000,abs_tol=0.1)
        assert math.isclose(math.hypot(r["applied_N"][0],r["applied_N"][2]),6240000,abs_tol=0.1)
        predicted = [[gi+(xi-gi)*math.cos(angle)+(zi-gi)*math.sin(angle)
                      for gi,xi,zi in zip(gu,xu,zu)] for gu,xu,zu in zip(g,x,z)]
        actual = r["u_m"]
        drift = [1000*math.hypot(u[0],u[2]) for u in actual]
        linear = [1000*math.hypot(u[0],u[2]) for u in predicted]
        error = [1000*math.hypot(a[0]-b[0],a[2]-b[2]) for a,b in zip(actual,predicted)]
        summaries.append(dict(angle_deg=r["angle_deg"],max_horizontal_mm=max(drift),
                              superposed_max_horizontal_mm=max(linear), max_horizontal_field_error_mm=max(error),
                              field_error_over_peak_percent=100*max(error)/max(drift),max_horizontal_node=drift.index(max(drift)),
                              taut_count=len(r["taut_ids"]), cable_count=r["cable_count"]))
    write_table("wind.csv",summaries)
    return {"min_drift":min(summaries,key=lambda r:r["max_horizontal_mm"]),
            "max_drift":max(summaries,key=lambda r:r["max_horizontal_mm"]),
            "max_field_error":max(summaries,key=lambda r:r["max_horizontal_field_error_mm"]),
            "peak_field_relative_error":max(r["field_error_over_peak_percent"] for r in summaries),
            "taut_count_range":[min(r["taut_count"] for r in summaries),max(r["taut_count"] for r in summaries)],
            "axis_x":summaries[0], "axis_z":summaries[6]}


def roof_table(records):
    rows = [r for r in records if r["series"].startswith("roof-")]
    model = read_json(ROOT / "public/cases/pavilion/model.json")
    east = {r["node"] for r in model["supports"] if model["nodes"][r["node"]]["position"][0]>0}
    summary=[]
    for r in rows:
        force = -r["applied_N"][1]
        if force < 0: raise ValueError("Unexpected upward roof force.")
        share = sum(s["force"][1] for s in r["reactions"] if s["node"] in east)/force if force else None
        summary.append(dict(series=r["series"],pressure_equiv_Pa=r["pressure_equiv_Pa"],pressure_applied_Pa=r["pressure_applied_Pa"],
                            downward_force_kN=force/1000, min_net_kN=r["min_net_kN"], controlling_member=r["min_net_id"],
                            negative_net_count=r["negative_net_count"],max_total_mm=r["max_total_mm"],
                            positive_x_reaction_share=share,onset_check=r.get("onset_check",False)))
    for p in range(0,601,25):
        f=[r["downward_force_kN"] for r in summary if r["pressure_equiv_Pa"]==p and not r["onset_check"]]
        assert len(f)==2 and math.isclose(f[0],f[1],abs_tol=1e-8)
    write_table("roof.csv",summary)
    return {"onsets":{r["series"]:r for r in summary if r["onset_check"]},
            "at_reference_force":{r["series"]:r for r in summary if r["pressure_equiv_Pa"]==300}}


def main():
    with gzip.open(DATA/"fields.jsonl.gz","rt") as f:
        rows=[json.loads(line) for line in f]
    cases,bridge=bridge_tables(rows)
    checks={}
    for s in ("h0","h3"):
        for i,refname in [(0,"prestress"),(10,"loaded")]:
            r=read_json(BRIDGE/"results"/s.upper()/f"js_{refname}.json")["result"]
            checks[f"{s}_{refname}"]=compare(cases[s][i],[n["displacement"] for n in r["nodes"]],[m["axialForce"] for m in r["members"]])
    orig=read_json(ROOT/"validation/original-loop-towers.json")["result"]
    gravity=next(r for r in rows if r["series"]=="tower-gravity")
    checks["tower_gravity"]=compare(gravity,[orig["u"][i:i+3] for i in range(0,len(orig["u"]),3)],orig["force"])
    depth=next(r for r in rows if r["series"]=="tower-depth-control")
    rotated=next(r for r in rows if r["series"]=="tower-wind" and r["angle_deg"]==90)
    checks["tower_native_depth_wind"]=compare(rotated,depth["u_m"],depth["axial_N"])
    orig=read_json(ROOT/"validation/original-pavilion.json")["result"]
    baseline=next(r for r in rows if r["series"]=="roof-full" and r["pressure_equiv_Pa"]==300)
    checks["pavilion_baseline"]=compare(baseline,orig["displacements"],orig["axial"])
    assert abs(cases["h0-matched"][0]["u_m"][13][1]-cases["h3"][0]["u_m"][13][1]) <= 1e-5
    results={"baseline_checks":checks,"states":len(rows),"bridge":bridge,"towers":tower_table(rows),
             "pavilion":roof_table(rows),"max_force_imbalance_N":max(r["force_imbalance_N"] for r in rows)}
    (DATA/"metrics.json").write_text(json.dumps(results,indent=2,allow_nan=False)+"\n")
    print(f"Verified {len(checks)} archived or native comparisons and wrote four CSV tables.")


if __name__=="__main__":
    main()
