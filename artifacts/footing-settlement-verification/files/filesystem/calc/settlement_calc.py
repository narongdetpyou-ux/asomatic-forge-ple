import math
import json

# Soil Parameters for Stratum 2 CL Clay Aquitard
H_ft = 18.0
H_in = H_ft * 12.0 # 216.0 inches
e0 = 0.92
sigma_0 = 1850.0 # psf at mid-depth El. 729.0
sigma_p = 1900.0 # psf (Casagrande preconsolidation)
Cc = 0.28
Cr = 0.045
cv_cm2_s = 4.5e-4
cv_ft2_day = cv_cm2_s * (1.0 / 30.48)**2 * 86400 # 0.041806 ft2/day
H_dr_ft = H_ft / 2.0 # 9.0 ft double drainage

# Loading
delta_sigma_governing = 900.0 # psf at mid-depth (interior columns C-6, C-7)
sigma_f_governing = sigma_0 + delta_sigma_governing # 2750.0 psf

delta_sigma_corner = 500.0 # psf at mid-depth (corner columns C-1, C-4, C-11, C-12)
sigma_f_corner = sigma_0 + delta_sigma_corner # 2350.0 psf

# Primary Consolidation Settlement - Governing Interior
# Accounting for preconsolidation (sigma_0 < sigma_p < sigma_f)
Sc_recomp_gov = (H_in / (1.0 + e0)) * Cr * math.log10(sigma_p / sigma_0)
Sc_virgin_gov = (H_in / (1.0 + e0)) * Cc * math.log10(sigma_f_governing / sigma_p)
Sc_total_gov = Sc_recomp_gov + Sc_virgin_gov

# Purely normally consolidated formula (sigma_p = sigma_0)
Sc_nc_gov = (H_in / (1.0 + e0)) * Cc * math.log10(sigma_f_governing / sigma_0)

# Primary Consolidation Settlement - Corner Footing
Sc_recomp_cor = (H_in / (1.0 + e0)) * Cr * math.log10(sigma_p / sigma_0)
Sc_virgin_cor = (H_in / (1.0 + e0)) * Cc * math.log10(sigma_f_corner / sigma_p)
Sc_total_cor = Sc_recomp_cor + Sc_virgin_cor

# Differential Consolidation Settlement
delta_Sc = Sc_total_gov - Sc_total_cor

# Immediate Elastic Settlement from CB-GEO-007 Sheet 3
Si_gov = 0.90 # in (F-C6)
Si_cor = 0.70 # in (F-C12)
delta_Si = 0.20 # in

# Total Settlement (Immediate + Consolidation)
S_total_gov = Si_gov + Sc_total_gov
S_total_cor = Si_cor + Sc_total_cor
delta_S_total = delta_Si + delta_Sc

# Tolerances (Spec 31 20 00 Art 3.6 / DBM Rev.2 Sec 7.3)
tol_total = 1.0 # in
tol_diff = 0.5 # in

# Utilization / Ratios
ratio_total = S_total_gov / tol_total
ratio_diff = delta_S_total / tol_diff
ratio_Sc_alone = Sc_total_gov / tol_total

# Consolidation Timing
t_50_days = 0.197 * (H_dr_ft**2) / cv_ft2_day
t_90_days = 0.848 * (H_dr_ft**2) / cv_ft2_day
t_50_years = t_50_days / 365.25
t_90_years = t_90_days / 365.25

# At Round 15 (06/26/2026, 196 days from 12/12/2025)
t_elapsed_days = 196.0
Tv_196 = cv_ft2_day * t_elapsed_days / (H_dr_ft**2)
U_196 = 2.0 * math.sqrt(Tv_196 / math.pi)

# Field Monitoring Data Round 15
mon_max_val = 0.61 # in at MP-7 (interior C-7)
mon_min_val = 0.31 # in at MP-12 (corner C-12)
mon_overall_diff = mon_max_val - mon_min_val # 0.30 in
mon_adj_diff = 0.61 - 0.36 # 0.25 in (MP-7 vs MP-10)
mon_last_rate = 0.07 / 14.0 # 0.0050 in/day
mon_first_rate = 0.03 / 14.0 # 0.0021 in/day

results = {
    "parameters": {
        "H_ft": H_ft,
        "H_in": H_in,
        "e0": e0,
        "sigma_0_psf": sigma_0,
        "sigma_p_psf": sigma_p,
        "Cc": Cc,
        "Cr": Cr,
        "cv_cm2_s": cv_cm2_s,
        "cv_ft2_day": round(cv_ft2_day, 5),
        "H_dr_ft": H_dr_ft,
        "delta_sigma_governing_psf": delta_sigma_governing,
        "delta_sigma_corner_psf": delta_sigma_corner
    },
    "consolidation_settlement": {
        "Sc_recomp_gov_in": round(Sc_recomp_gov, 4),
        "Sc_virgin_gov_in": round(Sc_virgin_gov, 4),
        "Sc_total_gov_in": round(Sc_total_gov, 4),
        "Sc_nc_gov_in": round(Sc_nc_gov, 4),
        "Sc_total_cor_in": round(Sc_total_cor, 4),
        "delta_Sc_in": round(delta_Sc, 4)
    },
    "total_settlement": {
        "Si_gov_in": Si_gov,
        "Si_cor_in": Si_cor,
        "delta_Si_in": delta_Si,
        "S_total_gov_in": round(S_total_gov, 4),
        "S_total_cor_in": round(S_total_cor, 4),
        "delta_S_total_in": round(delta_S_total, 4)
    },
    "checks": {
        "tol_total_in": tol_total,
        "tol_diff_in": tol_diff,
        "ratio_total": round(ratio_total, 2),
        "ratio_diff": round(ratio_diff, 2),
        "ratio_Sc_alone": round(ratio_Sc_alone, 2)
    },
    "timing": {
        "t_50_days": round(t_50_days, 1),
        "t_50_years": round(t_50_years, 2),
        "t_90_days": round(t_90_days, 1),
        "t_90_years": round(t_90_years, 2),
        "t_elapsed_days": t_elapsed_days,
        "Tv_196": round(Tv_196, 4),
        "U_196_pct": round(U_196 * 100.0, 1)
    },
    "monitoring": {
        "mon_max_val_in": mon_max_val,
        "mon_min_val_in": mon_min_val,
        "mon_overall_diff_in": round(mon_overall_diff, 2),
        "mon_adj_diff_in": round(mon_adj_diff, 2),
        "mon_last_rate_in_day": round(mon_last_rate, 4),
        "mon_first_rate_in_day": round(mon_first_rate, 4)
    }
}

with open("calc/settlement_results.json", "w") as f:
    json.dump(results, f, indent=2)

print("Calculation completed. Results:")
print(json.dumps(results, indent=2))
