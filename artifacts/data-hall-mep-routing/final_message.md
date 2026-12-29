### Engineering Coordination & Delivery Summary

The coordination model for Data Hall 1 (`dc_model__hall_seed000_d000__mep_routing`) has been authored, verified against the complete seven-sheet drawing set, clash-checked, and validated against the IFC4 standard.

#### Deliverables Produced
- **`output/solution.py`**: Self-contained Python script using `ifcopenshell` and `numpy` that deterministically builds the complete IFC4 model of the data hall fit-out and routed MEP services.
- **`output/model.ifc`**: IFC4 coordinated building information model containing the architectural coordination background and the three routed MEP services.
- **`output/reconciliation.json`**: Technical reconciliation log detailing clearances, dimensional datums, and pathway cross-sections applied across all drawing sheets.
- **`calc/inputs.csv`**, **`calc/conditions.csv`**, and **`calc/check.py`**: Calculation traceability and verification suite confirming `MISSES 0`.

---

#### 1. Architectural & Fit-Out Coordination Background
- **Room Envelope & Access Floor**: 27,000 × 21,000 mm footprint, 35 mm access floor panel (`IfcSlab`, `FLOOR`) with top at finished floor elevation ±0, structural slab top at −900 mm (865 mm under-floor plenum), ceiling soffit at +3600 mm.
- **Structural Columns**: 6 columns (`IfcColumn`, `COLUMN`, 600 × 600 mm) at structural grid intersections (X: 8400, 16800, 25200 mm; Y: 8400, 16800 mm) extending full clear height (Z: 0 to 3600 mm).
- **Equipment Racks (`IfcFurniture`, `USERDEFINED`, `"Rack"`)**: Exactly 128 cabinets across rows A through F (Row A: 22, Row B: 23, Row C: 18, Row D: 23, Row E: 22, Row F: 20), accurately sized (C1: 600 × 1200 mm, N1: 800 × 1200 mm, height 2000 mm), facing South across Row A/C/E and North across Row B/D/F with correct facing rotations about footprint centres.
- **CRAH Units (`IfcUnitaryEquipment`, `USERDEFINED`, `"CRAH"`)**: 4 perimeter units (1200 × 900 × 2000 mm) at South wall tiles B01, P01, AC01, AQ01, plus 18 in-row units (600 × 1200 × 2000 mm, 3 per row) integrated into row bay sequences.
- **Power Distribution Units (`IfcElectricDistributionBoard`, `USERDEFINED`, `"PDU"`)**: 6 units (762 × 813 × 1959 mm) flush with row fronts at rows A–F, maintaining 1800 mm dedicated vertical electrical clearance above each unit.
- **Cold-Aisle Containment (`IfcCovering`, `IfcDoor`)**: CAC-BC and CAC-DE with dual roof sections (width 1400 mm, thickness 55.5 mm, underside at +2000 mm) and 4 end doors per aisle (height 2000 mm, thickness 60 mm) flanking the cross aisle.
- **Sprinkler Grid (`IfcFireSuppressionTerminal`, `SPRINKLER`)**: 63 ceiling pendent heads on a 3000 mm grid with deflector elevation at +3575 mm (relocated clear of structural keep-out zones per F-101 Detail 2) and 16 in-aisle heads beneath containment roofs at deflector elevation +1890 mm.

---

#### 2. MEP Overhead Pathway Routing & Tier Assignment
All three services enter at the designated West service entries at X = 0 mm, Y = 9900 mm and run via dedicated North–South trunks in the West Service Strip (X: 0 to 1800 mm) before branching into East–West headers along rows A–F:
- **Tier 1 — Chilled Water (`IfcPipeSegment`, `PIPE`, `"ChilledWaterPipe"`)**:
  - Main trunk at X = 1200 mm, Z: [2640, 2808.3] mm (DN100, bare OD 114.3 mm, insulated OD 168.3 mm).
  - Row headers along rows A–F (serving all 18 in-row CRAHs) and perimeter header along South wall at Y = 600 mm (serving perimeter units CRAH-01 to 04 within < 700 mm).
- **Tier 2 — Telecom Cable Tray (`IfcCableCarrierSegment`, `CABLELADDERSEGMENT`, `"CableTray"`)**:
  - Main trunk at X = 600 mm, Z: [2820, 2947] mm (683 × 127 mm).
  - Continuous row headers along all cabinet rows A–F serving > 95% of row length.
- **Tier 3 — Power Busway (`IfcCableSegment`, `BUSBARSEGMENT`, `"Busway"`)**:
  - Main trunk at X = 1600 mm, Z: [2960, 3107] mm (128 × 147 mm).
  - Row headers along rows A–F serving > 95% of row length.

---

#### 3. Code & Clash Compliance Results
- **Clash Check**: **0 hard clashes** across the model. Adjacent segments abut with 0 mm overlap; all headers clear structural columns (by > 80 mm); all doors fit under containment roofs.
- **Clear Headroom**: Minimum elevation of overhead services is Z = 2640 mm, exceeding the 2600 mm clear headroom requirement.
- **Sprinkler Clearances**: Maximum elevation of overhead services is Z = 3107 mm, maintaining 468 mm clearance below ceiling deflectors (+3575 mm), satisfying the 460 mm NFPA 13 / TIA-942 standoff.
- **Pathway Separation**: Busway and Cable Tray are separated horizontally along the Y-axis by ≥ 394 mm in all row runs and along the X-axis by 656 mm in trunk runs, exceeding the 300 mm code requirement.
- **PDU Protection**: No chilled-water piping traverses the dedicated zone (1800 mm clear space) above any PDU.
- **IFC Validation**: Validated with `ifcopenshell.validate.validate(express_rules=True)` with **0 errors**.