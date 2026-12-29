# Supplemental Review Memo of Record: Bramwick Commons Solar (Feeder ALN-214)

**Deliverable Issued:**  
`/filesystem/Bramwick_Commons_Screen_Memo.docx`  
*(Document Number: `IS-BRAM-2025-07-14`, superseding `IS-BRAM-2025-06-25 Rev v1`)*

---

### Key Technical Findings & Procedural Audit

1. **Defects Identified in Earlier Memo (`IS-BRAM-2025-06-25 Rev v1`):**
   - **Prohibited Overnight Minimum Load:** Memo v1 extracted a feeder minimum load of **1.10 MW (1,100 kW)**, which occurred on Sunday, March 23, 2025 at **03:45:00 AM** (overnight). *SRP-3 Rev 3 §4* explicitly prohibits overnight minimums:  
     > *"For solar DER, the minimum load used in this screen shall be the minimum load within the daytime window 10:00–16:00, determined from feeder AMI interval data. The absolute overnight minimum shall NOT be used."*
   - **Non-Conforming Cadence:** Memo v1 evaluated 60-minute interval averages rather than the mandated 15-minute intervals aligned to AMI collection cadence (*SRP-3 Rev 3 §4*).
   - **Non-Conforming Data Window:** Memo v1 evaluated an ad-hoc window (06/24/2024–06/24/2025) rather than the most recent complete twelve (12) calendar months (07/01/2024–06/30/2025).

2. **Authoritative Recomputation from AMI Interval Data (`ALN-214_AMI_Interval_Load_Export.xlsx`):**
   - **Baseline Dataset:** 35,040 consecutive 15-minute intervals covering July 1, 2024 through June 30, 2025 (zero missing intervals; zero outage/switching exclusions).
   - **Daytime Window Evaluated:** 8,760 intervals with start times between 10:00:00 and 15:45:00 inclusive (24 intervals/day across 365 days; 9,125 intervals including 16:00:00).
   - **True Daytime Feeder Minimum Load:** **2,400 kW (2.40 MW)**, observed on **February 12, 2025 at 11:30:00 AM**. *(Secondary minimums: 2,418 kW on 01/25/2025 10:00 AM; 2,433 kW on 01/26/2025 10:00 AM).*
   - **Screen D Demand vs. Capacity:** Requested solar nameplate capacity of **1,800 kW (1.80 MW)** against the 2,400 kW daytime minimum load yields a penetration ratio of **75.0% ≤ 100.0%**.
   - **Screen D Call:** **PASS** (Reverses Memo v1 failure).

---

### Screen-by-Screen Determinations of Record (SRP-3 Rev 3 §3 & §4)

| Screen | Governing Code & Clause | Baseline / Limiting Criterion | Demand (Proposed) | Capacity / Limit | Ratio (%) | Determination |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **Screen A** | SRP-3 §3 / DIS-01 | Feeder Published Available Hosting Capacity | 1.80 MW aggregate DER *(0 kW exist + 0 kW queue)* | 4.90 MW *(HCM-2024-Q2, ALN-214 12.47 kV Pure Gen)* | **36.7%** | **PASS** |
| **Screen B** | SRP-3 §3 / Planning | Steady-State Voltage Rise & Flicker Limit | 1.80 MW export | Feeder study dated 12/2023 *(<24 months old; ±2.5% V, IEEE 1453)* | **Pass** | **PASS** |
| **Screen C** | SRP-3 §3 / DPS-07 | 87.5% Protective Device Interrupting Rating | Smart inverter fault current *(1.1–1.2× rated)* | Feeder switchgear & recloser interrupting headroom | **Pass** | **PASS** |
| **Screen D** | SRP-3 §4 (AMI 15-min) | 100% Feeder Daytime Minimum Load (10:00–16:00) | 1.80 MW requested | 2.40 MW feeder daytime minimum load *(02/12/2025 11:30 AM)* | **75.0%** | **PASS** |
| **Screen E** | SRP-3 §3 Substation | Reverse Power Flow into Substation Transformer | 1.80 MW peak solar export | 2.40 MW min feeder load *(+600 kW forward import maintained)* | **0.0% Rev** | **PASS** |

---

### Governing Disposition & Ordered Case Actions

Because **all five supplemental review screens (A through E) PASS**, the procedure dictates the following disposition and administrative actions:

1. **Advance Without Study Agreement:** The requirement to execute a System Impact Study Agreement is **RESCINDED in its entirety**. The application is approved to advance directly without study delay or study fees.
2. **Supersede Memo v1 in the File of Record:** Screening Memo `IS-BRAM-2025-06-25 Rev v1` is formally **SUPERSEDED** pursuant to *SRP-3 Rev 3 §4 and §6(f)*. Case management shall affix a *"SUPERSEDED BY IS-BRAM-2025-07-14"* cancellation stamp to the v1 cover in the project file.
3. **Queue Database Correction:** Case handling personnel shall immediately clear the `"failed-screen"` flag on Feeder ALN-214 in the ICQ tracking system and release the administrative hold on the PXA record.
4. **Advance to Interconnection Service Agreement (ISA) Scoping:** Advance directly to ISA drafting and standard protective scoping under *DIS-01 Rev 4 Category 3* (medium-scale solar, 1 MW–5 MW) and *TCS-02* telemetry integration requirements (utility-owned RTU and live SCADA monitoring).
5. **Applicant Notification:** Transmit a formal determination letter to Bramwick Commons Solar LLC enclosing `Bramwick_Commons_Screen_Memo.docx`, withdrawing the Study Agreement offer, and providing the schedule for ISA tender.