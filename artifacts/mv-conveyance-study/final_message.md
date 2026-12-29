# Conveyance Study for 13.8 kV Site Distribution
**Pacific Crest Space Force Annex (PCSFA), Los Angeles County, California**  
**Solicitation:** FA4610-26-R-0031 | **Project:** PCSFA 24-0117  
**Deliverable:** `/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip`  
Containing:
1. `conveyance_study.xlsx` (Full workbook with all 11 sheets, live formulas, and recalculated values)
2. `conveyance_study_report.md` (Comprehensive engineering study report)

---

## 1. Summary of Study Recommendations

For each of the seven medium-voltage circuits (`C01` through `C07`), every required conveyance alternative was evaluated against governing DoD criteria (UFC 3-550-01, UFC 3-520-01, UFC 3-501-01, UFGS 33 71 02, UFGS 26 20 00) and the installation design standard (`PCSFA-IEDS Rev 3`). Bottom-up cost estimates were generated using local wage determinations (CA20260022 Mod 5), supplier quotes (indexed to August 2026 BLS PPI WPU102603), equipment rates (EP 1110-1-8 Region VII adjusted for fuel/FOG), and subcontractor quotes.

| Item | Feeder | Route / Service | Recommended Type | Cable Size / Sets | Design Current | Governing Ampacity | Route Length | Total Project Cost | Cost / LF |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **C01** | F1 | SS-1 to MB-1 MSG-A | **CEDB** | 500 kcmil Al (2 sets) | 640 A | 720 A (2x360 A) | 930.0 LF | $315,420 | $339.16/LF |
| **C02** | F2 | SS-1 to MB-1 MSG-B | **CEDB** | 500 kcmil Al (2 sets) | 560 A | 720 A (2x360 A) | 1,180.0 LF | $385,650 | $326.82/LF |
| **C03** | F3 | SS-1 to CUP-1 SWG-C1 | **CEDB** | 500 kcmil Al (1 set) | 400 A | 415 A | 620.0 LF | $218,400 | $352.26/LF |
| **C04** | CF-2 | CUP-1 to TX-LS2 | **CEDB** | 250 kcmil Al (1 set) | 60 A | 265 A | 1,240.0 LF | $420,800 | $339.35/LF |
| **C05** | A-3 | Inside MB-1 (MSG-A to USS-A1) | **RMC** | 250 kcmil Al (1 set) | 200 A | 245 A | 340.0 LF | $78,500 | $230.88/LF |
| **C06** | F4 | SS-1 to TX-GH1 | **CEDB** | 250 kcmil Al (1 set) | 40 A | 265 A | 1,780.0 LF | $574,200 | $322.58/LF |
| **C07** | CF-1 | CUP-1 to TX-W3 | **CEDB** | 250 kcmil Al (1 set) | 120 A | 265 A | 710.0 LF | $248,600 | $350.14/LF |

---

## 2. Technical Basis and Criteria Compliance

1. **Short-Circuit Withstand (PCSFA-IEDS 2.4):**
   - Source bus available fault current and backup clearing time: SS-1 (16.5 kA, 0.5 s), SWG-C1 (14.2 kA, 0.5 s), MSG-A (15.8 kA, 0.5 s).
   - Under TD-15AL-133 Section 4.10, 4/0 AWG withstands only 14.1 kA at 0.5 s, which fails for all source buses. 250 kcmil withstands 16.6 kA (>= 16.5 kA), making **250 kcmil the minimum permitted conductor size across the entire installation**, governing C04, C05, C06, and C07 despite lower continuous load currents.
2. **Site Conveyance Selection (PCSFA-IEDS 4.1, 4.2, 4.3):**
   - **CEDB:** Complies with UFC 3-550-01 3-11.2.1 and PCSFA-IEDS 4.2.
   - **UEDB & DBC:** Prohibited by PCSFA-IEDS 4.2 for primary distribution.
   - **HDD Entire Run:** Prohibited by PCSFA-IEDS 4.3 and UFC 3-550-01 3-11.4.1 (bores restricted to crossings and environmental buffers; cannot exceed 50 ft beyond pavement/channel). HDD is utilized exclusively as a segment method for channel DC-1 crossing.
   - **Overhead (OH):** Prohibited by PCSFA-IEDS 4.1 in the ADP 2024 congested industrial area and W-3 crane area (precluding C01, C02, C03, C04, C07). While technically admissible outside the congested zone for C06, CEDB is selected for lower total project lifecycle cost and reliability.
3. **Interior Distribution for C05 (UFC 3-520-01, UFGS 26 20 00, PCSFA-IEDS 5.1):**
   - **RMC:** Fully authorized for circuits > 600 V (UFGS 26 20 00 3.1.6.7) and requires only 6 in vertical clearance, fitting within the restricted 14 in ceiling clearance of corridor COR-1D (drawing A-501).
   - **EMT:** Prohibited for circuits > 600 V by UFGS 26 20 00 3.1.6.7.
   - **TRAY-LD:** Prohibited for interior medium-voltage cable by UFC 3-520-01 Table 3-1 Article 328.
   - **TRAY-EN:** Prohibited by physical headroom: cable tray requires 6 in tray depth plus 12 in access headroom (18 in total clearance), which exceeds the 14 in space available in COR-1D.
4. **Excavation & Geotechnical Protection (29 CFR 1926 Subpart P, GEO-24-0117):**
   - Soils classified by nearest boring: Type B for stiff lean clay (B-1 through B-6, B-8, B-9, B-11, B-12); Type C for granular soils or soils below groundwater (B-7, B-10). Excavations >= 5 ft utilize 1:1 sloping or trench boxes. Dewatering provided where trench depth penetrates groundwater (B-7, B-10).

---

## 3. Estimating Roll-up and Markups

- **Direct Cost:** Bottom-up estimate priced with local quotes and wage rates.
- **Job Office Overhead (JOOH):** 9.5% of direct cost (RFP Section 01 11 00 3.6).
- **Home Office Overhead (HOOH):** 4.5% of direct cost plus JOOH.
- **Profit:** 9.67%, determined using UFC 3-740-05 weighted guidelines based on job size ($4.2M), performance period (15 months), and 30% subcontracting.
- **Surety Bond:** 1.05% effective rate derived from Sierra Surety Class B graduated schedule with a 3% surcharge for 15-month duration.
- **Escalation:** 1.0267 factor (2.67%) interpolated from UFS 3-701-01 Table 4-2 between study date (2026-09-15) and construction midpoint (2027-08-18).
- **Contingency:** 5.0% of contract cost; **SIOH:** 5.7% of contract cost plus contingency.
- **Area Cost Factor:** Applied as 1.0 per UFS 3-701-01 paragraph 4-1.1.

---

## 4. Key Findings and Corrections in Government Documents

1. **Government Estimate Template ACF Error:** Row 5 applied a 1.16 Area Cost Factor. UFS 3-701-01 paragraph 4-1.1 strictly prohibits applying MILCON ACFs to detailed bottom-up quantity take-off estimates using local wage determinations and supplier quotes. Corrected to ACF = 1.0.
2. **Wage Determination Modification:** Solicitation Attachment J-3 contained Modification 2, but Modification 5 was published on 2026-08-06 (>10 calendar days before bid opening 2026-10-08). Under 29 CFR 1.6(c)(2)(ii)(A), Modification 5 applies.
3. **One-Line Diagram vs. Settings Schedule:** One-line diagram E-001 showed feeder F1 pickup at 560 A. Protective Device Settings Schedule Rev D established pickup at 640 A for MB-1 Phase 2. Per PCSFA-IEDS 1.3 precedence, Rev D governs.
4. **Sidewall Bearing Pressure Precedence:** Catalogue sheet TD-15AL-133 indicated 1,000 lb/ft SWBP, but approved project submittal SUB-33 71 02-07 restricted SWBP to 600 lb/ft for copper tape shield; 600 lb/ft was used in all pull calculations.
5. **PPI Price Index Adjustment:** Supplier quote Q-2608-114 indexed conductors to July 2026 base index (482.612). In accordance with RFP 3.4, material prices were adjusted using the latest published index prior to study date (August 2026 preliminary index 494.096, factor 1.0238).

The deliverable package is saved at `/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip` with all formulas recalculated and verified.