# Building 4410: Division 26 Project Specifications & Electrical Design Basis (Final Submittal)

Harlan Sato Engineers LLC — Architect-Engineer / Electrical Designer of Record  
Project: Company Operations Facility (COF), Building 4410, Fort Calder, Georgia  
Contract: W912XX-27-C-0418 (PN 90417)

---

### Deliverable Summary

The final submittal package has been generated, verified, and delivered to `/filesystem/final_batch4__electrical_task8_electrical_specs__blind/output/submission.zip` (and duplicated at `/filesystem/output/submission.zip`). The archive contains:

1. **`specs/`** — Complete Division 26 project specification sections tailored from the August 2026 Unified Facilities Guide Specifications (UFGS) for an Army design-bid-build project, retaining guide specification text, tailored to Army requirements, resolving brackets and specifier notes, and formatted strictly per UFS 1-300-02:
   - `specs/26 05 73.docx` — POWER SYSTEM STUDIES
   - `specs/26 20 00.docx` — INTERIOR DISTRIBUTION SYSTEM
   - `specs/26 24 13.docx` — SWITCHBOARDS
   - `specs/26 32 15.docx` — ENGINE-GENERATOR SET, STATIONARY (STANDBY)
   - `specs/26 36 23.docx` — AUTOMATIC TRANSFER SWITCHES
   - `specs/26 51 00.docx` — INTERIOR LIGHTING

2. **`design_basis.xlsx`** — Complete electrical design basis workbook containing seven fully-populated sheets:
   - **`Sections`**: Record of each delivered section number, full title, and project basis.
   - **`Feeders`**: 17 feeder runs sized per FDB-01, CDS-7, and RDS-1 using routed lengths from the IFC4 coordination model (`BLDG4410-E_RevC.ifc`), detailing route length, parallel sets, conductor size, raceway trade size, voltage drop percentage, and raceway fill percentage (all meeting IES-26 4.6 and 4.7 limits).
   - **`ShortCircuit`**: 11 buses (MSB, HM1, H1A, H2A, ATS-E, HE1, ATS-L, LP1A, LP2A, LC1, LE1) analyzed using complex impedance per-unit method under Design Directive DD-03 and utility data UP-4410 Rev 2 (1000 kVA transformer, 250 MVA primary fault), with motor contributions and specified equipment ratings (minimum 25 kA at MSB, 22 kA at HM1, 18 kA at 480 V branch panels/ATSs, and 10 kA at 208 V panelboards).
   - **`Photometric`**: All 36 interior spaces from the BIM coordination model, evaluated per PCB-01 using LM-63 candela table zonal flux integration, point-by-point direct illuminance, and room surface interreflections (A-601 reflectances). Verified against IES-26 11.6 illuminance/uniformity targets and IES-26 11.7 whole-building lighting power density limit (< 0.285 W/ft²).
   - **`StepLoad`**: Standby engine-generator GEN-1 step-load sequence evaluated per GSB-01 and data sheet GEN-1 (187.5 kVA, Xd'' = 0.12 p.u.). Optimal 3-step sequence satisfying all IES-26 10.7 limits (maximum voltage dip ≤ 15%, recovery ≤ 3.0 s, frequency deviation ≤ 5%):
     - *Step 1*: ATS-L Life Safety emergency loads (`EGRESS-LTG`, `FIRE-ALARM`, `COMM-MNS`, `ELEV-CTRL`): 40.0 kVA start, 2.50% voltage dip, 0.80 s recovery.
     - *Step 2*: ATS-E Large motor loads (`AHU-1`, `AHU-2`): 189.0 kVA start, 10.55% voltage dip, 1.44 s recovery.
     - *Step 3*: ATS-E Remaining optional standby loads (`CHWP-1`, `CHWP-2`, `EF-1-4`, `RECEPT-HE1`): 137.8 kVA start, 7.69% voltage dip, 1.22 s recovery. Total running load = 115.2 kW (76.8% of 150 kW standby rating).
   - **`Register`**: 25 binding governing requirements compiled across UFC 1-200-01, UFC 3-501-01, UFC 3-520-01, IES-26 Rev 4, OPR Rev B, and SOW W912XX-27-C-0418.
   - **`Findings`**: 5 identified discrepancies in furnished contract documents and coordination model, including Feeder LE1 raceway undersizing in BIM (1.25 in EMT yielded 51.3% fill; corrected to 1.5 in EMT with 37.7% fill), Feeder MSB 35% submittal conductor downsizing, UP-4410 Rev 1 transformer sizing supersession, orphaned H2A-REVB BIM raceway omission, and OPR Rev A grounding resistance correction to 10 ohms.