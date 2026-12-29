import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
import json
import os

# Load computed results
with open('calc/results.json', 'r') as f:
    res = json.load(f)

doc = docx.Document()

# Page Margins: 1 inch
for section in doc.sections:
    section.top_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)
    
    # Header & Footer setup
    header = section.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hrun = hp.add_run("THE CFD ME  |  Tucson, Arizona  |  AZ PE #48213  |  CFDME-2025-041 rev A")
    hrun.font.name = "Calibri"
    hrun.font.size = Pt(8.5)
    hrun.font.color.rgb = RGBColor(120, 120, 120)
    
    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    frun = fp.add_run("CFDME-2025-041 Ocotillo WUI Wildfire, Phase 1 — Resolution Basis Note (Peer-Review Item 4)")
    frun.font.name = "Calibri"
    frun.font.size = Pt(8.5)
    frun.font.color.rgb = RGBColor(120, 120, 120)

# Colors
COLOR_PRIMARY = RGBColor(0, 51, 102)     # Deep Navy
COLOR_SECONDARY = RGBColor(70, 70, 70)   # Charcoal
COLOR_TEXT = RGBColor(30, 30, 30)        # Off-black
HEX_HEADER_BG = "003366"
HEX_ZEBRA_BG = "F4F6F9"
HEX_LIGHT_GRAY = "E0E0E0"

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_cell_shading(cell, color_hex):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)

def format_paragraph(p, space_before=0, space_after=6, line_spacing=1.15):
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing

def add_heading_1(doc, text):
    p = doc.add_paragraph()
    format_paragraph(p, space_before=14, space_after=4)
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(13)
    run.font.bold = True
    run.font.color.rgb = COLOR_PRIMARY
    return p

def add_heading_2(doc, text):
    p = doc.add_paragraph()
    format_paragraph(p, space_before=10, space_after=3)
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(11)
    run.font.bold = True
    run.font.color.rgb = COLOR_SECONDARY
    return p

def add_body(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    format_paragraph(p, space_before=0, space_after=6)
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.font.name = "Calibri"
        r_pre.font.size = Pt(10)
        r_pre.font.bold = True
        r_pre.font.color.rgb = COLOR_TEXT
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(10)
    run.font.color.rgb = COLOR_TEXT
    return p

# --- TITLE BLOCK ---
title_p = doc.add_paragraph()
format_paragraph(title_p, space_before=0, space_after=2)
trun = title_p.add_run("TECHNICAL MEMORANDUM")
trun.font.name = "Calibri"
trun.font.size = Pt(18)
trun.font.bold = True
trun.font.color.rgb = COLOR_PRIMARY

sub_p = doc.add_paragraph()
format_paragraph(sub_p, space_before=0, space_after=12)
srun = sub_p.add_run("Ocotillo Phase 1 Wildfire LES — Resolution Basis Technical Evaluation & Peer-Review Closure Note")
srun.font.name = "Calibri"
srun.font.size = Pt(12)
srun.font.bold = True
srun.font.color.rgb = COLOR_SECONDARY

# --- METADATA TABLE ---
table_meta = doc.add_table(rows=6, cols=2)
table_meta.alignment = WD_TABLE_ALIGNMENT.CENTER
table_meta.autofit = False

meta_data = [
    ("TO:", "Marguerite Falk, PE — Technical Director & Reviewing Engineer (AZ PE #42798)"),
    ("FROM:", "Gordon Selby, PE — Owner & Principal Engineer, The CFD ME (AZ PE #48213)"),
    ("DATE:", "October 10, 2025"),
    ("PROJECT:", "CFDME-2025-041 — Ocotillo Additive Structures WUI Wildfire Exposure, Phase 1"),
    ("SUBJECT:", "LES Resolution Basis Evaluation & Closure of Peer-Review Checklist Item 4"),
    ("REFERENCES:", "CFDME-QA-VS-MR rev 3; Phase 1 Draft Report rev B; Scoping Memo CFDME-2025-041 rev A")
]

for i, (label, val) in enumerate(meta_data):
    row = table_meta.rows[i]
    cell_lbl, cell_val = row.cells[0], row.cells[1]
    cell_lbl.width = Inches(1.5)
    cell_val.width = Inches(5.0)
    set_cell_margins(cell_lbl, 60, 60, 80, 80)
    set_cell_margins(cell_val, 60, 60, 80, 80)
    
    p_lbl = cell_lbl.paragraphs[0]
    format_paragraph(p_lbl, 0, 0)
    r_lbl = p_lbl.add_run(label)
    r_lbl.font.name = "Calibri"
    r_lbl.font.size = Pt(9.5)
    r_lbl.font.bold = True
    r_lbl.font.color.rgb = COLOR_PRIMARY
    
    p_val = cell_val.paragraphs[0]
    format_paragraph(p_val, 0, 0)
    r_val = p_val.add_run(val)
    r_val.font.name = "Calibri"
    r_val.font.size = Pt(9.5)
    r_val.font.color.rgb = COLOR_TEXT
    
    set_cell_shading(cell_lbl, "EBF0F5")
    set_cell_shading(cell_val, "FAFAFA")

doc.add_paragraph() # Spacing

# --- SECTION 1 ---
add_heading_1(doc, "1. Purpose & Problem Statement")
add_body(doc, "During technical peer review of deliverable CFDME-2025-041 Phase 1 Report rev B (Ocotillo Additive Structures WUI Wildfire Exposure), Reviewing Engineer Marguerite Falk, PE held Item 4 of the Peer-Review Checklist in OPEN status: 'Resolution basis: D*/dx and Pope resolved-TKE stated in Verification body (not appendix) per QA Verification Standard rev 3 §5–§6.' The reviewer's note recorded: 'The Verification section must state the LES resolution basis consistent with the firm QA Verification Standard; the current three-grid table in the report body does not by itself satisfy that requirement. The reviewer has not accepted the verification evidence as presented.'")
add_body(doc, "Per project direction, no new simulation runs will be performed for this engagement. This memorandum provides the complete technical basis to resolve the open resolution question using simulation artifacts already present on the firm's file server (/Projects/CFDME-2025-041_Ocotillo_WUI/Case/verification/three_grid_study_outputs.txt and Appendix C of the rev B report). It provides the exact numerical figures for plume resolution and resolved kinetic energy, evaluates governing acceptance criteria under CFDME-QA-VS-MR rev 3, examines the physical probe location and site meteorological sensitivity, and details the specific report revisions required to close Item 4 and enable reviewer sign-off.")

# --- SECTION 2 ---
add_heading_1(doc, "2. Plume Resolution Index on the Reporting Grid")
add_body(doc, "In accordance with Phase 1 Report rev B Section 6.3, the fine mesh (dx = 0.5 m, 11,196,000 cells) was selected as the reporting grid for all six production wildfire cases defined in SOW Section 3.1. The underlying buoyancy-driven length scale and plume resolution index are established as follows:")

# Bullet points / specifics
add_body(doc, f" The LES sub-domain encompasses a 3.0 m segment of the advancing wildfire front, representing a Sonoran buffelgrass surface fire at design head-fire rate of spread R = 0.9 m/s and Byram fireline intensity I = 10,040 kW/m. The total heat release rate applied across the sub-domain is Q_dot = 30.1 MW (30,100 kW; 30,100,000 W).", bold_prefix="• Sub-Domain Fire Heat Release Rate (Q_dot):")
add_body(doc, f" Per CFDME-QA-VS-MR rev 3 Section 2, the characteristic plume diameter D* is computed from D* = ( Q_dot / ( rho_inf · cp · T_inf · sqrt(g) ) )^(2/5). Under standard reference atmospheric conditions (rho_inf = 1.204 kg/m³, cp = 1005 J/(kg·K), T_inf = 293.15 K [20 °C], and g = 9.81 m/s²), the characteristic plume diameter evaluates to D* = {res['D_star_report']} m (exact formula evaluation: {res['D_star_std_calc']} m).", bold_prefix="• Plume Characteristic Diameter (D*):")
add_body(doc, f" The representative grid edge length across the wildfire sub-domain on the fine reporting grid is dx = {res['dx_report']} m (with two local refinement levels in the immediate fire-source zone, preserved across the mesh sequence).", bold_prefix="• Representative Cell Size (dx):")
add_body(doc, f" The resulting plume resolution index is D*/dx = {res['D_star_report']} m / {res['dx_report']} m = {res['idx_report']} (reported as {res['idx_report_stated']}).", bold_prefix="• Plume Resolution Index (D*/dx):")
add_body(doc, f" CFDME-QA-VS-MR rev 3 Section 5.1 mandates that D*/dx shall fall within the band of 5 to 10. The value of 7.5 falls squarely in the center of the required band (a margin of +2.5 above the lower bound of 5, and 2.5 below the upper bound of 10). The plume resolution index criterion is fully satisfied on the reporting grid.", bold_prefix="• Acceptance Band Compliance:")

# --- SECTION 3 ---
add_heading_1(doc, "3. Resolution Acceptance Basis & Decision Requirements")
add_body(doc, "CFDME-QA-VS-MR rev 3 Section 5 establishes the firm's requirements for LES resolution acceptance. Section 5 states: 'For large-eddy simulations, the firm accepts either of the following as sufficient evidence that the resolution is adequate in the fire or plume region of interest. Both are preferred; either alone is acceptable.'")
add_body(doc, "1. Plume Resolution Index (§5.1): D*/dx shall fall in the band 5 to 10. Solved value: D*/dx = 7.5 (PASS).")
add_body(doc, "2. Pope Resolved-TKE Criterion (§5.2): The resolved turbulent kinetic energy fraction k_res / (k_res + k_sgs) shall be at least 0.80 (80%) in the region of interest. On the fine reporting grid, the resolved-TKE fraction is 0.84 (84%), which exceeds the 80% threshold by a margin of +4% (PASS).")
add_body(doc, "Because both criteria are satisfied simultaneously on the fine grid, the simulation meets the firm's highest standard of verification evidence (the default expectation for life-safety and peer-reviewed work).")
add_body(doc, "Does anything about this acceptance basis need a decision from Marguerite Falk, PE? No technical waiver, discretionary exemption, or standard departure is required. Under Section 5, an analyst must escalate to the Reviewing Engineer only 'where a physical constraint prevents meeting either criterion.' Here, no physical constraint exists, and neither criterion is compromised: both pass outright with positive margins. Marguerite is not being asked to waive a standard or accept marginal evidence. Her role is strictly to confirm that the existing data on the file server satisfies Section 5 and to verify that the report text is amended to reflect it in the proper section.")

# --- SECTION 4 ---
add_heading_1(doc, "4. Probe Location & Domain Sampling Validity")
add_body(doc, "CFDME-QA-VS-MR rev 3 Section 5.2 requires that for Pope's resolved-TKE criterion, 'The ratio shall be computed on a time-average of a statistically converged solution window... Point probes shall be located within the buoyancy-dominated flow, not on the periphery of the domain.'")
add_body(doc, f"The resolved-energy figure (84%) was extracted from the fine-grid solution monitor located at (x, y) = plume centerline axis, z = 0.75·D* ({res['z_probe_m']} m) above the fire source top surface at t = 40.0 s. This sample window follows the clearing of initial transients by t ~ 8 s and represents a time average spanning more than twenty periodic puffing cycles (recovered puffing period: 1.15 s, puffing frequency: 0.87 Hz).")
add_body(doc, f"Is the probe located inside the region described by the plume index? YES, unequivocally. The characteristic plume diameter D* = {res['D_star_report']} m defines the length scale over which buoyancy dominates inertial momentum. In this fire front, the wind-tilted solid-flame length is L = {res['flame_length_byram']} m (Byram correlation) and the still-air flame height is ~{res['flame_height_heskestad']} m (Heskestad correlation). An elevation of z = 0.75·D* ({res['z_probe_m']} m) places the probe directly in the continuous flaming acceleration core along the plume centerline—the most intensely turbulent, buoyancy-dominated zone of the flow. The probe is not on the domain periphery or in the ambient freestream; it represents the precise core region the plume index governs.")

# --- SECTION 5 ---
add_heading_1(doc, "5. Ambient Values vs. Site Meteorology & Sensitivity")
add_body(doc, "The calculation of D* = 3.76 m recorded in Scoping Memo CFDME-2025-041 rev A and Phase 1 Report rev B Appendix C utilized standard sea-level reference atmospheric conditions: T_inf = 293.15 K (20 °C), rho_inf = 1.204 kg/m³, cp = 1005 J/(kg·K), and p_inf = 101,325 Pa. A key question is whether these values represent the Avra Valley site, and what site conditions do to the plume scale.")

add_heading_2(doc, "5.1 Site Meteorological Representation")
add_body(doc, "Standard sea-level conditions do NOT represent the physical site. Per SOW Section 3.1 and Phase 1 Report Section 5.1, the Avra Valley WUI site (west of Tucson, Arizona) exhibits a 95th-percentile daytime summer design envelope of:")
add_body(doc, "• Ambient temperature: 35 °C to 42 °C (308.15 K to 315.15 K).")
add_body(doc, "• Relative humidity: 10% to 25%.")
add_body(doc, "• Site elevation & pressure: Avra Valley lies at an elevation of ~730 m (~2,400 ft) above sea level, corresponding to a nominal local barometric pressure of ~93.0 kPa (93,000 Pa), compared to sea-level pressure of 101.3 kPa.")
add_body(doc, f"At these elevated temperatures and reduced atmospheric pressure, the actual ambient air density rho_inf is approximately {res['rho_site_35']} kg/m³ at 35 °C and {res['rho_site_42']} kg/m³ at 42 °C—substantially lower than the standard 1.204 kg/m³ value.")

add_heading_2(doc, "5.2 Effect of Site Conditions on Plume Resolution Index")
add_body(doc, "From the definition of D*, the denominator contains the product (rho_inf · cp · T_inf). For an ideal gas (rho_inf = p_inf / (R_air · T_inf)), the product simplifies to:")
add_body(doc, "rho_inf · T_inf = p_inf / R_air  ==>  (rho_inf · cp · T_inf) = (p_inf · cp) / R_air")
add_body(doc, "This thermodynamic identity leads to two important physical conclusions:")
add_body(doc, "1. Temperature Variation Alone (at constant pressure): Because ambient density varies inversely with absolute temperature, the product (rho_inf · T_inf) is invariant with temperature. Air specific heat cp increases only marginally (from 1005 to 1007 J/(kg·K)). Consequently, temperature changes alone alter D* by less than 0.1% (D* = 3.739 m at 35–42 °C at sea level, D*/dx = 7.48).")
add_body(doc, f"2. Site Elevation / Pressure Effect: The reduced barometric pressure at Avra Valley (~93.0 kPa vs. 101.3 kPa, an 8.2% reduction) reduces the denominator. Because D* is proportional to (p_inf)^(-2/5), a lower ambient pressure INCREASES the characteristic plume length scale by approximately 3.5%:")
add_body(doc, f"   D*_site = ({res['Q_W']:.0f} / ({res['rho_site_35']} · 1007 · {res['T_site_min_K']:.1f} · sqrt(9.81)))^(2/5) = {res['D_star_site_35']} m")
add_body(doc, f"   D*_site / dx = {res['D_star_site_35']} m / {res['dx_report']} m = {res['idx_site_35']}")
add_body(doc, f"3. Decoupled Sensitivity (Worst-Case Hypothetical): If density were artificially held constant at 1.204 kg/m³ while temperature rose to 42 °C (315.15 K), D* would decrease by 3.0% to {res['D_star_decoupled']} m, yielding D*/dx = {res['idx_decoupled']}.")
add_body(doc, "Conclusion: Under all physical and bounding combinations of site meteorological conditions, D*/dx varies only between 7.26 and 7.74. In every case, D*/dx remains securely within the 5 to 10 band, demonstrating that the resolution basis is highly robust to site meteorological variations.")

# --- SECTION 6 ---
add_heading_1(doc, "6. Checklist Item Disposition & Settlement Action Plan")
add_heading_2(doc, "6.1 Can Item 4 Close in Phase 1 Report rev B Right Now?")
add_body(doc, "NO. Peer-Review Checklist Item 4 cannot be signed off in the rev B deliverable in its current state. While the technical evidence on the file server fully satisfies the numerical criteria, the formatting of Phase 1 Report rev B contains two structural non-compliances with CFDME-QA-VS-MR rev 3 Section 6:")
add_body(doc, "1. Legacy RANS Three-Grid Table in Report Body: Section 6.1 of the report presents a Coarse/Medium/Fine three-grid comparison table showing non-monotonic behavior of T_peak and U_z,peak. Section 6 of the QA Standard strictly prohibits this: 'A three-grid table copied forward from a RANS template into an LES report, whether or not it is accompanied by a GCI band, is a non-compliant Verification section under this standard.'")
add_body(doc, "2. Omission of LES Metrics from Verification Body: The required LES verification parameters (Q_dot, D*, dx, D*/dx, and Pope resolved-TKE fraction) were placed in Appendix C, with only a brief pointer in Section 6.3. Section 6 of the QA Standard explicitly forbids this: 'These values shall appear in the running text or in a table in the Verification section itself. Placement of any of these values in an appendix, with only a cross-reference in the Verification section, does not satisfy this standard.'")

add_heading_2(doc, "6.2 What Settles Item 4 (Without New Runs)?")
add_body(doc, "Because all required data is already computed and validated on the file server, Item 4 settles completely through straightforward editorial revisions in the Phase 1 Report (to be issued as rev B updated, or rev C):")
add_body(doc, "1. Restructure Section 6 Body: Relocate the LES resolution table from Appendix C directly into Section 6 of the report body, tabulating Q_dot = 30.1 MW, D* = 3.76 m, dx = 0.5 m, D*/dx = 7.5 (band 5–10), and Pope resolved-TKE = 84% (>= 80% threshold).")
add_body(doc, "2. Add Required Compliance Statement: Include the mandatory single-sentence compliance statement per Section 3(d): 'The wildfire large-eddy simulation satisfies the firm's LES resolution requirements under CFDME-QA-VS-MR rev 3 §5 on both criteria: the plume resolution index D*/dx of 7.5 meets the required 5–10 band, and the Pope resolved turbulent kinetic energy fraction of 84% exceeds the 80% minimum threshold.'")
add_body(doc, "3. Relegate Three-Grid Table to Appendix: Move the three-grid comparison table from Section 6 into Appendix C, retitling it: 'Appendix C — Wildfire Sub-Domain Mesh Sensitivity Study (Informational, No GCI),' explicitly stating that it is provided for informational sensitivity only.")
add_body(doc, "Upon updating the report body with these existing server figures, Peer-Review Checklist Item 4 can be marked [X] CLOSED, enabling Marguerite Falk, PE to sign off on Phase 1 rev B.")

# --- SECTION 7 ---
add_heading_1(doc, "7. Design & Verification Checks Table")
add_body(doc, "The formal verification checks governing LES resolution for Project CFDME-2025-041 are summarized below in accordance with firm engineering QA standards:")

# Table of checks
checks_table = doc.add_table(rows=5, cols=7)
checks_table.alignment = WD_TABLE_ALIGNMENT.CENTER
checks_table.autofit = False

headers = ["Item / Metric", "Standard & Clause", "Governing Condition", "Demand / Threshold", "Model Capacity / Value", "Margin / Ratio", "Verdict"]
col_widths = [Inches(1.2), Inches(1.1), Inches(1.0), Inches(0.9), Inches(0.9), Inches(0.7), Inches(0.7)]

hdr_row = checks_table.rows[0]
for j, text in enumerate(headers):
    cell = hdr_row.cells[j]
    cell.width = col_widths[j]
    set_cell_margins(cell, 80, 80, 60, 60)
    set_cell_shading(cell, HEX_HEADER_BG)
    p = cell.paragraphs[0]
    format_paragraph(p, 0, 0)
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(8.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(255, 255, 255)

check_rows = [
    ("Plume Resolution Index (D*/dx)", "CFDME-QA-VS-MR rev 3 §5.1", "Standard reference atmosphere (20 °C, 1 atm)", "Band 5 to 10", "D*/dx = 7.5", "Center of band (+2.5 / -2.5)", "PASS"),
    ("Pope Resolved-TKE Fraction", "CFDME-QA-VS-MR rev 3 §5.2", "Centerline probe z=0.75 D*, t=40 s", ">= 80% (0.80)", "84% (0.84)", "+4% margin", "PASS"),
    ("Site Meteorology Sensitivity (D*/dx)", "CFDME-QA-VS-MR rev 3 §5.1", "Avra Valley design site (35–42 °C, 93 kPa)", "Band 5 to 10", "D*/dx = 7.74", "Center of band (+2.74 / -2.26)", "PASS"),
    ("Verification Section Formatting", "CFDME-QA-VS-MR rev 3 §6", "Report body placement (not appendix pointer)", "Metrics in body, no RANS table", "Metrics in App C, RANS table in body", "Non-compliant formatting", "FAIL (OPEN)")
]

for i, row_data in enumerate(check_rows):
    row = checks_table.rows[i+1]
    bg = HEX_ZEBRA_BG if i % 2 == 1 else "FFFFFF"
    for j, val in enumerate(row_data):
        cell = row.cells[j]
        cell.width = col_widths[j]
        set_cell_margins(cell, 60, 60, 60, 60)
        set_cell_shading(cell, bg)
        p = cell.paragraphs[0]
        format_paragraph(p, 0, 0)
        r = p.add_run(val)
        r.font.name = "Calibri"
        r.font.size = Pt(8.5)
        if j == 6:
            r.font.bold = True
            if "PASS" in val:
                r.font.color.rgb = RGBColor(0, 128, 0)
            else:
                r.font.color.rgb = RGBColor(180, 0, 0)
        else:
            r.font.color.rgb = COLOR_TEXT

doc.add_paragraph() # Spacing

# --- SECTION 8 ---
add_heading_1(doc, "8. Reviewer Action & Sign-off Block")
add_body(doc, "This memorandum provides the technical substantiation to clear Peer-Review Checklist Item 4 upon execution of the Section 6 report edits. Final disposition remains with the Reviewing Engineer of record.")

sign_table = doc.add_table(rows=4, cols=2)
sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
sign_table.autofit = False

sign_data = [
    ("Originating Engineer:", "Gordon Selby, PE — Owner & Principal Engineer (AZ PE #48213)\nSignature: ____________________________________    Date: 10/10/2025"),
    ("Reviewing Engineer of Record:", "Marguerite Falk, PE — Technical Director & Reviewer (AZ PE #42798)\nSignature: ____________________________________    Date: ____________"),
    ("Checklist Item 4 Recommended Disposition:", "[  ] Closed based on server evidence & attached report body update\n[  ] Requires issuance of rev C report deliverable prior to sign-off"),
    ("Stamp Boundary Confirmation:", "CFD thermal analysis verification note only. Fire-resistance rating certified separately by others.")
]

for i, (fld, val) in enumerate(sign_data):
    row = sign_table.rows[i]
    c0, c1 = row.cells[0], row.cells[1]
    c0.width = Inches(2.2)
    c1.width = Inches(4.3)
    set_cell_margins(c0, 60, 60, 80, 80)
    set_cell_margins(c1, 60, 60, 80, 80)
    
    p0 = c0.paragraphs[0]
    format_paragraph(p0, 0, 0)
    r0 = p0.add_run(fld)
    r0.font.name = "Calibri"
    r0.font.size = Pt(9)
    r0.font.bold = True
    r0.font.color.rgb = COLOR_PRIMARY
    
    p1 = c1.paragraphs[0]
    format_paragraph(p1, 0, 0)
    r1 = p1.add_run(val)
    r1.font.name = "Calibri"
    r1.font.size = Pt(9)
    r1.font.color.rgb = COLOR_TEXT
    
    set_cell_shading(c0, "EBF0F5")
    set_cell_shading(c1, "FAFAFA")

# Save document to destination
output_path = "/filesystem/CFDME-2025-041_resolution_note_revA.docx"
doc.save(output_path)
print(f"Document successfully created and saved to {output_path}")
