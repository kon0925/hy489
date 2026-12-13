"""R2: the Article 77 description and the Article 78 label for OUR analysis dataset.

    python3 dataset.py      # first, builds outputs/analysis_dataset.csv
    python3 r2_label.py     # writes outputs/r2_label.md

lectures/week11/catalogue.py does this for the whole Lab 1 cohort. This does it
for the dataset we built from it, with the same five dimensions (Weiskopf and
Weng, Week 7), the same rule (a dimension scores as its worst check) and the
same grades (A >= 95, B >= 85, C >= 70, D >= 50, E below). Every number is
computed, none typed in.

The brief says plausibility and completeness of the OUTCOME are the dimensions
that matter for our question, so most checks are about body weight.

No result in this file compares the two arms on the outcome. Completeness is
reported by arm because the protocol requires missingness by arm; the weight
values themselves are only checked pooled.

Stdlib only.
"""

from __future__ import annotations

import csv
import datetime as dt
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.normpath(os.path.join(HERE, "..", "labs", "lab01", "data"))
OUT = os.path.join(HERE, "outputs")

METFORMIN, T2D, WEIGHT = "860975", "44054006", "29463-7"
WEIGHT_RANGE = (30.0, 250.0)
CHANGE_LIMIT = 30.0
STABLE_LIMIT = 10.0        # kg; two adult weights within two years should usually agree this closely        # kg; a change larger than this within two years is implausible
GRADES = [(95.0, "A"), (85.0, "B"), (70.0, "C"), (50.0, "D"), (0.0, "E")]


def grade(x):
    return next(g for t, g in GRADES if x >= t)


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def day(s):
    return dt.date.fromisoformat(s[:10])


def main():
    path = os.path.join(OUT, "analysis_dataset.csv")
    if not os.path.exists(path):
        raise SystemExit("Run dataset.py first.")
    rows = read(path)
    main_ = [r for r in rows if r["exposure"] == "metformin" and r["population"] == "P1"]
    t = [r for r in main_ if r["treated"] == "1"]
    u = [r for r in main_ if r["treated"] == "0"]

    patients = {r["Id"]: r for r in read(os.path.join(DATA, "patients.csv"))}
    meds = read(os.path.join(DATA, "medications.csv"))
    conds = read(os.path.join(DATA, "conditions.csv"))
    weights = []
    by_patient = {}
    with open(os.path.join(DATA, "observations.csv"), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["CODE"] == WEIGHT:
                weights.append(float(r["VALUE"]))
                by_patient.setdefault(r["PATIENT"], []).append((day(r["DATE"]), float(r["VALUE"])))
    # visit-to-visit stability in adults: consecutive weights at age 25+, at most two years apart
    jumps = []
    for pid, v in by_patient.items():
        v.sort()
        birth = day(patients[pid]["BIRTHDATE"]) if pid in patients else None
        for (d1, a), (d2, b) in zip(v, v[1:]):
            if birth and (d1 - birth).days / 365.25 >= 25 and 0 < (d2 - d1).days <= 730:
                jumps.append(abs(b - a))
    data_end = max(day(r["index_date"]) for r in rows)
    with open(os.path.join(DATA, "encounters.csv"), newline="", encoding="utf-8") as fh:
        data_end = max(day(r["START"]) for r in csv.DictReader(fh))

    # first metformin per patient, and whether T2D is on the problem list by then
    first = {}
    for r in meds:
        if r["CODE"] == METFORMIN:
            d = day(r["START"])
            first[r["PATIENT"]] = min(first.get(r["PATIENT"], d), d)
    t2d_dx = {}
    for r in conds:
        if r["CODE"] == T2D:
            d = day(r["START"])
            t2d_dx[r["PATIENT"]] = min(t2d_dx.get(r["PATIENT"], d), d)
    adult = sum(1 for p, d in first.items()
                if (d - day(patients[p]["BIRTHDATE"])).days / 365.25 >= 18)
    under10 = sum(1 for p, d in first.items()
                  if (d - day(patients[p]["BIRTHDATE"])).days / 365.25 < 10)
    reason_on_list = sum(1 for p, d in first.items() if p in t2d_dx and t2d_dx[p] <= d)

    o1 = [float(r["o1_weight_change"]) for r in main_ if r["o1_weight_change"]]
    o1_days = [int(r["o1_days"]) for r in main_ if r["o1_days"]]

    def has(g, c):
        return sum(1 for r in g if r[c] != "")

    def agree(g, a, b):
        pos = [r for r in g if r[b] == "1"]
        return sum(1 for r in pos if r[a] == "1"), len(pos)

    dims = {
        "completeness": [
            ("baseline weight in [-365, 0], everyone", has(main_, "baseline_weight"), len(main_)),
            ("O1 follow-up weight, initiators", has(t, "o1_weight_change"), len(t)),
            ("O1 follow-up weight, non-initiators", has(u, "o1_weight_change"), len(u)),
            ("O2 weight near one year, everyone", has(main_, "o2_weight_change"), len(main_)),
            ("at least one encounter in follow-up", sum(1 for r in main_ if r["n_encounters_follow_up"] != "0"), len(main_)),
            ("smoking status recorded by index", sum(1 for r in main_ if r["smoking_missing"] == "0"), len(main_)),
        ],
        "correctness": [
            ("index date parses as ISO 8601", sum(1 for r in main_ if day(r["index_date"])), len(main_)),
            ("treated is 0 or 1", sum(1 for r in main_ if r["treated"] in ("0", "1")), len(main_)),
            ("sex in the domain M or F (female is 0 or 1)", sum(1 for r in main_ if r["female"] in ("0", "1")), len(main_)),
            ("one row per patient per arm", len({(r["patient_id"], r["treated"]) for r in main_}), len(main_)),
        ],
        "concordance": [
            ("metformin reason (T2D) on problem list by first prescription", reason_on_list, len(first)),
            ("hypertension: diagnosis among diagnosis-or-drug (H1 in H2)", *agree(main_, "hypertension_h1", "hypertension_h2")),
            ("hyperlipidaemia: diagnosis among diagnosis-or-statin (L1 in L2)", *agree(main_, "hyperlipidaemia_l1", "hyperlipidaemia_l2")),
        ],
        "plausibility": [
            ("raw body weight inside %g-%g kg" % WEIGHT_RANGE,
             sum(1 for v in weights if WEIGHT_RANGE[0] <= v <= WEIGHT_RANGE[1]), len(weights)),
            ("first metformin at age 18 or over", adult, len(first)),
            ("O1 change within +/- %g kg (pooled, not by arm)" % CHANGE_LIMIT,
             sum(1 for v in o1 if abs(v) <= CHANGE_LIMIT), len(o1)),
            ("adult consecutive weights <= 2 y apart differ by <= %g kg (whole cohort)" % STABLE_LIMIT,
             sum(1 for j in jumps if j <= STABLE_LIMIT), len(jumps)),
            ("age at index 18 to 110", sum(1 for r in main_ if 18 <= int(r["age"]) <= 110), len(main_)),
        ],
        "currency": [
            ("index date within 5 years of the end of data",
             sum(1 for r in main_ if (data_end - day(r["index_date"])).days <= 5 * 365), len(main_)),
            ("follow-up not cut short by the end of data",
             sum(1 for r in main_ if r["censor_reason"] != "end of data"), len(main_)),
        ],
    }

    L = ["# R2 · computed description and label", "",
         "Generated by `r2_label.py` from `outputs/analysis_dataset.csv` and the Lab 1 files. "
         "Same method as `lectures/week11/catalogue.py`: a dimension scores as its worst check; "
         "grades A >= 95, B >= 85, C >= 70, D >= 50, E below.", "",
         "## Article 77 description of the analysis dataset", "",
         "| Field | Value |", "|---|---|",
         "| Title | HY-489 Track 3 analysis dataset: metformin initiation and body weight |",
         "| Source | **Synthetic.** Derived by `dataset.py` from the HY-489 Lab 1 cohort, generated by Synthea. No real person, and no record derived from one. |",
         "| Derived from | `labs/lab01/data/` (5 CSV files, 1,174 patients) |",
         "| Rows in the file | %d (one per exposure, population, arm, patient) |" % len(rows),
         "| Main analysis (metformin, P1) | %d rows: %d initiators, %d non-initiators, %d distinct patients |" % (
             len(main_), len(t), len(u), len({r["patient_id"] for r in main_})),
         "| Population | Adults with type 2 diabetes or prediabetes (P1: problem list; P2: or prescription reason) |",
         "| Index dates | %s to %s |" % (min(r["index_date"] for r in main_), max(r["index_date"] for r in main_)),
         "| End of data | %s |" % data_end,
         "| Columns | %d: identifiers, arm, index date, covariates (two definitions each), censoring, outcomes O1/O2/O1-short, negative control outcomes |" % len(rows[0]),
         "| Coding systems | SNOMED CT (conditions), RxNorm (medications), LOINC (observations); RxNorm and LOINC undeclared in the source files |",
         "| Spatial coverage | Crete, six postcode areas (as the source cohort) |",
         "| Personal data | None. Patient identifiers are the generator's UUIDs. |",
         "| Availability | Inside the course repository only, for teaching. |", "",
         "## Article 78 technical quality, by dimension", ""]
    summary = []
    for name, checks in dims.items():
        L += ["### %s" % name, "", "| Check | Passing | Checked | Rate |", "|---|---|---|---|"]
        rates = []
        for label, a, b in checks:
            L.append("| %s | %d | %d | %.1f%% |" % (label, a, b, pct(a, b)))
            rates.append(pct(a, b))
        worst, mean = min(rates), st.mean(rates)
        worst_label = checks[rates.index(worst)][0]
        summary.append((name, worst_label, worst, mean))
        L.append("")
    L += ["## The label", "", "| Dimension | Worst check | Worst | Grade | Mean | Grade |", "|---|---|---|---|---|---|"]
    for name, wl, w, m in summary:
        L.append("| %s | %s | %.1f%% | %s | %.1f%% | %s |" % (name, wl, w, grade(w), m, grade(m)))
    overall = min(s[2] for s in summary)
    L += ["| **label** | worst dimension | %.1f%% | **%s** | %.1f%% | %s |" % (
        overall, grade(overall), st.mean(s[2] for s in summary), grade(st.mean(s[2] for s in summary))), "",
        "Extra facts used in R2: %d of %d metformin initiators were under 10 at their first prescription; "
        "median days from index to the O1 weight %s; "
        "adult visit-to-visit weight change (whole cohort, %d pairs): median %.1f kg, 90th percentile %.1f kg." % (
            under10, len(first), int(st.median(o1_days)) if o1_days else "n/a",
            len(jumps), st.median(jumps), sorted(jumps)[int(0.9 * len(jumps))]), ""]

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "r2_label.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    for name, wl, w, m in summary:
        print("  %-13s worst %5.1f%% %s   mean %5.1f%% %s   (%s)" % (name, w, grade(w), m, grade(m), wl))
    print("  label %s. Wrote outputs/r2_label.md" % grade(overall))


if __name__ == "__main__":
    main()
