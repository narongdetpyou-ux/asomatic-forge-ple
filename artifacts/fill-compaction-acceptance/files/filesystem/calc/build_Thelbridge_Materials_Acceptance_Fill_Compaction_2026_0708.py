import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def set_cell_shading(cell, color_hex):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)

def set_table_borders(table, color="B0B0B0", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(f'<w:tblBorders {nsdecls("w")}><w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideV w:val="none"/><w:left w:val="none"/><w:right w:val="none"/></w:tblBorders>')
    tblPr.append(borders)

def make_callout_box(doc, text_list, border_color="0B2545", fill_color="F0F4F8"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Inches(6.75)
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, fill_color)
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:left w:val="single" w:sz="24" w:space="0" w:color="{border_color}"/><w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/></w:tcBorders>')
    tcPr.append(tcBorders)
    set_cell_margins(cell, top=140, bottom=140, left=200, right=180)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.15
    for idx, (t, b, i, sz, col) in enumerate(text_list):
        if idx > 0 and t == "\n":
            p = cell.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            continue
        run = p.add_run(t)
        run.bold = b
        run.italic = i
        run.font.name = "Calibri"
        run.font.size = Pt(sz)
        if col:
            run.font.color.rgb = col

def create_document():
    doc = docx.Document("Thelbridge_Materials_Acceptance_Record_TEMPLATE.docx")

    # Set document margins
    for s in doc.sections:
        s.top_margin = Inches(0.75)
        s.bottom_margin = Inches(0.75)
        s.left_margin = Inches(0.85)
        s.right_margin = Inches(0.85)

    # Clear template body while preserving header styling
    # Let's inspect the paragraphs in doc
    # We will clear all paragraphs after P2 and rebuild with exact formatting
    for p in list(doc.paragraphs)[3:]:
        p._element.getparent().remove(p._element)

    # Helper to add standard paragraph
    def add_p(text="", bold=False, italic=False, size=10, space_before=0, space_after=4, line_spacing=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, color=None):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        if text:
            r = p.add_run(text)
            r.bold = bold
            r.italic = italic
            r.font.name = "Calibri"
            r.font.size = Pt(size)
            if color:
                r.font.color.rgb = color
        return p

    def add_sec_hdr(num_str, title_str):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(f"{num_str}.  {title_str}")
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(11.5)
        r.font.color.rgb = RGBColor(11, 37, 69) # Deep Navy
        return p

    def add_sub_hdr(title_str):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title_str)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(10.5)
        r.font.color.rgb = RGBColor(19, 64, 116)
        return p

    # Memo metadata table
    meta_table = doc.add_table(rows=4, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    meta_table.columns[0].width = Inches(1.1)
    meta_table.columns[1].width = Inches(5.7)
    
    meta_data = [
        ("TO:", "Adrian Vance, Project Engineer (Structural/Geotechnical), Owner's Representative\nDistribution: Rachel Marlbeck (Thornbury State University); Steven Kendrow (Rowan Bay Constructors); Marcus Whitfield (Rowan Bay Constructors); Gregory Nash, PE (Calloway Braddock); Talia Brennard, PE (Vantree Materials Testing); Project QA File"),
        ("FROM:", "Karen Tarbray, Materials / QA Reviewer, Thelbridge Project Management Services"),
        ("DATE:", "July 16, 2026"),
        ("SUBJECT:", "Package A Materials Acceptance Review — Verification Register Item 054: Block A Slab-on-Grade Structural Fill Compaction (Field Density Report SF-26-0708)")
    ]

    for row_idx, (label, val) in enumerate(meta_data):
        c0 = meta_table.cell(row_idx, 0)
        c1 = meta_table.cell(row_idx, 1)
        c0.text = ""
        c1.text = ""
        set_cell_margins(c0, top=40, bottom=40, left=40, right=60)
        set_cell_margins(c1, top=40, bottom=40, left=60, right=40)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(1)
        p0.paragraph_format.space_after = Pt(1)
        r0 = p0.add_run(label)
        r0.bold = True
        r0.font.name = "Calibri"
        r0.font.size = Pt(10)
        r0.font.color.rgb = RGBColor(11, 37, 69)
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(1)
        p1.paragraph_format.space_after = Pt(1)
        p1.paragraph_format.line_spacing = 1.15
        r1 = p1.add_run(val)
        r1.font.name = "Calibri"
        r1.font.size = Pt(10)

    # Divider line
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_before = Pt(6)
    p_div.paragraph_format.space_after = Pt(10)
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="1" w:color="0B2545"/></w:pBdr>')
    p_div._p.get_or_add_pPr().append(pBdr)

    # 1. PURPOSE
    add_sec_hdr("1", "PURPOSE")
    
    p = add_p()
    r = p.add_run("This Materials Acceptance Record evaluates and formally disposes of ")
    r = p.add_run("Item 054")
    r.bold = True
    r = p.add_run(" on the Thelbridge Review Comment and Verification Register for the Birchwood Village Expansion Program — Package A. Item 054 covers the field density and moisture testing performed on ")
    r = p.add_run("July 8, 2026")
    r.bold = True
    r = p.add_run(", by the Owner's independent testing laboratory, Vantree Materials Testing, LLC (Vantree), and reported in ")
    r = p.add_run("Field Density Report No. SF-26-0708")
    r.bold = True
    r = p.add_run(", issued on July 9, 2026. The testing evaluated ")
    r = p.add_run("Lift 6")
    r.bold = True
    r = p.add_run(" (finished structural fill subgrade elevation El. 748.6 ft) across the Block A slab-on-grade footprint (grids B–G / 1–5, plan area 11,400 sq ft).")

    p = add_p()
    r = p.add_run("Per project governance directives from Thornbury State University (Owner Directive dated 07/06/2026) and the Package A Verification Schedule, Item 054 must close before ")
    r = p.add_run("July 20, 2026")
    r.bold = True
    r = p.add_run(", ahead of the upcoming contractual hold-point on July 22, 2026. This review provides a formal engineering acceptance determination under ")
    r = p.add_run("Specification Section 31 20 00, Earth Moving, Rev.3")
    r.bold = True
    r = p.add_run(". This record explicitly defines the governing acceptance basis, the quantitative numerical limits it produces, what in the project record establishes that basis for this structural fill, whether the testing methodology and reporting are adequate to support acceptance, and the mandatory prerequisite deliverables and field actions required before any subsequent construction (capillary break, vapor retarder, reinforcement, or concrete) may proceed on this fill pad.")

    # Callout Summary
    callout_text = [
        ("EXECUTIVE DETERMINATION: REJECTED", True, False, 11, RGBColor(180, 0, 0)),
        ("\n", False, False, 10, None),
        ("Field Density Report SF-26-0708 and Lift 6 of the Block A slab-on-grade structural fill are formally ", False, False, 10, None),
        ("REJECTED", True, False, 10, RGBColor(180, 0, 0)),
        (". The laboratory report is fundamentally non-conforming because it evaluated field results against an invalid historical Standard Proctor (ASTM D698 Method A, Report VMT-2024-0403-P1B, silty clay) in direct violation of Specification Section 31 20 00 Articles 1.2.A.1 and 1.4.C, and completely omitted moisture compliance evaluation. When evaluated against the governing contract standard—ASTM D1557 Method C (Modified Proctor Report VMT-25-0918-P04: max dry density 128.4 pcf, optimum moisture 9.2%)—two out of the four test locations (FD-14 at 6.1% moisture and FD-17 at 5.8% moisture) FAIL the specified moisture range of 8.2% to 11.2% (−1.0% to +2.0% of optimum) by being substantially too dry (deficiencies of 2.1% and 2.4% below the lower limit). Per Specification Section 31 20 00 Articles 3.4.B, 3.4.C, and 3.4.D, compliance requires dual independent satisfaction of both density and moisture at each test location; averaging is prohibited. Rework, re-compaction, re-testing, and a corrected, certified laboratory report are required prior to release of the fill pad.", False, False, 10, None)
    ]
    make_callout_box(doc, callout_text, border_color="B40000", fill_color="FDF2F2")

    # 2. DOCUMENTS REVIEWED
    add_sec_hdr("2", "DOCUMENTS REVIEWED")
    p = add_p("The following project documents, contract specifications, laboratory reports, field logs, correspondence, and technical records were reviewed in conducting this evaluation:")

    docs_list = [
        ("Specification Section 31 20 00, Earth Moving, Rev.3", "Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE — Ohio PE #E-63421), dated March 6, 2026. Contract document defining earthwork execution, laboratory reference standards, placement tolerances, compaction criteria, quality assurance, and field testing frequencies."),
        ("Field Density Test Report No. SF-26-0708", "Vantree Materials Testing, LLC (Field Technician: J. Rennick; Reviewer: K. Halbrenn; Sealed by Talia Brennard, PE — Ohio License PE-078412), date of test: 07/08/2026, date of issue: 07/09/2026. Reports nuclear gauge field density and moisture tests FD-14 through FD-17 for Block A slab-on-grade fill Lift 6."),
        ("Fill Placement and Grading Records — Block A Slab-on-Grade, Record No. RB-FPR-BA-2026", "Rowan Bay Constructors, Inc. (Marcus Whitfield, Superintendent; E. Halstrom, Field Engineer), dated June 22, 2026 through July 8, 2026, certified July 9, 2026. Daily field placement logs, lift elevations, haul tallies, roller passes, and equipment records for Lifts 1 through 6."),
        ("Laboratory Compaction Characteristics of Soil — Modified Proctor, Report No. VMT-25-0918-P04", "Vantree Materials Testing, LLC (Talia Brennard, PE), dated September 18, 2025. Governing ASTM D1557-12(2021) Method C test on Package A structural fill borrow (Larchwood Pit / Stockpile North of Block C), establishing γd,max = 128.4 pcf and wopt = 9.2%."),
        ("Laboratory Compaction Characteristics of Soil — Standard Proctor, Report No. VMT-2024-0403-P1B", "Vantree Materials Testing, LLC (Talia Brennard, PE), dated April 3, 2024. ASTM D698 Method A test on Wexford Ridge silty clay (CL-ML) borrow from Phase 1, reporting γd,max = 118.6 pcf and wopt = 12.1% (erroneously referenced in SF-26-0708)."),
        ("Thelbridge Review Comment and Verification Register — Package A", "Thelbridge Project Management Services (Adrian Vance, Register Custodian / Primary Reviewer; Karen Tarbray, Materials / QA Reviewer), updated through July 15, 2026. Specifically Item 054 (verification thread Item 054) and Item 012 (Modified Proctor confirmation)."),
        ("Request for Information (RFI) Log — Package A", "Thelbridge Project Management Services. Including RFI 079 ('Approval of borrow stockpile north of Block C for reuse', closed 10/10/2025) and RFI 125 ('Interpretation of moisture criteria on field density report SF-26-0708', opened 07/08/2026)."),
        ("Thelbridge Field Observation Memorandum TPM-26-063", "Thelbridge Project Management Services (Rahul Nimkar / Adrian Vance), dated June 18, 2026. Documenting witness and written acceptance of exposed subgrade proof-rolling at El. 745.0 ft prior to placement of Lift 1."),
        ("Package A Progress Meeting Minutes No. 26", "Thelbridge Project Management Services, issued July 10, 2026. Specifically Minute 26.3.2 (SF-26-0708 status), Minute 26.4.1 (Open verifications), and Action Item AI-26-04 assigned to K. Tarbray due 07/16/2026."),
        ("Rowan Bay Letter of Transmittal / Pour-Readiness Notification", "Email transmittal from Steven Kendrow, Project Executive, Rowan Bay Constructors, Inc., dated July 14, 2026 (claiming compliance for SF-26-0708)."),
        ("Thornbury State University Verification Directive", "Email directive from Rachel Marlbeck, University Program Director, Office of Capital Programs, dated July 6, 2026 (prohibiting permanent work without written Thelbridge verification).")
    ]

    for title, desc in docs_list:
        p = add_p()
        p.paragraph_format.left_indent = Inches(0.25)
        r = p.add_run(f"•  {title}: ")
        r.bold = True
        r = p.add_run(desc)

    # 3. BASIS OF REVIEW
    add_sec_hdr("3", "BASIS OF REVIEW")
    
    add_sub_hdr("3.1 Governing Specification Articles")
    p = add_p("The materials acceptance review is governed by Specification Section 31 20 00, Earth Moving, Rev.3. The controlling contractual provisions are:")
    
    spec_articles = [
        ("Article 1.2.A.1 (ASTM D698 Prohibited as Acceptance Basis)", "Explicitly stipulates that ASTM D698 (Standard Proctor) is 'Cited for historical borrow characterization only; not the acceptance basis for Package A structural fill.'"),
        ("Article 1.2.A.2 (ASTM D1557 Governing Laboratory Standard)", "Explicitly designates ASTM D1557 (Modified Proctor) as the 'Governing laboratory reference for Package A structural fill.'"),
        ("Article 1.2.A.3 & Article 1.4.B (ASTM D6938 Field Density)", "Establishes ASTM D6938 nuclear gauge direct-transmission mode as the governing field density and water content test method, requiring daily standard counts and current operator radiation safety training."),
        ("Article 1.2.A.4 (ASTM D2216 Referee Moisture)", "Specifies ASTM D2216 (laboratory oven-drying) as the contract referee method whenever nuclear moisture readings are disputed or near threshold limits."),
        ("Article 1.4.C (Placed-Material Correspondence)", "Requires that 'The laboratory maximum dry density and optimum moisture content used as the acceptance denominators for any test location shall be those determined by ASTM D1557 Method C on the material actually placed at that location.'"),
        ("Article 1.5.B.1 (Daily Reporting Mandate)", "Mandates daily field density reports identifying test location, lift number, elevation, measured dry density, measured moisture content, the ASTM D1557 Method C denominators, percent compaction, and moisture deviation from optimum."),
        ("Article 1.6.B (Lift Sequencing Prerequisite)", "Dictates that 'No fill placement shall proceed on any lift until the preceding lift has been tested and accepted per Article 3.4.'"),
        ("Article 2.1 (Structural Fill Material)", "Defines structural fill as well-graded granular fill classified USCS SM or SW-SM, containing no more than 12% passing the No. 200 sieve, plasticity index (PI) <= 6, free of organic matter or particles > 3 inches, tested per ASTM D1557 Method C prior to placement."),
        ("Article 3.3.A & 3.3.B (Placement and Moisture-Conditioning)", "Requires structural fill to be placed in horizontal lifts not exceeding 12 inches loose thickness (Contractor production test strip on 06/19/2026 established 8 inches loose / 7.2 inches compacted) and moisture-conditioned to within the range specified in Article 3.4.B prior to compaction."),
        ("Article 3.4.B (Acceptance Criteria)", "Mandates dual independent compliance: 'Structural fill shall be placed and compacted to a dry density of not less than 95% of the maximum dry density determined by ASTM D1557 Method C for the placed material, AND shall be placed at a moisture content within −1% to +2% of the optimum moisture content determined by the same test. Both criteria must be satisfied for each test location.'"),
        ("Article 3.4.C (Failing Tests and Non-Conforming Work)", "Specifies that where either density or moisture fails, the affected area shall be reworked (scarified, moisture-conditioned, and recompacted) and retested. Clause 3.4.C.3 explicitly states: 'Isolated failing tests may not be averaged with adjacent passing tests to demonstrate compliance. Acceptance is evaluated at each test location independently.'"),
        ("Article 3.4.D (Interpretation Rule)", "Mandates that 'No test location shall be accepted on the basis of density alone. No test location shall be accepted on the basis of moisture alone. Compliance requires that both the density criterion and the moisture criterion of Article 3.4.B be independently satisfied at that test location...'"),
        ("Article 3.7.A.1 (Testing Frequency)", "Specifies field density testing at a minimum frequency of one test per 5,000 sf per lift, and not fewer than three tests per lift regardless of lift area."),
        ("Article 3.8.A (Protection of Completed Fill)", "Requires protection of completed structural fill from disturbance, drying, and softening until covered by permanent construction.")
    ]

    for art_title, art_text in spec_articles:
        p = add_p()
        p.paragraph_format.left_indent = Inches(0.2)
        r = p.add_run(f"•  {art_title}: ")
        r.bold = True
        r = p.add_run(art_text)

    add_sub_hdr("3.2 Acceptance Basis and Numerical Limits")
    p = add_p("In strict conformance with Specification Section 31 20 00 Articles 1.2.A.2, 1.4.C, 2.1.D, and 3.4.B, the governing acceptance baseline for Package A structural fill placed in the Block A slab-on-grade pad is:")

    # Summary table of baseline limits
    base_table = doc.add_table(rows=7, cols=3)
    base_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    base_table.autofit = False
    base_table.columns[0].width = Inches(2.2)
    base_table.columns[1].width = Inches(2.0)
    base_table.columns[2].width = Inches(2.5)

    base_headers = ["Parameter", "Governing Value / Range", "Contract Specification Reference"]
    for c_idx, h in enumerate(base_headers):
        cell = base_table.cell(0, c_idx)
        cell.text = h
        set_cell_shading(cell, "0B2545")
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.runs[0].font.name = "Calibri"
        p.runs[0].font.size = Pt(9.5)
        p.runs[0].font.bold = True
        p.runs[0].font.color.rgb = RGBColor(255, 255, 255)

    base_rows = [
        ("Governing Compaction Standard", "ASTM D1557-12(2021) Method C\n(56,000 ft-lbf/ft³ modified effort)", "Spec 31 20 00 Art. 1.2.A.2 & 2.1.D"),
        ("Governing Laboratory Proctor Report", "VMT-25-0918-P04 (dated 09/18/2025)", "Spec 31 20 00 Art. 1.4.C; Item 012"),
        ("Laboratory Maximum Dry Density (γd,max)", "128.4 pcf", "Report VMT-25-0918-P04 Section 7"),
        ("Laboratory Optimum Moisture Content (wopt)", "9.2%", "Report VMT-25-0918-P04 Section 7"),
        ("Minimum Required Dry Density (95% γd,max)", "121.98 pcf  (122.0 pcf)", "Spec 31 20 00 Art. 3.4.B (0.95 × 128.4)"),
        ("Allowable Placement Moisture Range", "8.2% to 11.2%  (−1.0% to +2.0% wopt)", "Spec 31 20 00 Art. 3.4.B (9.2% −1.0% / +2.0%)")
    ]

    for r_idx, row_data in enumerate(base_rows, start=1):
        bg = "F7F9FB" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row_data):
            cell = base_table.cell(r_idx, c_idx)
            cell.text = val
            set_cell_shading(cell, bg)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
            p = cell.paragraphs[0]
            p.runs[0].font.name = "Calibri"
            p.runs[0].font.size = Pt(9.5)
            if c_idx == 0:
                p.runs[0].font.bold = True
    set_table_borders(base_table)

    add_sub_hdr("3.3 What in the Project Record Establishes This Basis for This Fill")
    p = add_p("The establishment of ASTM D1557 Method C and Vantree Report VMT-25-0918-P04 as the sole contractual acceptance basis for this specific fill is corroborated by four independent records:")
    
    estab_points = [
        ("Specification Mandate and Prohibition", "Spec Section 31 20 00 Article 1.2.A.1 explicitly bars ASTM D698 from being used as the acceptance basis for Package A structural fill, while Article 1.2.A.2 and Article 2.1 establish ASTM D1557 Method C as the sole governing test."),
        ("Contractor's Certified Placement Log (RB-FPR-BA-2026)", "In the Contractor's Daily Fill Placement and Grading Records for Block A Slab-on-Grade, signed and certified by Superintendent Marcus Whitfield on 07/09/2026, Cover row 24 explicitly registers: 'Governing Proctor reference: Vantree Materials Testing Report VMT-25-0918-P04, ASTM D1557 Method C, γd,max = 128.4 pcf, wopt = 9.2%'. Furthermore, Cover row 25 cites 'Specification Section 31 20 00, Article 3.4.B', and Sheet Notes Note 5 reaffirms that VMT-25-0918-P04 is the governing laboratory Proctor carried for this work."),
        ("Borrow Source Traceability and RFI 079 Approval", "The structural fill placed in Block A was hauled from the designated on-site stockpile north of Block C, which consists of structural fill borrow sourced from the Larchwood Pit approved for reuse under RFI 079 (closed 10/10/2025). Report VMT-25-0918-P04 was sampled directly from this Package A structural fill material."),
        ("Thelbridge Verification Register Precedent (Item 012)", "Item 012 on the Package A Verification Register was closed on 09/22/2025, formally establishing VMT-25-0918-P04 as the controlling compaction curve of record for Package A granular structural fill. Placed-material correspondence under Article 1.4.C is thus fully established.")
    ]

    for ep_title, ep_desc in estab_points:
        p = add_p()
        p.paragraph_format.left_indent = Inches(0.2)
        r = p.add_run(f"({chr(97 + _)})  {ep_title}: " if False else f"•  {ep_title}: ")
        r.bold = True
        r = p.add_run(ep_desc)

    # 4. FINDINGS
    add_sec_hdr("4", "FINDINGS")
    p = add_p("Based on a rigorous cross-examination of the field density test results, testing procedures, laboratory reports, and daily placement logs against Specification Section 31 20 00, nine specific findings are determined:")

    findings = [
        ("Finding 1: Scope of Placement and Lift Geometry (RB-FPR-BA-2026, Cover & Daily Placement Log; Spec 31 20 00, p. 3)",
         "Structural fill placement for the Block A slab-on-grade pad commenced on June 22, 2026, on the stripped and proof-rolled subgrade at El. 745.0 ft (accepted under Thelbridge memo TPM-26-063), and was completed through Lift 6 on July 8, 2026, reaching finished subgrade elevation El. 748.6 ft (total placed thickness: 3.6 ft). The pad covers 11,400 sq ft across grids B–G / 1–5. Lift 6 was placed at a loose thickness of 8 inches and compacted to an average thickness of 7.2 inches using 6 coverage passes of a Caterpillar CS56B vibratory smooth-drum roller followed by 4 passes of a Caterpillar PS-150C pneumatic-tire roller, matching the pattern established in the 06/19/2026 production test strip."),

        ("Finding 2: Field Testing Execution, Apparatus Calibration, and Frequency Compliance (SF-26-0708, pp. 1–2; Spec 31 20 00, pp. 2, 5)",
         "In-place density and moisture testing on Lift 6 was performed on July 8, 2026, by Vantree technician J. Rennick using a Troxler Model 3440 surface moisture-density gauge (Serial No. 34-047162). Direct transmission mode with a 6-inch probe depth was utilized, which is appropriate for the 7.2-inch compacted lift. Daily gauge standard counts (density: 2,478; moisture: 738) were verified within manufacturer tolerances against the factory calibration dated 02/06/2026. A total of four (4) tests (FD-14 through FD-17) were conducted across the 11,400 sq ft pad. Under Spec Section 31 20 00 Article 3.7.A.1, requiring one test per 5,000 sq ft and not fewer than three tests per lift, the required number of tests is max(3, ceil(11,400 / 5,000)) = 3 tests. Therefore, the testing frequency of four tests numerically satisfies the contract frequency requirement."),

        ("Finding 3: Erroneous Compaction Standard Referenced in Report SF-26-0708 (SF-26-0708, p. 1; Spec 31 20 00, pp. 1, 2; VMT-2024-0403-P1B, pp. 1–3)",
         "Section 3 of Field Density Report SF-26-0708 reports percent compaction relative to ASTM D698 Method A (Standard Proctor), referencing Vantree Report No. VMT-2024-0403-P1B (γd,max = 118.6 pcf, wopt = 12.1%). This constitutes a severe quality assurance error. Report VMT-2024-0403-P1B was performed on April 3, 2024, for Phase 1 borrow qualification of Wexford Ridge borrow—a low-plasticity silty clay (USCS CL-ML, 68% passing No. 200 sieve, PI = 11). The material actually placed in Block A is well-graded silty sand and gravel (USCS SM / SW-SM, 9.4% passing No. 200, PI = NP) from the Larchwood Pit. Using an old, standard-effort clay Proctor on modified-effort granular structural fill directly violates Spec Section 31 20 00 Article 1.2.A.1 ('not the acceptance basis for Package A structural fill') and Article 1.4.C ('Placed-Material Correspondence')."),

        ("Finding 4: Complete Omission of Moisture Compliance Evaluation in Report SF-26-0708 (SF-26-0708, pp. 1–2; Spec 31 20 00, pp. 4–5)",
         "Field Density Report SF-26-0708 tabulated measured moisture contents but made no evaluation of moisture compliance against any optimum moisture content, failed to calculate moisture deviation from optimum as mandated by Article 1.5.B.1 and Article 3.7.B, and declared 'PASS' based solely on dry density exceeding 95% of standard Proctor. This directly violates Spec Section 31 20 00 Article 3.4.D, which expressly prohibits accepting any test location on density alone and mandates independent compliance with both density and moisture."),

        ("Finding 5: Quantitative Evaluation Against Governing ASTM D1557 Method C (VMT-25-0918-P04; Spec 31 20 00, p. 4; SF-26-0708, pp. 1–2)",
         "When the raw field test measurements recorded by Vantree on July 8, 2026, are evaluated against the true governing contract criteria (Report VMT-25-0918-P04: ASTM D1557 Method C, γd,max = 128.4 pcf, wopt = 9.2%; density limit >= 121.98 pcf [95.0%]; moisture range 8.2% to 11.2% [−1.0% to +2.0%]), two of the four tests FAIL the moisture requirement. Specifically, Test FD-14 (moisture 6.1%) and Test FD-17 (moisture 5.8%) are severely dry of optimum, falling 2.1% and 2.4% below the lower specification threshold of 8.2%."),

        ("Finding 6: Independent Evaluation and Prohibition of Averaging (Spec 31 20 00, pp. 4–5, Articles 3.4.C.3 and 3.4.D)",
         "Specification Section 31 20 00 Article 3.4.C.3 explicitly states: 'Isolated failing tests may not be averaged with adjacent passing tests to demonstrate compliance. Acceptance is evaluated at each test location independently.' Even though the arithmetic average moisture of the four tests is 8.03% (and average density is 124.3 pcf / 96.8% compaction), averaging is strictly prohibited. Because Tests FD-14 and FD-17 fail the moisture criterion, Lift 6 exhibits an unacceptable 50% test location failure rate."),

        ("Finding 7: Geotechnical and Structural Ramifications of Under-Moisture Compaction (Spec 31 20 00, p. 5, Article 3.6; KGI-2024-0417 Rev.2)",
         "Compacting granular fill containing non-plastic fines on the dry side of optimum (w < 8.2%) creates a metastable soil fabric prone to high void ratio, lack of capillary interlock, and desiccation bulking. When such fill is subsequently wetted—such as by groundwater fluctuations, capillary rise, or water infiltration during slab construction—it is subject to hydro-compression (collapse settlement). Under Spec Section 31 20 00 Article 3.6, total settlement is limited to 1.0 inch and differential settlement to 0.5 inch over 30 ft. Placing the slab-on-grade over under-moistened structural fill introduces substantial risk of slab cracking, joint dislocation, and foundation distress."),

        ("Finding 8: Absence of Laboratory Oven Moisture Verification (ASTM D2216 / Spec 31 20 00, pp. 1–2, Article 1.2.A.4)",
         "Spec Section 31 20 00 Article 1.2.A.4 specifies ASTM D2216 (oven drying) as the referee method when nuclear moisture readings are disputed. Vantree field records show that no companion bag samples were collected on July 8, 2026, for 24-hour oven-dry moisture verification to confirm gauge calibration on the coarse granular borrow."),

        ("Finding 9: Verification Gap on Underlying Lifts 1 through 5 and Status of RFI 125 (RB-FPR-BA-2026; RFI Log Package A, row R26; 20260714 Pour-Readiness)",
         "While Rowan Bay's placement log (RB-FPR-BA-2026) asserts that Lifts 1 through 5 passed in-place density testing under reports FDR-BA-01 through FDR-BA-05, the discovery of systematic reliance on ASTM D698 in Report SF-26-0708 raises critical concern that Vantree may have evaluated Lifts 1 through 5 against the incorrect standard as well. Furthermore, Rowan Bay submitted RFI 125 on 07/08/2026 questioning the interpretation of moisture criteria on SF-26-0708, yet Steven Kendrow's pour-readiness email of 07/14/2026 prematurely claimed full compliance. RFI 125 remains open and Lifts 1–5 reports must be audited before final acceptance.")
    ]

    for f_title, f_body in findings:
        add_sub_hdr(f_title)
        p = add_p(f_body)

    # Insert Checks Table right after Finding 5 / between findings
    p_tbl_intro = add_p("Table 4.1: Engineering Verification and Compliance Checks Table — Lift 6 Compaction (Report SF-26-0708 vs. Spec 31 20 00)", bold=True, size=9.5, space_before=8, space_after=3)
    p_tbl_intro.paragraph_format.keep_with_next = True

    checks_table = doc.add_table(rows=5, cols=9)
    checks_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    checks_table.autofit = False

    col_widths = [Inches(0.65), Inches(1.1), Inches(0.65), Inches(0.65), Inches(0.7), Inches(0.65), Inches(0.7), Inches(0.85), Inches(0.8)]
    for idx, w in enumerate(col_widths):
        checks_table.columns[idx].width = w

    headers_checks = [
        "Test ID", "Grid Location", "Lift & El. (ft)",
        "Dry Density (pcf)", "% Comp (D1557)",
        "Density Check", "Moisture Content", "Moisture Deviation", "Overall Result"
    ]

    for c_idx, h in enumerate(headers_checks):
        cell = checks_table.cell(0, c_idx)
        cell.text = h
        set_cell_shading(cell, "0B2545")
        set_cell_margins(cell, top=70, bottom=70, left=40, right=40)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.runs[0]
        r.font.name = "Calibri"
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    test_rows_data = [
        ("FD-14", "Grid B-3\n(Northwest)", "Lift 6\nEl. 748.6", "124.8", "97.2%", "PASS\n(>=95%)", "6.1%", "-3.1%\n(FAIL: <8.2%)", "REJECT\n(Too Dry)"),
        ("FD-15", "Grid D-5\n(South-Central)", "Lift 6\nEl. 748.6", "123.5", "96.2%", "PASS\n(>=95%)", "9.8%", "+0.6%\n(PASS: in range)", "ACCEPT\n(Compliant)"),
        ("FD-16", "Grid F-4\n(Southeast)", "Lift 6\nEl. 748.6", "122.9", "95.7%", "PASS\n(>=95%)", "10.4%", "+1.2%\n(PASS: in range)", "ACCEPT\n(Compliant)"),
        ("FD-17", "Grid G-2\n(Southwest)", "Lift 6\nEl. 748.6", "126.1", "98.2%", "PASS\n(>=95%)", "5.8%", "-3.4%\n(FAIL: <8.2%)", "REJECT\n(Too Dry)")
    ]

    for r_idx, r_data in enumerate(test_rows_data, start=1):
        is_fail = "REJECT" in r_data[8]
        row_bg = "FFF5F5" if is_fail else "F4FAF4"
        for c_idx, val in enumerate(r_data):
            cell = checks_table.cell(r_idx, c_idx)
            cell.text = val
            set_cell_shading(cell, row_bg)
            set_cell_margins(cell, top=50, bottom=50, left=40, right=40)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.05
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx not in [0, 1] else WD_ALIGN_PARAGRAPH.LEFT
            r = p.runs[0]
            r.font.name = "Calibri"
            r.font.size = Pt(8.5)
            if "REJECT" in val or "FAIL" in val:
                r.font.bold = True
                r.font.color.rgb = RGBColor(180, 0, 0)
            elif "ACCEPT" in val or "PASS" in val:
                r.font.bold = True
                r.font.color.rgb = RGBColor(0, 120, 0)
    set_table_borders(checks_table)

    # 5. CONCLUSION AND RECOMMENDATION
    add_sec_hdr("5", "CONCLUSION AND RECOMMENDATION")
    
    add_sub_hdr("5.1 Formal Determination")
    p = add_p()
    r = p.add_run("In accordance with Specification Section 31 20 00 Articles 3.4.B, 3.4.C, and 3.4.D, and established Thelbridge materials acceptance conventions, Field Density Report No. SF-26-0708 and Lift 6 of the Block A slab-on-grade structural fill are formally ")
    r = p.add_run("REJECTED")
    r.bold = True
    r.font.color.rgb = RGBColor(180, 0, 0)
    r = p.add_run(". Item 054 on the Package A Review Comment and Verification Register remains ")
    r = p.add_run("OPEN (NOT ACCEPTED)")
    r.bold = True
    r = p.add_run(" pending satisfactory completion and documentation of the corrective actions detailed below.")

    add_sub_hdr("5.2 Summary of Reasons for Rejection")
    reasons = [
        ("Invalid Laboratory Reference Proctor", "Field Density Report SF-26-0708 evaluated field compaction against ASTM D698 Method A (Report VMT-2024-0403-P1B, Phase 1 Wexford Ridge silty clay CL-ML), which is explicitly prohibited by Spec Section 31 20 00 Article 1.2.A.1 and violates the placed-material correspondence requirement of Article 1.4.C."),
        ("Omission of Moisture Acceptance Evaluation", "The laboratory report evaluated density only and failed to evaluate moisture content against the optimum moisture content, violating Spec Section 31 20 00 Articles 1.5.B.1, 3.4.D, and 3.7.B."),
        ("Failing Field Moisture Measurements", "When evaluated against the governing ASTM D1557 Method C baseline (Report VMT-25-0918-P04: wopt = 9.2%, allowable range 8.2% to 11.2%), Test FD-14 (6.1% moisture) and Test FD-17 (5.8% moisture) fail by 2.1% and 2.4% below the lower specification threshold. Per Article 3.4.C.3 and Article 3.4.D, isolated tests cannot be averaged, and failing moisture independently disqualifies the test location."),
        ("Contactor Conformance Misrepresentation", "Rowan Bay's pour-readiness claim of full compliance relies on an erroneous test report and ignores active open RFI 125.")
    ]
    for r_title, r_desc in reasons:
        p = add_p()
        p.paragraph_format.left_indent = Inches(0.2)
        r = p.add_run(f"•  {r_title}: ")
        r.bold = True
        r = p.add_run(r_desc)

    add_sub_hdr("5.3 Mandatory Actions and Deliverables Required Before Anything Is Built on This Fill")
    p = add_p("In accordance with Specification Section 31 20 00 Articles 1.6.B, 3.4.C, 3.7.B, 3.7.C, and 3.8.A, and the Owner Directive of 07/06/2026, ")
    r = p.add_run("NO CAPILLARY BREAK STONE, DRAINAGE LAYER, VAPOR RETARDER, REINFORCING STEEL, OR SLAB CONCRETE SHALL BE PLACED")
    r.bold = True
    r = p.add_run(" over the Block A slab-on-grade fill pad until ALL of the following conditions are met and documented in hand:")

    actions_required = [
        ("1. Remedial Rework of Lift 6 (Spec 31 20 00 Art. 3.4.C.1)",
         "The Contractor shall scarify the failing areas of Lift 6 (at Grid B-3 and Grid G-2, encompassing a minimum radial buffer of 25 ft around each failing test point, or across the full pad if desiccation is continuous), apply moisture-conditioning water uniformly via water truck with calibrated spray bar, thoroughly disc and blend to achieve uniform moisture within the specified 8.2% to 11.2% range, and recompact to full depth using the approved roller pattern (minimum 6 CS56B vibratory passes and 4 PS-150C pneumatic passes)."),

        ("2. Independent Re-Testing by Vantree (Spec 31 20 00 Art. 3.4.C.2)",
         "Vantree shall perform independent ASTM D6938 nuclear density and moisture re-tests at the reworked locations (minimum two retests in the reworked zones plus one re-verification test in the adjacent areas). In addition, per Spec Section 31 20 00 Article 1.2.A.4, companion soil samples shall be collected for 24-hour laboratory oven drying (ASTM D2216) to referee and calibrate nuclear moisture readings against the granular borrow."),

        ("3. Issuance of Corrected and Conforming Field Density Report (Spec 31 20 00 Art. 3.7.B)",
         "Vantree shall issue a revised, sealed Field Density Report (or Retest Report) bearing the signature and PE seal of Talia Brennard, PE. The revised report must explicitly reference ASTM D1557 Method C and Proctor Report VMT-25-0918-P04 as the sole denominators (γd,max = 128.4 pcf, wopt = 9.2%), report both dry density and moisture content, calculate percent compaction and moisture deviation from optimum, and demonstrate that 100% of retested locations achieve >= 95.0% compaction (>= 122.0 pcf) AND moisture within 8.2% to 11.2%."),

        ("4. Audit and Conformance Verification of Underlying Lifts 1 through 5 (Spec 31 20 00 Art. 1.6.B)",
         "Rowan Bay and Vantree must transmit to Thelbridge copies of Field Density Reports FDR-BA-01 through FDR-BA-05 covering Lifts 1 through 5. Thelbridge Materials / QA shall audit these reports to confirm that ASTM D1557 Method C was applied as the reference standard and that all five underlying lifts satisfied both density and moisture criteria prior to succeeding lift placement."),

        ("5. Formal Engineering Closure of RFI 125",
         "Thelbridge and Kelbrook Geotechnical shall issue a formal written response to Rowan Bay's RFI 125, confirming that Specification Section 31 20 00 Article 3.4.B strictly requires dual compliance (density and moisture) and that no relaxation of moisture limits is permitted."),

        ("6. Pad Surface Grade Verification and Protection (Spec 31 20 00 Art. 3.8.A)",
         "Following successful retesting, the finished fill grade shall be verified by survey to El. 748.6 ft (+/- 0.1 ft) and inspected by Thelbridge. The Contractor shall maintain the pad in a protected, unyielding state, free of ponding water, desiccation, or heavy traffic disturbance until capillary break stone is placed."),

        ("7. Written Thelbridge Verification and Release of Hold-Point",
         "Upon receipt and verification of Items 1 through 6, Thelbridge Project Management Services will issue a revised Materials Acceptance Record closing Verification Register Item 054 as 'ACCEPTED' and releasing the hold-point for capillary break and slab-on-grade construction.")
    ]

    for a_title, a_desc in actions_required:
        p = add_p()
        p.paragraph_format.left_indent = Inches(0.2)
        r = p.add_run(f"{a_title}: ")
        r.bold = True
        r = p.add_run(a_desc)

    # Signature Block
    p_sig_hdr = add_p()
    p_sig_hdr.paragraph_format.space_before = Pt(20)
    p_sig_hdr.paragraph_format.keep_with_next = True

    sig_table = doc.add_table(rows=4, cols=2)
    sig_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_table.autofit = False
    sig_table.columns[0].width = Inches(3.4)
    sig_table.columns[1].width = Inches(3.4)

    sig_data = [
        ("PREPARED AND SUBMITTED BY:", "REVIEWED AND CONCURRED BY:"),
        ("/s/ Karen Tarbray", "/s/ Adrian Vance, PE"),
        ("Karen Tarbray\nMaterials / QA Reviewer\nThelbridge Project Management Services\nktarbray@thelbridgepm.com",
         "Adrian Vance, PE\nProject Engineer (Structural/Geotechnical)\nOwner's Representative, Thelbridge PM Services\navance@thelbridgepm.com"),
        ("Date: July 16, 2026", "Date: July 16, 2026")
    ]

    for r_idx, (c0_text, c1_text) in enumerate(sig_data):
        c0 = sig_table.cell(r_idx, 0)
        c1 = sig_table.cell(r_idx, 1)
        c0.text = ""
        c1.text = ""
        set_cell_margins(c0, top=30, bottom=30, left=40, right=40)
        set_cell_margins(c1, top=30, bottom=30, left=40, right=40)
        
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(1)
        p0.paragraph_format.space_after = Pt(1)
        r0 = p0.add_run(c0_text)
        r0.font.name = "Calibri"
        r0.font.size = Pt(9.5)
        if r_idx == 0:
            r0.bold = True
            r0.font.color.rgb = RGBColor(11, 37, 69)
        elif r_idx == 1:
            r0.bold = True
            r0.italic = True
            r0.font.size = Pt(10.5)

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(1)
        p1.paragraph_format.space_after = Pt(1)
        r1 = p1.add_run(c1_text)
        r1.font.name = "Calibri"
        r1.font.size = Pt(9.5)
        if r_idx == 0:
            r1.bold = True
            r1.font.color.rgb = RGBColor(11, 37, 69)
        elif r_idx == 1:
            r1.bold = True
            r1.italic = True
            r1.font.size = Pt(10.5)

    output_path = "/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx"
    doc.save(output_path)
    print(f"Document successfully created and saved to {output_path}")

if __name__ == "__main__":
    create_document()
