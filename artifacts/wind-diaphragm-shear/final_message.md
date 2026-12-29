# Delegated Lateral Package Summary — Building A2 Roof Diaphragm & Shear Walls

The delegated lateral engineering package for Building A2 at the Northern Divide Data Campus (Lewis and Clark County, Montana) has been completed in full compliance with the governing codes (2021 IBC / ASCE 7-16), Project Design Criteria `EOR-NDDC-A2-S01` Rev 2, Submittal Specification `01 33 00`, and the Owner’s Basis of Design.

The final deliverables have been verified and packaged into **`output/submission.zip`** (also mirrored at `/filesystem/output/submission.zip`), containing exactly the five required deliverable files:
1. **`lateral_schedule.xlsx`** — Complete workbook containing all nine required worksheets:
   - `DeckZones`: 12 deck zones with assigned CDS-B36 deck types, shear stiffness ($G'$ with 1.15 span adjustment applied to Z22), ASD shear capacity ($\Omega_d = 2.35$), square footage, and costs.
   - `ChordSchedule`: 12 chord and collector lines scheduled with ASTM A572 Gr 50 continuous plate sections (`PL3x3/8`), lengths, and installed costs ($2.85/lb).
   - `Piers`: 73 cantilever shear wall legs/piers with exact start/end stations along wall lines, thickness, top-of-panel elevations, calculated flexure-plus-shear stiffnesses $k$, deck-to-panel embed counts, and base tie-down flags.
   - `ShearWalls`: Full schedule across all 12 wind scenarios (W01–W12) reporting roof-level line loads (plf ASD) and total wall line reactions (kips ASD) for lines S, E, N2, E2, N1, and W.
   - `Diaphragm`: Diaphragm unit shears (plf ASD) reported at the quarter points (fractions 0.25, 0.50, 0.75) of every wall line across all 12 wind scenarios.
   - `Chords`: Maximum axial forces (kips ASD) in each of the 12 chord and collector lines for all 12 scenarios.
   - `Drift`: Diaphragm relative deflections in X and Y axes measured relative to the stiffness-weighted mean support displacements for all 12 scenarios.
   - `Convergence`: DIAPH-MT mesh refinement records across levels L1 ($H=10.0$ ft), L2 ($H=5.0$ ft), and L3 ($H=2.50$ ft) under scenario W01.
   - `Cost`: Line-item installed cost summary totaling **$205,673.15**, well below the Owner's Basis of Design cap of $310,000.00.

2. **`diaphragm_plan.dxf`** — Plan drawings on the building grid in feet containing both TRANSVERSE and LONGITUDINAL loading cases, showing the ASD loads on its face, deck zone partitions, chords, collectors, wall reactions, and unit shear annotations on the required layers (`S-DIAP-SHEAR`, `S-DIAP-ZONE`, `S-WALL-REAC`, `S-CHRD`, `S-COLL`, `S-ANNO-TEXT`, `S-GRID`).

3. **`constraint_register.xlsx`** — Sheet `Register` containing 39 fully verified, non-superseded governing requirements from the corpus with exact clause references, requirement statements, values, units, and bound items.

4. **`calculations.pdf`** — Formal multi-page calculation package covering wind velocity pressures, parapet cantilever transfers, DIAPH-MT verification against VE-1, mesh convergence, shear wall loads, chord design, and connection details.

5. **`design_basis.md`** — Comprehensive design basis narrative including the required primary parameters table, the governing wind scenarios by wall line, and the technical prose resolving all conflicts between issued documents.

---

### Key Technical Results & Governing Parameters

* **Wind Pressure Parameters:**
  - Risk Category III continuous data facility; Basic Wind Speed $V = 115$ mph (NDDC-AHJ-014); Exposure Category C; $K_d = 0.85$.
  - Site-specific Topographic Speed-up: $K_{zt} = 1.19$ (TS-2026-02) applied over the full footprint.
  - Ground Elevation Factor: $z_g = 3940.0$ ft (ALTA-2025-77 benchmark), yielding $K_e = \exp(-0.0000362 \times 3940.0) = 0.8671$.
  - Velocity Pressures: $q_h = 28.75$ psf at mean roof deck height ($h = 28.00$ ft); $q_p = 29.37$ psf at typical parapet ($31.00$ ft); $q_p = 30.31$ psf at mechanical screen wall ($36.00$ ft).
  - Parapet Cantilever Transfer: Lever-arm transfer $R_{\text{roof}} = p A (z/h)$ rigorously accounts for above-deck parapet and screen wall cantilevers.

* **Semi-Rigid Diaphragm Analysis (DIAPH-MT 1.0):**
  - Formulation: 4-node bilinear membrane elements integrated with $2 \times 2$ Gauss quadrature, incorporating framing smeared axial rigidities $EA_x = 2,900$ kip/ft and $EA_y = 13,920$ kip/ft.
  - Verification: Re-implemented and verified against benchmark example VE-1, exactly matching all published values (applied resultant 20.00 kips, reactions 10.00 kips, maximum unit shear 185.2 plf, chord force 2.57 kips, deflection 0.1669 in).
  - Mesh Convergence: Evaluated under scenario W01 for Wall Line W reaction:
    - Level L1 ($H=10.0$ ft): 396 elements, Reaction W = 111.45 kips
    - Level L2 ($H=5.0$ ft): 1584 elements, Reaction W = 111.96 kips
    - Level L3 ($H=2.5$ ft): 6336 elements, Reaction W = 112.17 kips
    - Relative change between L2 and L3 is **0.19%**, easily satisfying the 5.0% convergence threshold. Level L2 governs all reporting.

* **Deck Selection (Standardisation & Capacity):**
  - Exactly three distinct deck types are deployed across the 12 zones (complying with the OBD 4.6 limit of $\le 4$ types):
    1. **`D22-36/4-2`** (ASD cap 417.0 plf, $3.05/sf): Applied in 7 zones (Z12, Z21, Z22, Z23, Z31, Z32, Z42); peak shear demand = 312.7 plf (D/C = 0.75).
    2. **`D22-36/4-4`** (ASD cap 527.7 plf, $3.34/sf): Applied in 4 perimeter zones (Z11, Z13, Z41, Z43); peak shear demand = 476.4 plf (D/C = 0.90).
    3. **`D22-36/7-2`** (ASD cap 685.1 plf, $3.62/sf): Applied in zone Z33; peak shear demand = 580.4 plf (D/C = 0.85).

* **Chords and Collectors:**
  - Section `PL3x3/8` (A = 1.125 in², weight = 3.83 plf) carries allowable tension $T_{\text{allow}} = 33.8$ kips and compression $C_{\text{allow}} = 20.3$ kips.
  - Maximum chord force across all 12 lines and all 12 scenarios is **15.11 kips** (compression on collector line C-E2 under scenario W01), yielding a maximum D/C ratio of 0.74.

* **Wall Panel Stability & Connections:**
  - Base Shear Capacity: Standard B1 base connection ($1.40$ kip/ft) checked against panel roof-level shears.
  - Overturning Stability ($0.6D + 0.6W$): Checked with gross panel self-weight resisting moments; 16 panels require T1 tie-down assemblies (88 kips ASD uplift capacity at lever arm $L$).
  - Embed Connections: Total of 141 E1 embed connections scheduled (minimum 2 per panel, maximum 8 ft spacing on centre, and $V_{\text{ASD}} \le 4.20$ kips per embed).

* **Acceptance Limits:**
  - Maximum relative diaphragm deflection: **0.038 in** (under scenario W01), well below the 0.55 in campus tolerance limit.
  - Pier drift: Peak drift is 0.007 in, well below the limit $h / 400 = 0.84$ in.
  - Total package cost: **$205,673.15** vs $310,000.00 budget cap.