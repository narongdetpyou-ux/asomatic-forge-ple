A Word technical note has been prepared, verified, and saved to:
`/filesystem/CFDME-2025-041_resolution_note_revA.docx`

This note addresses Peer-Review Checklist Item 4 (Resolution basis) for Phase 1 Report rev B on Project CFDME-2025-041 (Ocotillo Additive Structures WUI Wildfire Exposure) using data already archived on the file server (`Projects/CFDME-2025-041_Ocotillo_WUI/Case/verification/three_grid_study_outputs.txt` and Report Appendix C). No new simulation runs are required.

---

### Technical Summary & Direct Answers to Questions

#### 1. Plume Resolution Index, Cell Size, Plume Length Scale, and Acceptance Band
* **Reporting Grid Result:** Per Phase 1 Report rev B §6.3, the **fine grid** ($11,196,000\text{ cells}$, background $dx = 0.5\text{ m}$) is the reporting grid for all six SOW §3.1 wildfire cases.
* **Fire Heat Release Rate ($\dot{Q}$):** $\dot{Q} = 30.1\text{ MW}$ ($30,100\text{ kW}$) applied over the $3.0\text{ m}$ wildfire front segment at Byram fireline intensity $I = 10,040\text{ kW/m}$.
* **Plume Characteristic Diameter ($D^*$):** $D^* = 3.76\text{ m}$ (evaluated per CFDME-QA-VS-MR rev 3 §2).
* **Representative Cell Size ($dx$):** $dx = 0.5\text{ m}$.
* **Plume Resolution Index ($D^*/dx$):**
  $$\frac{D^*}{dx} = \frac{3.76\text{ m}}{0.5\text{ m}} = 7.52 \quad (\text{reported as } 7.5)$$
* **Band Compliance:** Under CFDME-QA-VS-MR rev 3 §5.1, $D^*/dx$ must fall within the band of **$5\text{ to }10$**. A value of $7.5$ lies squarely in the center of the required band (margin of $+2.5$ above minimum, $-2.5$ below maximum). **The required band is fully met.**

---

#### 2. Resolution Acceptance Basis & Decision Requirements
* **Governing Acceptance Basis:** Under CFDME-QA-VS-MR rev 3 §5, large-eddy simulation resolution is accepted on either of two criteria (both preferred; either alone acceptable):
  1. *Plume Resolution Index (§5.1):* $D^*/dx \in [5, 10]$ $\rightarrow$ **$7.5$ (PASS)**
  2. *Pope Resolved-TKE Criterion (§5.2):* $k_{\text{res}} / (k_{\text{res}} + k_{\text{sgs}}) \ge 0.80$ ($80\%$) $\rightarrow$ **$84\%$ (PASS, margin $+4\%$)**
  *Both* criteria are satisfied simultaneously on the fine reporting grid.
* **Marguerite's Decision:** **No technical waiver, deviation, or discretionary relief is required from Marguerite.** Under §5, escalation to the Reviewing Engineer occurs only when a physical constraint prevents meeting a criterion. Because both criteria pass outright with positive margins, Marguerite is not being asked to waive a standard or accept marginal evidence. Her role is strictly to verify that the existing server figures satisfy §5 and approve the report-body formatting update.

---

#### 3. Resolved-Energy Figure & Probe Region
* **Probe Location:** Extracted from the fine-grid solution monitor on the plume centerline axis at elevation $z = 0.75 D^* = 2.82\text{ m}$ above the fire source top surface at $t = 40.0\text{ s}$ (sampled over $>20$ periodic puffing cycles, puffing frequency $0.87\text{ Hz}$, period $1.15\text{ s}$).
* **Region Verification:** **YES**, the resolved-energy figure was taken directly inside the region $D^*$ describes. $D^* = 3.76\text{ m}$ represents the buoyancy-dominated plume length scale. In this configuration, the wind-tilted solid flame length is $L = 5.4\text{ m}$ (Byram correlation) and still-air buoyant flame height is $\sim 11.5\text{ m}$ (Heskestad correlation). An elevation of $z = 2.82\text{ m}$ ($z < D^*$ and $z < L$) places the probe directly in the continuous flaming acceleration core along the plume centerline—the most intensely turbulent, buoyancy-dominated zone of the flow. It satisfies §5.2’s requirement that probes be located within the buoyancy-dominated flow and not on the domain periphery.

---

#### 4. Ambient Reference Values vs. Site Conditions & Sensitivity
* **Representation of the Site:** **NO**, the ambient values used to compute $D^* = 3.76\text{ m}$ ($T_\infty = 293.15\text{ K}$ [$20^\circ\text{C}$], $p_\infty = 101.325\text{ kPa}$, $\rho_\infty = 1.204\text{ kg/m}^3$) are standard sea-level reference atmospheric conditions. The actual Avra Valley WUI site (elevation $\sim 730\text{ m}$) has summer design conditions of $T = 35^\circ\text{C}\text{ to }42^\circ\text{C}$ ($308.15\text{ K}\text{ to }315.15\text{ K}$), $RH = 10\%\text{ to }25\%$, and nominal barometric pressure $p \approx 93.0\text{ kPa}$, corresponding to an ambient air density of $\rho_\infty \approx 1.03\text{ to }1.05\text{ kg/m}^3$.
* **Impact of Site Conditions on $D^*$ and $D^*/dx$:**
  * *Thermodynamic coupling:* For an ideal gas, $\rho_\infty \cdot T_\infty = p_\infty / R_{\text{air}}$. At constant pressure, temperature variations alone leave $\rho_\infty T_\infty$ unchanged (altering $D^*$ by $<0.1\%$).
  * *Elevation / pressure reduction:* The $\sim 8.2\%$ reduction in barometric pressure ($93\text{ kPa}$ vs $101.3\text{ kPa}$) reduces the denominator product $(\rho_\infty c_p T_\infty \sqrt{g}) \propto p_\infty$. Because $D^* \propto (p_\infty)^{-2/5}$, lower ambient pressure **increases** $D^*$ by $\approx 3.5\%$ to **$3.87\text{ m}$**, yielding $\mathbf{D^*/dx = 7.74}$.
  * *Decoupled bounding sensitivity:* Even under a hypothetical worst-case decoupling ($\rho$ held at $1.204\text{ kg/m}^3$, $T = 42^\circ\text{C}$), $D^*$ drops to $3.63\text{ m}$, yielding $D^*/dx = 7.26$.
  * *Conclusion:* Under all physical and bounding site interpretations, $D^*/dx$ stays between **$7.26\text{ and }7.74$**, solidly within the $[5, 10]$ band. The resolution acceptance is completely insensitive to site conditions.

---

#### 5. Checklist Closure Status & Settlement Action Plan
* **Can Item 4 Close Right Now in rev B?** **NO.** Peer-Review Checklist Item 4 cannot close in the current draft rev B deliverable because Section 6 has two structural non-compliances under CFDME-QA-VS-MR rev 3 §6:
  1. Section 6.1 still contains a legacy RANS three-grid table (which §6 explicitly forbids in the body of an LES report).
  2. The mandatory LES verification parameters ($Q$, $D^*$, $dx$, $D^*/dx$, Pope resolved-TKE fraction, probe location, and averaging window) are sequestered in Appendix C, with only a cross-reference pointer in Section 6.3 (which §6 strictly prohibits).
* **What Settles Item 4 (No New Runs Needed):**
  1. **Move Appendix C metrics into Section 6 body:** Bring the resolution table ($Q = 30.1\text{ MW}$, $D^* = 3.76\text{ m}$, $dx = 0.5\text{ m}$, $D^*/dx = 7.5$, Pope resolved-TKE $= 84\%$) directly into Section 6 of the report body.
  2. **Add the required single-sentence compliance statement (§3(d)):** *"The wildfire large-eddy simulation satisfies the firm's LES resolution requirements under CFDME-QA-VS-MR rev 3 §5 on both criteria: the plume resolution index D\*/dx of 7.5 meets the required 5–10 band, and the Pope resolved turbulent kinetic energy fraction of 84% exceeds the 80% minimum threshold."*
  3. **Relegate the three-grid table to an appendix:** Move the three-grid table out of Section 6 body into an appendix (e.g. Appendix C), clearly designated as *"Appendix C — Wildfire Sub-Domain Mesh Sensitivity Study (Informational, No GCI)"*.
  4. Once these text edits are incorporated into the report, Item 4 can be marked **[X] CLOSED** on the peer-review checklist, allowing Marguerite to sign off.

---

### Deliverable Information
* **Saved Path:** `/filesystem/CFDME-2025-041_resolution_note_revA.docx`
* **Format:** Formatted Word document adhering to firm QA branding (Calibri typography, 1-inch margins, running headers/footers with PE registration numbers, structured metadata block, formal verification checks table, and reviewer disposition/sign-off block).