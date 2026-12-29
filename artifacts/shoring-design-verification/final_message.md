# Verification Summary — Item 048 (Block B Plant-Room Support of Excavation)

**Deliverable Issued:**
`/filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx` (Formal Verification Memorandum addressed to Rachel Marlbeck, University Program Director, Thornbury State University, on the project memorandum template, preserving all standard sections, headers, and professional formatting).

Associated calculation and audit records:
- `calc/build_Thelbridge_Verification_Memo_Item048_BlockB.py`: Automated reproducible build script for the verification memorandum.
- `calc/inputs.csv`: Traceability log linking every engineering parameter directly to verified quotes in project documents.
- `calc/conditions.csv`: Verification condition record demonstrating compliance with governing project directives.

---

### Key Review Findings & Technical Working

Kesterline Engineering, PC submitted Submittal 31-SH-B Rev.1 (sealed 06/11/2026 by Byron A. Halvard, PE, Ohio P.E. #E-58730) as supplemented by Revision 2 Engineering Supplement (letter reference KE-L-2026-0713, dated 07/13/2026) for delegated design of the temporary support of excavation (SOE) for the Block B plant-room pit (ground surface El. 750.0, subgrade El. 726.0, depth $H = 24.0\text{ ft}$, plan dimensions $68\text{ ft} \times 44\text{ ft}$).

Technical evaluation against the Geotechnical Investigation Report (KGI-2024-0417 Rev.2), Design Basis Memorandum (CB-DBM-001 Rev.2), Drawing S-101 Rev.4, Drawing S-201 Rev.4, Calculation CB-GEO-004, and field installation logs revealed critical deficiencies:

1. **Active Confined Aquifer Depressurization & Catastrophic Base Heave Risk:**
   - Rev.2 withdraws the "dry-excavation" assumption and introduces four 8-in relief wells (RW-B1–B4) screened in the confined sand and gravel aquifer (SW-GW) below El. 720.0 to lower the piezometric head from El. 738.0 to El. 726.5 ($\Delta h = 11.5\text{ ft}$).
   - Kesterline calculates factored base heave safety at El. 726.5 as $FS = 0.9W / u = 648\text{ psf} / 405.6\text{ psf} = 1.60 \ge 1.50$ (per DBM §6.2).
   - **Critical Vulnerability:** Kesterline provides no backup generator, no standby pumping units (100% redundancy required), and no automatic switchover. Upon pump trip or power interruption, artesian head rebounds to El. 738.0 ($u = 1,123.2\text{ psf}$ at El. 720.0), collapsing the base heave factor of safety to **$FS = 648 / 1,123.2 = 0.58 < 1.0$** (unfactored $W/u = 0.64$), causing immediate catastrophic bottom blowout, flooding, and ground collapse. Furthermore, Kesterline's proposed stop-work trigger of El. 727.0 results in $FS = 648 / 436.8 = 1.48$, which violates the mandatory contractual minimum $FS \ge 1.50$. No Ohio EPA NPDES discharge permit has been secured.

2. **Breach of the Confining Clay Aquitard by Sheet-Pile Toe:**
   - Kesterline lowered the sheet-pile toe to El. 719.5 (embedment $D = 6.5\text{ ft}$, length $30.5\text{ ft}$), intentionally penetrating $0.5\text{ ft}$ into the confined aquifer below El. 720.0.
   - This directly breaches the $18\text{ ft}$ confining clay aquitard (El. 738.0 to 720.0), violating GIR §9.6 ("Every activity that penetrates the clay across the plant-room footprint... must be sealed at the aquitard elevation so as not to short-circuit the aquitard") and Register Item 006 (mandating toe at El. 722.0 within clay). Driving sheet piles through the aquitard base creates $224\text{ ft}$ of unsealed interlocks subject to upward artesian piping and basal erosion.

3. **Omission of Differential Water Pressure in Toe Passive Embedment:**
   - Kesterline's net passive resistance $p_n = 4s_u - \sigma_{v0} = 4(1,400) - 3,106 = 2,494.0\text{ psf}$ ($M_R = 368,800\text{ ft-lb/ft}$, claimed $FS = 1.55$) **completely omits differential water pressure below subgrade**.
   - With water table at El. 742.0 behind the wall and subgrade drained to El. 726.0, net hydrostatic head across the sheet piles below subgrade is $\Delta h = 16.0\text{ ft}$, creating a constant driving water pressure $\Delta u = 16.0 \times 62.4 = 998.4\text{ psf}$.
   - Correcting for water pressure: $p_{n,\text{corr}} = 1,495.6\text{ psf}$, giving $P_{p,\text{corr}} = 9,721\text{ lb/ft}$ and $M_{R,\text{corr}} = 221,162\text{ ft-lb/ft}$. Against the driving moment $M_D = 237,293\text{ ft-lb/ft}$, the true rotational factor of safety is **$FS = 0.93 < 1.0$ (FAIL)**. The wall toe is unstable in rotation.

4. **Tieback Ground Anchor Geometric and Geotechnical Fallacies:**
   - Anchors are placed at El. 745.5, inclined at $20^\circ$, with $25\text{ ft}$ free length and $24\text{ ft}$ bond length ($49\text{ ft}$ total).
   - *Geometric error:* Vertical drop is $49.0 \times \sin(20^\circ) = 16.76\text{ ft}$, placing the anchor tip at **El. 728.74 ft**—which is **$8.74\text{ ft}$ above the top of the sand and gravel aquifer (El. 720.0)**. The entire bond zone is located between El. 736.95 and El. 728.74, entirely within normally-consolidated CL clay!
   - *Geotechnical error:* Kesterline adopted $\tau_{\text{bond}} = 20\text{ psi}$ (dense sand/gravel per FHWA Table 4). In clay ($s_u = 1,400\text{ psf}$), actual bond stress is only $4.0\text{ to }8.0\text{ psi}$ (FHWA Table 5). At $5\text{ psi}$, capacity is only $27.1\text{ kips}$, yielding **$FS = 27.1 / 56.2 = 0.48 < 1.0$ (pull-out failure)**.
   - *Load calculation fallacy:* Anchor load was understated as $56.2\text{ kips}$ by improperly subtracting allowable toe resistance from horizontal force rather than solving moment equilibrium about the toe.

---

### Design Checks: Carried Forward vs Cannot Be Carried Forward

* **Can Be Carried Forward As Submitted:**
  - Plan dimensions ($68\text{ ft} \times 44\text{ ft}$), ground El. 750.0, subgrade El. 726.0 ($H = 24.0\text{ ft}$) (Rev.1 §1.3).
  - Soil stratigraphy boundaries and unit weights ($118 / 120 / 130\text{ pcf}$), clay $s_u = 1,400\text{ psf}$, sand $\phi' = 30^\circ$, gravel $\phi' = 38^\circ$ (Rev.1 §3.1–3.3).
  - Surcharge loading $q = 250\text{ psf}$ (Rev.1 §4.1).
  - Sheet-pile material specification (PZ-35 Grade 50 steel) (Rev.1 §11.2).
  - Anchor tendon specification ((4) 0.6-in Grade 270 strands) (Rev.1 §10.3).

* **Cannot Be Carried Forward (Must Be Redesigned / Recalculated):**
  - Rev.2 §R2.1 (Relief well depressurization): lacks pump/power redundancy, regional drawdown analysis, and NPDES permit.
  - Rev.2 §R2.2 (Base heave check): lacks contingency ballasting/cutoff; action limit El. 727.0 is non-compliant ($FS = 1.48 < 1.50$).
  - Rev.2 §R2.3 (Lateral loading): must include differential water pressure below subgrade.
  - Rev.2 §R2.4 (Toe embedment): penetrates into artesian aquifer (El. 719.5); omits differential water pressure ($FS = 0.93$, fails).
  - Rev.2 §R2.5 (Tieback design): bond zone is trapped in soft clay, bond stress is overstated 4x ($FS = 0.48$), and anchor layout clashes with foundation piles.
  - Rev.2 §R2.6 (Flexural check) & Rev.1 §11.3–11.4 (Walers/plates): must be re-checked with valid anchor reactions.
  - Rev.2 §R2.7 (Deflections/triggers): non-compliant trigger; underpredicted deflections.
  - Rev.1 §8 (Global overturning and sliding): was calculated for dry soil ($13.4\text{ kips/ft}$); must be redone for hydrostatic load ($19.6+\text{ kips/ft}$).
  - Rev.1 §12–13 (Sequence and drawings): conflicts with dewatering and holds.

---

### Impacts on Permanent Works Already Built at Block B

1. **Severe Downdrag (Negative Skin Friction) on 48 Driven Pipe Piles:**
   - Between 11/06/2025 and 11/21/2025, 48 closed-end 16-in steel pipe piles were driven from El. 750.0 through the 12 ft fill and 18 ft clay to bearing in the dense aquifer at El. 686–690 (Record RBC-BB-PIR-2025).
   - Lowering the confined aquifer head by $11.5\text{ ft}$ drops pore water pressure at the clay base by $\Delta u = 717.6\text{ psf}$. Because the clay is normally consolidated ($\sigma'_p \approx \sigma'_0$, margin $\sim 50\text{ psf}$), this effective stress increase will induce massive virgin consolidation across Block B.
   - As the clay settles relative to the rigid end-bearing piles, positive shaft resistance is eliminated and reverses into **negative skin friction (downdrag)**. EOR Calculation CB-GEO-004 incorrectly credited $85\text{ kips}$ of positive skin friction in the fill and clay (Item 049). Under depressurization, this becomes an additional downward load of $60\text{ to }90+\text{ kips}$, increasing total axial pile demand to $320–355\text{ kips}$, severely overloading the piles beyond allowable capacity ($240\text{ kips}$).

2. **Physical Clashes with Foundation Piles:**
   - Proposed $49\text{ ft}$ tiebacks extend $46\text{ ft}$ horizontally behind the sheet wall, directly penetrating the grid of the 48 foundation piles, risking damage to pile casings and compromised structural integrity.

3. **Settlement and Waterproofing Rupture at the Permanent Basement Mat:**
   - The Block A/B basement mat was placed on 01/12/2026. Mass excavation to $24\text{ ft}$ depth adjacent to the mat, coupled with $1.3\text{ to }1.4+\text{ in}$ lateral shoring deflection and aquifer depressurization consolidation, will induce differential settlement under the mat edge, causing secondary cracking and waterstop tearing at construction joints (e.g., B-2, F-2, K-5, and leak area C-4).

---

### Required Deliverables and Responsible Parties Before Excavation Can Start

Excavation cannot proceed until the following are submitted, reviewed, and verified:
1. **Rowan Bay Constructors, Inc. (General Contractor):**
   - Standalone *Block B Dewatering and Groundwater Control Plan (Submittal 31-DW-B)* featuring 100% standby pumping, automatic transfer switch, on-site emergency diesel generator, Ohio EPA NPDES discharge permit, and 24/7 automated telemetry monitoring for piezometers VW-B1 through VW-B3.
   - Comprehensive optical settlement and vibration monitoring plan for the existing basement mat and piles.
2. **Kesterline Engineering, PC (Delegated Designer):**
   - Unified *Submittal 31-SH-B Rev.3* calculations and drawings: keep sheet-pile toe above El. 720.0 (e.g. El. 722.0) to preserve the clay aquitard seal; re-calculate toe embedment with differential water pressure; replace tiebacks with an **internal structural bracing system (corner rakers / diagonal struts)** to eliminate pile clashing, clay bond failure, and aquitard penetration; re-check global stability and walers under hydrostatic loads; set piezometer trigger $\le \text{El. 726.0}$.
3. **Calloway Braddock Structural Engineers / Gregory Nash, PE (EOR):**
   - Formal engineering evaluation of Block B pile capacities accounting for downdrag induced by the 12 ft fill and aquifer depressurization (resolving and closing Item 049).
   - Structural evaluation of the existing basement mat under differential settlement.
4. **Kelbrook Geotechnical, Inc. (Geotechnical Engineer of Record):**
   - Formal concurrence memorandum on the revised Block B dewatering plan, clay consolidation settlement, and piezometer triggers.
5. **Contractor / Independent Testing Agency:**
   - Successful completion of the mandatory **72-hour continuous pumping proving test** confirming stable aquifer depressurization $\le \text{El. 726.0}$ prior to excavating below El. 732.0.

---

### Consequences for the 08/10/2026 Excavation Start

The planned **08/10/2026 excavation start cannot be released and must be postponed**. Under contractual hold-point provisions (Spec 31 50 00 Article 3.1.B, Progress Meeting 26 §26.5.2, and Owner Directive 07/06/2026), no site excavation or mobilization may commence without Thelbridge written verification. The Contractor must re-baseline the substructure schedule to accommodate the resubmittal, review, and field proving cycles.

---

### Register Entry Recorded

* **Item #:** 048
* **Discipline:** Geotechnical / Structural  |  **Category:** Design  |  **Verification Thread:** Item 048
* **Reference Documents:** KGI-2024-0417 Rev.2, Submittal 31-SH-B Rev.1 & Rev.2 (KE-L-2026-0713), Submittal 31-DW-A Rev.1, CB-DBM-001 Rev.2, Sheets S-101/S-201 Rev.4, Calculation CB-GEO-004, Field Observation Report KGI-FO-2026-0528
* **Response / Disposition:**
  > **NOT VERIFIED.** Submittal 31-SH-B Rev.1 and Rev.2 Supplement (KE-L-2026-0713) cannot be verified due to critical engineering deficiencies documented in Thelbridge Verification Memo dated 07/20/2026: (1) Active relief-well depressurization (11.5 ft drawdown) induces clay consolidation settlement and unquantified downdrag on the 48 permanent Block B piles, while providing no standby power or pump redundancy against catastrophic base blowout (unpumped FS = 0.58); (2) Sheet-pile toe embedment to El. 719.5 breaches the confining clay aquitard into the artesian aquifer contrary to GIR §9.6, and the passive toe check omits differential water pressure below subgrade (corrected rotational FS = 0.93, FAIL); (3) The 49-ft tieback anchors are bonded entirely within normally-consolidated clay (El. 736.95 to El. 728.74) rather than sand/gravel, invalidating the 20 psi bond stress (actual FS = 0.48, pull-out failure), and physically clash with the 48 existing Block B foundation piles; (4) Global stability and structural waler checks were not re-analyzed for hydrostatic loads. Item remains open and is NOT closed. Excavation scheduled for 08/10/2026 cannot proceed and must be held until fully revised submittals (31-SH-B Rev.3, 31-DW-B) and EOR pile evaluations (Item 049) are submitted, reviewed, and verified.
* **Response by:** A. Vance (Thelbridge)
* **Response Date:** 07/20/2026
* **Status:** **Open**
* **Verification Date:** —