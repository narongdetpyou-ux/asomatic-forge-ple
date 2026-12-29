### Summary of Deliverables & Actions Taken

1. **Word Letter Reply Delivered**:
   - **File Path**: `/filesystem/Halbray_Backfeed_Reply.docx`
   - **Date of Review**: July 14, 2025
   - **Addressee**: Imogen Strathe, Project Manager, Halbray Community Solar LP
   - **Sender**: Alleniom Utilities, DER Program Office (Commissioning Coordinator S. Rennick, with Licensed Professional Engineer technical review concurrence)

2. **OpenProject Work Package Created**:
   - **Project**: DER Program Backlog Review (Project ID `3`)
   - **Work Package ID**: `#47`
   - **Subject**: *Halbray Field Solar Site 3 (PXA-2024-0002) — Pre-PTO Backfeed Prerequisites*
   - **Assignee**: S. Rennick (Commissioning Coordinator)
   - **Status / Priority**: New / High (Due: 2025-07-29)

---

### Key Engineering Determinations & Letter Summary

#### 1. Plain Determination on July 29, 2025 Energization
- **Can we energize on 07/29/2025?** **YES, CONDITIONALLY.**
- **The Basis**: Alleniom Utilities can energize the site’s 2,500 kVA step-up transformer (T-1) and 800 V ac collection switchboard (CSB-1) on **July 29, 2025**, **provided that** Halbray and its contractor clear the statutory municipal permit prerequisite and establish physical generation lockout prior to switching. 
- *Current Status on the Record (as of 07/14/2025)*: Energization cannot proceed unconditionally today because the mandatory Authority Having Jurisdiction (AHJ) electrical inspection sign-off has not yet been executed. However, because the final electrical inspection is booked for **July 24, 2025**, sufficient time exists for Halbray to satisfy this condition before July 29, 2025.

#### 2. What Stands in the Way on the Record, Governing Basis, and Required Actions
1. **AHJ Final Electrical Approval (Permit EP-25-0418)**:
   - *What Stands in the Way*: Absence of written Certificate of Final Electrical Approval / inspection sign-off on file.
   - *What It Rests On*: Kelloway Township Electrical Permit EP-25-0418, issued 05/12/2025 under NFPA 70 (NEC 2023 per Township Ordinance 2024-03), which explicitly conditions: *“No permitted work shall be energized before final approval.”* The permit covers the entire 2.3 MW ac installation, inverters, 800 V collection system, 2,500 kVA transformer, and 13.2 kV interconnection switchgear.
   - *Action Required Before 07/29/2025*: Tamsworth Electrical Constructors Inc. (Lic. #EC-11847) must host and successfully pass the booked electrical inspection on **July 24, 2025**, with Inspector Graham Telford, secure the written Certificate of Final Electrical Approval (or signed permit inspection card), and submit an official copy to Alleniom DER Commissioning by close of business on **July 28, 2025**.
   - *Responsible Parties*: Tamsworth Electrical Constructors Inc. and Halbray Community Solar LP.

2. **Generation Lockout & Non-Parallel Operational Boundary**:
   - *What Stands in the Way*: Verification of physical isolation between the backfed distribution circuit and customer generation.
   - *What It Rests On*: Executed Interconnection Service Agreement (`ISA-Halbray-Field-Site-3`) Pre-PTO Backfeed Term; Alleniom Distribution Protection Standard DPS-07 §4.1; and IEEE 1547-2018. During pre-PTO backfeed, generating facilities must remain strictly disabled and non-parallel.
   - *Action Required Before 07/29/2025*: Tamsworth must tag and padlock open (LOTO) all four skid visible-break fused disconnects (AD-1 through AD-4, 600 A) and combiner panel inverter breakers (ACP-1 to ACP-4). CSB-1 feeder breakers C-1 through C-4 must remain open until pre-start checks begin. Only T-1, CSB-1 main, and auxiliary panel AUX-1 (supplying single-axis tracker controllers TC-1 to TC-8) may be energized. Tamsworth must confirm LOTO status at the pre-switching tailboard on July 29, 2025.
   - *Responsible Parties*: Tamsworth Electrical Constructors Inc. and Halbray Community Solar LP.

3. **Field Switching Coordination**:
   - *What Stands in the Way*: Coordination of utility switching execution with customer field personnel.
   - *What It Rests On*: ISA Pre-PTO Backfeed Term (*“Distribution Operations performs the switching for a backfeed under its own switching order”*).
   - *Action Required on 07/29/2025*: Authorized contractor personnel must be on site at 6120 Halbray Road at the scheduled switching time (tentatively 09:00 EDT) to participate in the tailboard briefing, unlock padlocks on primary switch PSW-1 / transformer T-1 as needed, and verify secondary nominal voltage (800Y/462 V) and phase rotation at CSB-1 upon energization.
   - *Responsible Parties*: Alleniom Distribution Operations (switching) and Tamsworth Electrical Constructors Inc. (site acceptance).

---

#### 3. Status of Items Under Separate Review (Confirmed Outside Commissioning Records)
- **Site Utility RTU & POI Recloser**: Reviewed and accepted. Utility RTU point-to-point test was accepted on 07/02/2025 by SCADA/EMS Engineering (Marcus Deele) per TCS-02 §3.6. POI recloser site acceptance testing (SAT items 1–7) was accepted in writing on 07/07/2025 by Distribution Protection Engineering (N. Achterberg, P.E.) per DPS-07 §6.2.
- **POI Recloser Settings & Protection Coordination Study**: Reviewed and issued. The formal settings sheet and coordination study were issued on 06/16/2025 by Distribution Protection Engineering (N. Achterberg, P.E.) under DPS-07 §5.1, and are loaded into recloser controls.
- **Backfeed Switching Order**: Logged with Distribution Operations. Operational switching for feeder ALN-159 is entered in the schedule for 07/29/2025 under its dedicated switching order, awaiting release upon receipt of the township inspection approval.
- **Queue Position**: Maintained with Meera Vellanki (Interconnection Studies). Active queue position PXA-2024-0002 is in full compliance with the executed ISA (11/18/2024) and in good standing.
- **System Impact Study (SIS) & Conditions**: Maintained with Interconnection Studies. All study conditions required prior to facility energization and backfeed have been incorporated into the project design and ISA terms.

---

#### 4. Post-Backfeed Roadmap to Permission to Operate (PTO)
The letter outlines the subsequent regulatory milestones once backfeed testing is complete:
1. **Certified Equipment Verification**: Inverters (8 x Nordreem NG-XT-225 and 4 x Nordreem NG-XT-125) are verified as listed on the current Certified Equipment List (`CEL-2025-Q2`).
2. **Formal Witness Test Determination**: Governed by `ENG-PRC-014 §4.1`, evaluated upon formal submittal of the PTO request.
3. **Live SOC SCADA Telemetry**: Real-time confirmation of all RTU analog and status points communicating live and unforced to the System Operations Center (`TCS-02 §5`), confirmed at the exact time PTO is granted.
4. **Formal Written PTO**: Parallel export is strictly prohibited until formal written PTO is issued.