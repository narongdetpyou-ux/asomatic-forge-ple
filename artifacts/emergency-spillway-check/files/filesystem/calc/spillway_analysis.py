import math
import json

# ==========================================
# DESERT SAGE RANCH PHASE 3 - EMERGENCY SPILLWAY CALCULATION & VERIFICATION
# ==========================================

# 1. Basin Elevations & Geometries (Record: Sheet C-9, Sheet C-6, MDS Appendix D-2)
elev_bottom = 2851.00       # ft NAVD 88 (Basin bottom)
elev_wsel_100 = 2857.91     # ft NAVD 88 (100-year design WSEL)
elev_spillway_crest = 2858.50 # ft NAVD 88 (Emergency spillway crest)
elev_top_of_berm = 2859.20   # ft NAVD 88 (Top of berm)
elev_toe_grade = 2853.00    # ft NAVD 88 (Natural grade at downstream toe)

# Freeboard Calculations
fb_total = elev_top_of_berm - elev_wsel_100 # 2859.20 - 2857.91 = 1.29 ft
fb_crest_to_wsel = elev_spillway_crest - elev_wsel_100 # 2858.50 - 2857.91 = 0.59 ft
fb_crest_to_berm = elev_top_of_berm - elev_spillway_crest # 2859.20 - 2858.50 = 0.70 ft

# C-9 Drawing Text Discrepancies
c9_detail_text_fb = 0.71    # ft (C-9 detail claims crest is 0.71' above 100-yr WSEL)
c9_note5_text_fb = 0.60     # ft (C-9 Note 5 claims crest is 0.60' above 100-yr WSEL)
err_detail = c9_detail_text_fb - fb_crest_to_wsel # +0.12 ft error
err_note5 = c9_note5_text_fb - fb_crest_to_wsel   # +0.01 ft error

# 2. Hydraulic Demands
# Demand 1: Peak inflow to Phase 3 basin (unattenuated)
# Record: MDS Appendix D-1, Storm Drain HGL Line A summary, Hydrology Worksheet
q_peak_inflow = 88.40       # cfs (100-year, 6-hour peak inflow delivered to basin via S-15)

# Demand 2: Routed basin outflow at spillway crest elevation
# Record: MDS Appendix D-2
q_routed_crest = 41.50      # cfs (MDS stage-discharge at elev 2858.50')

# Demand 3: 100-year peak outflow via primary outlet structure
# Record: MDS Appendix D-1, Table 4-1
q_primary_outflow = 27.90   # cfs (100-year routed outflow through 12"x18" orifice)

# 3. As-Drawn Spillway Capacity Check
# Broad-crested weir equation: Q = C * L * H^(1.5)
# Drawn weir length: L = 20.00 ft
# Available head to top of berm: H_avail = 0.70 ft
c_broad_crested = 3.00      # US customary weir coefficient (typically 2.6 to 3.087; 3.0 standard)
c_broad_crested_conservative = 2.63

l_drawn = 20.00             # ft (weir length along berm)
h_max_drawn = fb_crest_to_berm # 0.70 ft

q_cap_drawn_30 = c_broad_crested * l_drawn * (h_max_drawn ** 1.5)
q_cap_drawn_263 = c_broad_crested_conservative * l_drawn * (h_max_drawn ** 1.5)

# Head required to pass 88.40 cfs through drawn 20 ft weir
h_req_88_drawn = (q_peak_inflow / (c_broad_crested * l_drawn)) ** (2.0 / 3.0)
wsel_overtop_drawn = elev_spillway_crest + h_req_88_drawn
berm_overtop_depth = wsel_overtop_drawn - elev_top_of_berm

# Head required to pass 41.50 cfs through drawn 20 ft weir
h_req_41_drawn = (q_routed_crest / (c_broad_crested * l_drawn)) ** (2.0 / 3.0)
wsel_crest_flow_drawn = elev_spillway_crest + h_req_41_drawn
overtop_41 = wsel_crest_flow_drawn - elev_top_of_berm

# 4. Required Weir Sizing
# To convey Q_peak = 88.40 cfs within available head H = 0.70 ft:
l_req_88 = q_peak_inflow / (c_broad_crested * (h_max_drawn ** 1.5))
# To convey Q = 41.50 cfs within available head H = 0.70 ft:
l_req_41 = q_routed_crest / (c_broad_crested * (h_max_drawn ** 1.5))

# If length is set to 50.00 ft:
l_proposed = 50.00          # ft
q_cap_proposed = c_broad_crested * l_proposed * (h_max_drawn ** 1.5)
h_req_proposed_88 = (q_peak_inflow / (c_broad_crested * l_proposed)) ** (2.0 / 3.0)
residual_fb_proposed = elev_top_of_berm - (elev_spillway_crest + h_req_proposed_88)

# 5. Downstream Apron & Energy Dissipation Check
drop_height = elev_spillway_crest - elev_toe_grade # 2858.50 - 2853.00 = 5.50 ft
berm_ext_slope = 3.0        # 3H:1V exterior slope
slope_run_ft = berm_ext_slope * drop_height # 3 * 5.50 = 16.50 ft
apron_length_drawn = 15.00  # ft (drawn on C-9)
apron_deficit = apron_length_drawn - slope_run_ft # -1.50 ft (fails to even reach the toe!)

# Minimum riprap thickness per CCRFCD standard:
d50_in = 12.00              # in
d50_ft = 1.00               # ft
t_riprap_min_in = 2.0 * d50_in # 24.0 in (2.0 ft)
bedding_thickness_in = 6.00 # in Type II / gravel filter

# 6. Storage Allocation Check
vol_alloc_mds = 6.40        # ac-ft (Phase 3 allocation in MDS Table 4-1)
vol_provided_c9 = 6.40      # ac-ft (provided at 100-yr WSEL 2857.91 ft on C-9)
vol_reserve_crest = 7.12    # ac-ft (at spillway crest 2858.50 ft)
vol_structural_berm = 8.02  # ac-ft (at top of berm 2859.20 ft)

results = {
    "elevations": {
        "basin_bottom_ft": elev_bottom,
        "wsel_100_ft": elev_wsel_100,
        "spillway_crest_ft": elev_spillway_crest,
        "top_of_berm_ft": elev_top_of_berm,
        "toe_grade_ft": elev_toe_grade
    },
    "freeboard": {
        "total_berm_freeboard_ft": fb_total,
        "crest_to_wsel_ft": fb_crest_to_wsel,
        "crest_to_berm_ft": fb_crest_to_berm,
        "c9_detail_text_fb_ft": c9_detail_text_fb,
        "c9_note5_text_fb_ft": c9_note5_text_fb,
        "error_detail_ft": err_detail,
        "error_note5_ft": err_note5
    },
    "hydraulics": {
        "q_peak_inflow_cfs": q_peak_inflow,
        "q_routed_crest_cfs": q_routed_crest,
        "q_primary_outflow_cfs": q_primary_outflow,
        "drawn_weir_length_ft": l_drawn,
        "drawn_weir_head_ft": h_max_drawn,
        "drawn_capacity_c30_cfs": q_cap_drawn_30,
        "drawn_capacity_c263_cfs": q_cap_drawn_263,
        "demand_capacity_ratio_inflow": q_peak_inflow / q_cap_drawn_30,
        "demand_capacity_ratio_routed": q_routed_crest / q_cap_drawn_30,
        "h_req_drawn_inflow_ft": h_req_88_drawn,
        "wsel_overtop_drawn_ft": wsel_overtop_drawn,
        "berm_overtop_depth_ft": berm_overtop_depth,
        "h_req_drawn_routed_ft": h_req_41_drawn,
        "wsel_crest_flow_drawn_ft": wsel_crest_flow_drawn,
        "overtop_41_ft": overtop_41,
        "l_req_inflow_88_ft": l_req_88,
        "l_req_routed_41_ft": l_req_41,
        "l_proposed_ft": l_proposed,
        "q_cap_proposed_cfs": q_cap_proposed,
        "h_req_proposed_88_ft": h_req_proposed_88,
        "residual_fb_proposed_ft": residual_fb_proposed
    },
    "apron": {
        "drop_height_ft": drop_height,
        "exterior_slope": f"{berm_ext_slope}H:1V",
        "slope_run_ft": slope_run_ft,
        "apron_length_drawn_ft": apron_length_drawn,
        "apron_deficit_ft": apron_deficit,
        "d50_in": d50_in,
        "t_riprap_min_in": t_riprap_min_in,
        "bedding_thickness_in": bedding_thickness_in
    },
    "storage": {
        "vol_alloc_mds_ac_ft": vol_alloc_mds,
        "vol_provided_c9_ac_ft": vol_provided_c9,
        "vol_reserve_crest_ac_ft": vol_reserve_crest,
        "vol_structural_berm_ac_ft": vol_structural_berm
    }
}

with open("calc/spillway_results.json", "w") as f:
    json.dump(results, f, indent=2)

print("Calculation complete. Results written to calc/spillway_results.json")
for k, v in results.items():
    print(f"=== {k} ===")
    for sk, sv in v.items():
        print(f"  {sk}: {sv}")
