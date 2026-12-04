"""WP3 analysis for Track 3: metformin initiation and body weight.

Implements the analysis plan in protocol.md version 1.

    python3 analysis.py

Reads outputs/analysis_dataset.csv (built by dataset.py) and writes
outputs/results.csv. Stdlib only.

Three things to know before running:
  1. COVARIATES below is PROVISIONAL. With 11 treated patients in the
     complete-case analysis the protocol's full list is too long. Fix the final
     list, and have it recorded in amendments.md, BEFORE running this.
  2. Confidence intervals are percentile bootstrap intervals that resample
     PATIENTS, not rows, because 31 patients appear in both arms.
  3. Only covariates measured on or before the index date go in COVARIATES.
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

COVARIATES = ["age", "female", "baseline_weight", "t2d", "n_encounters_baseline"]
N_BOOT = 2000
SEED = 489
NCOS = ["nco_pharyngitis", "nco_sinusitis", "nco_otitis"]


# ---- estimators ------------------------------------------------------------

def is_treated(r):
    return str(r["treated"]) == "1"


def naive(rows, outcome):
    """Initiators minus non-initiators, mean of the outcome."""
    t = [float(r[outcome]) for r in rows if is_treated(r)]
    u = [float(r[outcome]) for r in rows if not is_treated(r)]
    return st.mean(t) - st.mean(u)


def solve(A, b):
    """Gaussian elimination with partial pivoting."""
    n = len(A)
    M = [A[i][:] + [b[i]] for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        if abs(M[p][i]) < 1e-10:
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
    """Treatment coefficient from linear regression of the outcome on treatment
    plus the baseline covariates (ordinary least squares, normal equations)."""
    covs = COVARIATES if covs is None else covs
    if not any(is_treated(r) for r in rows) or all(is_treated(r) for r in rows):
        raise ValueError("one arm missing")
    X = [[1.0, 1.0 if is_treated(r) else 0.0] + [float(r[c]) for c in covs] for r in rows]
    y = [float(r[outcome]) for r in rows]
    k = len(X[0])
    xtx = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    xty = [sum(x[i] * v for x, v in zip(X, y)) for i in range(k)]
    return solve(xtx, xty)[1]


def stratified(rows, outcome):
    """Difference within age bands, pooled with weights = treated in the band.
    Bands lacking either arm are skipped."""
    num = den = 0.0
    for band in {r["age_band"] for r in rows}:
        g = [r for r in rows if r["age_band"] == band]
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


def inject(rows, delta):
    """Positive control: subtract delta kg from the initiators' O1 outcome."""
    out = []
    for r in rows:
        r2 = dict(r)
        if r2["treated"] == "1" and r2["o1_weight_change"] != "":
            r2["o1_weight_change"] = float(r2["o1_weight_change"]) - delta
        out.append(r2)
    return out


def fmt(v):
    return "   n/a" if v is None else "%+7.2f" % v


def main():
    with open(DATA, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    met_p1 = block(rows, "metformin", "P1")
    met_p2 = block(rows, "metformin", "P2")
    amox_p1 = block(rows, "amoxicillin", "P1")

    results = []
    # Main analysis
    results.append(run("MAIN metformin E1 P1 O1", met_p1, "o1_weight_change"))
    # Simpler adjustment, for comparison
    sub = [r for r in met_p1 if r["o1_weight_change"] != ""]
    try:
        s = stratified(sub, "o1_weight_change")
        lo, hi = bootstrap_ci(sub, lambda x: stratified(x, "o1_weight_change"))
    except (ValueError, ZeroDivisionError, st.StatisticsError):
        s = lo = hi = None
    results.append({"analysis": "stratified by age band (metformin E1 P1 O1)",
                    "n_treated": sum(1 for r in sub if is_treated(r)),
                    "n_comparator": sum(1 for r in sub if not is_treated(r)),
                    "adjusted": s, "adjusted_lo": lo, "adjusted_hi": hi})

    # Sensitivity
    results.append(run("sens E2 (sustained start; uses post-index dispenses)",
                       [r for r in met_p1 if r["treated"] == "0" or r["e2_sustained_start"] == "1"],
                       "o1_weight_change"))
    results.append(run("sens P2 population", met_p2, "o1_weight_change"))
    results.append(run("sens O2 outcome", met_p1, "o2_weight_change"))
    results.append(run("sens O1-short outcome", met_p1, "o1_short_weight_change"))

    # Negative control outcomes (binary, same population and adjustment; linear probability model)
    for nco in NCOS:
        res = run("NCO %s (risk difference)" % nco, met_p1, nco)
        res["events_treated"] = sum(1 for r in met_p1 if is_treated(r) and r[nco] == "1")
        res["events_comparator"] = sum(1 for r in met_p1 if not is_treated(r) and r[nco] == "1")
        results.append(res)

    # Negative control exposure: amoxicillin, same outcome
    results.append(run("NCE amoxicillin P1 O1", amox_p1, "o1_weight_change"))

    # Positive control: injected effect into the negative control exposure dataset
    for delta in (2, 5):
        results.append(run("PC inject -%d kg into amoxicillin P1 O1 (truth = -%d)" % (delta, delta),
                           inject(amox_p1, delta), "o1_weight_change"))

    # TODO: immortal-time demonstration ("ever treated", clock from first encounter).
    # Needs the first-encounter date per patient (dataset.load()) and a decision with
    # Nikiforos on which outcome the naive version compares.

    fields = ["analysis", "n_treated", "n_comparator", "naive", "naive_lo", "naive_hi",
              "adjusted", "adjusted_lo", "adjusted_hi", "events_treated", "events_comparator"]
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in results:
            w.writerow({k: ("" if r.get(k) is None else (round(r[k], 3) if isinstance(r.get(k), float) else r.get(k, "")))
                        for k in fields})

    print("covariates: %s   bootstrap: %d patient-level resamples" % (", ".join(COVARIATES), N_BOOT))
    print("%-62s %4s %4s  %-7s (%-7s, %-7s)  %-7s (%-7s, %-7s)" %
          ("analysis", "n_tx", "n_un", "naive", "lo", "hi", "adj", "lo", "hi"))
    for r in results:
        print("%-62s %4d %4d  %s (%s, %s)  %s (%s, %s)" % (
            r["analysis"][:62], r["n_treated"], r["n_comparator"],
            fmt(r.get("naive")), fmt(r.get("naive_lo")), fmt(r.get("naive_hi")),
            fmt(r.get("adjusted")), fmt(r.get("adjusted_lo")), fmt(r.get("adjusted_hi"))))
    print("wrote %s" % OUT)


if __name__ == "__main__":
    main()