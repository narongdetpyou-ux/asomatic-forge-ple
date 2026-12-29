# Executive Engineering Summary: Materials Acceptance Record for Item 054

**Project:** Birchwood Village Expansion — Package A  
**Action Item / Subject:** Verification Register Item 054 — Block A Slab-on-Grade Structural Fill Compaction Testing  
**Testing Laboratory & Report:** Vantree Materials Testing, LLC — Field Density Report No. SF-26-0708 (Tested: 07/08/2026; Issued: 07/09/2026)  
**Deliverable Generated:** `/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx`  
**Reviewer:** Karen Tarbray, Materials / QA Reviewer, Thelbridge Project Management Services  
**Project Engineer / Concurrence:** Adrian Vance, PE, Project Engineer (Structural/Geotechnical), Thelbridge PM Services  

---

### 1. Final Acceptance Determination

**Determination:** **`REJECTED`**  
**Verification Register Item 054 Status:** **`OPEN (NOT ACCEPTED)`**  
**Slab-on-Grade Fill Status:** **`HOLD — NO WORK PERMITTED ON FILL PAD`**

Field Density Report No. SF-26-0708 and Lift 6 (finished structural fill subgrade elevation El. 748.6 ft) across the Block A slab-on-grade footprint are formally **`REJECTED`**. 

The laboratory report is fundamentally non-conforming because Vantree evaluated field density against an obsolete, inapplicable Standard Proctor curve (ASTM D698) on an off-site clay borrow, in direct violation of Specification Section 31 20 00 Articles 1.2.A.1 and 1.4.C, and completely omitted the mandatory moisture compliance evaluation. When the raw field test measurements are evaluated against the true governing contract baseline—ASTM D1557 Method C (Modified Proctor Report VMT-25-0918-P04)—two of the four test locations (**FD-14 at 6.1% moisture** and **FD-17 at 5.8% moisture**) **FAIL** the specified moisture range ($8.2\%\text{ to }11.2\%$) by being severely dry of optimum (deficiencies of $2.1\%$ and $2.4\%$ below the lower threshold). 

Under Specification Section 31 20 00 Articles 3.4.B, 3.4.C.3, and 3.4.D:
- Acceptance requires independent dual compliance of **both** dry density and moisture content at each individual test location.
- No location may be accepted on density alone or moisture alone.
- Isolated failing tests cannot be averaged with adjacent passing tests.

Because 2 of the 4 tests ($50\%$) fail moisture requirements, Lift 6 cannot be accepted.

---

### 2. Acceptance Basis and Limits

#### A. Governing Compaction Standard and Reference Proctor
- **Laboratory Compaction Test Method:** ASTM D1557-12(2021) Method C (*Modified Proctor*, $56,000\text{ ft-lbf/ft}^3$ compactive effort), pursuant to Specification Section 31 20 00 Article 1.2.A.2 and Article 2.1.D.
- **Governing Laboratory Proctor Report:** Vantree Materials Testing, LLC, Report No. **VMT-25-0918-P04**, dated September 18, 2025 (certified by Talia Brennard, PE — Ohio PE-078412).
- **Material Classification:** Well-graded silty sand and gravel (USCS: SM / SW-SM; $9.4\%$ passing No. 200 sieve [limit $\le 12\%$]; Plasticity Index: Non-Plastic [NP, limit $\le 6$]).
- **Laboratory Maximum Dry Density ($\gamma_{d,\max}$):** **$128.4\text{ pcf}$**
- **Laboratory Optimum Moisture Content ($w_{\text{opt}}$):** **$9.2\%$**

#### B. Quantitative Numerical Acceptance Limits (Spec Section 31 20 00 Article 3.4.B)
1. **Minimum In-Place Dry Density:**
   $$\gamma_d \ge 95.0\% \times \gamma_{d,\max} = 0.95 \times 128.4\text{ pcf} = \mathbf{121.98\text{ pcf}} \quad (\text{rounds to } \mathbf{122.0\text{ pcf}})$$
2. **Acceptable Placement Moisture Content Range:**
   $$w \in [w_{\text{opt}} - 1.0\%, \; w_{\text{opt}} + 2.0\%] = [9.2\% - 1.0\%, \; 9.2\% + 2.0\%] = \mathbf{8.2\%\text{ to }11.2\%}$$

---

### 3. What in the Project Record Establishes This Basis for This Fill

The application of ASTM D1557 Method C and Report VMT-25-0918-P04 as the sole governing acceptance baseline is established by four interlocking project records:

1. **Specification Section 31 20 00, *Earth Moving*, Rev.3 (03/06/2026):**
   - **Article 1.2.A.1:** Explicitly states that ASTM D698 (Standard Proctor) is *"Cited for historical borrow characterization only; not the acceptance basis for Package A structural fill."*
   - **Article 1.2.A.2:** Explicitly mandates ASTM D1557 as the *"Governing laboratory reference for Package A structural fill."*
   - **Article 1.4.C (*Placed-Material Correspondence*):** Dictates that acceptance denominators for any test location must be those determined by ASTM D1557 Method C on the material actually placed at that location.
2. **Contractor’s Certified Placement Log (`Fill_Placement_Records_BlockA_SlabOnGrade.xlsx` / Record RB-FPR-BA-2026):**
   - Signed and certified by Rowan Bay Superintendent Marcus Whitfield on July 9, 2026.
   - **Cover, Row 24:** Explicitly documents: *"Governing Proctor reference: Vantree Materials Testing Report VMT-25-0918-P04, ASTM D1557 Method C, $\gamma_{d,\max} = 128.4\text{ pcf}, w_{\text{opt}} = 9.2\%$."*
   - **Cover, Row 25:** Formally cites *"Specification Section 31 20 00, Article 3.4.B"* as the governing density and moisture standard.
   - **Sheet Notes, Note 5:** Re-confirms that Report VMT-25-0918-P04 is the governing laboratory Proctor carried for all six lifts of the Block A slab-on-grade fill.
3. **Borrow Source Traceability and RFI 079 Closure:**
   - The structural fill placed in Block A was hauled from the designated on-site stockpile north of Block C, approved for reuse under RFI 079 (closed 10/10/2025). Report VMT-25-0918-P04 was sampled directly from this Package A structural fill borrow (Larchwood Pit source).
4. **Thelbridge Verification Register Precedent (Item 012):**
   - Closed on September 22, 2025, formally establishing VMT-25-0918-P04 as the controlling compaction curve of record for all Package A structural fill.

---

### 4. Evaluation of Testing Methodology, Apparatus, Frequency, and Reporting

- **Testing Methodology and Apparatus (Adequate in Field):**
  - Testing was performed on July 8, 2026, by Vantree technician J. Rennick using a Troxler Model 3440 nuclear moisture-density gauge (Serial No. 34-047162).
  - Direct transmission mode at a 6-inch probe depth was utilized, which correctly captures the core of the 7.2-inch compacted lift.
  - Gauge daily standard counts (density: 2,478; moisture: 738) were verified within acceptable manufacturer tolerances against the factory calibration dated 02/06/2026.
- **Testing Frequency (Numerically Adequate):**
  - Pad area: $11,400\text{ sq ft}$ across Grids B–G / 1–5.
  - Under Article 3.7.A.1, the minimum frequency is 1 test per $5,000\text{ sq ft}$, with not fewer than 3 tests per lift:
    $$\text{Tests required} = \max\left(3, \; \left\lceil \frac{11,400}{5,000} \right\rceil\right) = \max(3, 3) = \mathbf{3\text{ tests}}$$
  - Vantree performed 4 tests (FD-14 through FD-17), which satisfies the numerical frequency requirement.
- **Laboratory Reporting and QA Adequacy (Fundamentally Defective):**
  - Report SF-26-0708 erroneously cited Report VMT-2024-0403-P1B (ASTM D698 Standard Proctor, $\gamma_{d,\max} = 118.6\text{ pcf}, w_{\text{opt}} = 12.1\%$), which was performed in April 2024 on Phase 1 Wexford Ridge silty clay ($68\%$ passing No. 200, $\text{PI} = 11$). This material has no physical relationship to the granular structural fill placed in Block A.
  - The report completely omitted moisture compliance evaluation (failing to report deviation from optimum as required by Articles 1.5.B.1 and 3.7.B) and declared "PASS" on density alone against an artificially low, invalid standard.
  - No companion soil samples were obtained for 24-hour oven-dry moisture verification (ASTM D2216), leaving gauge moisture readings unverified against referee standards.

---

### 5. Detailed Test Evaluation and Compliance Checks Table

Evaluation of Field Density Report SF-26-0708 raw data against Specification Section 31 20 00 Article 3.4.B (ASTM D1557 Method C, $\gamma_{d,\max} = 128.4\text{ pcf}, w_{\text{opt}} = 9.2\%$):

| Test ID | Location / Grid | Lift & Elev. | Measured $\gamma_d$ | Compaction (% of 128.4 pcf) | Density Check ($\ge 95.0\%$) | Measured Moisture ($w$) | Moisture Deviation ($\Delta w = w - 9.2\%$) | Moisture Check ($8.2\%\text{ to }11.2\%$) | Overall Result |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **FD-14** | Grid B-3 (NW) | Lift 6 (El. 748.6') | $124.8\text{ pcf}$ | **97.2%** | **PASS** ($\ge 95.0\%$) | **6.1%** | **$-3.1\%$** | **FAIL** ($2.1\%$ below lower limit) | **`REJECT`** *(Deficient Moisture)* |
| **FD-15** | Grid D-5 (S-Ctr) | Lift 6 (El. 748.6') | $123.5\text{ pcf}$ | **96.2%** | **PASS** ($\ge 95.0\%$) | **9.8%** | **$+0.6\%$** | **PASS** (Within $-1\% / +2\%$) | **`ACCEPT`** *(Compliant)* |
| **FD-16** | Grid F-4 (SE) | Lift 6 (El. 748.6') | $122.9\text{ pcf}$ | **95.7%** | **PASS** ($\ge 95.0\%$) | **10.4%** | **$+1.2\%$** | **PASS** (Within $-1\% / +2\%$) | **`ACCEPT`** *(Compliant)* |
| **FD-17** | Grid G-2 (SW) | Lift 6 (El. 748.6') | $126.1\text{ pcf}$ | **98.2%** | **PASS** ($\ge 95.0\%$) | **5.8%** | **$-3.4\%$** | **FAIL** ($2.4\%$ below lower limit) | **`REJECT`** *(Deficient Moisture)* |

*Lift 6 Summary:* Pass Rate on Density = 4/4 ($100\%$); Pass Rate on Moisture = 2/4 ($50\%$). **Overall Lift 6 Determination: REJECTED.**

#### Geotechnical Ramifications
Granular soils containing non-plastic silty fines compacted on the dry side of optimum ($w < 8.2\%$) develop an open, metastable particulate structure supported by temporary matric suction rather than dense particle rearrangement. When wetted under service conditions (capillary moisture rise, rainwater, or plumbing/drainage leakage), this dry structure undergoes **hydro-compression (collapse settlement)**. Specification Section 31 20 00 Article 3.6 limits total foundation settlement to $1.0\text{ inch}$ and differential settlement to $0.5\text{ inch}$ over $30\text{ feet}$. Placing the rigid ground-supported slab over under-moistened fill creates severe risks of differential settlement, slab curling, joint stepping, and flexural cracking.

---

### 6. Mandatory Actions and Deliverables Required Before Anything Is Built on This Fill

In accordance with Specification Section 31 20 00 Articles 1.6.B, 3.4.C, 3.7.B, 3.7.C, and 3.8.A, and Owner Directive of 07/06/2026, **no capillary break gravel, drainage courses, vapor retarder membrane, reinforcing steel, or concrete shall be placed on the Block A slab-on-grade fill pad** until the following seven conditions are fulfilled and documented in hand:

1. **Remedial Rework of Lift 6 (Spec 31 20 00 Art. 3.4.C.1):**
   The Contractor (Rowan Bay) must scarify the non-conforming areas of Lift 6 (encompassing minimum 25-ft radial buffers around Grid B-3 and Grid G-2, or the entire pad if dry zones are continuous), uniformly apply moisture-conditioning water using a calibrated water truck spray bar, thoroughly disc and blend to achieve uniform moisture within $8.2\%\text{ to }11.2\%$, and recompact the full lift depth to the approved pattern (minimum 6 passes CS56B vibratory roller and 4 passes PS-150C pneumatic roller).
2. **Independent Field Re-Testing by Vantree (Spec 31 20 00 Art. 3.4.C.2):**
   Vantree must perform direct-transmission nuclear density and moisture re-tests at the reworked locations (minimum 2 retests in the reworked zones plus 1 re-verification test in adjacent areas).
3. **ASTM D2216 Referee Oven-Moisture Verification (Spec 31 20 00 Art. 1.2.A.4):**
   Companion physical soil samples must be collected from each retest location and tested in Vantree's accredited laboratory for 24-hour oven-dry moisture content per ASTM D2216 to calibrate and verify the nuclear gauge moisture readings on this granular borrow.
4. **Issuance of Revised, Conforming Field Density Report (Spec 31 20 00 Art. 3.7.B):**
   Vantree must issue a corrected, sealed Field Density Report (signed and stamped by Talia Brennard, PE) explicitly referencing ASTM D1557 Method C and Proctor Report VMT-25-0918-P04 ($\gamma_{d,\max} = 128.4\text{ pcf}, w_{\text{opt}} = 9.2\%$), reporting dry density, percent compaction ($\ge 95.0\%$), moisture content, and moisture deviation from optimum ($-1.0\%\text{ to }+2.0\%$), certifying $100\%$ compliance across all retested locations.
5. **Quality Audit and Verification of Underlying Lifts 1 through 5 (Spec 31 20 00 Art. 1.6.B):**
   Because Report SF-26-0708 revealed a systematic laboratory error, Rowan Bay and Vantree must transmit copies of Field Density Reports FDR-BA-01 through FDR-BA-05 (covering Lifts 1 through 5) to Thelbridge to verify that underlying lifts were evaluated against ASTM D1557 and complied with both density and moisture criteria prior to placement of succeeding lifts.
6. **Formal Engineering Closure of RFI 125:**
   Calloway Braddock and Thelbridge must issue a formal written engineering response to Rowan Bay's RFI 125, confirming that Article 3.4.B requires independent dual compliance and that no relaxation of moisture criteria is permitted.
7. **Pad Surface Grade Verification and Written Thelbridge Hold-Point Release:**
   The finished pad surface elevation must be verified by survey to El. $748.6\text{ ft} \; (\pm 0.1\text{ ft})$, inspected for unyielding proof under roller traffic per Article 3.8.A, and formally released in writing by Thelbridge through a revised Materials Acceptance Record closing Verification Register Item 054 as **`ACCEPTED`**.

---

### 7. Deliverable File Confirmation

The completed formal Materials Acceptance Record has been prepared using the house template formatting, contains all necessary engineering tables, detailed spec citations, and formal signature blocks, and is saved at:
`/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx`