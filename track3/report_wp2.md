# Report section draft · WP2, the analysis dataset

Owner: Myron. To be pasted into `REPORT.md` under Methods and Results when the template arrives. Every number comes from `outputs/` and is reproduced by `python3 dataset.py`.

## Methods: study population and comparator

We emulated the target trial in `protocol.md` with a **new-user design**. **Initiators** enter on the day of their first-ever metformin prescription. **Non-initiators** need an index date too, so they enter at the **first encounter at which they meet every eligibility criterion** and have not yet been prescribed metformin. Both arms are checked against the same criteria on their own index day: age 18 or over, at least 365 days of record, type 2 diabetes or prediabetes on the problem list (P1), a body weight in the baseline year, no pregnancy in the baseline year, and alive.

**Immortal time.** The clock starts at each patient's own index date in both arms, and a non-initiator who starts metformin later is censored that day. Neither arm is credited with time before its index, and nobody counts as treated before their prescription. A non-initiator who later starts metformin can also enter as an initiator on that later date, as the same person would in a sequence of target trials. This happens for 31 of the 36 initiators.

**Covariates** are measured only on or before the index date, each in the two definitions of `phenotypes/covariates.md`. **Follow-up** ends at the earliest of 730 days, death, end of data (2026-09-25), a pregnancy, or, for non-initiators, a first metformin prescription. **Outcome O1** is the first weight in [+90, +730] days, before the end of follow-up, minus the last baseline weight. O2 and O1 over [+90, +365] are built the same way for the sensitivity analysis. Weights outside 30–250 kg (14 in the whole cohort) are excluded, as `phenotypes/outcome_weight.md` fixes.

## Results: who is in the study

Flow diagram: `outputs/flow.md`.

Of 203 patients with a first metformin prescription, **150 had no T2D or prediabetes diagnosis on the problem list by that date** and were excluded under P1, 15 were under 18 and 2 had a pregnancy in the baseline year, leaving **36 initiators**. Of 1,154 patients with at least one encounter before any metformin, 324 met every criterion at some encounter and became **non-initiators**. Under P2, which also accepts a prescription reason of T2D, 110 initiators are eligible. This is the main sensitivity analysis on the population, and the asymmetry it carries is described in `protocol.md`.

**Baseline (Table 1, `outputs/table1.md`).** The arms differ before treatment. Initiators are older (45.1 vs 32.2 years, SMD +0.72), entered more recently (index year 2001.6 vs 1994.4, SMD +0.39), were seen more often in the baseline year (SMD +0.50), and more often have hyperlipidaemia (SMD +0.36) and a smoking record. Baseline weight is similar (72.9 vs 75.0 kg, SMD −0.14). Most covariates have |SMD| ≥ 0.1, so the unadjusted comparison is not interpretable, and adjustment is required.

**Missing outcome (`outputs/missingness.md`).** Only **11 of 36 initiators (31%)** and **85 of 324 non-initiators (26%)** have an O1 weight. 68% of all eligible patients have no encounter at all in follow-up, and a weight is only recorded at an encounter. The share missing is similar by arm, but the complete cases differ from the full arms: among them, initiators are more often T2D rather than prediabetes (SMD +0.44) and current smokers (SMD +0.64). The complete-case analysis therefore answers the question for patients who came back, not for everyone who started.

**Outcome quality (`R2`, `outputs/r2_label.md`).** In the whole cohort, two weights of the same adult taken at most two years apart differ by a median of 14.1 kg. In the main analysis 16 of 96 O1 changes exceed 30 kg. This variation comes from the generator, not from any drug, and it sets how small an effect the study could detect.

## What the dataset could and could not support

With 11 treated patients with an outcome and visit-to-visit noise of about 14 kg, the primary analysis cannot distinguish a realistic effect of metformin on weight (a few kilograms) from zero. The design is sound, with a new-user design, an index date for both arms, no immortal time and baseline-only covariates. What limits it is the data: the problem list misses most patients treated for diabetes, follow-up visits are rare, and recorded weight is unstable. Real data would need a population definition that does not depend on the problem list alone and an outcome measured on a schedule, not only when the patient happens to be seen.
