"""WP3 analysis for Track 3: metformin initiation and body weight.

Implements the analysis plan in protocol.md version 1.

    python3 analysis.py

Reads outputs/analysis_dataset.csv (built by dataset.py), writes
outputs/results.csv and outputs/immortal_time.csv. Stdlib only.

Model choice
  PRIMARY adjusted model = the 10 covariates in the protocol's Assignment row
  (smoking as dummies, reference "never"), phenotype versions H1/B1/L1/S1.
  The 5-covariate model (COVARIATES_5) was chosen after Table 1 and was NOT
  pre-specified. It is reported as ADDITIONAL, never as the primary result, and
  needs an amendment entry.

Other notes
  - Intervals are percentile bootstrap intervals that resample PATIENTS, not
    rows (31 patients appear in both arms).
  - Only covariates measured on or before the index date are used.
    follow_up_days, censor_*, n_encounters_follow_up and o*_days are post-index.
"""

from __future__ import annotations

import csv
import os
import random
import statistics as st
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "outputs", "analysis_dataset.csv")
OUT = os.path.join(HERE, "outputs", "results.csv")
OUT_IMMORTAL = os.path.join(HERE, "outputs", "immortal_time.csv")

# Pre-specified (protocol v1, Assignment row): 10 covariates, 12 model columns.
COVARIATES = ["age", "female", "baseline_weight", "obesity_b1", "hypertension_h1",
              "hyperlipidaemia_l1", "t2d", "index_year", "n_encounters_baseline",
              "smoking_former", "smoking_current", "smoking_missing"]
# NOT pre-specified: chosen after Table 1. Additional model only.
COVARIATES_5 = ["age", "female", "baseline_weight", "t2d", "n_encounters_baseline"]

N_BOOT = 2000
SEED = 489
NCOS = ["nco_pharyngitis", "nco_sinusitis", "nco_otitis"]


# ---- estimators ------------------------------------------------------------

def is_treated(r):
    return str(r["treated"]) == "1"


def naive(rows, outcome):
    t = [float(r[outcome]) for r in rows if is_treated(r)]
    u = [float(r[outcome]) for r in rows if not is_treated(r)]
    return st.mean(t) - st.mean(u)


def solve(A, b):
    """Gaussian elimination with partial pivoting."""
    n = len(A)
    scale = max(abs(A[i][i]) for i in range(n)) or 1.0
    M = [A[i][:] + [b[i]] for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        if abs(M[p][i]) < 1e-9 * scale:
            raise ValueError("singular")
        M[i], M[p] = M[p], M[i]
        for r in range(i + 1, n):
            f = M[r][i] / M[i][i]
            for c in range(i, n + 1):
                M[r][c] -= f * M[i][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][c] * x[c] for c in range(i + 1, n))) / M[i][i]
    return x


def adjusted(rows, outcome, covs=None):
    """Treatment coefficient from OLS of the outcome on treatment + covariates.
    Covariates are standardised (the treatment coefficient is unchanged by this);
    a covariate that is constant in the sample is dropped."""
    covs = COVARIATES if covs is None else covs
    treated = [1.0 if is_treated(r) else 0.0 for r in rows]
    if sum(treated) == 0 or sum(treated) == len(rows):
        raise ValueError("one arm missing")
    cols = []
    for c in covs:
        v = [float(r[c]) for r in rows]
        m, s = st.mean(v), st.pstdev(v)
        if s > 1e-12:
            cols.append([(x - m) / s for x in v])
    X = [[1.0, treated[i]] + [col[i] for col in cols] for i in range(len(rows))]
    k = len(X[0])
    if len(rows) <= k:
        raise ValueError("more parameters than rows")
    y = [float(r[outcome]) for r in rows]
    xtx = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    xty = [sum(x[i] * v for x, v in zip(X, y)) for i in range(k)]
    return solve(xtx, xty)[1]


def wband(r):
    w = float(r["baseline_weight"])
    return "<70" if w < 70 else ("70-89" if w < 90 else "90+")


def stratified(rows, outcome):
    """Difference within age band x baseline-weight band cells, pooled with
    weights = treated in the cell. Cells lacking either arm are skipped."""
    cells = defaultdict(list)
    for r in rows:
        cells[(r["age_band"], wband(r))].append(r)
    num = den = 0.0
    for g in cells.values():
        t = [float(r[outcome]) for r in g if is_treated(r)]
        u = [float(r[outcome]) for r in g if not is_treated(r)]
        if t and u:
            num += len(t) * (st.mean(t) - st.mean(u))
            den += len(t)
    if den == 0:
        raise ValueError("no usable stratum")
    return num / den


def bootstrap_ci(rows, estimator, n_boot=N_BOOT, seed=SEED):
    """Percentile 95% interval, resampling patients (all of a patient's rows move together)."""
    by = defaultdict(list)
    for r in rows:
        by[r["patient_id"]].append(r)
    ids = list(by)
    rng = random.Random(seed)
    draws = []
    for _ in range(n_boot):
        sample = [r for pid in (rng.choice(ids) for _ in ids) for r in by[pid]]
        try:
            draws.append(estimator(sample))
        except (ValueError, ZeroDivisionError, st.StatisticsError):
            pass
    if len(draws) < 0.9 * n_boot:
        return None, None
    draws.sort()
    return draws[int(0.025 * len(draws))], draws[int(0.975 * len(draws)) - 1]


# ---- one analysis, one row of the results table ---------------------------

def run(label, rows, outcome, covs=None):
    rows = [r for r in rows if r[outcome] != ""]
    res = {"analysis": label, "n_treated": sum(1 for r in rows if is_treated(r)),
           "n_comparator": sum(1 for r in rows if not is_treated(r))}
    for name, est in (("naive", lambda s: naive(s, outcome)),
                      ("adjusted", lambda s: adjusted(s, outcome, covs))):
        try:
            point = est(rows)
            lo, hi = bootstrap_ci(rows, est)
        except (ValueError, ZeroDivisionError, st.StatisticsError):
            point = lo = hi = None
        res[name], res[name + "_lo"], res[name + "_hi"] = point, lo, hi
    return res


def block(rows, exposure, population):
    return [r for r in rows if r["exposure"] == exposure and r["population"] == population]


def only_e2(rows):
    """E2: initiators with a sustained start (>= 2 dispenses, which is
    information from AFTER index, so biased by design); all comparators kept."""
    return [r for r in rows if r["treated"] == "0" or r["e2_sustained_start"] == "1"]


def inject(rows, delta):
    """Positive control: subtract delta kg from the initiators' O1 outcome."""
    out = []
    for r in rows:
        r2 = dict(r)
        if r2["treated"] == "1" and r2["o1_weight_change"] != "":
            r2["o1_weight_change"] = float(r2["o1_weight_change"]) - delta
        out.append(r2)
    return out


# ---- immortal time demonstration (mortality, as in lectures/week09/study.py) -

def immortal_time():
    """Rate of death in metformin users vs non-users, whole cohort, clock from
    each patient's first encounter. NAIVE: ever-treated patients count as exposed
    from first encounter. CORRECT: the time before the first prescription is
    unexposed time (and a death in it is an unexposed death)."""
    try:
        from dataset import load, METFORMIN
    except ImportError:
        return None
    pts, data_end, _ = load()
    n_d, n_py = {"exp": 0, "unexp": 0}, {"exp": 0.0, "unexp": 0.0}
    c_d, c_py = {"exp": 0, "unexp": 0}, {"exp": 0.0, "unexp": 0.0}
    immortal_py = 0.0
    for p in pts.values():
        if not p.encounters:
            continue
        start = p.encounters[0]
        end = p.death or data_end
        if end <= start:
            continue
        died = p.death is not None
        rx = p.rx.get(METFORMIN)
        rxd = rx[0][0] if rx else None
        if rxd is not None and rxd < end:
            t0 = max(start, rxd)
            n_py["exp"] += (end - start).days / 365.25
            n_d["exp"] += int(died)
            pre = (t0 - start).days / 365.25
            immortal_py += pre
            c_py["unexp"] += pre
            c_py["exp"] += (end - t0).days / 365.25
            if died:
                c_d["unexp" if p.death < t0 else "exp"] += 1
        else:
            for py, d in ((n_py, n_d), (c_py, c_d)):
                py["unexp"] += (end - start).days / 365.25
                d["unexp"] += int(died)
    out = []
    for label, d, py in (("naive (ever treated, clock from first encounter)", n_d, n_py),
                         ("correct (time before first prescription is unexposed)", c_d, c_py)):
        rate_e = 1000.0 * d["exp"] / py["exp"] if py["exp"] else None
        rate_u = 1000.0 * d["unexp"] / py["unexp"] if py["unexp"] else None
        out.append({"version": label, "deaths_exposed": d["exp"], "py_exposed": round(py["exp"], 1),
                    "deaths_unexposed": d["unexp"], "py_unexposed": round(py["unexp"], 1),
                    "rate_ratio": round(rate_e / rate_u, 2) if rate_e is not None and rate_u else None})
    return out, immortal_py


def fmt(v):
    return "   n/a" if v is None else "%+7.2f" % v


def main():
    with open(DATA, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:                      # smoking dummies, reference = never
        r["smoking_former"] = "1" if r["smoking_s1"] == "former" else "0"
        r["smoking_current"] = "1" if r["smoking_s1"] == "current" else "0"
    met_p1 = block(rows, "metformin", "P1")
    met_p2 = block(rows, "metformin", "P2")
    amox_p1 = block(rows, "amoxicillin", "P1")
    O1 = "o1_weight_change"

    results = []
    # Primary and additional
    results.append(run("MAIN metformin E1 P1 O1 [protocol covariates]", met_p1, O1))
    results.append(run("ADDITIONAL main, 5 covariates (NOT pre-specified)", met_p1, O1, COVARIATES_5))
    main_adj = results[0]["adjusted"]

    # Simpler adjustment: age band x baseline weight band
    sub = [r for r in met_p1 if r[O1] != ""]
    try:
        s = stratified(sub, O1)
        lo, hi = bootstrap_ci(sub, lambda x: stratified(x, O1))
    except (ValueError, ZeroDivisionError, st.StatisticsError):
        s = lo = hi = None
    results.append({"analysis": "stratified by age band x weight band (E1 P1 O1)",
                    "n_treated": sum(1 for r in sub if is_treated(r)),
                    "n_comparator": sum(1 for r in sub if not is_treated(r)),
                    "adjusted": s, "adjusted_lo": lo, "adjusted_hi": hi})

    # Sensitivity grid: E x O x P (the main cell is the MAIN row), then the short window
    for exp_name, keep in (("E1", lambda x: x), ("E2", only_e2)):
        for pop_name, data in (("P1", met_p1), ("P2", met_p2)):
            for out_name, col in (("O1", O1), ("O2", "o2_weight_change")):
                if (exp_name, pop_name, out_name) == ("E1", "P1", "O1"):
                    continue
                tag = " (post-index dispenses, biased by design)" if exp_name == "E2" else ""
                results.append(run("sens %s %s %s%s" % (exp_name, pop_name, out_name, tag),
                                   keep(data), col))
            results.append(run("sens %s %s O1-short" % (exp_name, pop_name),
                               keep(data), "o1_short_weight_change"))
    results.append(run("sens T2D only (E1 P1 O1)", [r for r in met_p1 if r["t2d"] == "1"], O1))

    # Negative control outcomes (binary; linear probability model)
    for nco in NCOS:
        res = run("NCO %s (risk difference)" % nco, met_p1, nco)
        res["events_treated"] = sum(1 for r in met_p1 if is_treated(r) and r[nco] == "1")
        res["events_comparator"] = sum(1 for r in met_p1 if not is_treated(r) and r[nco] == "1")
        results.append(res)

    # Negative control exposure
    results.append(run("NCE amoxicillin P1 O1", amox_p1, O1))
    nce_adj = results[-1]["adjusted"]

    # Positive control: injected effect, metformin main dataset as in the protocol and
    # amendment 1; the amoxicillin version is kept as an extra. The shift is exact by
    # construction; what matters is whether the interval still includes 0 at -5 kg.
    for delta in (2, 5):
        for name, data, base in (("metformin P1", met_p1, main_adj),
                                 ("amoxicillin P1 (extra)", amox_p1, nce_adj)):
            exp = "" if base is None else " (expect adjusted %.1f)" % (base - delta)
            results.append(run("PC inject -%d kg into %s O1%s" % (delta, name, exp),
                               inject(data, delta), O1))

    fields = ["analysis", "n_treated", "n_comparator", "naive", "naive_lo", "naive_hi",
              "adjusted", "adjusted_lo", "adjusted_hi", "events_treated", "events_comparator"]
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in results:
            w.writerow({k: ("" if r.get(k) is None else (round(r[k], 3) if isinstance(r.get(k), float) else r.get(k, "")))
                        for k in fields})

    print("primary covariates (%d columns): %s" % (len(COVARIATES), ", ".join(COVARIATES)))
    print("bootstrap: %d patient-level resamples, seed %d" % (N_BOOT, SEED))
    print("%-66s %4s %4s  %-7s (%-7s, %-7s)  %-7s (%-7s, %-7s)" %
          ("analysis", "n_tx", "n_un", "naive", "lo", "hi", "adj", "lo", "hi"))
    for r in results:
        print("%-66s %4d %4d  %s (%s, %s)  %s (%s, %s)" % (
            r["analysis"][:66], r["n_treated"], r["n_comparator"],
            fmt(r.get("naive")), fmt(r.get("naive_lo")), fmt(r.get("naive_hi")),
            fmt(r.get("adjusted")), fmt(r.get("adjusted_lo")), fmt(r.get("adjusted_hi"))))
    print("wrote %s" % OUT)

    imm = immortal_time()
    if imm is None:
        print("immortal-time demo skipped: dataset.py not importable from here")
    else:
        rows_imm, immortal_py = imm
        with open(OUT_IMMORTAL, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows_imm[0].keys()))
            w.writeheader()
            w.writerows(rows_imm)
        print("\nIMMORTAL TIME (mortality, whole cohort; %.0f person-years of pre-prescription time)" % immortal_py)
        for r in rows_imm:
            print("  %-56s deaths %3d / %7.1f py vs %3d / %7.1f py   rate ratio %s" % (
                r["version"], r["deaths_exposed"], r["py_exposed"],
                r["deaths_unexposed"], r["py_unexposed"], r["rate_ratio"]))
        print("wrote %s" % OUT_IMMORTAL)


if __name__ == "__main__":
    main()