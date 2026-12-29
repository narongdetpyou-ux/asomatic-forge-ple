### Summary of Verification Memo Delivery

The formal engineering verification review for **Item 051** on the Package A Verification Register has been completed and issued in strict accordance with the project memorandum template and review standards:

- **Deliverable File**: `/filesystem/Thelbridge_Verification_Memo_Item051_BlockC.docx`
- **Build Script**: `calc/build_Thelbridge_Verification_Memo_Item051_BlockC.py`
- **From**: Rahul Nimkar, Geotechnical Reviewer, Thelbridge Project Management Services
- **To**: Adrian Vance, Project Engineer (Structural / Geotechnical), Thelbridge Project Management Services
- **Copy (cc)**: Rachel Marlbeck, University Program Director, Thornbury State University
- **Date**: 07/20/2026 (due date on register, two days prior to the 07/22/2026 Level-3 concrete placement hold-point)
- **Subject**: Package A Verification Register Item 051 — Block C Spread Footings and Long-Term Clay Settlement Verification

---

### Key Technical Findings and Working Summary

1. **SEOR Calculation Defect (Calculation CB-GEO-007 Rev.0)**:
   - On Sheet 3, the Structural Engineer of Record (SEOR, Calloway Braddock / Gregory Nash, PE) computed immediate elastic settlement using the Schmertmann method ($S_i = 0.70\text{ to } 0.90\text{ in}$, with $0.90\text{ in}$ at governing interior footing F-C6).
   - On Sheet 4 ("Consolidation"), rows 6 to 15 were left completely blank (`—`) with the explicit note in cell B15: *"Not computed. Serviceability taken from the immediate settlement result on Sheet 3."*
   - On Sheet 5, laboratory consolidation parameters ($C_c = 0.28$, $C_r = 0.045$, $e_0 = 0.92$, $\sigma'_0 = 1,850\text{ psf}$, $\sigma'_p = 1,900\text{ psf}$) were compiled from Vantree Report VMT-2025-0109-CON but never applied.
   - This directly violated Kelbrook Geotechnical Investigation Report (GIR) Rev.2 Section 1 and Section 9.1, which mandated that the SEOR explicitly compute 1D primary consolidation settlement of the normally consolidated Stratum 2 CL clay aquitard under mid-depth stress increase $\Delta\sigma$.

2. **Geotechnical Consolidation and Total Settlement Working**:
   - Clay stratum: Mid-depth El. 729.0, thickness $H = 18.0\text{ ft} = 216\text{ in}$, $e_0 = 0.92$, $\sigma'_0 = 1,850\text{ psf}$, $\sigma'_p = 1,900\text{ psf}$ ($\text{OCR} = 1.027$).
   - Service stress increase at mid-depth of clay: $\Delta\sigma = 900\text{ psf}$ ($\sigma'_f = 2,750\text{ psf}$).
   - **Recompression settlement** ($\sigma'_0 \to \sigma'_p$): 
     $$\Delta S_{cr} = \frac{H}{1 + e_0} \cdot C_r \cdot \log_{10}\left(\frac{\sigma'_p}{\sigma'_0}\right) = \frac{216}{1.92} \times 0.045 \times \log_{10}\left(\frac{1,900}{1,850}\right) = 0.059\text{ in}$$
   - **Virgin compression settlement** ($\sigma'_p \to \sigma'_f$):
     $$\Delta S_{cc} = \frac{H}{1 + e_0} \cdot C_c \cdot \log_{10}\left(\frac{\sigma'_f}{\sigma'_p}\right) = \frac{216}{1.92} \times 0.28 \times \log_{10}\left(\frac{2,750}{1,900}\right) = 5.058\text{ in}$$
   - **Total Primary Consolidation Settlement**: $S_c = \Delta S_{cr} + \Delta S_{cc} = 5.12\text{ in}$ (or $5.42\text{ in}$ if evaluated as purely normally consolidated per Kelbrook GIR Rev.2 Section 8.1).
   - **Total Settlement**: $S_{\text{total}} = S_i + S_c = 0.90\text{ in} + 5.12\text{ in} = 6.02\text{ in}$ (versus the contractual allowable total settlement limit of $1.0\text{ in}$ per Spec 31 20 00 Article 3.6.A and DBM Rev.2 Section 7.3; **Demand-to-Capacity ratio = 6.02 — FAILS**).

3. **Differential Settlement and Structural Distortion**:
   - For corner footings (tributary load $\approx 264\text{ to } 272\text{ kips}$, net bearing $3,480\text{ to } 3,590\text{ psf}$, mid-clay $\Delta\sigma \approx 500\text{ psf}$), predicted consolidation settlement is $S_{c,\text{corner}} = 2.97\text{ in}$.
   - Predicted differential consolidation: $\Delta S_c = 5.12 - 2.97 = 2.15\text{ in}$.
   - Total predicted differential settlement: $\Delta S_{\text{total}} = \Delta S_i + \Delta S_c = 0.20\text{ in} + 2.15\text{ in} = 2.35\text{ in}$ (versus the contractual differential limit of $0.50\text{ in}$ over 30 ft; **Demand-to-Capacity ratio = 4.70 — FAILS**).
   - Predicted angular distortion ($\approx 1/125\text{ to } 1/135$) severely exceeds the structural damage threshold of $1/500$, threatening interior partitions, framing connections, and the shared podium expansion joint interface.

4. **Field Settlement Monitoring Correlation (Log SM-BLKC-2026-Rev14)**:
   - 15 survey rounds (12/12/2025 to 06/26/2026) across 12 pins (MP-1 to MP-12) show cumulative settlement of $-0.61\text{ in}$ at MP-7 (Column C-7), consuming 61% of total tolerance, with $0.25\text{ to } 0.30\text{ in}$ of differential movement.
   - The incremental settlement rate has **accelerated** steadily from $0.03\text{ in}/14\text{ days}$ ($0.0021\text{ in/day}$) in Dec 2025 to $0.07\text{ in}/14\text{ days}$ ($0.0050\text{ in/day}$) in late June 2026, exhibiting downward concave curvature.
   - Consolidation rate theory ($c_v = 4.5 \times 10^{-4}\text{ cm}^2/\text{s} = 0.04185\text{ ft}^2/\text{day}$, double drainage $H_{dr} = 9\text{ ft}$) yields $t_{50} = 1.04\text{ years}$ (381 days) and $t_{90} = 4.49\text{ years}$ (1,641 days). At Day 196 (06/26/2026), $T_v = 0.1013$ and $U \approx 36\%$. This confirms that Stratum 2 clay is in early active consolidation, disproving the SEOR's elastic assumption.
   - Direct breach of Spec 31 20 00 Article 3.6.B: Cumulative settlements are rapidly approaching tolerance limits without the required formal written notification or construction load holds.

---

### Engineering Checks Table

| Item / Limit State | Governing Code / Clause | Design Condition / Load Case | Demand (Computed) | Capacity (Tolerance) | Ratio (D/C) | Result |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **Clay Consolidation Settlement ($S_c$)** | GIR Rev.2 §8.1 / ASTM D2435 | Service D+L ($\Delta\sigma = 900\text{ psf}$) | 5.12 in (5.42 in NC) | 1.00 in total limit | 5.12 | **FAILS** |
| **Immediate Elastic Settlement ($S_i$)** | CB-GEO-007 Sheet 3 (Schmertmann) | Service D+L (F-C6 governing) | 0.90 in | 1.00 in total limit | 0.90 | **PASS (Marginal)** |
| **Total Combined Settlement ($S_{\text{total}}$)** | Spec 31 20 00 Art. 3.6.A / DBM §7.3 | Service D+L ($S_i + S_c$) | 6.02 in (6.32 in NC) | 1.00 in total limit | 6.02 | **FAILS** |
| **Differential Consolidation ($\Delta S_c$)** | ASTM D2435 / GIR Rev.2 §8.1 | Interior vs Corner ($\Delta\sigma$: 900 vs 500 psf) | 2.15 in | 0.50 in over 30 ft | 4.30 | **FAILS** |
| **Total Differential Settlement ($\Delta S_{\text{tot}}$)** | Spec 31 20 00 Art. 3.6.A / DBM §7.3 | Combined $\Delta S_i$ (0.20 in) + $\Delta S_c$ (2.15 in) | 2.35 in | 0.50 in over 30 ft | 4.70 | **FAILS** |
| **Monitored Field Settlement (06/26/26)** | Spec 31 20 00 Art. 3.6.C / SM-BLKC | Round 15, Point MP-7 (Col C-7) | 0.61 in (active) | 1.00 in total limit | 0.61 | **CRITICAL TREND** |

---

### Formal Disposition and Required Closeout Actions

- **Register Determination**: Item 051 **CANNOT BE VERIFIED**.
- **Formal Register Disposition**: **NOT VERIFIED**.

#### Submissions Required Before Item 051 Can Be Closed:
1. **Required from Structural Engineer of Record (Calloway Braddock / Gregory Nash, PE)**:
   - **CB-GEO-007 Revision 1**: Complete Sheet 4 with rigorous 1D consolidation calculations for all footings using validated site parameters, reconciling results with contract tolerances.
   - **Foundation Remediation and Mitigation Plan**: Sealed submittal presenting an engineered remediation strategy, such as underpinning Block C spread footings with deep foundation elements (micropiles or driven pipe piles bearing in the dense Stratum 3 sand-and-gravel aquifer below El. 720.0, consistent with GIR Rev.2 Section 9.1 and the Block B system), structural tie-in/mat stiffening, or superstructure articulation and re-jacking provisions.
   - **Superstructure Impact Assessment**: Comprehensive evaluation of secondary stresses, slab cracking risks, partition damage, and expansion joint integrity between Block C and the shared podium under 0.61 to 2.35 inches of differential settlement.

2. **Required from General Contractor (Rowan Bay Constructors / Steven Kendrow / Marcus Whitfield)**:
   - **Continuous Bi-Weekly Surveying**: Maintain precise leveling on MP-1 through MP-12 closed on BM-SITE-A1 and report data within 24 hours of each round.
   - **Superimposed Load Hold on Block C**: In strict compliance with Spec 31 20 00 Article 3.6.B, immediately halt placement of non-essential superimposed dead loads (masonry, permanent MEP plant, stored construction materials) on Block C.
   - **Article 3.6.B Non-Conformance Notice**: Issue formal contractual notification acknowledging settlement threshold consumption under an accelerating trend.

3. **Coordination with Level-3 Concrete Placement Hold-Point (07/22/2026)**:
   - In accordance with Rachel Marlbeck’s directive of 07/06/2026, permanent work cannot proceed without written verification. 
   - Project Engineer Adrian Vance and Thornbury State University must withhold the Level-3 concrete placement on 07/22/2026 unless the SEOR provides an interim structural engineering certification confirming that Block C is structurally isolated/decoupled such that ongoing clay settlement induces no adverse stresses, load shedding, or cracking in the shared Level-3 elevated podium framing.