"""Build the analysis dataset for Track 3 (WP2): metformin initiation and body weight.

Implements protocol.md version 1 and the phenotypes in phenotypes/ (codes.csv).

    python3 dataset.py

Writes to outputs/:
    analysis_dataset.csv   one row per (exposure, population, arm, patient)
    table1.md, table1.csv  baseline table, E1 / P1 / metformin, with standardised differences
    flow.md                who was excluded and why, both arms
    missingness.md         outcome availability by arm

Stdlib only. Reads the cohort from ../labs/lab01/data/.

Design in one paragraph. Initiators enter on the day of their first-ever
prescription of the exposure drug. Non-initiators enter at the first encounter
at which they meet every eligibility criterion and have not yet had the drug.
Both arms are checked against exactly the same criteria on their own index day,
and the clock starts at that day for both, so no one gets credit for time
before their index (no immortal time). A non-initiator who starts the drug
later is censored on that day; the same person can then also appear as an
initiator, which is what the target trial would do at that later date.
"""

from __future__ import annotations

import csv
import datetime as dt
import math
import os
import statistics as st
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.normpath(os.path.join(HERE, "..", "labs", "lab01", "data"))
OUT = os.path.join(HERE, "outputs")

# ---- codes, from phenotypes/codes.csv -------------------------------------
METFORMIN = "860975"
AMOXICILLIN = "308192"           # negative control exposure
T2D, PREDIABETES = "44054006", "15777000"
HYPERTENSION_DX = {"59621000", "38341003"}
ANTIHYPERTENSIVES = {"308136", "314076"}
OBESITY_DX = "162864005"
HYPERLIPIDAEMIA_DX, SIMVASTATIN = "55822004", "312961"
PREGNANCY = "72892002"
WEIGHT, SMOKING = "29463-7", "72166-2"
NEGATIVE_CONTROL_OUTCOMES = {"nco_pharyngitis": "195662009",
                             "nco_sinusitis": "40055000",
                             "nco_otitis": "196416002"}

# ---- windows, in days relative to index ------------------------------------
BASELINE = (-365, 0)
O1_WINDOW, O1_SHORT_WINDOW, O2_WINDOW = (90, 730), (90, 365), (180, 540)
O2_TARGET = 365
FOLLOW_UP_MAX = 730
MIN_HISTORY = 365
WEIGHT_RANGE = (30.0, 250.0)     # outcome_weight.md: outside this is implausible, counted and excluded

EXPOSURES = {"metformin": METFORMIN, "amoxicillin": AMOXICILLIN}
POPULATIONS = ("P1", "P2")


def day(s):
    return dt.date.fromisoformat(s[:10])


def read(name):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        raise SystemExit("Cannot find %s\nRun this from track3/ inside the repository." % path)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# ---- load: one record per patient, everything sorted by date ---------------

class Patient:
    __slots__ = ("pid", "birth", "death", "sex", "encounters", "weights",
                 "conditions", "rx", "rx_reason", "smoking")

    def __init__(self, pid, birth, death, sex):
        self.pid, self.birth, self.death, self.sex = pid, birth, death, sex
        self.encounters = []          # dates
        self.weights = []             # (date, kg), plausible only
        self.conditions = defaultdict(list)   # code -> START dates
        self.rx = defaultdict(list)           # code -> (START, dispenses)
        self.rx_reason = defaultdict(list)    # reason code -> START dates
        self.smoking = []             # (date, value)


def load():
    pts = {}
    for r in read("patients.csv"):
        pts[r["Id"]] = Patient(r["Id"], day(r["BIRTHDATE"]),
                               day(r["DEATHDATE"]) if r["DEATHDATE"] else None, r["GENDER"])
    data_end = None
    for r in read("encounters.csv"):
        d = day(r["START"])
        pts[r["PATIENT"]].encounters.append(d)
        data_end = d if data_end is None or d > data_end else data_end
    for r in read("conditions.csv"):
        pts[r["PATIENT"]].conditions[r["CODE"]].append(day(r["START"]))
    for r in read("medications.csv"):
        p, d = pts[r["PATIENT"]], day(r["START"])
        p.rx[r["CODE"]].append((d, int(r["DISPENSES"] or 0)))
        if r["REASONCODE"]:
            p.rx_reason[r["REASONCODE"]].append(d)
    implausible = 0
    with open(os.path.join(DATA, "observations.csv"), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["CODE"] == WEIGHT:
                v = float(r["VALUE"])
                if WEIGHT_RANGE[0] <= v <= WEIGHT_RANGE[1]:
                    pts[r["PATIENT"]].weights.append((day(r["DATE"]), v))
                else:
                    implausible += 1
            elif r["CODE"] == SMOKING:
                pts[r["PATIENT"]].smoking.append((day(r["DATE"]), r["VALUE"]))
    for p in pts.values():
        p.encounters.sort()
        # two weights on the same day: use their mean (3 patient-days in the cohort)
        same_day = defaultdict(list)
        for d, v in p.weights:
            same_day[d].append(v)
        p.weights = sorted((d, st.mean(v)) for d, v in same_day.items())
        p.smoking.sort()
        for v in p.conditions.values():
            v.sort()
        for v in p.rx.values():
            v.sort()
    return pts, data_end, implausible


# ---- small helpers on one patient ------------------------------------------

def first_rx(p, code):
    return p.rx[code][0] if p.rx.get(code) else None           # (date, dispenses)


def any_on_or_before(dates, t):
    return any(d <= t for d in dates)


def in_window(d, t, w):
    return w[0] <= (d - t).days <= w[1]


def age_at(p, t):
    return int((t - p.birth).days / 365.25)


def in_population(p, t, pop):
    """P1: T2D or prediabetes on the problem list on or before t.
    P2: P1, or any prescription with reason T2D on or before t."""
    if any_on_or_before(p.conditions.get(T2D, []), t) or any_on_or_before(p.conditions.get(PREDIABETES, []), t):
        return True
    return pop == "P2" and any_on_or_before(p.rx_reason.get(T2D, []), t)


# The eligibility criteria, in the order the flow diagram reports them.
# Each takes (patient, candidate index date, population) and returns True if met.
CRITERIA = [
    ("in population (T2D or prediabetes) by index", lambda p, t, pop: in_population(p, t, pop)),
    ("age 18 or over at index", lambda p, t, pop: age_at(p, t) >= 18),
    ("365 days of record before index", lambda p, t, pop: p.encounters and (t - p.encounters[0]).days >= MIN_HISTORY),
    ("a body weight in [-365, 0]", lambda p, t, pop: any(in_window(d, t, BASELINE) for d, _ in p.weights)),
    ("no pregnancy recorded in [-365, 0]", lambda p, t, pop: not any(in_window(d, t, BASELINE) for d in p.conditions.get(PREGNANCY, []))),
    ("alive at index", lambda p, t, pop: p.death is None or p.death > t),
]


def first_failed(p, t, pop):
    for i, (_, ok) in enumerate(CRITERIA):
        if not ok(p, t, pop):
            return i
    return None


# ---- the two arms ----------------------------------------------------------

def initiators(pts, drug, pop, flow):
    """Index = START of first-ever prescription of the drug."""
    out = []
    flow["initiators: first-ever prescription of the drug"] = 0
    fails = Counter()
    for p in pts.values():
        f = first_rx(p, drug)
        if not f:
            continue
        flow["initiators: first-ever prescription of the drug"] += 1
        t = f[0]
        k = first_failed(p, t, pop)
        if k is None:
            out.append((p, t, f[1]))
        else:
            fails[k] += 1
    left = flow["initiators: first-ever prescription of the drug"]
    for i, (name, _) in enumerate(CRITERIA):
        left -= fails[i]
        flow["initiators: excluded, not %s" % name] = fails[i]
    flow["initiators: eligible"] = left
    return out


def non_initiators(pts, drug, pop, flow):
    """Index = first encounter at which every criterion holds and the drug has
    not yet been prescribed (no prescription on or before that day)."""
    out = []
    best = Counter()    # how far each never-eligible patient got through CRITERIA
    n = 0
    for p in pts.values():
        f = first_rx(p, drug)
        before = [t for t in p.encounters if f is None or t < f[0]]
        if not before:
            continue
        n += 1
        got = -1
        index = None
        for t in before:
            k = first_failed(p, t, pop)
            if k is None:
                index = t
                break
            got = max(got, k)      # furthest criterion reached at any encounter
        if index:
            out.append((p, index, None))
        else:
            best[got] += 1         # the criterion they never got past
    flow["non-initiators: patients with an encounter before any prescription of the drug"] = n
    left = n
    for i, (name, _) in enumerate(CRITERIA):
        left -= best[i]
        flow["non-initiators: excluded, never %s" % name] = best[i]
    flow["non-initiators: eligible"] = left
    return out


# ---- one row --------------------------------------------------------------

def last_before(pairs, t):
    v = [x for d, x in pairs if d <= t]
    return v[-1] if v else None


def row(p, t, dispenses, arm, drug_code, exposure, pop, data_end):
    """Everything measured for one patient at one index date."""
    f = first_rx(p, drug_code)
    # end of follow-up and why
    ends = [(t + dt.timedelta(days=FOLLOW_UP_MAX), "max follow-up"),
            (data_end, "end of data")]
    if p.death:
        ends.append((p.death, "death"))
    if arm == 0 and f:
        ends.append((f[0], "started the drug"))
    preg = [d for d in p.conditions.get(PREGNANCY, []) if 0 < (d - t).days <= FOLLOW_UP_MAX]
    if preg:
        ends.append((preg[0], "pregnancy"))
    censor, censor_reason = min(ends)
    fu_days = (censor - t).days

    def follow_up(window):
        # weights in the window and strictly before the censoring day
        return [(d, v) for d, v in p.weights if in_window(d, t, window) and d < censor]

    base = [(d, v) for d, v in p.weights if in_window(d, t, BASELINE)]
    base_last = base[-1][1]
    base_mean = st.mean(v for _, v in base)

    o1 = follow_up(O1_WINDOW)
    o1s = follow_up(O1_SHORT_WINDOW)
    o2 = follow_up(O2_WINDOW)
    o2_pick = min(o2, key=lambda x: (abs((x[0] - t).days - O2_TARGET), x[0])) if o2 else None

    enc_follow = [d for d in p.encounters if 0 < (d - t).days and d < censor]

    t2d_dx = any_on_or_before(p.conditions.get(T2D, []), t)
    t2d_rx = any_on_or_before(p.rx_reason.get(T2D, []), t)
    htn_dx = any(any_on_or_before(p.conditions.get(c, []), t) for c in HYPERTENSION_DX)
    htn_rx = any(any(d <= t for d, _ in p.rx.get(c, [])) for c in ANTIHYPERTENSIVES)
    lip_dx = any_on_or_before(p.conditions.get(HYPERLIPIDAEMIA_DX, []), t)
    lip_rx = any(d <= t for d, _ in p.rx.get(SIMVASTATIN, []))
    obese_dx = any_on_or_before(p.conditions.get(OBESITY_DX, []), t)
    smoke = last_before(p.smoking, t)
    smoke3 = {"Never smoker": "never", "Former smoker": "former",
              "Current every day smoker": "current"}.get(smoke, "missing")

    r = {
        "exposure": exposure, "population": pop, "patient_id": p.pid,
        "treated": arm, "index_date": t.isoformat(),
        # for the immortal-time demonstration only, never a covariate
        "first_encounter_date": p.encounters[0].isoformat(),
        "first_drug_date": f[0].isoformat() if f else "",
        "e2_sustained_start": "" if arm == 0 else int(dispenses >= 2),
        # covariates, all measured on or before index
        "age": age_at(p, t),
        "age_band": "18-44" if age_at(p, t) < 45 else ("45-64" if age_at(p, t) < 65 else "65+"),
        "female": int(p.sex == "F"),
        "index_year": t.year,
        "baseline_weight": round(base_last, 1),
        "baseline_weight_mean": round(base_mean, 2),
        "t2d": int(t2d_dx or (pop == "P2" and t2d_rx)),
        "t2d_dx": int(t2d_dx),
        "hypertension_h1": int(htn_dx), "hypertension_h2": int(htn_dx or htn_rx),
        "obesity_b1": int(obese_dx), "obesity_b2": int(obese_dx or base_last >= 100),
        "hyperlipidaemia_l1": int(lip_dx), "hyperlipidaemia_l2": int(lip_dx or lip_rx),
        "smoking_s1": smoke3, "smoking_s2_current": int(smoke3 == "current"),
        "smoking_missing": int(smoke3 == "missing"),
        "n_encounters_baseline": sum(1 for d in p.encounters if in_window(d, t, BASELINE)),
        # follow-up
        "censor_date": censor.isoformat(), "censor_reason": censor_reason,
        "follow_up_days": fu_days,
        "n_encounters_follow_up": len(enc_follow),
        # outcomes: O1 primary, O2 and O1 short as sensitivity
        "o1_weight_change": round(o1[0][1] - base_last, 2) if o1 else "",
        "o1_days": (o1[0][0] - t).days if o1 else "",
        "o1_short_weight_change": round(o1s[0][1] - base_last, 2) if o1s else "",
        "o2_weight_change": round(o2_pick[1] - base_mean, 2) if o2_pick else "",
        "o2_days": (o2_pick[0] - t).days if o2_pick else "",
    }
    # negative control outcomes: a recorded START in [+1, +730], before censoring.
    # prior_* says whether the patient already had it on or before index.
    for name, code in NEGATIVE_CONTROL_OUTCOMES.items():
        starts = p.conditions.get(code, [])
        r[name] = int(any(0 < (d - t).days and d < censor for d in starts))
        r["prior_" + name[4:]] = int(any_on_or_before(starts, t))
    return r


def build():
    pts, data_end, implausible = load()
    rows, flows = [], {}
    for exposure, code in EXPOSURES.items():
        for pop in POPULATIONS:
            flow = {}
            treated = initiators(pts, code, pop, flow)
            control = non_initiators(pts, code, pop, flow)
            for p, t, disp in treated:
                rows.append(row(p, t, disp, 1, code, exposure, pop, data_end))
            for p, t, _ in control:
                rows.append(row(p, t, None, 0, code, exposure, pop, data_end))
            both = {p.pid for p, _, _ in treated} & {p.pid for p, _, _ in control}
            flow["patients in both arms (non-initiator first, initiator later)"] = len(both)
            flows[(exposure, pop)] = flow
    return rows, flows, data_end, implausible, len(pts)


# ---- Table 1 ---------------------------------------------------------------

def smd_cont(a, b):
    if len(a) < 2 or len(b) < 2:
        return float("nan")
    s = math.sqrt((st.variance(a) + st.variance(b)) / 2)
    return (st.mean(a) - st.mean(b)) / s if s else 0.0


def smd_bin(a, b):
    pa, pb = st.mean(a), st.mean(b)
    s = math.sqrt((pa * (1 - pa) + pb * (1 - pb)) / 2)
    return (pa - pb) / s if s else 0.0


TABLE1 = [  # (label, column, kind)
    ("Age, years", "age", "cont"),
    ("Female", "female", "bin"),
    ("Baseline weight, kg (last in [-365, 0])", "baseline_weight", "cont"),
    ("Type 2 diabetes (vs prediabetes)", "t2d", "bin"),
    ("Hypertension, H1 diagnosis", "hypertension_h1", "bin"),
    ("Hypertension, H2 diagnosis or drug", "hypertension_h2", "bin"),
    ("Obesity, B1 diagnosis", "obesity_b1", "bin"),
    ("Obesity, B2 diagnosis or weight >= 100 kg", "obesity_b2", "bin"),
    ("Hyperlipidaemia, L1 diagnosis", "hyperlipidaemia_l1", "bin"),
    ("Hyperlipidaemia, L2 diagnosis or simvastatin", "hyperlipidaemia_l2", "bin"),
    ("Smoking: never", "smoking_s1=never", "bin"),
    ("Smoking: former", "smoking_s1=former", "bin"),
    ("Smoking: current", "smoking_s1=current", "bin"),
    ("Smoking: no record", "smoking_s1=missing", "bin"),
    ("Year of index", "index_year", "cont"),
    ("Encounters in baseline year", "n_encounters_baseline", "cont"),
]


def col(rows, c):
    if "=" in c:
        name, val = c.split("=")
        return [int(r[name] == val) for r in rows]
    return [float(r[c]) for r in rows]


def table1(rows, title):
    t = [r for r in rows if r["treated"] == 1]
    u = [r for r in rows if r["treated"] == 0]
    lines = ["### %s" % title, "",
             "| | Initiators (n=%d) | Non-initiators (n=%d) | SMD |" % (len(t), len(u)),
             "|---|---|---|---|"]
    csv_rows = []
    for label, c, kind in TABLE1:
        a, b = col(t, c), col(u, c)
        if kind == "cont":
            fa = "%.1f (%.1f)" % (st.mean(a), st.stdev(a))
            fb = "%.1f (%.1f)" % (st.mean(b), st.stdev(b))
            d = smd_cont(a, b)
        else:
            fa = "%d (%.1f%%)" % (sum(a), 100 * st.mean(a))
            fb = "%d (%.1f%%)" % (sum(b), 100 * st.mean(b))
            d = smd_bin(a, b)
        flag = " **" if abs(d) >= 0.1 else ""
        lines.append("| %s | %s | %s | %+.2f%s |" % (label, fa, fb, d, flag))
        csv_rows.append({"table": title, "variable": label, "initiators": fa,
                         "non_initiators": fb, "smd": round(d, 3)})
    lines += ["", "Continuous: mean (SD). Binary: n (%). SMD = standardised mean difference, "
              "initiators minus non-initiators; ** marks |SMD| >= 0.1 (imbalance).", ""]
    return lines, csv_rows


# ---- missingness, flow ----------------------------------------------------

def missingness(rows):
    lines = ["| Exposure | Population | Arm | n | O1 measured | O1 missing | O2 missing | "
             "no encounter in follow-up | median follow-up, days |",
             "|---|---|---|---|---|---|---|---|---|"]
    out = []
    for exposure in EXPOSURES:
        for pop in POPULATIONS:
            for arm, name in ((1, "initiators"), (0, "non-initiators")):
                g = [r for r in rows if r["exposure"] == exposure and r["population"] == pop and r["treated"] == arm]
                if not g:
                    continue
                n = len(g)
                o1 = sum(1 for r in g if r["o1_weight_change"] != "")
                o2 = sum(1 for r in g if r["o2_weight_change"] != "")
                no_enc = sum(1 for r in g if r["n_encounters_follow_up"] == 0)
                med = st.median(r["follow_up_days"] for r in g)
                lines.append("| %s | %s | %s | %d | %d | %d (%.0f%%) | %d (%.0f%%) | %d (%.0f%%) | %d |" % (
                    exposure, pop, name, n, o1, n - o1, 100 * (n - o1) / n, n - o2, 100 * (n - o2) / n,
                    no_enc, 100 * no_enc / n, med))
                out.append(g)
    return lines


def censor_table(rows):
    g = [r for r in rows if r["exposure"] == "metformin" and r["population"] == "P1"]
    lines = ["| Reason follow-up ended | Initiators | Non-initiators |", "|---|---|---|"]
    reasons = sorted({r["censor_reason"] for r in g})
    for reason in reasons:
        lines.append("| %s | %d | %d |" % (reason,
                     sum(1 for r in g if r["treated"] == 1 and r["censor_reason"] == reason),
                     sum(1 for r in g if r["treated"] == 0 and r["censor_reason"] == reason)))
    return lines


def flow_mermaid(f, n_patients):
    """The main analysis (metformin, P1) as a flowchart GitHub renders."""
    short = ["no T2D or prediabetes by index", "under 18 at index", "under 365 days of record",
             "no baseline weight", "pregnancy in baseline year", "dead before index"]

    def ex(prefix):
        counts = [v for k, v in f.items() if k.startswith(prefix + ": excluded")]
        return "<br/>".join("%s: %d" % (s, v) for s, v in zip(short, counts) if v)
    n_t = f["initiators: first-ever prescription of the drug"]
    n_u = f["non-initiators: patients with an encounter before any prescription of the drug"]
    return [
        "```mermaid",
        "flowchart TD",
        '  A["Lab 1 cohort<br/>{:,} patients"] --> T["First-ever metformin prescription<br/>n = %d"]'.format(n_patients) % n_t,
        '  A --> U["Encounter before any metformin<br/>n = %d"]' % n_u,
        '  T --> TX["Excluded at the first prescription<br/>%s"]' % ex("initiators"),
        '  U --> UX["Never eligible at any encounter<br/>%s"]' % ex("non-initiators"),
        '  T --> TE["<b>Initiators</b><br/>n = %d"]' % f["initiators: eligible"],
        '  U --> UE["<b>Non-initiators</b><br/>n = %d"]' % f["non-initiators: eligible"],
        '  TE -.- B["In both arms at different dates: %d"]' % f["patients in both arms (non-initiator first, initiator later)"],
        '  UE -.- B',
        "```",
        "",
    ]


def flow_md(flows, n_patients):
    lines = ["# Flow: who was excluded and why", "",
             "## Main analysis: metformin, population P1", ""]
    lines += flow_mermaid(flows[("metformin", "P1")], n_patients)
    lines += ["## Every analysis, step by step", "",
             "Generated by `dataset.py`. Exclusion criteria are applied in this order, and each",
             "patient is counted once, under the first criterion they fail.", "",
             "For initiators the criteria are checked on the day of the first prescription.",
             "For non-initiators they are checked at every encounter before any prescription of",
             "the drug; the index is the first encounter where all hold. A patient never eligible is",
             "counted under the first criterion they never got past.", ""]
    for (exposure, pop), f in flows.items():
        lines += ["## %s, population %s" % (exposure, pop), ""]
        for k, v in f.items():
            bold = "**" if k.endswith("eligible") else ""
            indent = "  - " if "excluded" in k else "- "
            lines.append("%s%s%s: %d%s" % (indent, bold, k, v, bold))
        lines.append("")
    return lines


def main():
    rows, flows, data_end, implausible, n_patients = build()
    os.makedirs(OUT, exist_ok=True)

    with open(os.path.join(OUT, "analysis_dataset.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    main_rows = [r for r in rows if r["exposure"] == "metformin" and r["population"] == "P1"]
    l1, c1 = table1(main_rows, "All eligible (metformin, E1, P1)")
    cc = [r for r in main_rows if r["o1_weight_change"] != ""]
    l2, c2 = table1(cc, "Complete cases for O1 (metformin, E1, P1)")
    with open(os.path.join(OUT, "table1.md"), "w", encoding="utf-8") as fh:
        fh.write("# Table 1: baseline characteristics\n\nGenerated by `dataset.py`. "
                 "Everything here is measured on or before the index date.\n\n")
        fh.write("\n".join(l1 + l2))
        fh.write("\nThe second table is the population the complete-case analysis actually uses. "
                 "Comparing it with the first shows who is lost by requiring a follow-up weight.\n")
    with open(os.path.join(OUT, "table1.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(c1[0].keys()))
        w.writeheader()
        w.writerows(c1 + c2)

    with open(os.path.join(OUT, "flow.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(flow_md(flows, n_patients)))

    with open(os.path.join(OUT, "missingness.md"), "w", encoding="utf-8") as fh:
        fh.write("# Outcome missingness by arm\n\nGenerated by `dataset.py`.\n\n")
        fh.write("A weight is only recorded when a patient is seen, so a missing outcome mostly means "
                 "no encounter in the window before follow-up ended.\n\n")
        fh.write("\n".join(missingness(rows)))
        fh.write("\n\n## Why follow-up ended (metformin, P1)\n\n")
        fh.write("\n".join(censor_table(rows)))
        fh.write("\n\nImplausible weights (outside %g-%g kg) excluded from the whole cohort: %d.\n"
                 % (WEIGHT_RANGE[0], WEIGHT_RANGE[1], implausible))
        fh.write("End of data (last encounter in the cohort): %s.\n" % data_end)

    print("wrote %d rows to outputs/analysis_dataset.csv" % len(rows))
    for (exposure, pop), f in flows.items():
        print("  %-11s %s  initiators %4d  non-initiators %4d  in both arms %3d" % (
            exposure, pop, f["initiators: eligible"], f["non-initiators: eligible"],
            f["patients in both arms (non-initiator first, initiator later)"]))
    print("wrote outputs/table1.md, table1.csv, flow.md, missingness.md")


if __name__ == "__main__":
    main()
