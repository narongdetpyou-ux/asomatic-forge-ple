# Device Takeoff and Priced Bill of Materials Summary

**Project:** Meridian Data Center — Phase 1, Data Hall 1 (`MDC-2026-014`)  
**Deliverable:** `/filesystem/final_batch4__electrical_task17_ec_0205_d100__blind/output/submission.zip`

The deliverable package has been assembled, verified against all project requirements, and archived in `/filesystem/final_batch4__electrical_task17_ec_0205_d100__blind/output/submission.zip`.

---

### Contents of `output/submission.zip`

1. **`takeoff.csv`**
   - Contains exact device type mark counts derived from drawing sheets `E-001`, `E-201`, `E-202`, `E-203`, `E-204`, `E-211`, `E-231`, `E-232`, `E-233`, along with the governing provisions of `ADD-02` and sheet keynotes.
   - All scheduled type marks from `E-002` are accounted for (`R1`–`R8`, `J1`, `P1`, `F1`–`F6`, `D1`).

2. **`locations.csv`**
   - Reports device counts aggregated by parent/enlarged sheet, type mark, structural grid bay (e.g. `A1`, `B2`, etc., determined per E-001 Legend Notes 6 & 7), and condition (`DRY-STUD`, `DRY-MASONRY`, `RATED-2HR`, `DAMP`, `CEILING`, `ACCESS-FLOOR`, `EMERGENCY`, `IG`).

3. **`bom.csv`**
   - Structured with two distinct row types:
     - **Attribution rows**: specify line item, description, type mark (`for_type_mark`), condition, required quantity, unit price based on the project price list volume break band for required quantity, and extended price.
     - **Purchase rows**: specify `(PURCHASE)` under `for_type_mark` and `(STOCK)` under `condition`, with quantities incorporating the Owner's required 5% spare stock rounded up to the nearest whole carton per `price_list_2026Q2.md`.
   - Incorporates assembly requirements from Divisions 26 05 33, 26 20 00, 28 31 76, and 07 84 00 (including intumescent firestop pads on 2-hour rated partitions, isolated ground conductors, and while-in-use weatherproof accessories).

4. **`register.csv`**
   - Itemizes compliance for every clause (`E-01` through `E-22`) defined in `criteria/takeoff_criteria_manual.md`, citing governing documents and verification details.

5. **`basis.md`**
   - Details the engineering basis of estimate: counting conventions C1–C9, drawing sheets referenced, resolution of addenda (`ADD-02`), condition assignments correlated to `A-102` wall types and wet/damp boundaries, assembly selections, spare stock methodology (5%), and carton packaging rules.

---

### Key Verification & Compliance Results
- **Validation**: Verified with internal check script (`calc/check.py`) confirming `MISSES 0`.
- **Engineering Discipline Records**: Maintained in `calc/inputs.csv` (source document citations and quotes) and `calc/conditions.csv` (compliance verification register).