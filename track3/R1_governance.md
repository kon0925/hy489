# R1 · Governance

Owner: Nikiforos (WP1). Draft 2, 24 November 2026.

Structured as the six paragraphs of Week 10, slide 7.2: the controller, the basis, the access route, the data, the outputs, the end. Each paragraph says what the governance would have to be on real records, then what we actually did on the synthetic Lab 1 cohort, as the brief asks. This file is not part of the protocol, so changes here do not go in `amendments.md`.

**The study.** A retrospective new-user cohort study, emulating a target trial, of whether starting metformin is followed by a change in body weight among adults with type 2 diabetes or prediabetes (`protocol.md`).

## 1. The controller

**On real data.** The records come from **four providers**: PAGNI University Hospital, Venizeleio General Hospital, Chania General Hospital and Rethymno Health Centre (`encounters.csv`, column ORGANIZATION, about a quarter each). Each is the controller of its own records (GDPR Art. 4(7), Art. 24). For this study the **controller** is **PAGNI University Hospital**, Heraklion: it determines the purpose and means, hosts the analysis, and is the body that answers to the Hellenic Data Protection Authority. The other three providers send their extracts to PAGNI under a **data sharing agreement**, and each approves the use of its own records. If the four set the purpose together, they would instead be joint controllers under Art. 26. The named people, following Week 10's "somebody signs":

| Role | Who |
|---|---|
| Controller | PAGNI University Hospital |
| Principal investigator | **John Doe (fictional name)**, Consultant Endocrinologist, Endocrinology Department, PAGNI. Employed by the controller, signs the application, answers for the study |
| Data protection officer | PAGNI's DPO, consulted before the application (Art. 38–39) |
| Data custodian | PAGNI's health informatics service: prepares the extract, knows what is really in it, confirms deletion at the end |
| Researchers | the three of us, working under the PI |

**On synthetic data.** No controller is needed: the cohort is generated and is not personal data. We name the roles because the brief asks who would carry them.

## 2. The basis

**On real data.** This is scientific research in the sense of **GDPR Article 89**: estimating the effect of a routine treatment for future patients, not treating the patients in the data.

- **Art. 6 (lawfulness):** Art. 6(1)(e), a task in the public interest, because PAGNI is a public university hospital whose tasks include research.
- **Art. 9 (health data):** **Art. 9(2)(j)**, processing necessary for scientific research, based on Member State law and subject to the safeguards of Art. 89(1).
- **National provision:** **Article 30 of Greek Law 4624/2019**, which allows special category data to be processed for scientific research without consent when it is necessary and appropriate measures are taken.
- **Not consent:** asking thousands of former patients is impracticable, and those who could not be reached would be missing in a way that biases the result.

**The Article 89 safeguards in our case:**
1. The question, population and analysis were fixed and committed before any outcome was computed (`protocol.md`, git history), and every later change is logged (`amendments.md`).
2. Minimisation: only the columns in paragraph 4.
3. Pseudonymisation: a study-specific pseudonym; the key stays with the custodian.
4. The analysis runs only inside the controller's trusted research environment; no record-level data leaves.
5. Only checked aggregate outputs leave (paragraph 5).
6. No decision is taken about any individual patient on the basis of the study.
7. The extract is destroyed at the end (paragraph 6).

**On synthetic data.** No basis is needed, because no real person is in the file. We state the one that would apply.

## 3. The access route

**On real data.** Two separate bodies, as the brief requires for research:

1. **The research ethics committee** of PAGNI. It decides whether the study is ethical and scientifically sound, and whether processing without consent is justified.
2. **The data access committee.** It decides whether this data may be released in this form, scoring the request against the Five Safes. Per Week 10, it should include an independent chair, information governance, a clinician, a statistician, the data custodian, a **lay member** and a secretary who keeps the record.

Before both, the controller completes a **data protection impact assessment** (Art. 35).

**What they see:** `protocol.md`, `phenotypes/` with the code list, the analysis plan, the DPIA, and this governance section.

**Our own Five Safes score, using the rubric in `lectures/week10/request.py`** (1 point per criterion met):

| Safe | Criteria | Score | Note |
|---|---|---|---|
| People | P1 training, P2 accountable organisation, P3 signed agreement | 3 | PI employed by the controller; researchers trained and signed |
| Projects | J1 basis and ethics, J2 public benefit, J3 minimum fields | 3 | Results published whatever they show |
| Settings | S1 controller's environment, S2 no copy leaves, S3 log reviewed | 3 | A named person reviews the access log |
| Data | D1 no direct identifiers, D2 no external linkage key, D3 dates and geography coarsened | 2 | D3 not met: the design needs exact intervals, so dates are shifted per patient, not coarsened |
| Outputs | O1 aggregate only, O2 independent checker, O3 cumulative register | 3 | See paragraph 5 |
| **Total** | | **14 / 15** | No safe below 2: **approve**, by the rubric's rule |

**Conditions we expect to be attached:** analysis only in the trusted research environment; no download; every output checked before release; material protocol changes go back to the ethics committee; the extract is destroyed at the end.

**Where the record is:** the committees' decisions are kept in their minutes and in the controller's register. On our side, the protocol commit, `amendments.md` and the output register (paragraph 5) are the record.

**On synthetic data.** No committee reviewed this study. We worked on laptops and in a GitHub repository, which is acceptable only because the data is synthetic. On real data the repository could hold code, protocol and approved aggregate tables, never data.

## 4. The data

**On real data.** Only the columns the protocol uses. For each, why it is needed:

| Table | Columns | Why |
|---|---|---|
| patients | pseudonym; year of birth; sex; date of death | age and sex are confounders; death ends follow-up |
| encounters | pseudonym; date; class | ≥ 365 days of prior record; healthcare use as a confounder; dates of measurement |
| conditions | pseudonym; code; start date | population (T2D, prediabetes), covariates, pregnancy, negative control outcomes |
| medications | pseudonym; code; start date; dispenses; reason code | exposure (E1, E2), alternative population (P2), covariates, negative control exposure |
| observations | pseudonym; code; date; value, for weight, blood pressure and smoking only | outcome, baseline weight, smoking status |

**Not requested, although the files contain them:** name, national identifiers, passport and licence numbers, address, postcode, coordinates, income, healthcare costs, payer, cholesterol and HDL values. None is used by the protocol. As Week 10 puts it, the column never collected is the one that cannot leak.

**Dates.** Exact intervals are needed to place the index date and the outcome windows, so dates are not coarsened. The custodian shifts all of a patient's dates by the same random offset, which keeps every interval the study uses.

**Asked for and did not get**, because the cohort does not contain it:
- **HbA1c**, the measure of how severe the diabetes is. It is the main reason a doctor starts metformin, so its absence is the largest **unmeasured confounder** in this study.
- **Height**, so no BMI. Obesity is taken from a diagnosis code or a crude weight threshold.
- **Dispensing records** showing who kept taking the drug, so no per-protocol analysis.

**On synthetic data.** We used all five files as given, including fake names and addresses, because nobody can be identified.

## 5. The outputs

**On real data.** Only aggregate results leave the trusted research environment, and each is checked by an output checker who is not on the project.

**The rule:**
- No published cell counts fewer than **10** patients, the threshold Week 10 cites for small-area health statistics.
- Where a suppressed cell could be recovered by subtraction from a total, a second cell is suppressed as well (**complementary suppression**).
- Effect estimates are released only with the number of patients they are based on, and only if both arms have at least 10.

**Our cumulative release**, which the output register records and checks each new output against, so that two approved outputs cannot be subtracted to isolate a patient:
1. the flow diagram (counts excluded at each step);
2. Table 1, baseline characteristics by arm;
3. missing outcome counts by arm;
4. naive and adjusted estimates;
5. the negative control and positive control results;
6. the sensitivity table across phenotype definitions and windows;
7. the immortal time comparison.

Several of these are counts of the same population cut different ways, which is exactly where the differencing attack works. The flow diagram and Table 1 are the most likely to need complementary suppression. The negative control with the fewest events (otitis media) may not be releasable by arm at all.

**On synthetic data.** Our tables go into `outputs/` without checking. On real data every one would pass the rule above first.

## 6. The end

**On real data.**
- **The extract** is kept in the trusted research environment until the report is accepted, plus the period the ethics committee sets for verification. Then it is **deleted**.
- **Who confirms:** the data custodian, in writing to the controller. The confirmation is filed in the register.
- **What survives:** the code, the protocol, the amendment log, and the approved aggregate outputs, so any number can be reproduced by somebody granted the same access. The data does not survive.
- **Patients:** individual notice would be disproportionate, so under **Art. 14(5)(b)** the controller publishes a notice describing the study, its basis and how to object.

**On synthetic data.** Nothing needs deleting: the repository keeps everything, including the data, because it is synthetic and part of the course repository.

---

**Open points for the group:** PAGNI as the single controller, or four joint controllers; whether we agree with our own score of 2 on safe data.
