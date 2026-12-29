import json
import math

# Baseline Section 2
s2_orig = {
    '2.04': {'desc': '36-inch RCP, Class III, in trench, complete in place', 'qty': 870, 'unit': 'LF', 'price': 172.0, 'sheet': 'C-8'},
    '2.06': {'desc': '48-inch RCP, Class III, in trench, complete in place', 'qty': 687, 'unit': 'LF', 'price': 258.0, 'sheet': 'C-8'},
    '2.08': {'desc': '60-inch RCP, Class III, in trench, complete in place', 'qty': 1334, 'unit': 'LF', 'price': 372.0, 'sheet': 'C-8, C-6'},
    '2.30': {'desc': 'Catch basin, Type A, standard curb inlet, depth <= 6 ft', 'qty': 12, 'unit': 'EA', 'price': 4850.0, 'sheet': 'C-8'},
    '2.34': {'desc': 'Drop inlet, area drain', 'qty': 2, 'unit': 'EA', 'price': 3900.0, 'sheet': 'None (stands)'},
    '2.35': {'desc': 'Storm drain manhole, 48-inch dia., depth <= 8 ft', 'qty': 14, 'unit': 'EA', 'price': 6400.0, 'sheet': 'C-8'},
    '2.39': {'desc': 'Junction structure, cast-in-place, sized per plan', 'qty': 60, 'unit': 'CY', 'price': 1150.0, 'sheet': 'None (stands)'},
    '2.40': {'desc': 'Headwall, cast-in-place, up to 48-inch pipe', 'qty': 2, 'unit': 'EA', 'price': 5400.0, 'sheet': 'None (stands)'},
    '2.42': {'desc': 'Riprap, D50 = 12 inches, on filter fabric', 'qty': 500, 'unit': 'SY', 'price': 86.0, 'sheet': 'C-9 (stands)'},
    '2.44': {'desc': 'Detention basin excavation, unclassified material', 'qty': 10000, 'unit': 'CY', 'price': 9.75, 'sheet': 'C-9 (stands)'},
    '2.45': {'desc': 'Detention basin outlet structure, per plan', 'qty': 1, 'unit': 'LS', 'price': 28000.0, 'sheet': 'C-9 (stands - Actual)'},
    '2.46': {'desc': 'Detention basin fencing, 6-ft chain link', 'qty': 1400, 'unit': 'LF', 'price': 34.0, 'sheet': 'None (stands)'},
    '2.99': {'desc': 'Field connections to Phase 2 storm outfall structure', 'qty': 1, 'unit': 'LS', 'price': 2300.0, 'sheet': 'None (stands)'},
}

orig_s2_subtotal = sum(v['qty'] * v['price'] for v in s2_orig.values())
print(f"Original Section 2 Subtotal: ${orig_s2_subtotal:,.2f}")

# Reconciled Section 2
# 1. Missing Item Added: 30" RCP (Item 2.03) from Sheet C-9 / C-6 (100 LF @ $138.00 = $13,800.00)
# 2. Unit-Price Change: Manholes on Sheet C-8 are 5-foot (60-inch) diameter per Note 3.
#    Item 2.36 (60-inch dia., depth <= 10 ft) published price is $8,750.00 (was $6,400.00 for 48-inch).
#    14 EA @ $8,750.00 = $122,500.00 (diff: +$32,900.00).
# 3. Flagged Item: Item 2.30 (Curb Inlets). Plans specify Type G (SD-305). Published schedule lacks Type G.
#    Per prompt, flagged and amount already carried ($58,200.00) stands in subtotal.
# 4. Item 2.45: Schedule states 'Actual, >= $18,000'. Amount carried ($28,000.00) stands.
# 5. Items with no plan dimensions/stationing (2.34, 2.39, 2.40, 2.42, 2.44, 2.46, 2.99): Amounts carried stand.

rev_s2_subtotal = orig_s2_subtotal + 13800.0 + 32900.0
print(f"Corrected Section 2 Subtotal: ${rev_s2_subtotal:,.2f}")

# Overall Estimate
orig_const_subtotal = 4856565.75
non_s2_subtotal = orig_const_subtotal - orig_s2_subtotal
rev_const_subtotal = non_s2_subtotal + rev_s2_subtotal
print(f"Corrected Construction Subtotal: ${rev_const_subtotal:,.2f}")

section_9_allowances = 500000.0 # 11.01 ($350k) + 11.03 ($150k)
rev_total_unrounded = rev_const_subtotal + section_9_allowances
print(f"Revised Total Cost (unrounded): ${rev_total_unrounded:,.2f}")

rev_bond_rounded = math.ceil(rev_total_unrounded / 1000.0) * 1000.0
print(f"Revised Rounded Bond Figure: ${rev_bond_rounded:,.2f}")
print(f"Original Rounded Bond Figure: $5,357,000.00")
print(f"Net Bond Increase: ${rev_bond_rounded - 5357000.0:,.2f}")

# Save results to json for reporting
results = {
    "orig_s2_subtotal": orig_s2_subtotal,
    "rev_s2_subtotal": rev_s2_subtotal,
    "s2_variance": rev_s2_subtotal - orig_s2_subtotal,
    "orig_const_subtotal": orig_const_subtotal,
    "rev_const_subtotal": rev_const_subtotal,
    "section_9_allowances": section_9_allowances,
    "rev_total_unrounded": rev_total_unrounded,
    "orig_bond_rounded": 5357000.0,
    "rev_bond_rounded": rev_bond_rounded,
    "bond_variance": rev_bond_rounded - 5357000.0
}

with open("calc/results.json", "w") as f:
    json.dump(results, f, indent=2)
