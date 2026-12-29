# Witness-Test Scope and Scheduling Package: Municipal DER Commissioning Batch
**Record Date:** July 14, 2025 (Prior to the August 15, 2025 Alleron Municipal League Response and September 10, 2025 APUC Briefing)  
**Governing Directives & Standards:** Standards Engineering DIR-2025-0627; Regulatory Affairs RA-2025-07-01; OpenProject Case #45; ENG-PRC-014 Rev 3 §3–§4; DIS-01 Rev 4 §6; TCS-02 Rev 1 §5; DPS-07 Rev 2; IEEE 1547.1-2020 / UL 1741-SB  
**Current Certified Equipment List Reference:** `CEL-2025-Q2` (effective April 30, 2025)  
**Primary Deliverable File:** `/filesystem/Municipal_Witness_Test_Package.docx` (filed also in Program Office commissioning folder: `/filesystem/Commissioning/Municipal/Municipal_Witness_Test_Package.docx`)

---

### 1. Batch Scope Reconciliation (as of 07/14/2025)

The initial municipal batch comprised six (6) candidate facilities submitting commissioning checklists with pre-marked waiver claims. As of July 14, 2025:
* **Tresbay Community Center Array** (560 kW, PXA-2025-0061): Formally withdrew its interconnection application and waiver request on **07/09/2025** (recorded in case tracking: *"Tresbay Community Center withdrew its request on 07/09/2025 and is out of this batch"*). **Status: OUT OF SCOPE.**
* **In-Scope Facilities (Exactly 5 Arrays):**
  1. **Cravenwood High School Array** (Cravenwood CSD, 860 kW, PXA-2024-0779)
  2. **Darnwick Elementary School Array** (Darnwick CSD, 640 kW, App #2024-M-018)
  3. **Holcott Public Library Array** (Town of Holcott, 510 kW, App #2024-M-022)
  4. **Lockmere Middle School Array** (Lockmere CSD, 720 kW, PXA-2024-0793)
  5. **Marden Falls Water Reclamation Facility Array** (City of Marden Falls, 980 kW, App #2024-M-009)

---

### 2. Certified Equipment List Carriage Determinations

Under **ENG-PRC-014 Rev 3 §3**, witness-test waiver eligibility applies **solely to equipment listed on the current edition** (`CEL-2025-Q2`) at the waiver date. Listings appearing solely on superseded editions (`CEL-2024-Q4`) do not confer eligibility (Corollaries 3 & 4), and grandfathering is strictly prohibited:

| Facility Name | Installed Inverter Make & Model | Total Inverter Capacity | Current CEL Status (`CEL-2025-Q2`) | Carriage Call | Witness-Test Requirement |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cravenwood High School** | Solmery Power SM-215K-3P (4 units) | 860 kW AC | **LISTED** (Row 6, UL 1741-SB, eff. 11/18/2024) | **CARRIED** | Waiver-Eligible (No Witness Test) |
| **Darnwick Elementary School** | Arvexa PV-750 (1 unit) | 640 kW AC | **NOT LISTED** (Absent from Q2-2025 and Q4-2024) | **NOT CARRIED** | **WITNESS TEST REQUIRED** |
| **Holcott Public Library** | Selvix SV-720 (1 unit) | 510 kW AC | **DELISTED** (Listed on superseded Q4-2024 Row 29; dropped Q2-2025) | **NOT CARRIED** | **WITNESS TEST REQUIRED** |
| **Lockmere Middle School** | Torvane Electric TE-180K (4 units) | 720 kW AC | **LISTED** (Row 14, UL 1741-SB, eff. 12/09/2024) | **CARRIED** | Waiver-Eligible (No Witness Test) |
| **Marden Falls WRF** | Solmery Power SM-245K-3P (4 units) | 980 kW AC | **LISTED** (Row 7, UL 1741-SB, eff. 01/27/2025) | **CARRIED** | Waiver-Eligible (No Witness Test) |

*Technical carriage details:*
* **Cravenwood High School:** The Solmery Power SM-215K-3P is fully certified under UL 1741-SB and carried on `CEL-2025-Q2`.
* **Darnwick Elementary School:** The Arvexa PV-750 is not carried on `CEL-2025-Q2` nor was it ever on `CEL-2024-Q4`. The pre-marked waiver checkbox on the checklist was an unverified developer copy-forward.
* **Holcott Public Library:** The Selvix SV-720 was dropped upon publication of `CEL-2025-Q2` due to non-renewal under UL 1741-SB Category II ride-through requirements. Per ENG-PRC-014 §3 Corollaries 3 & 4, superseded listings confer no eligibility.
* **Lockmere Middle School & Marden Falls WRF:** Torvane TE-180K and Solmery SM-245K-3P are both carried on `CEL-2025-Q2`.

---

### 3. System Operations Center (SOC) Release List (as of 07/14/2025)

Under **ENG-PRC-014 §4.3** and **TCS-02 §5**, commercial release for Permission to Operate (PTO) requires both:
1. Formal waiver or witness disposition executed by Standards Engineering (Evan Solberg).
2. Live, verified SCADA telemetry via utility-owned RTU.

* **Status as of 07/14/2025:** As the strict administrative record stands on 07/14/2025, **ZERO (0)** arrays can be released today by the SOC, because Standards Engineering has not yet affixed its formal signature to any waiver disposition (which remains with Standards Engineering and is not ours to make).
* **Immediate Operational Release Recommendations upon Standards Engineering Signature:**
  * **Lockmere Middle School (720 kW):** **IMMEDIATE RELEASE CANDIDATE.** Checklist Sections 1–6 are 100% PASS. Utility-owned RTU (asset `RTU-LKM-171-04`) is installed, point-to-point SCADA is verified (SCADA ticket `TKT-25-04188`), and live telemetry has been streaming continuously to the SOC since 06/17/2025 15:20. As soon as Standards Engineering signs the waiver disposition, the SOC can be instructed to release Lockmere Middle School immediately.
  * **Marden Falls WRF (980 kW):** Utility RTU is installed and SCADA verified per TCS-02 §5. Eligible for immediate SOC release upon waiver execution.
* **Withheld from Release:**
  * **Cravenwood High School (860 kW):** Inverter is carried, but Checklist Section 5 RTU telemetry is pending. Cannot be released to SOC until live telemetry is established.
  * **Darnwick Elementary School (640 kW) & Holcott Public Library (510 kW):** Inverters are NOT carried; mandatory witness testing and pending RTU telemetry must both be completed before SOC release.

---

### 4. Witness-Testing Specification (Darnwick Elementary & Holcott Public Library)

* **Governing Standards:** IEEE 1547.1-2020, DIS-01 Rev 4 §6, DPS-07 Rev 2, TCS-02 Rev 1.
* **Standardized Test Battery:**
  1. *Visual & Physical Inspection:* Disconnect switch visibility/lockability, signage, equipment grounding/bonding, nameplate verification.
  2. *Over/Under-Voltage Trip Verification (ANSI 27/59):* OV2 (V > 120%, ≤ 0.16 s), OV1 (110% < V ≤ 120%, ≤ 2.0 s), UV1 (70% ≤ V < 88%, ≤ 2.0 s), UV2 (V < 50%, ≤ 0.16 s).
  3. *Over/Under-Frequency Trip Verification (ANSI 81O/81U):* OF2 (f > 62.0 Hz, ≤ 0.16 s), OF1 (60.5 < f ≤ 62.0 Hz, ≤ 300 s), UF1 (58.5 ≤ f < 59.5 Hz, ≤ 300 s), UF2 (f < 56.5 Hz, ≤ 0.16 s).
  4. *Unintentional Anti-Islanding Trip:* Physical feeder separation under active generation (> 50% load); clearing time ≤ 2.0 s.
  5. *Cease-to-Energize & Reconnection Time Delay:* Reconnection hold-off timer verified for ≥ 300 seconds following restoration of normal grid voltage/frequency.
  6. *Ride-Through Validation:* Verification of UL 1741-SB Category II voltage and frequency disturbance profiles.
  7. *SCADA Telemetry Checkout:* Real-time verification of breaker status, trip alarms, and analog values (kW, kVAR, kV, PF) at the SOC console.
* **Roles & Responsibilities:**
  * *Testing Performer (Customer / EPC / Commissioning Agent):* Develops and submits test script, provides qualified electrical/relay personnel, supplies NIST-traceable calibrated test sets (Omicron/Doble), and operates plant equipment.
  * *Testing Witness (Alleniom Standards Engineering / Field Commissioning Engineer):* Observes testing, verifies parameters against approved coordination study, logs timestamps, confirms SCADA point indications with SOC, and executes the formal Witness-Test Disposition Form (`DIS-01-F3`).
* **Mandatory Prerequisites (Must Be on File Prior to Test Scheduling):**
  1. Approved site-specific witness-test plan (submitted ≥ 10 business days prior).
  2. Certified test equipment calibration records (within 12 calendar months).
  3. PE-stamped as-built single-line and three-line diagrams.
  4. Alleniom-approved protection coordination settings record.
  5. Signed AHJ electrical inspection sign-off / Certificate of Occupancy.
  6. Manufacturer Factory Acceptance Test (FAT) records and firmware documentation.
  7. Utility RTU physical installation, dedicated AC station power, and preliminary point-to-point SCADA checkout (TCS-02 §5).

---

### 5. Program Office Case Tracking Actions (OpenProject)

1. **Created Scheduling Item 1 (Work Package #47):**  
   *Title:* `Darnwick Elementary School Witness Test Scheduling` (Project 3, Type: Task, Priority: High). Tracks test procedure submission, prerequisite documentation, and field scheduling.
2. **Created Scheduling Item 2 (Work Package #48):**  
   *Title:* `Holcott Public Library Witness Test Scheduling` (Project 3, Type: Task, Priority: High). Tracks test procedure submission, prerequisite documentation, and field scheduling.
3. **Reconciled & Closed Master Batch Case (Work Package #45):**  
   *Title:* `Process the municipal witness-test waiver batch`. Updated with full batch determinations, confirmed alignment between package determinations and standing scheduling items (#47 and #48), and transitioned status to **Closed** (Status ID 12) with **100% Done**.

---

### 6. Deliverable Verification

* **Word Document Created & Filed:** `Municipal_Witness_Test_Package.docx` has been generated with complete engineering text, formatted metadata tables, determination matrices, test specifications, and approval blocks.
* **File Locations:**
  * `/filesystem/Municipal_Witness_Test_Package.docx`
  * `/filesystem/Commissioning/Municipal/Municipal_Witness_Test_Package.docx`
  * Uploaded to Nextcloud document store at `/DER_Program/Commissioning/Municipal/Municipal_Witness_Test_Package.docx`.