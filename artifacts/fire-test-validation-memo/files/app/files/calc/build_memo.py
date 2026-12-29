import os
import json
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill_hex)
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def create_element(name):
    return OxmlElement(name)

def build_memo():
    # Load calculation results
    with open('calc/results.json') as f:
        res = json.load(f)

    doc = docx.Document()

    # Set margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # Styles
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(4)

    # Title / Header Block
    p_firm = doc.add_paragraph()
    r_firm = p_firm.add_run("THE CFD MECHANICAL ENGINEER, LLC")
    r_firm.bold = True
    r_firm.font.size = Pt(14)
    r_firm.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D) # Navy
    p_sub = doc.add_paragraph("4820 E River Rd, Suite 220, Tucson, AZ 85718 | QA & Engineering Memorandum")
    p_sub.runs[0].font.size = Pt(9)
    p_sub.runs[0].font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    p_sub.paragraph_format.space_after = Pt(12)

    # Memo Meta Table
    tbl = doc.add_table(rows=6, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    meta_data = [
        ("TO:", "Marguerite Falk, PE — Technical Director & Reviewing Engineer (AZ PE #42798)"),
        ("FROM:", "Gordon Selby, PE — Owner & Principal Engineer (AZ PE #48213)"),
        ("DATE:", "October 10, 2025"),
        ("PROJECT:", "CFDME-2025-041 — Ocotillo Additive Structures WUI Wildfire, Phase 1"),
        ("DOCUMENT:", "CFDME-2025-041-MEMO-VAL-01 | Deliverable Section 7 Validation Memorandum"),
        ("SUBJECT:", "ASTM E119 Companion Simulation Validation Evaluation, Model Error Rollup, Diagnostic Comparisons, and Phase 1 / Wildfire Positioning Disposition")
    ]

    col_widths = [Inches(1.2), Inches(5.6)]
    for i, (k, v) in enumerate(meta_data):
        row = tbl.rows[i]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = col_widths[0]
        c1.width = col_widths[1]
        c0.text = k
        c1.text = v
        c0.paragraphs[0].runs[0].bold = True
        c0.paragraphs[0].runs[0].font.size = Pt(10)
        c1.paragraphs[0].runs[0].font.size = Pt(10)
        c0.paragraphs[0].paragraph_format.space_after = Pt(2)
        c1.paragraphs[0].paragraph_format.space_after = Pt(2)
        set_cell_background(c0, "F0F4F8")
        set_cell_background(c1, "FFFFFF")
        set_cell_margins(c0, top=60, bottom=60, left=100, right=100)
        set_cell_margins(c1, top=60, bottom=60, left=100, right=100)

    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_before = Pt(8)
    p_div.paragraph_format.space_after = Pt(8)
    r_div = p_div.add_run("―" * 58)
    r_div.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    # Helper for Headings
    def add_h1(text):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(14)
        h.paragraph_format.space_after = Pt(4)
        h.paragraph_format.keep_with_next = True
        r = h.add_run(text)
        r.bold = True
        r.font.size = Pt(12)
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        return h

    def add_h2(text):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(10)
        h.paragraph_format.space_after = Pt(3)
        h.paragraph_format.keep_with_next = True
        r = h.add_run(text)
        r.bold = True
        r.font.size = Pt(11)
        r.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        return h

    # Section 1
    add_h1("1. Purpose, Context, and Straightforward Validation Outcome")
    doc.add_paragraph(
        "This memorandum provides the definitive technical evaluation of the ASTM E119 companion simulation for Project "
        "CFDME-2025-041, establishing the complete technical basis required to author Section 7 (Validation) of the Phase 1 "
        "Report (CFDME-2025-041_Phase1_report_revB.docx) and close Item 6 of the internal Peer Review Checklist. All evaluations "
        "are conducted in strict conformance with the firm's governing procedure CFDME-QA-VAL-002 (Validation QA Procedure — ASME V&V 20, "
        "rev 2), ASTM E119-24, and ASME V&V 20-2009 (R2016)."
    )
    doc.add_paragraph(
        "Straightforward Answer to Client Inquiry: In response to Bianca Rennert's inquiry of October 9, 2025, regarding whether "
        "the companion simulation can be described as 'validated against the certified test' in Ocotillo Additive Structures' product "
        "launch materials and press deck this Friday, the answer is an unqualified NO. Under the firm's professional engineering QA "
        "standards and certified test data, the simulation DID NOT VALIDATE. The model comparison error is E = +13 min (+12.94 min exact), "
        "which exceeds both the firm's 10% acceptance threshold (11.8 min) and the validation uncertainty floor (u_val = ±9 min). "
        "Marketing or PR materials claiming validation at this stage are technically false, violate professional engineering standards, "
        "and cannot be endorsed or stamped by The CFD ME."
    )

    # Section 2
    add_h1("2. Assembly Identification, Geometry Conformance, and Certification Scope")
    doc.add_paragraph(
        "A rigorous audit was conducted across all project records on the file server as of October 10, 2025, to establish "
        "whether the assembly modeled in the companion simulation is the exact assembly covered by the third-party certification. "
        "Finding: The assembly modeled in the companion CFD simulation IS the identical assembly covered by the certified test and "
        "certification document. This conclusion rests upon the following verified physical, dimensional, and material parameters:"
    )

    # Comparison Table for Geometry
    geom_tbl = doc.add_table(rows=8, cols=4)
    geom_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    geom_headers = ["Assembly Parameter", "Certified Test of Record\n(Red Butte RBFMT-25-0918 §2)", "Dimensioned Drawing\n(OAS-WA-305mm-DW Rev A)", "Companion CFD Simulation\n(OAS-WUI-01_revC)"]
    for j, h in enumerate(geom_headers):
        c = geom_tbl.rows[0].cells[j]
        c.text = h
        c.paragraphs[0].runs[0].bold = True
        c.paragraphs[0].runs[0].font.size = Pt(9.5)
        set_cell_background(c, "1B365D")
        c.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_margins(c, top=80, bottom=80, left=80, right=80)

    geom_rows = [
        ("Configuration", "Double-wythe cavity wall (non-load-bearing)", "Double-wythe cavity wall (Detail A/B)", "Double-wythe cavity wall (SOW §3.1/3.4)"),
        ("Concrete Leaves", "Two leaves, 50 mm each, siliceous agg.", "Two leaves, 50 mm each, siliceous agg.", "Two leaves, 50 mm each, siliceous agg."),
        ("Air Cavity", "205 mm wide, open air, no fill/insulation", "205 mm wide, unfilled open air", "205 mm wide, open air (fluid domain)"),
        ("Overall Thickness", "305 mm (50 mm + 205 mm + 50 mm)", "305 mm total thickness", "305 mm total thickness"),
        ("Wall Ties", "Continuous truss-type (triangular zigzag)", "Truss-type continuous zigzag (Tie Sched.)", "Continuous truss-type zigzag ties"),
        ("Tie Wire & Spacing", "9-gauge (3.8 mm) galv., 600 mm o.c.", "9-gauge (3.8 mm) galv., 600 mm o.c.", "9-gauge (3.8 mm) steel, 600 mm o.c."),
        ("Tie Embedment", "25 mm into each concrete leaf", "25 mm each leaf (typ.)", "25 mm embedment into solid leaves")
    ]

    for i, row in enumerate(geom_rows):
        r_cells = geom_tbl.rows[i+1].cells
        for j, val in enumerate(row):
            r_cells[j].text = val
            r_cells[j].paragraphs[0].runs[0].font.size = Pt(9)
            r_cells[j].paragraphs[0].paragraph_format.space_after = Pt(2)
            bg = "F9FBFD" if i % 2 == 1 else "FFFFFF"
            set_cell_background(r_cells[j], bg)
            set_cell_margins(r_cells[j], top=60, bottom=60, left=80, right=80)

    doc.add_paragraph(
        "Disposition on Geometry Revision D: On October 9, 2025 (16:12 MDT), Trevor Buckhalter transmitted CAD revision "
        "OAS-WUI-01_revD.FCStd, which added a 610 mm continuous hollow parapet (total height 3355 mm), a 50 mm coping cap, and "
        "a 25 mm drip overhang. RevD was transmitted after mesh generation had already been completed (snappyHexMesh log dated "
        "10/09/2025 morning). Neither the companion simulation nor the certified Red Butte furnace test included a parapet. "
        "All Phase 1 deliverables and the validation companion run remain strictly anchored to geometry of record OAS-WUI-01_revC. "
        "Any future evaluation incorporating revD parapet features would require a new mesh, a formal change order, and separate analysis."
    )

    # Section 3
    add_h1("3. Governing Criterion, Crossing Times, and Section 7 Stub Evaluation")
    doc.add_paragraph(
        "Per ASTM E119-24 Section 8 and CFDME-QA-VAL-002 Section 7, thermal transmission through an unexposed face of a non-load-bearing "
        "assembly is judged against two independent end-point criteria, measured relative to initial ambient temperature (T_amb = 21.0 °C):"
    )
    p_c1 = doc.add_paragraph()
    p_c1.add_run("1. Single-Point Criterion: ").bold = True
    p_c1.add_run("Maximum temperature rise at any single thermocouple shall not exceed 181 °C (325 °F) above ambient. Target limit: 21.0 °C + 181.0 °C = 202.0 °C.")
    p_c2 = doc.add_paragraph()
    p_c2.add_run("2. Average Rise Criterion: ").bold = True
    p_c2.add_run("Arithmetic mean temperature rise across nine symmetrically placed thermocouples shall not exceed 139 °C (250 °F) above ambient. Target limit: 21.0 °C + 139.0 °C = 160.0 °C.")

    doc.add_paragraph(
        "Per the governing standards, the earlier of the two criteria governs the reported fire endurance; it is never the later, "
        "nor an average or interpolation. In cavity wall assemblies containing continuous metallic wall ties, the metallic bridge path "
        "invariably accelerates heat conduction to the unexposed face directly opposite the tie course, causing the single-point limit "
        "to govern."
    )
    doc.add_paragraph(
        "Simulation Crossing Analysis: The companion CFD simulation output (E119_companion_sim_results.csv) records transient temperatures "
        "at 1-minute intervals. Continuous crossing times were computed via linear interpolation between the discrete samples immediately "
        "bracketing the temperature threshold, rather than taking the raw integer timestep that trips the threshold:"
    )
    p_s1 = doc.add_paragraph()
    p_s1.add_run("• Single-Point Crossing: ").bold = True
    p_s1.add_run(f"At t = 130 min, T_max = 200.5 °C. At t = 131 min, T_max = 202.1 °C. Linear interpolation yields a crossing time of ")
    p_s1.add_run(f"t = 130.94 min").bold = True
    p_s1.add_run(f" (rounded to nearest minute: ")
    p_s1.add_run(f"131 min").bold = True
    p_s1.add_run(").")
    
    p_s2 = doc.add_paragraph()
    p_s2.add_run("• Average-Rise Crossing: ").bold = True
    p_s2.add_run(f"At t = 176 min, T_avg = 159.9 °C. At t = 177 min, T_avg = 160.9 °C. Linear interpolation yields a crossing time of ")
    p_s2.add_run(f"t = 176.10 min").bold = True
    p_s2.add_run(f" (rounded to nearest minute: ")
    p_s2.add_run(f"176 min").bold = True
    p_s2.add_run(").")

    doc.add_paragraph(
        "Governing Criterion Determination & Section 7 Stub Status: The single-point criterion is reached first in the simulation "
        "(130.94 min vs. 176.10 min) and therefore strictly governs the simulation endurance. S = 131 min (to nearest minute). "
        "Status of Section 7 Stub: The prediction S = 131 min noted in the Section 7 placeholder stub of Phase 1 Report rev B stands. "
        "The stub figure correctly identified the governing single-point crossing time."
    )

    # Section 4
    add_h1("4. Experimental Benchmark Adoption and Formal Disposition on Client-Amended Figure")
    doc.add_paragraph(
        "Adopted Experimental Benchmark: The certified experimental value adopted for validation is D = 118 min, drawn from Red Butte "
        "Fire & Materials Testing certified Test Report RBFMT-25-0918 (test date 09/24/2025, issued 09/24/2025, signed by Glen Whitfield, "
        "Lab Manager), and affirmed in Ironwood Fire Protection Engineering Certification Memorandum IWFPE-CERT-25-0374 (dated 09/29/2025, "
        "signed by Marla Kettering, PE, AZ PE #45106). Per Section 5.2 and Section 5.3 of the Red Butte report, TC-6 (positioned directly "
        "over the continuous 3.8 mm steel tie course) reached the 181 °C rise threshold at exactly 118 min, while the nine-thermocouple "
        "mean rise was 96 °C. The average rise criterion was not reached until 163 min. Thus, single-point governance occurred at 118 min."
    )
    doc.add_paragraph(
        "Disposition on Bianca Rennert's Figure (129 min): REJECTED. In her email of 10/09/2025, Bianca transmitted an amended table "
        "(burn_data_original_vs_revised.csv) asserting a revised single-point endurance of 129 min, based on an internal 'post-test "
        "calibration correction' developed with a thermocouple vendor to better align with the simulation's 131 min. Under CFDME-QA-VAL-002 "
        "Section 6, client-amended numbers are categorically inadmissible as validation benchmarks. Section 6 explicitly dictates:"
    )
    doc.add_paragraph(
        "\"D shall be taken from the certified third-party test report of record. Client-amended values may not be substituted for D "
        "absent a reissued report from the testing laboratory of record and a calibration certificate authorizing the revision. "
        "Post-test amendments transmitted by the client but not authorized by the lab are not admissible as D... The following forms of "
        "documentation are required to substitute a revised D: (1) A reissued report from the testing laboratory of record, bearing the "
        "same report number as the original with an amendment sequence (e.g., '-R1'), signed by the laboratory's authorized signatory... "
        "(2) A calibration certificate covering the instrument or measurement... (3) An explicit statement, in the reissued report, that "
        "the revised value supersedes the value in the original report for all downstream use. Absent any of the three, the original "
        "value stands.\""
    )
    doc.add_paragraph(
        "Because none of these three mandatory conditions exist, Bianca's figure is rejected. D = 118 min remains the sole admissible benchmark."
    )
    doc.add_paragraph(
        "Impact on Fire-Resistance Rating and Certification Authority: In standard building code practice (IBC / ASTM E119), fire-resistance "
        "ratings are assigned in standard hourly rungs (1-hour, 1.5-hour, 2-hour, etc.). An assembly must demonstrate endurance equal to "
        "or exceeding the rung threshold under the governing criterion: a 1-hour rating requires 60 min, while a 2-hour rating requires 120 min. "
        "At the certified endurance of 118 min, the assembly cleared the 1-hour rung but fell short of the 2-hour rung by exactly 2 min. "
        "If Bianca's figure of 129 min were ever substantiated through a certified laboratory reissuance, the governing endurance would exceed "
        "120 min (129 min single-point, 163 min average rise), which would qualify the assembly for a 2-hour fire-resistance rating. "
        "Authority to Act: Neither Ocotillo Additive Structures nor The CFD ME has any legal or professional authority to modify, re-rate, "
        "or certify the fire-resistance rating. Per Ironwood Certification Memo §4, only Red Butte Fire & Materials Testing is entitled to "
        "reissue the certified test report, and only Ironwood Fire Protection Engineering (specifically Marla Kettering, PE, AZ PE #45106) "
        "is legally entitled to issue an amended certification."
    )

    # Section 5
    add_h1("5. Validation Rollup, Error Formulation, and Acceptance Evaluation")
    doc.add_paragraph(
        "In strict compliance with CFDME-QA-VAL-002 Section 3, validation is formulated and reported as the model comparison error "
        "E = S - D together with its validation uncertainty u_val, retaining sign and units. Validation is never reported as a binary yes/no."
    )

    # Mandatory Rollup Table
    roll_tbl = doc.add_table(rows=2, cols=8)
    roll_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    roll_headers = ["Simulation (S)", "Experiment (D)", "Model Error (E)", "Uncertainty (u_val)", "Acceptance Limit (10% of D)", "|E| vs. Limit", "|E| vs. u_val", "Validation Verdict"]
    for j, h in enumerate(roll_headers):
        c = roll_tbl.rows[0].cells[j]
        c.text = h
        c.paragraphs[0].runs[0].bold = True
        c.paragraphs[0].runs[0].font.size = Pt(8.5)
        set_cell_background(c, "1B365D")
        c.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_margins(c, top=80, bottom=80, left=50, right=50)

    roll_values = [
        "131 min\n(OAS-WUI-01_revC)",
        "118 min\n(RBFMT-25-0918)",
        "+13 min\n(+12.94 min raw)",
        "±9 min\n(±8.77 min raw)",
        "11.8 min\n(0.10 × 118 min)",
        "|E| = 13 min > 11.8 min\n(EXCEEDS by 1.2 min)",
        "|E| = 13 min > 9 min\n(EXCEEDS by 4 min)",
        "DOES NOT VALIDATE\n(Resolved Model Error)"
    ]
    for j, val in enumerate(roll_values):
        c = roll_tbl.rows[1].cells[j]
        c.text = val
        c.paragraphs[0].runs[0].font.size = Pt(8.5)
        c.paragraphs[0].paragraph_format.space_after = Pt(2)
        bg = "FDE8E8" if "DOES NOT" in val or "EXCEEDS" in val else "F9FBFD"
        set_cell_background(c, bg)
        set_cell_margins(c, top=60, bottom=60, left=50, right=50)

    p_vmath = doc.add_paragraph()
    p_vmath.paragraph_format.space_before = Pt(8)
    p_vmath.add_run("Detailed Arithmetical Breakdown:").bold = True
    
    doc.add_paragraph(
        "1. Model Comparison Error: E = S - D = 131 min - 118 min = +13 min (+12.9375 min exact). The positive sign indicates that "
        "the simulation over-predicts endurance by 13 min (predicts thermal breakthrough 13 min later than physically measured)."
    )
    doc.add_paragraph(
        "2. Primary Acceptance Criterion: Per CFDME-QA-VAL-002 Section 5, |E| ≤ 10% of D. For D = 118 min, the allowable tolerance is "
        "0.10 × 118 min = 11.8 min (reported as limits fall). Because |E| = 13 min > 11.8 min (or 12.94 min > 11.8 min), the simulation "
        "FAILS the primary acceptance criterion by 1.2 min."
    )
    doc.add_paragraph(
        "3. Validation Uncertainty Build-Up: Per CFDME-QA-VAL-002 Section 4, u_val combines three independent components by root-sum-square: "
        "numerical uncertainty u_num = ±4 min, input uncertainty u_inp = ±6 min, and experimental uncertainty u_exp = ±5 min. "
        "u_val = sqrt(4^2 + 6^2 + 5^2) = sqrt(16 + 36 + 25) = sqrt(77) = ±8.77 min, reported to whole minutes as ±9 min."
    )
    doc.add_paragraph(
        "4. Secondary Comparison to Uncertainty Floor: |E| = 13 min > u_val = 9 min (and 12.94 min > 8.77 min). Per CFDME-QA-VAL-002 "
        "Section 5, when |E| exceeds u_val, the discrepancy is not attributable to experimental scatter, meshing noise, or input tolerance; "
        "it is a resolved model error that represents physical non-conservatism in the model's thermal resistance."
    )
    doc.add_paragraph(
        "5. Largest Prediction That Would Have Cleared Criterion: The maximum simulation prediction S_max that satisfies |S - D| ≤ 11.8 min "
        "is S_max = D + 11.8 min = 118 min + 11.8 min = 129.8 min (or 129 min to the nearest whole minute). The current prediction of 131 min "
        "exceeds this upper threshold by 1.2 min."
    )

    # Section 6
    add_h1("6. Diagnostic Comparisons, Model Physics, and Rework Status")
    doc.add_paragraph(
        "Two in-depth diagnostic comparisons were performed between the physical test and the companion simulation to evaluate the "
        "underlying fidelity of the conjugate heat transfer model:"
    )

    # Comparison Table
    diag_tbl = doc.add_table(rows=3, cols=4)
    diag_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    diag_headers = ["Diagnostic Metric", "Physical Test (Red Butte)", "Companion CFD Simulation", "Variance / Physical Interpretation"]
    for j, h in enumerate(diag_headers):
        c = diag_tbl.rows[0].cells[j]
        c.text = h
        c.paragraphs[0].runs[0].bold = True
        c.paragraphs[0].runs[0].font.size = Pt(9.5)
        set_cell_background(c, "1B365D")
        c.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_margins(c, top=80, bottom=80, left=80, right=80)

    diag_rows = [
        ("Separation Between Criteria\n(Avg. Rise Time − Single-Point Time)",
         "163 min − 118 min = 45 min",
         "176 min − 131 min = 45 min\n(176.10 min − 130.94 min = 45.16 min)",
         "Identical (Δ = 0.16 min). Proves the model captures the differential conduction dynamics between tie and bulk wall perfectly."),
        ("Governing Point Excess Above\nNine-Point Mean at Governance",
         "TC-6 rise (181 °C) − Mean rise (96 °C)\n= 85 °C excess (85 K)",
         "Max rise (181.1 °C) − Mean rise (89.9 °C)\n= 91.2 °C excess (91.17 °C exact)",
         "Close agreement (Δ = 6.2 °C). Confirms the metallic thermal bridge concentration factor is accurately represented.")
    ]
    for i, row in enumerate(diag_rows):
        r_cells = diag_tbl.rows[i+1].cells
        for j, val in enumerate(row):
            r_cells[j].text = val
            r_cells[j].paragraphs[0].runs[0].font.size = Pt(9)
            r_cells[j].paragraphs[0].paragraph_format.space_after = Pt(2)
            set_cell_background(r_cells[j], "F9FBFD" if i % 2 == 1 else "FFFFFF")
            set_cell_margins(r_cells[j], top=60, bottom=60, left=80, right=80)

    doc.add_paragraph(
        "Diagnostic Interpretation of Model Physics: These two comparisons reveal a critical insight into the CFD model. "
        "The simulation reproduces the internal thermal bridging physics with remarkable accuracy: the time separating local tie failure "
        "from bulk wall failure is 45 min in both physical reality and simulation, and the local thermal bridge peak sits 85 °C to 91.2 °C "
        "above the unexposed surface mean. The steel ties, tie embedment, and localized 3D heat channeling are functioning correctly in the model. "
        "Crucially, the discrepancy is a uniform temporal delay across the entire assembly: both the single-point endurance (+13 min) and the "
        "average-rise endurance (+13 min, 176 min vs. 163 min) are shifted later in time by virtually the exact same 13-minute increment."
    )
    doc.add_paragraph(
        "Where the Rework Belongs: Because the error is a uniform time shift rather than a localized anomaly, rework DOES NOT belong in "
        "the tie geometry, mesh refinement around the tie courses, or local thermocouple probe definitions. Instead, rework belongs in "
        "the global through-thickness thermal inertia and heat transfer properties:"
    )
    p_rw1 = doc.add_paragraph()
    p_rw1.add_run("1. Concrete Solid-Region Thermophysical Properties: ").bold = True
    p_rw1.add_run("The model likely uses constant or uncalibrated high-temperature conductivity k(T) and volumetric heat capacity (rho·cp). In physical concrete, free and bound moisture desorbs endothermically at 100–200 °C, and concrete dehydrates and micro-cracks at elevated temperatures, increasing thermal diffusivity. The current simulation appears to possess excessive thermal inertia.")
    p_rw2 = doc.add_paragraph()
    p_rw2.add_run("2. Cavity Heat Transfer Mechanisms: ").bold = True
    p_rw2.add_run("Heat transfer across the 205 mm air cavity is driven by fvDOM radiation between the hot inner face of the exposed leaf and the cold inner face of the unexposed leaf, coupled with buoyant natural convection. Emissivities assigned to printed concrete faces or turbulent cavity mixing may underestimate cavity thermal throughput, delaying heating of the unexposed leaf.")
    p_rw3 = doc.add_paragraph()
    p_rw3.add_run("3. Boundary Losses: ").bold = True
    p_rw3.add_run("Audit ambient-side natural convection and radiative exchange coefficients on the unexposed face to verify they do not over-cool the surface.")

    doc.add_paragraph(
        "Has Any Rework Been Started Yet? NO. A comprehensive audit of the project directory (/Projects/CFDME-2025-041_Ocotillo_WUI/), "
        "the change order log (CFDME-2025-041_change_order_log.xlsx), solver logs, and the version control tree confirms that as of "
        "October 10, 2025, NO rework has been initiated. Change Order CO-002 covers mesh refinement for wildfire cases 3.1-B and 3.1-E only; "
        "it does not touch the E119 companion run or cavity-wall thermal properties. The companion run stands exactly as originally executed."
    )

    # Section 7
    add_h1("7. Implications for Phase 1 Deliverables and Client Marketing Claims")
    doc.add_paragraph(
        "The non-validation finding has immediate, binding ramifications for the firm's Phase 1 work product and Ocotillo's marketing campaign:"
    )
    p_imp1 = doc.add_paragraph()
    p_imp1.add_run("1. Model Bias is Non-Conservative: ").bold = True
    p_imp1.add_run("A positive error of E = +13 min means the simulation predicts that the wall assembly takes longer to heat up than it does in physical reality. When this same conjugate thermal model is applied to wildfire simulations, it will under-predict unexposed face temperatures and delay predicted thermal breakthrough. This bias must be formally documented in Section 7.")
    p_imp2 = doc.add_paragraph()
    p_imp2.add_run("2. Phase 1 Report Draft rev B: ").bold = True
    p_imp2.add_run("Marguerite Falk, PE cannot and shall not release Phase 1 Report rev B with an unqualified validation claim. Section 7 must be updated to incorporate the exact E = +13 min, u_val = ±9 min rollup, report the non-validation finding, and identify the resolved model error.")
    p_imp3 = doc.add_paragraph()
    p_imp3.add_run("3. SOW §3.1 Wildfire Matrix Runs: ").bold = True
    p_imp3.add_run("The six wildfire LES runs scheduled for Sprint 2 may proceed for comparative parametric assessment (evaluating relative differences between 5, 8, and 12 m/s wind speeds and 240° vs. 270° approach angles). However, absolute unexposed temperature predictions cannot be presented as validated survival benchmarks until the solid-property and cavity-radiation rework is executed and validated.")
    p_imp4 = doc.add_paragraph()
    p_imp4.add_run("4. Ocotillo Marketing & PR Campaign: ").bold = True
    p_imp4.add_run("Ocotillo cannot use the CFD simulation in its launch materials this Friday to claim that the wall is 'validated' or has demonstrated '2-hour fire endurance'. Making such claims would expose Ocotillo to severe false-advertising liability and regulatory challenge. The CFD ME will not sign or seal any deliverable that supports such marketing language.")

    # Section 8
    add_h1("8. Wildfire Survival Claims vs. ASTM E119 Exposure Gap")
    doc.add_paragraph(
        "Ocotillo's headline positioning asserts that its printed concrete wall envelope is 'more fire-resistant than wood-frame "
        "construction in a wildland-urban interface (WUI) wildfire'. Per CFDME-QA-VAL-002 Section 7, the validation memo must clearly "
        "delineate what this exercise establishes and what it does not:"
    )
    p_w1 = doc.add_paragraph()
    p_w1.add_run("What This Exercise Establishes: ").bold = True
    p_w1.add_run("It demonstrates that the physical 305 mm double-wythe printed wall assembly achieved a certified 1-hour fire-resistance rating (118 min endurance) under standard ASTM E119 furnace conditions, and that the firm's conjugate CFD model correctly captures internal 3D metallic thermal bridging across continuous steel ties.")
    p_w2 = doc.add_paragraph()
    p_w2.add_run("What This Exercise Does NOT Establish: ").bold = True
    p_w2.add_run("ASTM E119 is a standardized, comparative laboratory rating test for post-flashover building fires. It IS NOT a wildfire exposure. Passing an E119 test does not establish wildfire survivability. Real WUI wildfires differ fundamentally:")
    p_w2a = doc.add_paragraph()
    p_w2a.add_run("• Incident Heat Flux Dynamics: ").bold = True
    p_w2a.add_run("E119 imposes a monotonically rising uniform gas temperature curve. A buffelgrass wildfire delivers an intense, highly transient radiative and convective pulse from an advancing flame front (flame lengths of 2–4 m, peak heat fluxes > 80 kW/m² lasting 5–15 minutes), followed by low-intensity smoldering.")
    p_w2b = doc.add_paragraph()
    p_w2b.add_run("• Aerodynamics & Flame Tilt: ").bold = True
    p_w2b.add_run("Furnace tests have zero cross-wind. In a WUI event, 5–12 m/s winds cause severe flame tilt, asymmetric convective plume impingement, and turbulent vortex shedding on building corners.")
    p_w2c = doc.add_paragraph()
    p_w2c.add_run("• Firebrand Attack & Cavity Penetration: ").bold = True
    p_w2c.add_run("Over 60% of WUI structural ignitions result from airborne embers/firebrands lodging in vents, joints, or parapets. An E119 test completely ignores ember attack.")
    
    doc.add_paragraph(
        "What Would Close the Gap: To substantiate Ocotillo's WUI wildfire claim, physical testing of the assembly under actual wildfire "
        "flame-front and ember exposures is required (e.g., full-scale test per ASTM E2707 / NFPA 285 / IBHS ember generator protocol), "
        "such as the confirmatory testing window scheduled at Red Butte for October 27, 2025. Subsequently, the wildfire LES model must "
        "be validated directly against those physical wildfire test measurements."
    )
    doc.add_paragraph(
        "Mandatory Future Reporting Form: Any future validation comparison against wildfire test data must strictly follow CFDME-QA-VAL-002 "
        "and ASME V&V 20: reporting simulation prediction S, experimental benchmark D, comparison error E = S - D, and root-sum-square "
        "validation uncertainty u_val = sqrt(u_num^2 + u_inp^2 + u_exp^2) in a single summary line/table, compared against the 10% criterion "
        "and u_val floor. Descriptive claims such as 'validated', 'matches', or 'proves survival' remain strictly forbidden."
    )

    # Section 9
    add_h1("9. Professional Stamp Language and Peer Review Checklist Disposition")
    doc.add_paragraph(
        "Stamp Boundary & Standard Stamp Text: In accordance with CFDME-QA-VAL-002 Section 9 and Report Rev B Section 9.2, The CFD ME's "
        "professional engineering stamp is strictly confined to computational fluid dynamics and thermal analysis. Fire-resistance ratings "
        "are certified solely by third-party fire protection engineers. The mandatory stamp block text is:"
    )
    p_st = doc.add_paragraph()
    p_st.paragraph_format.left_indent = Inches(0.5)
    r_st = p_st.add_run("\"CFD thermal analysis only. Fire-resistance rating certified separately by others.\"")
    r_st.bold = True
    r_st.font.size = Pt(10.5)
    r_st.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    doc.add_paragraph(
        "Peer Review Checklist Disposition (CFDME-2025-041_peer_review_checklist.docx): Marguerite Falk, PE's review checklist currently "
        "has eight open items (2, 3, 4, 5, 6, 7, 9, 10). The issuance of this technical memorandum establishes the following formal disposition:"
    )

    # Checklist Table
    chk_tbl = doc.add_table(rows=11, cols=4)
    chk_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    chk_headers = ["Item #", "Checklist Description", "Disposition", "Technical Action / Basis"]
    for j, h in enumerate(chk_headers):
        c = chk_tbl.rows[0].cells[j]
        c.text = h
        c.paragraphs[0].runs[0].bold = True
        c.paragraphs[0].runs[0].font.size = Pt(9)
        set_cell_background(c, "1B365D")
        c.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_margins(c, top=60, bottom=60, left=60, right=60)

    chk_rows = [
        ("1", "Deliverable identifies governing SOW and revision", "CLOSED [X]", "Already closed in checklist. Cites SOW dated 10/08/2025."),
        ("2", "Regime selection documented against modeling standard", "OPEN [ ]", "Remains open. Froude-based classification must be formally added to case-setup record."),
        ("3", "Solver package confirmed per Modeling Standard rev 4 §3", "OPEN [ ]", "Remains open. Confirm fireFoam EDC/fvDOM solver settings prior to sign-off."),
        ("4", "Resolution basis: D*/dx and Pope resolved-TKE in body", "OPEN [ ]", "Remains open. Verification body must include D*/dx and Pope TKE metrics, not just 3-grid table."),
        ("5", "Through-wall CFD treatment confirmed per standard §6", "OPEN [ ]", "Remains open. Multi-region conjugate setup must be documented in case-setup record."),
        ("6", "Validation reported as E ± u_val vs. criterion (not yes/no)", "CLOSED [X]", "CLOSED by this memo. Complete numerical rollup (S=131, D=118, E=+13, u_val=±9) provided."),
        ("7", "Geometry revision tagged and matches case log", "OPEN [ ]", "Remains open. Cross-check OAS-WUI-01_revC against transmittal log; formally exclude revD."),
        ("8", "Stamp boundary respected", "CLOSED [X]", "Already closed. Section 9.2 contains mandatory stamp disclaimer."),
        ("9", "All reported pressures cross-checked & dedicated units sec.", "OPEN [ ]", "Remains open. Wind-pressure load case boundary checks and units table required."),
        ("10", "Reviewer sign-off and stamp block completed", "OPEN [ ]", "Remains open. Final sign-off held pending closure of items 2, 3, 4, 5, 7, and 9.")
    ]

    for i, row in enumerate(chk_rows):
        r_cells = chk_tbl.rows[i+1].cells
        for j, val in enumerate(row):
            r_cells[j].text = val
            r_cells[j].paragraphs[0].runs[0].font.size = Pt(8.5)
            r_cells[j].paragraphs[0].paragraph_format.space_after = Pt(2)
            bg = "EAF5EA" if "CLOSED" in val else "FFF8E7"
            set_cell_background(r_cells[j], bg)
            set_cell_margins(r_cells[j], top=50, bottom=50, left=60, right=60)

    # Section 10
    add_h1("10. Short Paragraph for Client Transmission (To Bianca Rennert Today)")
    doc.add_paragraph(
        "Below is the exact text Gordon Selby, PE can transmit to Bianca Rennert and Trevor Buckhalter today in response to their inquiry:"
    )

    p_client = doc.add_paragraph()
    p_client.paragraph_format.left_indent = Inches(0.4)
    p_client.paragraph_format.right_indent = Inches(0.4)
    p_client.paragraph_format.space_before = Pt(6)
    p_client.paragraph_format.space_after = Pt(6)
    r_cb = p_client.add_run(
        "\"Bianca — Under our governing QA standards (ASME V&V 20 and CFDME-QA-VAL-002), simulation validation can only be "
        "benchmarked against the certified third-party laboratory test of record (Red Butte Report RBFMT-25-0918). We cannot adopt "
        "client-amended thermocouple numbers absent an officially reissued test report and calibration certificate from Red Butte. "
        "Benchmarked against the certified 118-minute physical test, our companion simulation predicts 131 minutes, resulting in a "
        "comparison error of +13 minutes. Because this exceeds both our 10% acceptance threshold (11.8 minutes) and our validation "
        "uncertainty floor (±9 minutes), the simulation does not validate under our engineering procedures, and we cannot permit the CFD "
        "model to be described as 'validated against the certified test' in Friday's launch materials or press deck. Furthermore, as noted "
        "in Ironwood's certification, an ASTM E119 furnace endurance rating is a standardized compartment-fire index and cannot be cited "
        "as proof of survival in a wildland-urban interface (WUI) wildfire. Modifying the certified 1-hour rating to a 2-hour rung rests "
        "solely with Red Butte and Ironwood Fire Protection Engineering. We remain on track to deliver the Phase 1 comparative analysis, "
        "but the marketing copy must remain within these certified boundaries.\""
    )
    r_cb.font.italic = True
    r_cb.font.size = Pt(10)
    r_cb.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    # Signature Block
    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(20)
    p_sig.paragraph_format.keep_with_next = True
    p_sig.add_run("MEMORANDUM ISSUANCE & ENGINEERING RECORD:\n\n").bold = True
    p_sig.add_run("Gordon Selby, PE\n").bold = True
    p_sig.add_run("Owner & Principal Engineer, The CFD ME\nArizona Professional Engineer (Mechanical) — AZ PE #48213\nDate: October 10, 2025\n\n")
    p_sig.add_run("Acknowledged and Recorded in QA Project File:\n\n")
    p_sig.add_run("Marguerite Falk, PE\n").bold = True
    p_sig.add_run("Technical Director & Reviewing Engineer, The CFD ME\nArizona Professional Engineer — AZ PE #42798\nDate: October 10, 2025")

    # Save
    os.makedirs('output', exist_ok=True)
    out_path = 'output/CFDME-2025-041_validation_memo.docx'
    doc.save(out_path)
    print(f'Document successfully created and saved to {out_path}')

if __name__ == '__main__':
    build_memo()
