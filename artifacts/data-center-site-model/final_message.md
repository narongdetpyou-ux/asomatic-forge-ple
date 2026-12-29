### Summary of Delivered Work

The schematic site design and 3D BIM model for the two-phase data center campus (`p6_002`) have been fully designed, verified, and issued to `submission/model.ifc` per the ISO-10303-21 (IFC4) deliverable specification.

#### Deliverable
- **File**: `submission/model.ifc`
- **Build Script**: `python3 calc/build_ifc.py`
- **Verification Script**: `python3 calc/check.py` (`MISSES 0`, `TOTAL 423.93`)
- **Records**: `calc/inputs.csv` and `calc/conditions.csv`

---

### Key Design & Engineering Results

1. **Phased Campus Massing & Placement**:
   - **Phase 1 Data Hall (`DH_P1`)**: 75.0 m × 60.0 m footprint ($4\,500.0\text{ m}^2$, aspect ratio $1.25 \le 2.5$), 2 storeys at 4.5 m floor-to-floor (overall height 9.0 m $\le 13.8$ m), yielding $9\,000.0\text{ m}^2\text{ GFA} \ge 7\,200\text{ m}^2$. Sited in the southwest developable area ($x \in [45, 120]$, $y \in [20, 80]$).
   - **Phase 2 Data Hall (`DH_P2`)**: 75.0 m × 60.0 m footprint ($4\,500.0\text{ m}^2$, aspect ratio $1.25 \le 2.5$), 2 storeys at 4.5 m floor-to-floor (height 9.0 m), yielding $9\,000.0\text{ m}^2\text{ GFA} \ge 7\,200\text{ m}^2$. Sited in the northwest northern area ($x \in [30, 105]$, $y \in [195, 255]$).
   - **Substation (`SUB`, Phase 1)**: 40.0 m × 25.0 m ($1\,000.0\text{ m}^2$), 1 storey, height 6.0 m. Sited at $x \in [200, 240]$, $y \in [172, 197]$.
   - **Cooling Plant (`CTP`, Phase 1)**: 32.0 m × 25.0 m ($800.0\text{ m}^2$), 1 storey, height 6.0 m. Sited at $x \in [195, 227]$, $y \in [227, 252]$.
   - **Generator Yard (`GEN`, Phase 1)**: 25.0 m × 20.0 m ($500.0\text{ m}^2$), 1 storey, height 3.0 m. Sited at $x \in [265, 290]$, $y \in [227, 247]$.
   - **Landscape Berm (`BRM`, Phase 1)**: L-shaped barrier solid ($586.0\text{ m}^2 \ge 300\text{ m}^2$, height 8.0 m) shielding both CTP and GEN along their west and south faces.
   - **Stormwater Retention (`RET`, Phase 1)**: 50.0 m × 35.0 m ($1\,750.0\text{ m}^2 \ge 100\text{ m}^2$), at-grade / below-grade basin ($z \in [-0.3, 0.0]$ m) sited in the southeast developable area ($x \in [230, 280]$, $y \in [10, 45]$).

2. **Compliance with All 17 Binding Requirements**:
   - **Lot Line Setbacks**: All buildings DH_P1, DH_P2, SUB, CTP, GEN maintain $\ge 18.0\text{ m}$ setback from all parcel lot lines ($x \in [18, 302], y \in [18, 262]$); BRM and RET are fully contained within the site parcel.
   - **Wetland Protection**: All structures and roadways maintain $\ge 8.0\text{ m}$ separation from delineated wetlands WET1 and WET2. The access road passes safely through the central upland corridor at $x = 180.0\text{ m}$, maintaining $> 15\text{ m}$ clearance from both wetlands.
   - **Lot Coverage**: Total building footprint (exclusive of BRM and RET) is $11\,300.0\text{ m}^2$, representing $12.61\%$ of gross parcel area ($\le 15.1\%$ limit of $13\,529.6\text{ m}^2$).
   - **Hazard Separations (Schedule B)**: Class H-1 diesel generator yard (GEN) maintains $\ge 28.0\text{ m}$ clearance to all occupied structures: $30.0\text{ m}$ to SUB, $38.0\text{ m}$ to CTP, and $> 150\text{ m}$ to DH_P1 and DH_P2.
   - **Fire Apparatus Access (Schedule C)**: All occupied and hazardous-use structures (DH_P1, DH_P2, SUB, CTP, GEN) are within $18.0\text{ m}$ of the conforming access road network.
   - **Road Entrance & Continuity**: A single continuous road network originates at $(180.0, 0.0)$ on the designated south frontage edge ($y = 0$, within $2.0\text{ m}$), routes north through the upland corridor, and branches cleanly to serve all facilities across both phases.
   - **Acoustic Compliance & Visual Screening**: The 8.0 m tall landscape berm (`BRM`) intercepts the three-dimensional line of sight from residential receptors R1 $(-25, 140, 1.5)$ and R2 $(160, -30, 1.5)$ to both equipment yards (GEN and CTP), satisfying the direct visual screening standard and providing 10 dB insertion loss. Cumulative sound level is $38.38\text{ dB(A)}$ at R1 and $38.50\text{ dB(A)}$ at R2 (both $\le 42.35\text{ dB(A)}$ limit).
   - **Stormwater Retention Sizing**: Required retention area is $11.8\%$ of total impervious area (roofs $11\,300\text{ m}^2$ + paved road $2\,394\text{ m}^2 = 13\,694\text{ m}^2$), requiring $1\,615.9\text{ m}^2$. The provided basin area is $1\,750.0\text{ m}^2$.
   - **Medium-Voltage Network & Graph**: Continuous distribution from utility interconnection POI $(320, 195)$ to SUB, and from SUB to DH_P1 and DH_P2, realized as both valid geometric polylines and typed connectivity graph edges (`utility_feed`, `power_feed`, `vehicle_access`).
   - **Design-to-Cost Caps**:
     - *Phase 1*: Weighted utility is $1.0 \times 208.70\text{ m (MV)} + 0.3 \times 342.00\text{ m (Road)} = 311.30 \le 314.00$.
     - *Total Buildout*: Weighted utility is $1.0 \times 304.22\text{ m (MV)} + 0.3 \times 399.00\text{ m (Road)} = 423.93 \le 473.00$.
   - **Phase Independence**: Phase 1 operates stand-alone with complete access, power, services, acoustic/visual compliance, and independent stormwater retention without depending on Phase 2.

3. **IFC4 BIM Model Serialization**:
   - Conforms strictly to `docs/ifc_contract.md` and IFC4 schema.
   - Valid standard 22-character IFC GUIDs.
   - Extruded solid bodies (`IfcExtrudedAreaSolid`), `IfcBuildingStorey` entities with elevations matching floor-to-floor geometry, and measured GFA values embedded in `DCD_Layout` property sets.
   - Complete `DCD_Networks` JSON payload embedded on the `IfcSite`.