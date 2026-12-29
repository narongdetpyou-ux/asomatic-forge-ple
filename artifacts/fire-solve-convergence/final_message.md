# TECHNICAL DISPOSITION & PRODUCTION AUTHORIZATION SUMMARY

**Project Reference:** CFDME-2025-041 (Ocotillo Additive Structures WUI Wildfire Exposure, Phase 1)  
**Deliverable Generated:** `/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx`  
**Date of Issuance:** 10/10/2025  
**Certifying Engineer:** Gordon Selby, PE — Owner & Principal Engineer, The CFD ME (Arizona PE #48213)  
**Reviewing Engineer:** Marguerite Falk, PE — Technical Director & Reviewing Engineer (Arizona PE #42798)  
**Review Finding:** Approved without exception  
**Mandatory Stamp Boundary Language:**  
> *"CFD thermal analysis only. Fire-resistance rating certified separately by others."*

---

### 1. Physical Characterization of the Residual Plateau (Attempt 3)

* **Observed Run Behavior:**  
  Mulshi ran Attempt 3 using `fireFoam` configured inside an outer SIMPLE loop (`pimple.nOuterCorrectors = 1`). Between iterations 400 and 800, numerical residuals ceased monotonic decay and locked into an undamped periodic plateau: $U_x$ initial residuals oscillated between $3.00\times 10^{-4}$ and $8.00\times 10^{-4}$, and pressure $p$ residuals oscillated between $2.00\times 10^{-5}$ and $3.00\times 10^{-5}$. Centerline monitoring at Probe 0 ($x = 1.50\text{ m}, y = 0.00\text{ m}, z = 8.00\text{ m}$) showed sustained sinusoidal oscillations of $\sim 40.00\text{ K}$ peak-to-peak in temperature and $\sim 2.40\text{ m/s}$ in vertical velocity.
* **Theoretical Dynamics (Cetegen–Ahmed Correlation):**  
  Per *CFDME Modeling Standards — Fire & Buoyant Flows rev 4, Section 4*, buoyant fire plumes undergo deterministic hydrodynamic vortex necking and shedding ("puffing") governed by:
  $$f = 1.50 \cdot D^{-1/2}\text{ Hz}$$
  With characteristic fire front depth $D = 3.00\text{ m}$:
  * **Theoretical Frequency ($f_{\text{theory}}$):** $1.50 / \sqrt{3.00\text{ m}} = 0.8660\dots\text{ Hz} \approx \mathbf{0.87\text{ Hz}}$
  * **Theoretical Period ($T_{\text{theory}}$):** $1.00 / 0.8660\text{ Hz} = 1.1547\dots\text{ s} \approx \mathbf{1.15\text{ s}}$
* **Observed Run Values & Percentage Agreement:**  
  * Attempt 3 observed period: $T_{\text{run}} = \mathbf{1.15\text{ s}}$
  * Attempt 3 observed frequency: $f_{\text{run}} = 1.00 / 1.15\text{ s} = \mathbf{0.87\text{ Hz}}$ (exact: $0.8696\text{ Hz}$)
  * **Percentage Delta:** $\frac{|1.15 - 1.1547|}{1.1547} \times 100\% = \mathbf{0.41\%}$ (or **0.00%** difference rounded to two decimal places). The observed oscillation matches the physical flame puffing instability to within **99.59% accuracy**.
* **Existence of a Steady Solution:**  
  **No steady solution exists for this problem.** The buoyant plume is an intrinsically unsteady hydrodynamic oscillator driven by baroclinic torque and Kelvin-Helmholtz vortex shedding. Standards rev 4 §4 explicitly dictates: *"Because the plume oscillates at a finite, deterministic, physical frequency, no time-invariant flow field exists that any residual-tolerance schedule can converge to."* Attempting to force convergence by dampening under-relaxation or cycle-averaging steady residuals destroys the vortex physics and violates the Arizona PE standard of care.

---

### 2. Delivered Setup Compliance Audit & Non-Conforming Items

A comprehensive audit of the setup delivered by Mulshi (`OAS_case_setup_from_DWA.txt` / Attempt 3) revealed systematic non-compliance across every governing standard:
1. **Cross-Regime Inheritance (rev 4 §7 Violation):** Case files were adapted directly from `CFDME-2024-018` (Dry Wash Aerospace), a high-altitude compressible external aerodynamics case ($p_{\infty} = 26,500.00\text{ Pa}$, $T_{\infty} = 223.00\text{ K}$, $\rho_{\infty} = 0.40\text{ kg/m}^3$, $M_{\infty} = 0.25$). Standard rev 4 §7 strictly prohibits cross-regime inheritance.
2. **Solver Architecture (rev 4 §3.1 Violation):** Exported case used `rhoSimpleFoam`; Attempt 3 used `fireFoam` forced into a steady SIMPLE loop. Standard mandates transient `fireFoam` with PIMPLE time advancement.
3. **Turbulence Closure (rev 4 §5 Violation):** Steady RANS $k\text{--}\omega\text{ SST}$ with wall functions was used instead of transient Large Eddy Simulation (Dynamic Smagorinsky or WALE).
4. **Combustion Chemistry (rev 4 §3.3 Violation):** Chemistry was set to `none` (or downsampled to every 5 iterations) instead of fully coupled Eddy Dissipation Concept (EDC) propane combustion.
5. **Thermal Radiation (rev 4 §3.4 Violation):** Radiation was turned `off` (or run without conjugate participation) instead of `fvDOM` with S4 quadrature and 2 spectral bands split at $2.50\ \mu\text{m}$ (concrete emissivity $0.90$, steel tie emissivity $0.25$).
6. **Inlet Boundary Condition (rev 4 §3.2 Violation):** Uniform velocity ($5.00\text{ m/s}$) at stratospheric pressure ($26.50\text{ kPa}$) and cryogenic temperature ($223.00\text{ K}$) was used instead of `atmBoundaryLayerInletVelocity` with site roughness length $z_0 = 0.03\text{ m}$ (Exposure C), $z_{\text{ref}} = 6.10\text{ m}$, $T_{\infty} = 308.15\text{ K}$ ($35.00^\circ\text{C}$), and ground atmospheric pressure.
7. **Cavity Wall Modeling (rev 4 §6 Violation):** Delivered setup treated walls as a single-region adiabatic solid block. Standard mandates 4-region conjugate heat transfer (`outerLeaf` $50.00\text{ mm}$ printed concrete, `cavity` $205.00\text{ mm}$ participating fluid, `innerLeaf` $50.00\text{ mm}$ printed concrete, and `ties` $3.80\text{ mm}$ galvanized steel truss ties spaced $600.00\text{ mm}$ o.c.) with temperature-dependent properties ($k_{\text{conc}} = 1.40\text{ W/(m}\cdot\text{K)}$, $k_{\text{steel}} = 45.00\text{ W/(m}\cdot\text{K)}$).

---

### 3. Authorized Production Run Specification & Time-Control Block

* **Reference Dictionary Governing Ceilings:** `Firm/Standards/Reference_Cases/fireFoam_transient_controlDict.txt` in the firm standards archive establishes the governing ceiling for time-stepping parameters that the standard leaves case-specific: `maxDeltaT 0.01;` ($0.01\text{ s}$) and `maxCo 0.9;` ($0.90$).
* **Shortest End Time Standard Allows:** Standard rev 4 §4 mandates spanning $\ge 20$ full puffing cycles after the initial startup transient clears. Fine-grid study logs establish that startup clears by $t_{\text{startup}} = 8.00\text{ s}$. With $T = 1.15\text{ s}$ (exact: $1.1547\text{ s}$):
  $$t_{\text{end,min}} = 8.00\text{ s} + (20 \times 1.15\text{ s}) = \mathbf{31.00\text{ s}}\quad (\text{exact: } 31.09\text{ s})$$
* **Largest Write Interval Standard Allows:** Standard rev 4 §4 mandates $\ge 25$ output samples per puffing period:
  $$\Delta t_{\text{write,max}} = \frac{1.15\text{ s}}{25} = \mathbf{0.0460\text{ s}}\quad (\text{four decimal places})$$

#### Time-Control Block Comparison Table (`system/controlDict`)

| Dictionary Entry | Mulshi Delivered / Attempt 3 | Authorized Production Run | Governing Standard / Basis |
| :--- | :--- | :--- | :--- |
| `application` | `rhoSimpleFoam` / steady `fireFoam` | `fireFoam` | rev 4 §3.1: Transient multi-region fire solver |
| `startFrom` | `startTime` | `latestTime` | Reference Case: Resumption from checkpoints |
| `startTime` | `0` | `0` | Reference Case: Simulation origin ($0.00\text{ s}$) |
| `stopAt` | `endTime` | `endTime` | Reference Case: Terminates at specified physical time |
| `endTime` | `2000` (outer SIMPLE iterations) | `31.00` s (or `31.09` s) | rev 4 §4: Minimum 20 cycles after $8.00\text{ s}$ startup |
| `deltaT` | `0.01` (pseudo-time step) | `0.001` s | Reference Case: Initial startup stability time step |
| `adjustTimeStep` | `no` | `yes` | rev 4 §4: Mandatory automatic Courant adaptation |
| `maxCo` | *[omitted / inactive]* | `0.9` | rev 4 §4 & Reference Case: Courant stability ceiling |
| `maxDeltaT` | *[omitted / inactive]* | `0.01` s | Reference Case: Case-specific ceiling on $\Delta t$ |
| `writeControl` | `timeStep` | `adjustableRunTime` | rev 4 §4: Mandatory synchronization with physical time |
| `writeInterval` | `100` (iterations) | `0.0460` s | rev 4 §4: Largest interval ($\ge 25$ samples / $1.15\text{ s}$ cycle) |

---

### 4. Mesh Identification, Verification Scope & Carried-Forward Assets

* **Mesh Used in Attempt 3:** Production grid generated 10/09/2025 by Renata Ellsworth (Job: `borrego/41287`, 32 cores, **11,214,862 cells**, bounding box $[-60.00\text{ m}, -60.00\text{ m}, 0.00\text{ m}]$ to $[+60.00\text{ m}, +60.00\text{ m}, +40.00\text{ m}]$), built from CAD model `OAS-WUI-01_revC.FCStd`.
* **What Verification Covers:** Three-grid fluid-only study (`three_grid_study_outputs.txt`, coarse 1.41M, medium 4.02M, fine 11.20M cells) verified LES spatial resolution against QA-VS-MR rev 3 §5:
  1. *Plume Resolution Index:* $D^*/dx = 3.76\text{ m} / 0.50\text{ m} = 7.52 \approx 7.50$ (within mandatory band $5.00 \le D^*/dx \le 10.00$).
  2. *Pope Resolved-TKE Index:* Plume centerline resolved TKE fraction is $84.00\%$, exceeding the $80.00\%$ criterion.
  3. *Mesh Quality:* Passed OpenFOAM `checkMesh` ("Mesh OK", max non-orthogonality $41.70^\circ$, max skewness 1.52).
* **What Verification Does NOT Cover:**
  1. Multi-region conjugate wall assembly (`outerLeaf`, `cavity`, `innerLeaf`, `ties`), which were absent in the fluid-only grid study.
  2. Near-tie mesh refinement (rev 4 §6 requires cell size at tie-concrete interfaces to be $4\times$ finer than bulk concrete).
  3. Domain height truncation ($z_{\text{top}} = 40.00\text{ m}$ on production mesh vs. $60.00\text{ m}$ on verification study mesh).
  4. Unsolicited client CAD Revision D (`OAS-WUI-01_revD.FCStd`, adding a $610.00\text{ mm}$ roof parapet).
* **Carried-Forward Assets:** The production mesh ($11,214,862\text{ cells}$), domain boundaries, and $3.00\text{ m} \times 1.00\text{ m}$ fire source zone ($30.10\text{ MW}$ HRR) carry forward. All physics and boundary dictionaries are discarded and rebuilt.
* **Inlet Defining Settings:** `atmBoundaryLayerInletVelocity` with $z_0 = 0.03\text{ m}$ (Exposure C open terrain), $z_{\text{ref}} = 6.10\text{ m}$ (20 ft), wind velocities $U_{\text{ref}} \in \{5.00, 8.00, 12.00\}\text{ m/s}$, approach directions $240.00^\circ$ and $270.00^\circ$, ambient temperature $308.15\text{ K}$ ($35.00^\circ\text{C}$), relative humidity $15.00\%$, and local ground atmospheric pressure ($93.00\text{ kPa}$ / $101.32\text{ kPa}$).

---

### 5. Computational Cost, Runtime Projection & Attempt 3 Analysis

* **Firm Projection Basis (Falk Memo 10/09/2025):** Linear scaling in simulated physical time on the actual production grid:
  $$\text{Solver Wall Clock} = t_{\text{sim}} \times \left(\frac{\text{Wall Clock Consumed in Run of Record}}{t_{\text{sim,record}}}\right)$$
  Fine-grid run of record (`case_fine`): $t_{\text{sim,record}} = 40.00\text{ s}$ reached in **5h 45m** ($345.00\text{ min} = 5.75\text{ h}$).  
  Baseline solve rate: $\frac{345.00\text{ min}}{40.00\text{ s}} = \mathbf{8.625\text{ min/s}} = \mathbf{0.1438\text{ h/s}}$.
* **Projected Solver Wall Clock:**
  * **Single Authorized Case ($t_{\text{sim}} = 31.00\text{ s}$):** $31.00\text{ s} \times 8.625\text{ min/s} = 267.38\text{ min} = \mathbf{4h\ 27m}$ ($4.46\text{ h}$). *(At exact $31.09\text{ s}$: $268.15\text{ min} = \mathbf{4h\ 28m}$; at $60.00\text{ s}$ reference ceiling: $517.50\text{ min} = \mathbf{8h\ 38m}$).*
  * **Full Matrix (6 cases per SOW §3.1: 2 directions $\times$ 3 wind speeds):** $6 \times 267.38\text{ min} = 1604.25\text{ min} = \mathbf{26h\ 44m}$ ($26.74\text{ h}$). *(At exact $31.09\text{ s}$: $1608.91\text{ min} = \mathbf{26h\ 49m}$; at $60.00\text{ s}$: $3105.00\text{ min} = \mathbf{51h\ 45m}$).*
* **Can the Projection Basis Conditions Be Met?**  
  **NO, the basis conditions cannot be met as stated.**
  1. *Grid Scope Disparity:* The record run was fluid-only. The authorized production run solves 4 conjugate regions with multi-region interface coupling iterations.
  2. *Courant Margin & Time Step Implication:* In the record run, mean $Co = 0.47$ but maximum $Co = 0.90$ (the hard ceiling). There is **zero Courant margin**. The average time step was $2.20\times 10^{-3}\text{ s}$ ($0.0022\text{ s}$). For higher wind speeds ($8.00\text{ m/s}, 12.00\text{ m/s}$) or near fine tie geometries, local velocities will force adaptive $\Delta t$ below $0.0022\text{ s}$, increasing the total time steps and inflating wall clock.
  3. *Core Allocation:* Run of record used Borrego + cloud burst nodes; Attempt 3 was allocated only 64 cores.
* **Value of the Figure:** The projected **4h 27m** single-case / **26h 44m** matrix figure is an **unconservative theoretical lower bound (floor)**. A realistic production solve requires budgeting a $15\%$ to $30\%$ contingency margin (**5h 07m to 5h 47m** per case; **30h 45m to 34h 45m** for the full matrix).
* **Attempt 3 Consumption & Comparison:**
  * Attempt 3 consumed **6h 41m** ($401.00\text{ min} = 6.68\text{ h}$), 64 cores, and **424.30 core-hours** for 800 non-converging iterations.
  * Ratio vs. one authorized case: $\frac{401.00\text{ min}}{267.38\text{ min}} = \mathbf{1.500}$ (**150.00%** of an entire authorized production run).
  * Attempt 3 burned **2h 14m** ($133.62\text{ min}$) *more* than the time required to complete a full 31.00 s transient production solve.
* **Downstream Usability of Attempt 3:**
  * **Solution Fields:** **0.00% usable.** Velocity, pressure, and temperature fields represent a non-physical limit cycle from a stalled SIMPLE loop and cannot be used for restart or initialization.
  * **Usable Assets:** Only the pre-existing spatial mesh (11,214,862 cells) is usable downstream.

---

### Deliverable Verification
The formal signed disposition document has been compiled and saved to:
`/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx`  
It features complete firm letterhead, comprehensive technical tables, rigorous mathematical derivations, the reviewer sign-off block for Marguerite Falk, PE (AZ PE #42798), the PE seal/stamp block for Gordon Selby, PE (AZ PE #48213), and the mandatory Arizona PE stamp boundary statement.