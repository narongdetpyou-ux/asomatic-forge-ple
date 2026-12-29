### Phase 1 Foundation Strategy: Spread Footings vs. Rammed Aggregate Piers
**Cattail Run Data Campus — Loudoun County, Virginia**  
**Ardent Vale Infrastructure LLC | Permit BP-26-11884**

---

### 1. Deliverables Issued
The final submission archive has been created and verified at:
`/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`

The archive root contains exactly the six specified deliverables:
1. **`foundation_geometry.json`** — Complete BIM foundation parameter object matching the standard schema for all 36 foundation units across pads `CR-P1` through `CR-P6`.
2. **`ground_improvement_plan.json`** — Programmatic ground-improvement plan specifying stress concentration ratio ($n_s = 10.0$), pier diameter ($30\text{ in}$), rigs mobilised (2 rigs serving 4 improved pads), mobilization expenditure ($\$80,000$), verification modulus tests (1 per improved pad), and pad-level treatment depths/linear footages.
3. **`foundation_schedule.xlsx`** — Complete foundation schedule populated on the owner's template `AV-CR-2604_foundation_schedule_TEMPLATE.xlsx` (36 rows, one per unit).
4. **`foundation_feasibility_matrix.md`** — Comprehensive engineering evaluation matrix detailing demand vectors, bearing checks, predicted settlements, shear-wall stability checks (sliding, overturning, uplift), governing design constraints, and the cost of both alternatives deciding each pad.
5. **`constraint_register.xlsx`** — Rigorous register populated on the owner's template `constraint_register_template.xlsx` (32 substantive requirement rows $\le 96$), citing governing codes (UFC 3-220-01, UFC 3-301-01, ACI 318, EM 1110-1-1905, EM 1110-2-2502, FHWA GEC 13, and AHJ LC-BD-26-0774) and explicitly recording set-aside predecessor documents.
6. **`design_basis.md`** — Design basis opening with the prescribed fenced ` ```json ` block followed by the technical narrative covering criteria, geotechnical/structural methods, safety factors, durability, stability, and optimisation rationale.

---

### 2. Key Engineering Results & Campus Foundation Strategy

#### Frost Protection & Bearing Elevation
* **Air-Freezing Index:** 100-year return period AFI for station NOAA NCEI USC00444909 (Lincoln, VA) over the governing 1981–2010 normal period is **$556\text{ }^\circ\text{F-days}$** ($> 500\text{ }^\circ\text{F-days}$). Per AHJ Amendment 3, the required frost depth is **$42\text{ in}$** ($3.5\text{ ft}$). The 1951–1980 table ($416\text{ }^\circ\text{F-days}$) was set aside as superseded.
* **Bearing Elevation:** All 36 foundations bear at a uniform depth of **$42\text{ in}$** ($3.5\text{ ft}$) below finished grade. This places all footings within Stratum I while remaining comfortably above stabilized groundwater depths across all pads ($8.0\text{ to }21.0\text{ ft}$), incurring **0 days of dewatering**.

#### Concrete Specification & Durability (UFGS 03 30 00 / ACI 318 / BoD Rev 3)
* **CR-P1:** Sulfate 0.14% (Class S1) $\rightarrow$ $f'_c = 4,000\text{ psi}$, max $w/cm = 0.50$ [F1, W1, C1, S1].
* **CR-P2:** Sulfate 0.23% (Class S2) $\rightarrow$ $f'_c = 4,500\text{ psi}$, max $w/cm = 0.45$ [F1, W1, C1, S2].
* **CR-P3:** Sulfate 0.07% (Class S0) $\rightarrow$ $f'_c = 4,000\text{ psi}$, max $w/cm = 0.50$ [F1, W1, C1, S0].
* **CR-P4:** Sulfate 0.11% (Class S1) $\rightarrow$ $f'_c = 4,000\text{ psi}$, max $w/cm = 0.50$ [F1, W1, C1, S1].
* **CR-P5:** Sulfate 0.05% (Class S0), de-icing apron (Class F3) $\rightarrow$ $f'_c = 5,000\text{ psi}$, max $w/cm = 0.40$ [F3, W1, C1, S0].
* **CR-P6:** Sulfate 0.26% (Class S2) $\rightarrow$ $f'_c = 4,500\text{ psi}$, max $w/cm = 0.45$ [F1, W1, C1, S2].

#### Pad Foundation Decisions & Programme Optimisation
* **CR-P1 (Data Hall 1):** Soft Stratum I ($E_s = 110\text{ ksf}$) extending to $12.5\text{ ft}$ depth results in excessive spread settlement ($> 1.0\text{ in}$) and severe angular distortion ($> 1/500$). **Decision: `IMPROVED_SPREAD`** (Spread-only: $\$166,717.71$; Improved: $\$107,404.00$).
* **CR-P2 (Data Hall 2):** Very soft Stratum I ($E_s = 85\text{ ksf}$) up to $13.5\text{ ft}$ depth violates settlement and angular distortion limits under spread footings alone. **Decision: `IMPROVED_SPREAD`** (Spread-only: $\$265,825.89$; Improved: $\$115,767.24$).
* **CR-P3 (Electrical Yard):** Competent Stratum I ($E_s = 210\text{ ksf}$) with shallow bedrock/Stratum II contact ($5.5\text{ to }7.0\text{ ft}$). Spread footings fully satisfy bearing and settlement ($s \le 0.90\text{ in}$, $\Delta s/L \le 0.0016$). **Decision: `SPREAD`** (Spread-only: $\$32,990.43$; Improved: $\$63,454.26$).
* **CR-P4 (Admin & Operations):** Moderately compressible Stratum I ($E_s = 130\text{ ksf}$) down to $9.5\text{ ft}$. Ground improvement controls differential settlement and reduces concrete/excavation costs. **Decision: `IMPROVED_SPREAD`** (Spread-only: $\$59,470.26$; Improved: $\$54,794.40$).
* **CR-P5 (Logistics Warehouse):** Dense, stiff Stratum I ($E_s = 250\text{ ksf}$) underlain by shallow Stratum II at $4.5\text{ to }5.5\text{ ft}$. Spread footings readily satisfy bearing and settlement ($s \le 0.79\text{ in}$). **Decision: `SPREAD`** (Spread-only: $\$17,097.76$; Improved: $\$49,362.73$).
* **CR-P6 (Data Hall 3):** Compressible Stratum I ($E_s = 95\text{ ksf}$) up to $14.0\text{ ft}$ depth. Spread footings exhibit severe settlement. **Decision: `IMPROVED_SPREAD`** (Spread-only: $\$196,327.13$; Improved: $\$117,671.21$).

#### Rig Mobilisation & Campus Expenditure
* **Improved Pads:** 4 pads (`CR-P1`, `CR-P2`, `CR-P4`, `CR-P6`).
* **Mobilisation Logistics:** With each rig serving at most 2 pads within the milestone window, exactly $\lceil 4 / 2 \rceil = \mathbf{2\text{ rigs}}$ are mobilised (`RIG-1` serving CR-P1 & CR-P2; `RIG-2` serving CR-P4 & CR-P6) at a total mobilisation cost of **$\$80,000.00$**.
* **Total Campus Programme Cost:** **$\$525,725.04$** at project budget unit prices, representing the minimum-cost, fully code-compliant foundation procurement strategy.