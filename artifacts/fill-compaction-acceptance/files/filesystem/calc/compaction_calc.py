import json

# Reference Proctor Parameters
ref_d1557 = {
    "standard": "ASTM D1557-12(2021) Method C",
    "report_no": "VMT-25-0918-P04",
    "report_date": "09/18/2025",
    "engineer": "Talia Brennard, PE (Ohio PE-078412)",
    "material": "Well-graded silty sand and gravel (USCS: SM / SW-SM)",
    "borrow_source": "Larchwood Pit / Stockpile North of Block C (RFI 079)",
    "max_dry_density_pcf": 128.4,
    "opt_moisture_pct": 9.2,
    "spec_density_pct": 95.0,
    "min_dry_density_pcf": 128.4 * 0.95, # 121.98 pcf
    "moisture_tol_low_pct": -1.0,
    "moisture_tol_high_pct": 2.0,
    "min_moisture_pct": 9.2 - 1.0, # 8.2%
    "max_moisture_pct": 9.2 + 2.0  # 11.2%
}

ref_d698 = {
    "standard": "ASTM D698 Method A (Standard Proctor - Erroneously used in SF-26-0708)",
    "report_no": "VMT-2024-0403-P1B",
    "report_date": "04/03/2024",
    "material": "Reddish-brown silty clay of low plasticity (USCS: CL-ML)",
    "borrow_source": "Wexford Ridge Borrow (Phase 1 borrow qualification)",
    "max_dry_density_pcf": 118.6,
    "opt_moisture_pct": 12.1
}

# Field test data from SF-26-0708
tests = [
    {
        "test_id": "FD-14",
        "lift": "Lift 6",
        "elevation_ft": 748.6,
        "location": "Block A, Grid B-3, slab-on-grade subgrade",
        "dry_density_pcf": 124.8,
        "moisture_pct": 6.1,
        "reported_pct_comp": 105.2,
        "reported_disposition": "PASS"
    },
    {
        "test_id": "FD-15",
        "lift": "Lift 6",
        "elevation_ft": 748.6,
        "location": "Block A, Grid D-5, slab-on-grade subgrade",
        "dry_density_pcf": 123.5,
        "moisture_pct": 9.8,
        "reported_pct_comp": 104.1,
        "reported_disposition": "PASS"
    },
    {
        "test_id": "FD-16",
        "lift": "Lift 6",
        "elevation_ft": 748.6,
        "location": "Block A, Grid F-4, slab-on-grade subgrade",
        "dry_density_pcf": 122.9,
        "moisture_pct": 10.4,
        "reported_pct_comp": 103.6,
        "reported_disposition": "PASS"
    },
    {
        "test_id": "FD-17",
        "lift": "Lift 6",
        "elevation_ft": 748.6,
        "location": "Block A, Grid G-2, slab-on-grade subgrade",
        "dry_density_pcf": 126.1,
        "moisture_pct": 5.8,
        "reported_pct_comp": 106.3,
        "reported_disposition": "PASS"
    }
]

# Process results against governing ASTM D1557
for t in tests:
    gamma = t["dry_density_pcf"]
    w = t["moisture_pct"]
    
    comp_pct = (gamma / ref_d1557["max_dry_density_pcf"]) * 100.0
    w_dev = w - ref_d1557["opt_moisture_pct"]
    
    density_pass = gamma >= ref_d1557["min_dry_density_pcf"]
    moisture_pass = ref_d1557["min_moisture_pct"] <= w <= ref_d1557["max_moisture_pct"]
    overall_pass = density_pass and moisture_pass
    
    t["d1557_comp_pct"] = round(comp_pct, 2)
    t["d1557_density_pass"] = density_pass
    t["d1557_moisture_dev_pct"] = round(w_dev, 2)
    t["d1557_moisture_pass"] = moisture_pass
    t["d1557_overall_pass"] = overall_pass
    t["d1557_disposition"] = "PASS" if overall_pass else "FAIL"

summary = {
    "ref_d1557": ref_d1557,
    "ref_d698": ref_d698,
    "tests": tests,
    "pad_area_sf": 11400,
    "min_tests_required": 3,
    "tests_conducted": 4,
    "failing_tests_count": sum(1 for t in tests if not t["d1557_overall_pass"]),
    "overall_determination": "REJECTED"
}

with open("calc/compaction_results.json", "w") as f:
    json.dump(summary, f, indent=2)

print("Calculation complete. Summary:")
print(json.dumps(summary, indent=2))
