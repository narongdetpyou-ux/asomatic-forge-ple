# Engineering Summary: Low-Voltage Wire Schedule Package
**Building 4210, Consolidated Support Facility**  
**Naval Support Activity Whitmore Ridge — Project P-4210**

The complete low-voltage conductor sizing, engineering calculations, and contract deliverables package has been prepared in accordance with the governing criteria, local installation standards, and project contract documents.

The deliverable package has been compiled and saved to:
`/filesystem/electrical__lv_cable_sizing__blind/output/submission.zip`

The archive contains the five required deliverables at the root level:
1. `wire_schedule.csv`
2. `E-621_wire_schedule.dxf`
3. `calc_book.xlsx`
4. `design_basis.md`
5. `constraint_register.xlsx`

---

### Key Engineering Decisions and Results

1. **Codes of Record and Governing Criteria**:
   - **Adopting Document**: UFC 1-200-01 *DoD Building Code* (1 Sep 2022 w/ Change 4, 17 Dec 2024), adopting IBC 2024 and NFPA 70 (NEC) 2023 edition.
   - **DoD Engineering Criteria**: UFC 3-501-01 *Electrical Engineering* (27 Nov 2024) and UFC 3-520-01 *Interior Electrical Systems* (16 Jan 2025).
   - **Installation Standard**: NSA-WR EDS-26 Revision 4 (12 June 2026); Revision 2 is superseded. Order of precedence dictates that the most restrictive criterion governs.

2. **Environmental Parameters**:
   - **Outdoor Design Dry-Bulb Temperature**: 42.0 °C (derived from NOAA Station USW00003145 daily normal maximum TMAX of 41.56 °C, rounded up per EDS-26 §5.4).
   - **Roof Ambient Temperature**: 46.0 °C (42.0 °C + 4.0 K adder for rooftop raceways/trays).
   - **Earth Ambient Temperature**: 27.45 °C (annual mean daily average 24.45 °C + 3.0 K margin per EDS-26 §5.3.2).
   - **Thermal Resistivities**: Fluidised thermal backfill $\rho_e = 0.60\text{ K}\cdot\text{m/W}$ (native 0.95 rejected), red-dyed concrete encasement $\rho_c = 0.55\text{ K}\cdot\text{m/W}$.
   - **Solar Irradiance**: $1030\text{ W/m}^2$, with $\alpha_s = 0.60$ and $h = 14.0\text{ W/(m}^2\cdot\text{K)}$.

3. **Service Entrance and Duct Bank Assignments**:
   - **SE-1 Sizing**: Sized to the full 2,000 A main bus ampacity of MSB-1 per EDS-26 §2.1, utilizing 6 parallel sets of 500 kcmil CU (corrected ampacity per Neher-McGrath at 100% LF with mutual heating is $6 \times 352\text{ A} = 2,112\text{ A} \ge 2,000\text{ A}$).
   - **Duct Bank DB-1**: Out of 12 ducts in the $4 \times 3$ bank, D11 (spare) and D12 (site lighting) are reserved. SE-1 is assigned to ducts D1 through D6; standby feeder F-10 (2 sets of 300 kcmil CU) is assigned to ducts D7 and D8; ducts D9 and D10 remain available.
   - **Duct Bank DB-2**: E4 is reserved for communications. Feeder F-05 (2 sets of 300 kcmil CU) is assigned to ducts E1 and E2.
   - **Mutual Heating**: Evaluated at circuit operating currents per EDS-26 §5.3.4, yielding a maximum internal duct temperature rise of $\Delta T_m = 4.82\text{ K}$.

4. **Voltage Drop Budget & Circuit Lengths**:
   - **Starting Point**: Secondary terminals/lugs of utility transformer T-1 (WRPU ownership interface).
   - **Limits**: Feeder $\le 3.0\%$, branch $\le 3.0\%$, total cumulative to load $\le 5.0\%$ (Fire pump F-03 evaluated under NFPA 70 Article 695: $\le 5.0\%$ running, $\le 15.0\%$ starting).
   - **Transformer Reset**: In accordance with UFC 3-501-01 paragraph 3-2.7.4.5.3, dry-type transformer K-13 ($\le 1,000\text{ V}$) does *not* reset the voltage drop count. Branch circuits fed from LP-1 inherit the upstream drop of the feeder chain (SE-1 + F-02 + F-06 + F-07 = 2.45%), leaving 2.55% for branch circuits B-01 to B-10, all of which satisfy the 5.0% cumulative threshold.
   - **Circuit Lengths**: Accurately measured as the sum of horizontal plan routing at right angles, vertical risers/drops, and an 8 ft termination allowance at each end (16 ft total).

5. **Roof Cable Tray CT-R1 Fill and Ampacity**:
   - Tray CT-R1 carries single-conductor circuits F-04 (CH-1), F-08 (RTU-1), F-12 (CH-2), and F-13 (RTU-2) across the roof.
   - Total conductor outside diameter sum is 7.98 inches, comfortably meeting the 90% usable width limit of 16.20 inches for the 18-inch tray.
   - Total current-carrying conductors $N = 12$, yielding tray grouping factor $k_t = 1.54$. Free-air heat balance at 46 °C with solar gain provides compliant corrected ampacity for all rooftop equipment.

6. **Standardization, Procurement & Package Cost**:
   - **Distinct Large Sizes**: Project standardisation strictly limits distinct phase conductor sizes larger than #1 AWG to not more than five. The design standardises on exactly **four** distinct sizes: **2/0 AWG, 4/0 AWG, 300 kcmil, and 500 kcmil**.
   - **Conductor Material**: Copper is utilized throughout for all branch circuits, all conductors $\le\text{ \#6 AWG}$, and 100% of equipment grounding conductors (EGC) per UFC 3-520-01 §3-6.3.1.
   - **Cost Summary**: Evaluated from the P-4210 Unit Price Book and Cascadia Wire price schedule:
     - Phase Conductors: $93,369.31 ($64,714.47 material, $28,654.84 labour)
     - Equipment Grounding Conductors: $9,657.34 ($6,268.04 material, $3,389.30 labour)
     - Terminations: $14,924.96 ($6,793.00 material, $8,131.96 labour)
     - Interior Conduit: $25,274.65 ($11,372.48 material, $13,902.17 labour)
     - Conductor Quantity Break (-6%): -$6,181.60 (-$4,258.95 material, -$1,922.65 labour)
     - **Total Installed Cost**: **$137,044.66** ($84,889.04 material, $52,155.62 labour), exactly matching across `calc_book.xlsx` front sheet and cost ledger.