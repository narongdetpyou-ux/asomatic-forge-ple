# Summary of Deliverable & Key Technical Findings

**Deliverable Issued:**
* **File Path:** `/app/files/output/CFDME-2025-041_validation_memo.docx`
* **Title:** Memorandum: ASTM E119 Companion Simulation Validation Evaluation, Model Error Rollup, Diagnostic Comparisons, and Phase 1 / Wildfire Positioning Disposition
* **Author / Stamp:** Gordon Selby, PE — Owner & Principal Engineer (AZ PE #48213)
* **Recipient / Reviewer:** Marguerite Falk, PE — Technical Director & Reviewing Engineer (AZ PE #42798)
* **Date of Record:** October 10, 2025
* **Project:** CFDME-2025-041 (Ocotillo Additive Structures WUI Wildfire, Phase 1)

---

### Key Technical Results & Findings

1. **Assembly Match and Certification Scope:**
   * **Verdict:** **YES**, the assembly in the companion simulation is identical to the assembly covered by the certified test of record and Ironwood certification.
   * **Basis:** An exact cross-walk of dimensional, material, and structural parameters confirms identity across Red Butte Test Report RBFMT-25-0918 (§2), Ironwood Certification Memo IWFPE-CERT-25-0374 (§1.2), architectural drawing OAS-WA-305mm-DW Rev A, and simulation geometry OAS-WUI-01_revC: two 50 mm siliceous aggregate printed concrete leaves, 205 mm open-air unfilled cavity, 305 mm overall thickness, continuous 9-gauge (3.8 mm) galvanized steel truss-type zigzag ties at 600 mm vertical on-center spacing, embedded 25 mm into each leaf.
   * *Geometry Rev D Note:* The 610 mm hollow parapet revision (OAS-WUI-01_revD) transmitted by Trevor Buckhalter on the afternoon of 10/09/2025 was received post-mesh and was not incorporated into the companion run or certification; all Phase 1 work remains anchored to revC.

2. **Governing Criterion, Crossing Times, and Section 7 Stub Prediction:**
   * **ASTM E119 Unexposed-Face Criteria:** Single-point rise (181 °C above 21.0 °C ambient $\rightarrow$ 202.0 °C) vs. nine-thermocouple average rise (139 °C above 21.0 °C ambient $\rightarrow$ 160.0 °C). The earlier criterion strictly governs per ASTM E119 §8 and CFDME-QA-VAL-002 §7.
   * **Simulation Continuous Crossing Times:**
     * *Single-Point:* Crosses 202.0 °C at **130.94 min** (rounded to nearest minute: **131 min**).
     * *Average Rise:* Crosses 160.0 °C at **176.10 min** (rounded to nearest minute: **176 min**).
   * **Governing Criterion:** The single-point criterion is reached first and governs.
   * **Section 7 Stub Status:** The prediction of **$S = 131\text{ min}$** in the Section 7 stub of Phase 1 Report rev B **stands**.

3. **Adopted Experimental Value & Disposition on Bianca’s Figure:**
   * **Adopted Experimental Value ($D$):** **$D = 118\text{ min}$**, from certified Red Butte Test Report RBFMT-25-0918 (§5.2/5.3) and Ironwood Certification Memo IWFPE-CERT-25-0374 (§2), governed by TC-6 over the continuous steel tie course.
   * **Disposition on Bianca Rennert’s Figure ($129\text{ min}$):** **Formally REJECTED** under CFDME-QA-VAL-002 Section 6. Client post-test thermocouple calibrations are inadmissible absent: (1) a reissued lab report from Red Butte (e.g., -R1) signed by authorized laboratory personnel, (2) traceable calibration certificates, and (3) an explicit statement that the revision supersedes the original report. None of these exist.

4. **Validation Error Rollup & Acceptance Evaluation (ASME V&V 20):**
   * **Model Comparison Error ($E$):** $E = S - D = 131\text{ min} - 118\text{ min} = \mathbf{+13\text{ min}}$ ($+12.94\text{ min}$ exact).
   * **Firm Primary Acceptance Criterion:** $|E| \le 10\%\text{ of }D = 0.10 \times 118\text{ min} = \mathbf{11.8\text{ min}}$.
   * **Validation Uncertainty ($u_{\text{val}}$):** $u_{\text{val}} = \sqrt{u_{\text{num}}^2 + u_{\text{inp}}^2 + u_{\text{exp}}^2} = \sqrt{4^2 + 6^2 + 5^2} = \sqrt{77} = \pm 8.77\text{ min}$, reported as $\mathbf{\pm 9\text{ min}}$ per procedure.
   * **Comparison against Criterion:** $|E| = 13\text{ min} > 11.8\text{ min}$ $\rightarrow$ **FAILS** the primary acceptance criterion by $1.2\text{ min}$.
   * **Comparison against Uncertainty Floor:** $|E| = 13\text{ min} > u_{\text{val}} = 9\text{ min}$ $\rightarrow$ Discrepancy exceeds validation uncertainty; classified as a **resolved model error** representing physical non-conservatism (excessive thermal resistance / thermal lag).
   * **Validation Verdict:** The E119 companion simulation **DID NOT VALIDATE**.
   * **Largest Prediction Clearing Criterion:** $S_{\text{max}} = D + 10\% \times D = 118\text{ min} + 11.8\text{ min} = \mathbf{129.8\text{ min}}$ ($129\text{ min}$ to nearest integer).

5. **Diagnostic Comparisons & Model Physics:**
   * **Separation Between Criteria:** 
     * In certified test: $163\text{ min} - 118\text{ min} = \mathbf{45\text{ min}}$.
     * In companion run: $176.10\text{ min} - 130.94\text{ min} = \mathbf{45.16\text{ min}}$ ($45\text{ min}$ to nearest minute).
     * *Agreement:* Nearly identical ($\Delta = 0.16\text{ min}$).
   * **Governing Point Excess Above Nine-Point Mean at Governance:**
     * In certified test: $181\text{ °C} - 96\text{ °C} = \mathbf{85\text{ °C}}$ ($85\text{ K}$).
     * In companion run: $202.1\text{ °C} - 110.9\text{ °C} = \mathbf{91.2\text{ °C}}$ ($91.17\text{ °C}$ exact).
     * *Agreement:* Close match ($\Delta = 6.2\text{ °C}$).
   * **Physical Interpretation:** The model captures the internal 3D metallic thermal bridging and localized tie-conduction mechanics exceptionally well. The failure to validate is caused by a **uniform global temporal delay of $+13\text{ minutes}$** affecting both criteria equally.
   * **Where Rework Belongs:** Rework does not belong in tie geometry or local thermocouple modeling. It belongs in the solid-region bulk thermophysical properties of the printed concrete (accounting for high-temperature $k(T)$, $\rho c_p(T)$, and moisture desorption/latent heat plateaus) and cavity radiation/convection models (surface emissivities and cavity natural convection).
   * **Status of Rework:** **NO rework has been started** as of 10/10/2025.

6. **Impact on the Rest of Phase 1:**
   * Phase 1 Report rev B Section 7 must be updated to report the non-validation finding ($E = +13\text{ min}$, $u_{\text{val}} = \pm 9\text{ min}$) and identify the $+13\text{ min}$ non-conservative thermal lag bias.
   * Wildfire production LES runs (Sprint 2) can proceed for comparative parametric evaluations (wind speeds/directions), but absolute thermal endurance predictions carry this positive delay bias.
   * Marketing claims stating that the CFD model is validated against certified fire testing cannot be made.

7. **Wildfire Survival Claim vs. ASTM E119 Rating Gap:**
   * **What E119 Establishes:** Demonstrates assembly achieves a 1-hour rating ($118\text{ min}$) under standard comparative furnace conditions; demonstrates model captures tie thermal bridging.
   * **What E119 Does NOT Establish:** ASTM E119 is a monotonic post-flashover compartment-fire test. It is not a WUI wildfire exposure. It does not account for transient vegetation flame fronts, wind-driven flame tilt, fluctuating radiative/convective pulses, aerodynamic pressure fields, or airborne ember/firebrand deposition.
   * **What Closes the Gap:** Full-scale physical testing under wildfire exposures (e.g., ASTM E2707 / NFPA 285 / IBHS ember testing at the scheduled Red Butte 10/27/2025 window), followed by direct CFD validation against those wildfire measurements.
   * **Future Reporting Form:** Strictly ASME V&V 20 / CFDME-QA-VAL-002 numerical rollup presenting $S$, $D$, signed $E$, and $u_{\text{val}}$ against the $10\%$ criterion; never binary qualitative statements.

8. **Substantiation of Bianca’s Figure & Rating Authority:**
   * **Effect on Rating:** If substantiated by Red Butte via an amended test report, $129\text{ min}$ exceeds the $120\text{ min}$ threshold, qualifying the assembly for a **2-hour fire-resistance rating**.
   * **Authority to Act:** Only **Red Butte Fire & Materials Testing** (Glen Whitfield) has the authority to reissue the test report, and only **Ironwood Fire Protection Engineering** (Marla Kettering, PE, AZ PE #45106) has the professional and legal authority to certify or amend the fire-resistance rating. Neither Ocotillo nor The CFD ME has authority to certify ratings.

9. **Professional Stamp Language:**
   * `"CFD thermal analysis only. Fire-resistance rating certified separately by others."`

10. **Peer Review Checklist Disposition:**
    * **Item 6:** **CLOSED** by this validation memorandum.
    * **Items 2, 3, 4, 5, 7, 9, 10:** **Remain OPEN** pending respective case-setup, verification body, wind-pressure sanity check, and sign-off completions.

---

### Client Communication Paragraph (Ready to Transmit to Bianca Rennert Today)

> "Bianca — Under our governing QA standards (ASME V&V 20 and CFDME-QA-VAL-002), simulation validation can only be benchmarked against the certified third-party laboratory test of record (Red Butte Report RBFMT-25-0918). We cannot adopt client-amended thermocouple numbers absent an officially reissued test report and calibration certificate from Red Butte. Benchmarked against the certified 118-minute physical test, our companion simulation predicts 131 minutes, resulting in a comparison error of +13 minutes. Because this exceeds both our 10% acceptance threshold (11.8 minutes) and our validation uncertainty floor (±9 minutes), the simulation does not validate under our engineering procedures, and we cannot permit the CFD model to be described as 'validated against the certified test' in Friday's launch materials or press deck. Furthermore, as noted in Ironwood's certification, an ASTM E119 furnace endurance rating is a standardized compartment-fire index and cannot be cited as proof of survival in a wildland-urban interface (WUI) wildfire. Modifying the certified 1-hour rating to a 2-hour rung rests solely with Red Butte and Ironwood Fire Protection Engineering. We remain on track to deliver the Phase 1 comparative analysis, but the marketing copy must remain within these certified boundaries."