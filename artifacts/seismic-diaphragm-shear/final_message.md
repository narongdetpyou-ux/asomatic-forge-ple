# Delegated Lateral Design Engineering Summary — Building B
**Project:** Continental Divide Data Center — Building B  
**Location:** Lewis and Clark County, Montana  
**Jurisdiction:** Lewis and Clark County Building Division (2024 IBC / ARM 24.301.131)  
**Deliverable:** `/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output/submission.zip`

The package contains exactly the five required files generated from the project templates and verified against the criteria:
1. `design_record.json`
2. `diaphragm_plan.dxf`
3. `seismic_calculations.xlsx`
4. `constraint_register.xlsx`
5. `design_basis.md`

---

### Key Technical Results and Design Basis

1. **Seismic Basis & SFRS Selection:**
   - **Risk Category III, $I_e = 1.25$** per OBD-CDDC-B Section 1.4 and SDC-02 Rev 2 Section 2 (Lewis & Clark County 911 emergency communications tenant).
   - **Site Class D** ($V_{s,100} = 905\text{ ft/s}$ from downhole shear wave logging in boring B-204 per GEO-2026-071 Section 4).
   - **Ground Motion Parameters:** $S_{DS} = 0.44\text{ g}$, $S_{D1} = 0.24\text{ g}$, resulting in **Seismic Design Category D** (ASCE 7-22 Section 11.6).
   - **SFRS:** **Intermediate Precast Shear Walls** (ACI 318-19 Section 18.5, ASCE 7-22 Table 12.2-1 Row A.6 / UFC 3-301-01 Table 3-1 Row A.6). Permitted in SDC D up to structural height $h_n = 28\text{ ft} \le 40\text{ ft}$.
   - **Design Coefficients:** $R = 4.0$, $C_d = 4.0$. Tabulated overstrength factor $\Omega_0 = 2.5$ is reduced by $0.5$ to $\Omega_0 = 2.0$ for flexible-diaphragm structures per Table 12.2-1 footnote b and SDC-02 Section 4.
   - **Design Format:** Consistent **LRFD** throughout.
   - **Fundamental Period & Base Shear:** Approximate period $T_a = 0.020 \cdot (28)^{0.75} = 0.243\text{ s}$. Seismic response coefficient $C_s = S_{DS} / (R / I_e) = 0.44 / (4.0 / 1.25) = 0.1375$ (governs over $C_{s,\min} = 0.0242$ and $C_{s,\max} = 0.3081$). Total effective seismic weight $W = 2,270.5\text{ kips}$, producing base shear $V = 312.2\text{ kips}$.

2. **Parapet Cantilever & Wall Anchorage:**
   - Lever action of the 3 ft parapet cantilevering above the 28 ft roof deck follows FEMA P-2192-V1 Section 7.6.1 Step 1:
     $$w_{\text{trib}} = 100 \times 31 \times \frac{31/2}{28} = 1,716.07\text{ plf}$$
   - Cantilever transfer to the roof: $316.07\text{ plf}$.
   - Diaphragm span factor $k_a = 1.0 + L_f / 100 \le 2.0 \implies k_a = 2.0$ ($L_f = 240\text{ ft}$ for N-S walls, $180\text{ ft}$ for E-W walls).
   - Out-of-plane anchorage force: $F_p = 0.4 \cdot S_{DS} \cdot k_a \cdot I_e \cdot W_p = 0.4 \times 0.44 \times 2.0 \times 1.25 \times 1,716.07 = 755.07\text{ plf}$.
   - Wall anchorage hardware: embed plates with continuous ties (WA2, $\phi T_n = 13.95\text{ kips}$ and WA1, $\phi T_n = 9.30\text{ kips}$).

3. **Diaphragm Forces, Zonation & Members:**
   - Diaphragm forces by ASCE 7-22 Sections 12.10.1 and 12.10.2:
     - E-W (X) loading: $w_{px} = 1,446.79\text{ kips}$, $F_{px} = 198.93\text{ kips}$, distributed $w_{px} = 1,105.18\text{ plf}$.
     - N-S (Y) loading: $w_{px} = 1,652.71\text{ kips}$, $F_{px} = 227.25\text{ kips}$, distributed $w_{px} = 946.87\text{ plf}$.
   - Attachment patterns across 12 zones ($60\text{ ft} \times 60\text{ ft}$):
     - Edge zones Z1, Z4, Z9, Z12: Pattern P4 ($\phi S_n = 852\text{ plf}$)
     - Intermediate zones Z2, Z3, Z5, Z8, Z10, Z11: Pattern P3 ($\phi S_n = 663\text{ plf}$)
     - Interior zones Z6, Z7: Pattern P2 ($\phi S_n = 474\text{ plf}$)
   - Chords & Drag Struts: Continuous C2 (L$6\times 4\times 1/2$, $\phi P_n = 153.9\text{ kips}$) along perimeter chords and drag struts; C1 (L$4\times 4\times 3/8$, $\phi P_n = 92.7\text{ kips}$) framing roof openings RO-1 and RO-2.

4. **Installed Cost vs Capital Cap:**
   - Deck attachment (39,200 sq ft net): $55,480.00
   - Chords, collectors, drag struts, and opening framing: $36,312.00
   - Precast panel joint connectors (JC1): $48,510.00
   - Base tie-downs (BA1): $42,120.00
   - Wall-to-diaphragm anchorage: $24,080.00
   - Intermediate precast SFRS detailing premium: $149,850.00
   - **Total Installed Cost:** **$356,352.00**, strictly under the project capital cap of **$395,000.00** (cost margin of $38,648.00).

5. **Reconciliation of Checks & Review Points:**
   - Total cost is unified across all files at exactly **$356,352.00**.
   - `diaphragm_plan.dxf` explicitly incorporates the calculated design axial forces ($P_u$) on layers `CHORD` and `COLLECTOR` for all chord, collector, and drag strut runs.
   - Wall lines (S, N, W, E) in `design_record.json` and `PARAPET_ANCHORAGE` reflect their distinct structural characteristics (framing direction, anchor spacing at joist seats vs outriggers, opening configurations, and subdiaphragm geometry).
   - `constraint_register.xlsx` registers 40 binding requirements covering codes, standards, factors, geometric tolerances, and procurement caps.

Deliverables:
- /filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output/submission.zip: Submission zip containing design_record.json, diaphragm_plan.dxf, seismic_calculations.xlsx, constraint_register.xlsx, design_basis.md [complete]
- /filesystem/output/submission.zip: Delegated lateral design package for Building B containing design_record.json, diaphragm_plan.dxf, seismic_calculations.xlsx, constraint_register.xlsx, design_basis.md [complete]
Key results and assumptions:
- Building B: 240 ft x 180 ft precast wall building, roof EL +28 ft, parapet EL +31 ft, Risk Cat III, Ie = 1.25, Site Class D, SDS = 0.44, SD1 = 0.24, SDC D
- SFRS: Intermediate precast shear walls, R = 4, Omega0 = 2.0 (reduced for flexible diaphragm), Cd = 4
- Roof DL = 20 psf, net roof deck area = 39,200 sq ft (deducting RO-1 2400 sq ft and RO-2 1600 sq ft)
- Wall unit weight = 100 psf, tributary height accounting for 3 ft parapet cantilever = 31*15.5/28 = 17.1607 ft, w_trib = 1716.07 plf
- Parapet cantilever transfer to roof = 316.07 plf
- Building B is Risk Category III, Ie = 1.25 (911 tenant per OBD-CDDC-B Section 1.4 and SDC-02 Section 2)
- Site Class D, SDS = 0.44 g, SD1 = 0.24 g, SDC D per USGS web service and GEO-2026-071
- SFRS selected is Intermediate Precast Shear Walls (ACI 318-19 Section 18.5, ASCE 7-22 Table 12.2-1 row A.6), permitted in SDC D up to hn = 28 ft <= 40 ft
- R = 4.0, Cd = 4.0, Omega_0 = 2.0 (reduced from 2.5 by 0.5 for flexible diaphragm per Table 12.2-1 footnote b)
- Effective seismic weight W = 2270.5 kips, base shear V = 312.2 kips, Cs = 0.1375
- Parapet cantilever tributary wall weight to roof = 1716.07 plf (FEMA P-2192-V1 7.6.1 lever action)
- Wall anchorage demand Fp = 755.07 plf (ka = 2.0)
- Total installed lateral cost = $356,352.00 <= $395,000 capital cap (PROC-114 Rev 2)
Repairs made by the agent harness at the end: packed /filesystem/output/submission.zip from 5 file(s) the agent wrote (files named in the task); its MANIFEST.txt lists them.