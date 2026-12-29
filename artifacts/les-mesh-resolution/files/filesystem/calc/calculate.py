import json
import math

# Reference constants
g = 9.81
R_air = 287.05

# Values from report of record (Phase 1 rev B & Three-grid study)
Q_MW = 30.1
Q_W = 30.1e6
D_star_report = 3.76
dx_report = 0.5
idx_report = D_star_report / dx_report  # 7.52, reported 7.5
pope_tke_pct = 84.0
z_probe_Dstar = 0.75
z_probe_m = z_probe_Dstar * D_star_report  # 2.82 m
flame_length_byram = 5.4  # m
flame_height_heskestad = 11.5  # m

# Standard reference atmosphere used
T_std_K = 293.15
T_std_C = 20.0
rho_std = 1.204
cp_std = 1005.0
p_sl = 101325.0

# Site conditions (Avra Valley WUI)
T_site_min_C = 35.0
T_site_max_C = 42.0
T_site_min_K = T_site_min_C + 273.15
T_site_max_K = T_site_max_C + 273.15
RH_site_min_pct = 10.0
RH_site_max_pct = 25.0
p_site_nominal = 93000.0  # Pa (~730 m elevation)

# Sensitivity calculations for D*
# 1. Exact D* at standard reference
D_star_std_calc = (Q_W / (rho_std * cp_std * T_std_K * math.sqrt(g)))**0.4
idx_std_calc = D_star_std_calc / dx_report

# 2. Site conditions at p = 93 kPa, T = 35 C and 42 C
cp_site = 1007.0

rho_site_35 = p_site_nominal / (R_air * T_site_min_K)
D_star_site_35 = (Q_W / (rho_site_35 * cp_site * T_site_min_K * math.sqrt(g)))**0.4
idx_site_35 = D_star_site_35 / dx_report

rho_site_42 = p_site_nominal / (R_air * T_site_max_K)
D_star_site_42 = (Q_W / (rho_site_42 * cp_site * T_site_max_K * math.sqrt(g)))**0.4
idx_site_42 = D_star_site_42 / dx_report

# 3. Sea level pressure (101.3 kPa) at site temperatures 35 C and 42 C
rho_sl_35 = p_sl / (R_air * T_site_min_K)
D_star_sl_35 = (Q_W / (rho_sl_35 * cp_site * T_site_min_K * math.sqrt(g)))**0.4
idx_sl_35 = D_star_sl_35 / dx_report

# 4. Decoupled sensitivity (rho held at 1.204, T = 42 C)
D_star_decoupled = (Q_W / (rho_std * cp_site * T_site_max_K * math.sqrt(g)))**0.4
idx_decoupled = D_star_decoupled / dx_report

results = {
    "Q_MW": Q_MW,
    "Q_W": Q_W,
    "D_star_report": D_star_report,
    "dx_report": dx_report,
    "idx_report": round(idx_report, 2),
    "idx_report_stated": 7.5,
    "pope_tke_pct": pope_tke_pct,
    "z_probe_m": round(z_probe_m, 2),
    "flame_length_byram": flame_length_byram,
    "flame_height_heskestad": flame_height_heskestad,
    "T_std_C": T_std_C,
    "T_std_K": T_std_K,
    "rho_std": rho_std,
    "cp_std": cp_std,
    "D_star_std_calc": round(D_star_std_calc, 4),
    "idx_std_calc": round(idx_std_calc, 3),
    "T_site_min_C": T_site_min_C,
    "T_site_max_C": T_site_max_C,
    "T_site_min_K": T_site_min_K,
    "T_site_max_K": T_site_max_K,
    "p_site_nominal_Pa": p_site_nominal,
    "rho_site_35": round(rho_site_35, 3),
    "rho_site_42": round(rho_site_42, 3),
    "D_star_site_35": round(D_star_site_35, 4),
    "D_star_site_42": round(D_star_site_42, 4),
    "idx_site_35": round(idx_site_35, 3),
    "idx_site_42": round(idx_site_42, 3),
    "D_star_sl_35": round(D_star_sl_35, 4),
    "idx_sl_35": round(idx_sl_35, 3),
    "D_star_decoupled": round(D_star_decoupled, 4),
    "idx_decoupled": round(idx_decoupled, 3),
    "band_min": 5.0,
    "band_max": 10.0,
    "band_met": True,
    "tke_min_pct": 80.0,
    "tke_met": True
}

with open('calc/results.json', 'w') as f:
    json.dump(results, f, indent=2)

print("Updated calc/results.json successfully.")
