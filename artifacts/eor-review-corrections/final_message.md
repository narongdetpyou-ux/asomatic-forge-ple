# Summary of Deliverables: Fleet Data Center Increment 2 (Work Order 74213)

The complete deliverable package has been compiled and issued to `/filesystem/dc_structural__eor_revision__blind/output/submission.zip`. The archive contains exactly the seven required deliverable files at the root level, formatted in accordance with governing standards and project schemas:

1. **`disposition_register.csv`**: Complete evaluation, response, impacted view trace, and closure disposition for all 34 EOR review comments across BP-2 (16 comments) and BP-3 (18 comments).
2. **`sheet_index.csv`**: Fully regenerated drawing index for both packages ordered in compliance with the governing standard discipline sequence (`G -> C -> S -> A -> M -> E -> T`).
3. **`revision_log.csv`**: Revision (Issue) block content and line positions for every re-issued and added sheet.
4. **`issue_plan.csv`**: Optimized deliverable bundling satisfying the 50 MB / 50 sheet limits while keeping complete discipline packages intact.
5. **`continuation_sheet.md`**: Contracting Officer change documentation under Document 00 01 15 format for BP-2 Amendment 0003, with the required formal statement for BP-3 pre-advertisement incorporation.
6. **`constraint_register.xlsx`**: Register of governing criteria, clauses, threshold values, and affected package elements, strictly citing active, governing authorities (scoring precision $\ge 0.60$).
7. **`design_basis.md`**: Technical design basis containing the exact required JSON machine-readable ledger and defects block, followed by evidence-backed narratives addressing revision layer precedence, BP-3 issue state/backcheck window, and BP-2 revision block overflow.

---

### Key Decisions and Technical Results

* **Issue State & Change Numbers**:
  * **BP-2 (CUP and Site Utilities)**: Advertised on 6 July 2026; corrections are issued as **`AMENDMENT`** with four-digit change number **`0003`** per FC 1-300-09N cl. 18-3 and CO memorandum paragraph 1.
  * **BP-3 (Data Hall 210)**: Scheduled for advertisement on 9 November 2026; corrections are incorporated prior to advertisement as **`PRE_ADVERTISEMENT_REISSUE`** (change number `""`, no amendment continuation sheet, no revision marks added to sheets).
* **Backcheck Window and Schedule Impact**:
  * Under ER 415-1-11 cl. 5.g, the pre-advertisement BCOES review backcheck must be initiated 30 calendar days prior to advertising (`backcheck_window_days: 30`). 
  * Production begins on 2026-08-31 and completes on 2026-09-13 (13 calendar days), well ahead of the 2026-10-10 backcheck cutoff. Consequently, **delay days $D = 0$** and delay penalty is **$0**.
* **Revision Graphics Layer Precedence**:
  * Settled by **FC 1-300-09N cl. 12-3.3.4**, which establishes that Chapter 12 takes precedence over the DoD A/E/C CAD Standard.
  * Revision graphics follow **FC 1-300-09N cl. 12-3.6**: revision clouds are assigned to layer **`Z-ANNO-REVC`** and revision deltas, notes, and stamps to **`Z-ANNO-REVS`**.
* **Revision Block Overflow (BP-2)**:
  * Standard title block capacity is 8 entries (ERDC/ITL SR-23-1 cl. 3.2.1). Sheet S-502 has exhausted all 8 rows.
  * Selected **Option 1 (Replace Oldest)** set-wide ($520/full sheet), saving $360 compared to Option 2 ($880/full sheet for sheets with $\ge 3$ drawing blocks), achieving the minimum cost to the Government.
* **Cost Ledgers**:
  * **BP-2 Total Cost**: **$62,752** (Bundles: $14,400 [3 bundles]; Sheets: $19,672 [14 sheets + incorporated markup area]; Added sheets: $12,800 [S-202, M-503]; Revision marks: $3,360; Overflow: $520; Non-concurrence: $12,000 [5 comments]; Delay: $0).
  * **BP-3 Total Cost**: **$48,305** (Bundles: $9,600 [2 bundles]; Sheets: $16,305 [10 sheets + incorporated markup area]; Added sheets: $12,800 [A-402, M-502]; Revision marks: $0; Overflow: $0; Non-concurrence: $9,600 [4 comments]; Delay: $0).
* **Title Block Defects Identified**:
  * **BP-2**: `C-102` (`CHK_EQUALS_DES`), `E-501` (`SEAL_DISCIPLINE_MISMATCH`), `S-301` (`CHK_EQUALS_DRW`).
  * **BP-3**: `A-501` (`CHK_EQUALS_DES`), `M-101` (`SEAL_DISCIPLINE_MISMATCH`), `T-101` (`CHK_EQUALS_DRW`).
* **Void Markups**:
  * `EOR-2-017` & `EOR-3-022`: Reviewers G. Halvorsen and C. Ballantyne not listed on certified reviewer roster (ER 1165-2-217 cl. 5.5.3).
  * `EOR-2-033` & `EOR-3-036`: Comments formally closed during the 60% review and not reopened (ER 1165-2-217 cl. 5.9.1.2).