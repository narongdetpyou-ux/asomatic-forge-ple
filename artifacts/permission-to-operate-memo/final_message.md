### Summary of Deliverables and Review Findings

#### 1. Formal Memorandum Deliverable
* **Deliverable Path:** `/filesystem/Corwyn_PTO_Memo.docx`
* **Recipient:** Lena Kovalchuk, Shift Supervisor, System Operations Center (SOC)
* **Author / Sign-Off:** Reviewing Field Engineer, P.E. (M. Halbrook, P.E., AFE-1042 / Alleron Lic. #PE-1042), DER Program Office, with concurrence by S. Rennick, Commissioning Coordinator.
* **Date of Record:** July 14, 2025
* **Project Reference:** Corwyn Office Complex PV (Interconnection Application PXA-2023-0629, Feeder ALN-072, 13.2 kV, 700 kW AC export).

---

### Key Determination & Engineering Basis

#### A. Core Determination
**Permission to Operate (PTO) CAN issue on August 4, 2025**, the date requested by Corwyn Realty Partners.

An exhaustive audit of the project record as of July 14, 2025, demonstrates that **nothing on the record stands in the way** of PTO issuance. All prerequisites established under Article 6.2 of the Interconnection Service Agreement (`ISA-Corwyn-Office-Complex`), DIS-01 Rev 4, TCS-02, DPS-07 Rev 2, and ENG-PRC-014 Rev 3 are fully satisfied. Corwyn Realty Partners has no outstanding non-compliances, financial defaults, or documentation cures to settle.

#### B. Matters Under Separate Review (Explicitly Carved Out)
In accordance with established governance, four matters are under separate review outside this memorandum's scope:
1. **RTU and POI Recloser Installation, Configuration, and Commissioning Tests:** Administered by SCADA/EMS Engineering (Marcus Deele) and Distribution Protection Engineering (Nolan Achterberg, P.E.). (*Record finding: Both groups completed and accepted field testing on 07/08/2025 per TCS-02 §3.6/§6 and DPS-07 §6.2.*)
2. **POI Recloser Protection Settings & Coordination Study:** Developed and maintained by Distribution Protection Engineering outside these records. (*Record finding: Settings sheet and protection review signed off 06/18/2025 by N. Achterberg, P.E. per DPS-07 §5.1.*)
3. **Queue Position Tracking:** Administered by Meera Vellanki under weekly queue reports. (*Record finding: Active queue report confirms active status at "commissioning" with no holds.*)
4. **System Impact Study & Conditions:** Administered by Ivo Grantham's DER Planning Group outside these records. (*Record finding: All study conditions were incorporated into the executed ISA.*)

#### C. Verified Conditions Precedent on the Record (as of 07/14/2025)
* **AHJ Final Electrical Approval:** City of Wrenford Department of Inspections (Permit WEP-25-0317; Chief Electrical Inspector Dolores Achebe) signed the Certificate of Final Approval on 07/02/2025 with zero corrections, certifying the installation for utility parallel operation.
* **Certified Equipment Listing:** Five (5) Vexlar VX-140C canopy inverters (140 kW AC each, 700 kW AC aggregate, 480 V 3-phase) verified on Alleniom Certified Equipment List `CEL-2025-Q2` (Inverters, Row 18) with Certificate of Conformance `VX-CC-25-0522` (UL 1741-SB; IEEE 1547-2018 Category III) on file.
* **Canopy Electrical Installation:** Brantley Electric Drawing E-201 Rev C (`PXA-2023-0629_Corwyn_Canopy_Cable_Schedule.xlsx`, prepared by K. Osei) confirms code-compliant conductor sizing and routing from canopy inverters INV-C1–C5 to PV switchboard SWBD-PV.
* **Utility Witness Testing:** Conducted on-site on 07/08/2025 under switching order DO-2025-0677 by M. Halbrook, P.E. Witness Test Record `WT-0629-01` confirms all test points PASSED: over/undervoltage, over/underfrequency, Category III ride-through curves, visible-break disconnects, anti-islanding trip (output fell to zero in 0.39–0.46 s, well within the 2.0 s limit), and reconnection delay timing (301–304 s, exceeding the 300 s minimum).
* **Primary Revenue Metering:** Alleniom Metering installed and tested primary meter `RM-0629` on 07/08/2025; bidirectional delivered/received registers verified.
* **Telemetry & SCADA:** Company RTU point-to-point test verified and accepted 07/08/2025. Live SOC telemetry was formally confirmed active by Shift Supervisor Lena Kovalchuk on 07/08/2025. The project is not on the SOC PTO-Hold Log.
* **Commercial & Tariff Standing:** Construction Work Order Payment Ledger shows zero open balances or default notices (Tariff §12.5). The on-hold report (`2025-07-14_On_Hold_Queue_Report.xlsx`) confirms zero holds for Corwyn, and the active queue report (`2025-07-14_Active_Queue_Report.xlsx`) lists Corwyn in good standing. No withdrawal notices are on file (Tariff §12.4).
* **Customer Written Request:** Formal written PTO request submitted 07/10/2025 by Nadia Ferreira-Holt, Director of Property Operations.

#### D. What Stands in the Way, Required Actions, and Responsible Parties
* **Deficiencies Standing in the Way:** None.
* **Settlements Required by Corwyn Realty Partners:** None prior to August 4, 2025.
* **Go-Live Operational Sequencing on August 4, 2025:**
  1. **SOC Dispatch (Lena Kovalchuk):** Issue the formal written Permission to Operate notice to Corwyn Realty Partners effective 08/04/2025 (ISA Article 6.2).
  2. **Corwyn Realty Partners Operating Representative (Nadia Ferreira-Holt / Brantley Electric):** Establish contact with the SOC Generation Dispatch Desk on the morning of 08/04/2025 at (612) 555-0827 to confirm facility operating readiness (ISA Article 8.1).
  3. **SOC Generation Dispatch & Distribution Operations:** Supervise first parallel operation via SCADA remote control of the utility POI recloser in accordance with ISA Article 6.3 and DPS-07 §6.3.

---

### 2. OpenProject Work Package Deliverable
* **Project:** DER Program Backlog Review (Project ID: `3`)
* **Work Package ID:** `47`
* **Subject:** `PTO Determination: Corwyn Office Complex PV (PXA-2023-0629)`
* **Type:** Task (Type ID: `1`) | **Priority:** High (Priority ID: `9`)
* **Assignee:** Lena Kovalchuk (User ID: `13`)
* **Dates:** Start: `2025-07-14` | Due: `2025-08-04`
* **Content:** Detailed determination statement, complete milestone checklist verifications, demarcation of the four separate-review matters, and the operational responsibilities for go-live on 08/04/2025.