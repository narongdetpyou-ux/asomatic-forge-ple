import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def set_table_borders(table, color="CCCCCC", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(f'<w:tblBorders {nsdecls("w")}><w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:left w:val="none"/><w:right w:val="none"/><w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideV w:val="none"/></w:tblBorders>')
    tblPr.append(borders)

def build_document(output_path):
    doc = docx.Document()
    
    # Page setup - Standard Letter, 1 inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
        # Header / Footer
        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run("ALLENIOM UTILITIES | STANDARDS ENGINEERING — DER COMMISSIONING")
        hrun.font.name = "Arial"
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = RGBColor(120, 120, 120)
        
        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        frun = fp.add_run("Municipal DER Witness-Test Scope & Scheduling Package | Record Date: 07/14/2025")
        frun.font.name = "Arial"
        frun.font.size = Pt(8.5)
        frun.font.color.rgb = RGBColor(120, 120, 120)

    # Document Title Block
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after = Pt(4)
    run_title = title_p.add_run("MUNICIPAL WITNESS-TEST SCOPE & SCHEDULING PACKAGE")
    run_title.font.name = "Arial"
    run_title.font.size = Pt(20)
    run_title.font.bold = True
    run_title.font.color.rgb = RGBColor(0, 51, 102) # Navy

    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_after = Pt(16)
    run_sub = sub_p.add_run("Evaluation of Municipal Batch Interconnection Applications, Certified Equipment Carriage Determinations, Witness Testing Specifications, and SOC Release Recommendations")
    run_sub.font.name = "Arial"
    run_sub.font.size = Pt(11)
    run_sub.font.italic = True
    run_sub.font.color.rgb = RGBColor(80, 80, 80)

    # Metadata Table
    meta_table = doc.add_table(rows=5, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    set_table_borders(meta_table, color="D3D3D3", sz="4")
    
    meta_data = [
        ("Record & Evaluation Date:", "July 14, 2025 (Prior to August 15, 2025 Alleron Municipal League Response & Sept APUC Briefing)"),
        ("Governing Directives:", "Standards Engineering DIR-2025-0627; Regulatory Affairs RA-2025-07-01; OpenProject Case #45"),
        ("Technical Standards:", "ENG-PRC-014 Rev 3 §3–§4; DIS-01 Rev 4 §6; TCS-02 Rev 1 §5; DPS-07 Rev 2; IEEE 1547.1-2020 / UL 1741-SB"),
        ("Certified Equipment Reference:", "CEL-2025-Q2 (Certified Equipment List, Q2-2025 Edition, Published April 30, 2025)"),
        ("Originating Authority:", "Alleniom Utilities Standards Engineering / DER Program Office")
    ]
    
    col_widths = [Inches(2.2), Inches(4.3)]
    for r_idx, (label, val) in enumerate(meta_data):
        row = meta_table.rows[r_idx]
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.width, cell_val.width = col_widths[0], col_widths[1]
        
        p0 = cell_lbl.paragraphs[0]
        p0.paragraph_format.space_before = Pt(3)
        p0.paragraph_format.space_after = Pt(3)
        r0 = p0.add_run(label)
        r0.font.name = "Arial"
        r0.font.size = Pt(9.5)
        r0.font.bold = True
        r0.font.color.rgb = RGBColor(0, 51, 102)
        
        p1 = cell_val.paragraphs[0]
        p1.paragraph_format.space_before = Pt(3)
        p1.paragraph_format.space_after = Pt(3)
        r1 = p1.add_run(val)
        r1.font.name = "Arial"
        r1.font.size = Pt(9.5)
        r1.font.color.rgb = RGBColor(30, 30, 30)
        
        set_cell_background(cell_lbl, "F0F4F8")
        set_cell_background(cell_val, "FFFFFF")
        set_cell_margins(cell_lbl, top=80, bottom=80, left=120, right=120)
        set_cell_margins(cell_val, top=80, bottom=80, left=120, right=120)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # Helper function for headings
    def add_sec_heading(title, level=1):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        r.font.name = "Arial"
        if level == 1:
            r.font.size = Pt(13)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0, 51, 102)
        elif level == 2:
            r.font.size = Pt(11.5)
            r.font.bold = True
            r.font.color.rgb = RGBColor(70, 70, 70)
        return p

    # 1. EXECUTIVE SUMMARY & STATUTORY PURPOSE
    add_sec_heading("1. Executive Summary & Purpose")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "This witness-test scope and scheduling package is prepared for Standards Engineering and the DER Program Office "
        "to establish the technical determinations, witness-testing requirements, and operational release eligibility for the "
        "batch of municipal distributed energy resource (DER) arrays submitted with pre-marked waiver checklists. This evaluation "
        "reflects the administrative and operational record as it stands on July 14, 2025, prior to the scheduled August 15, 2025 "
        "Alleron Municipal League response and the September 10, 2025 APUC regulatory briefing."
    )
    
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "Authority & Jurisdictional Boundary: Pursuant to Standards Engineering Procedure ENG-PRC-014 Rev 3 §4.3 and Distribution "
        "Interconnection Standard DIS-01 Rev 4 §6, the formal waiver disposition itself remains exclusively with Standards Engineering "
        "(Evan Solberg, Manager of Standards Engineering) and is not ours to make. This package establishes the factual and technical "
        "determinations of Certified Equipment List (CEL) carriage, identifies the arrays requiring on-site witness testing, formulates the "
        "witness-testing scope and prerequisites, and provides the definitive list of arrays that the System Operations Center (SOC) can be "
        "asked to release for Permission to Operate (PTO)."
    )

    # 2. BATCH POPULATION & SCOPE DETERMINATION
    add_sec_heading("2. Batch Population & Scope Determination (as of 07/14/2025)")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "The municipal commissioning review initially comprised six (6) candidate facilities that submitted standard DER commissioning "
        "checklists with waiver eligibility pre-selected by developers or municipal sponsors. A mandatory threshold requirement of this "
        "evaluation is establishing which arrays remain legally and administratively in scope as of July 14, 2025:"
    )

    # Scope Table
    scope_table = doc.add_table(rows=7, cols=5)
    scope_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    scope_table.autofit = False
    set_table_borders(scope_table, color="D3D3D3", sz="4")
    
    headers = ["Facility Name", "Applicant / Municipality", "Capacity", "Interconnection Queue / App", "Scope Status (07/14/2025)"]
    hdr_widths = [Inches(1.8), Inches(1.5), Inches(0.7), Inches(1.1), Inches(1.4)]
    
    hdr_row = scope_table.rows[0]
    for idx, text in enumerate(headers):
        cell = hdr_row.cells[idx]
        cell.width = hdr_widths[idx]
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=100, bottom=100, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.font.name = "Arial"
        r.font.size = Pt(9)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)
        
    scope_rows = [
        ("Cravenwood High School", "Cravenwood CSD", "860 kW", "PXA-2024-0779", "IN SCOPE", "Active evaluation"),
        ("Darnwick Elementary School", "Darnwick CSD", "640 kW", "App #2024-M-018", "IN SCOPE", "Active evaluation"),
        ("Holcott Public Library", "Town of Holcott", "510 kW", "App #2024-M-022", "IN SCOPE", "Active evaluation"),
        ("Lockmere Middle School", "Lockmere CSD", "720 kW", "PXA-2024-0793", "IN SCOPE", "Active evaluation"),
        ("Marden Falls WRF", "City of Marden Falls", "980 kW", "App #2024-M-009", "IN SCOPE", "Active evaluation"),
        ("Tresbay Community Center", "Town of Tresbay", "560 kW", "PXA-2025-0061", "OUT OF SCOPE", "Formally Withdrawn 07/09/2025")
    ]
    
    for r_idx, (name, app, cap, q_id, status, notes) in enumerate(scope_rows, start=1):
        row = scope_table.rows[r_idx]
        data = [name, app, cap, q_id, status]
        for c_idx, val in enumerate(data):
            cell = row.cells[c_idx]
            cell.width = hdr_widths[c_idx]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(val)
            r.font.name = "Arial"
            r.font.size = Pt(8.5)
            if c_idx == 4:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r.font.bold = True
                if status == "IN SCOPE":
                    r.font.color.rgb = RGBColor(0, 102, 0) # Green
                else:
                    r.font.color.rgb = RGBColor(180, 0, 0) # Red
            else:
                r.font.color.rgb = RGBColor(30, 30, 30)
            
            bg = "F9FAFC" if r_idx % 2 == 1 else "FFFFFF"
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=70, bottom=70, left=80, right=80)

    p_note = doc.add_paragraph()
    p_note.paragraph_format.space_before = Pt(6)
    p_note.paragraph_format.space_after = Pt(8)
    p_note.paragraph_format.line_spacing = 1.15
    run_bold = p_note.add_run("Scope Finding on Tresbay Community Center: ")
    run_bold.bold = True
    p_note.add_run(
        "On July 9, 2025, the Town of Tresbay formally communicated the withdrawal of its interconnection application "
        "and waiver request for the 560 kW Tresbay Community Center Array (PXA-2025-0061). This withdrawal was officially logged "
        "in the Program Office's case tracking system (OpenProject Case #45: 'Tresbay Community Center withdrew its request on 07/09/2025 "
        "and is out of this batch'). Consequently, as of the July 14, 2025 record date, exactly five (5) arrays remain in scope for batch determination."
    )

    # 3. CERTIFIED EQUIPMENT CARRIAGE DETERMINATIONS
    add_sec_heading("3. Certified Equipment List Carriage Determinations")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "Governing Legal & Technical Standard: Witness-test waiver eligibility is strictly governed by Standards Engineering "
        "Procedure ENG-PRC-014 Rev 3 §3 and §4. The governing standard dictates:\n"
        "• Section 3.1: 'Witness-test waivers apply ONLY to equipment listed on the CURRENT edition of the Certified Equipment List at the waiver date. "
        "Equipment not carried on the current CEL edition requires an on-site witness test before Permission to Operate (PTO) is issued.'\n"
        "• Section 3.2: 'Listings appearing solely on a superseded CEL edition do NOT confer waiver eligibility on the current-edition date.'\n"
        "• Section 3 Corollaries 3 & 4: Withdrawal or omission of an equipment listing upon republication is a substantive event. Listings in prior editions "
        "confer no waiver rights once a successor edition takes effect. Informational footnotes or historical cross-references do not extend eligibility.\n"
        "• Current Reference Edition: The current edition in force on July 14, 2025 is CEL-2025-Q2 (published April 30, 2025). The superseded edition "
        "is CEL-2024-Q4 (published October 31, 2024)."
    )

    # Carriage Table
    carr_table = doc.add_table(rows=6, cols=6)
    carr_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    carr_table.autofit = False
    set_table_borders(carr_table, color="D3D3D3", sz="4")
    
    carr_headers = ["Facility Name", "Installed Inverter Make & Model", "Inverter Rating", "Status on Current CEL (CEL-2025-Q2)", "Carriage Determination", "Testing Requirement"]
    carr_widths = [Inches(1.5), Inches(1.5), Inches(0.7), Inches(1.1), Inches(1.0), Inches(1.2)]
    
    hdr_row = carr_table.rows[0]
    for idx, text in enumerate(carr_headers):
        cell = hdr_row.cells[idx]
        cell.width = carr_widths[idx]
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=100, bottom=100, left=80, right=80)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.font.name = "Arial"
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    carr_data = [
        ("Cravenwood High School", "Solmery Power SM-215K-3P (4 units)", "215 kW ea (860 kW tot)", "LISTED (Row 6, eff. 11/18/2024, UL 1741-SB)", "CARRIED", "Waiver Eligible (No Witness Test)"),
        ("Darnwick Elementary School", "Arvexa PV-750 (1 unit)", "640 kW", "NOT LISTED (Absent from Q2-2025 & Q4-2024)", "NOT CARRIED", "WITNESS TEST REQUIRED"),
        ("Holcott Public Library", "Selvix SV-720 (1 unit)", "510 kW", "DELISTED (Listed Q4-2024 Row 29; dropped Q2-2025)", "NOT CARRIED", "WITNESS TEST REQUIRED"),
        ("Lockmere Middle School", "Torvane Electric TE-180K (4 units)", "180 kW ea (720 kW tot)", "LISTED (Row 14, eff. 12/09/2024, UL 1741-SB)", "CARRIED", "Waiver Eligible (No Witness Test)"),
        ("Marden Falls WRF", "Solmery Power SM-245K-3P (4 units)", "245 kW ea (980 kW tot)", "LISTED (Row 7, eff. 01/27/2025, UL 1741-SB)", "CARRIED", "Waiver Eligible (No Witness Test)")
    ]

    for r_idx, (name, inv, cap, cel_stat, call_det, test_req) in enumerate(carr_data, start=1):
        row = carr_table.rows[r_idx]
        data = [name, inv, cap, cel_stat, call_det, test_req]
        for c_idx, val in enumerate(data):
            cell = row.cells[c_idx]
            cell.width = carr_widths[c_idx]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(val)
            r.font.name = "Arial"
            r.font.size = Pt(8)
            
            if c_idx == 4:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r.font.bold = True
                if call_det == "CARRIED":
                    r.font.color.rgb = RGBColor(0, 102, 0)
                else:
                    r.font.color.rgb = RGBColor(180, 0, 0)
            elif c_idx == 5:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r.font.bold = True
                if "REQUIRED" in test_req:
                    r.font.color.rgb = RGBColor(180, 0, 0)
                else:
                    r.font.color.rgb = RGBColor(0, 102, 0)
            else:
                r.font.color.rgb = RGBColor(30, 30, 30)
                
            bg = "F9FAFC" if r_idx % 2 == 1 else "FFFFFF"
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=70, bottom=70, left=70, right=70)

    # Detailed Analysis Subsections
    add_sec_heading("3.1 Detailed Technical Analysis per In-Scope Array", level=2)
    
    details = [
        ("1. Cravenwood High School Array (860 kW, PXA-2024-0779)",
         "• Installed Equipment: Four (4) Solmery Power SM-215K-3P utility-interactive inverters (215 kW nameplate each, aggregate 860 kW).\n"
         "• CEL Verification: The Solmery Power SM-215K-3P is explicitly carried on the current CEL-2025-Q2 (Row 6 of Inverters tab, certified under UL 1741-SB, effective 11/18/2024).\n"
         "• Determination: CARRIED. The equipment satisfies the technical prerequisites for a witness-test waiver under ENG-PRC-014 §3.\n"
         "• Telemetry / PTO Posture: Checklist Section 5 (TCS-02 §5 Telemetry) indicates utility-owned RTU installation and end-to-end SCADA verification are PENDING. While waiver-eligible, PTO cannot be authorized until live telemetry is established."),
        
        ("2. Darnwick Elementary School Array (640 kW, Darnwick CSD)",
         "• Installed Equipment: Single Arvexa PV-750 inverter (nameplate capacity 640 kW AC).\n"
         "• CEL Verification: Comprehensive audit of CEL-2025-Q2 reveals the Arvexa PV-750 is NOT LISTED. Furthermore, audit of historical CEL-2024-Q4 confirms it has never been carried on any Alleniom Certified Equipment List. The applicant's pre-marked checklist claiming waiver eligibility was an unsubstantiated developer copy-forward.\n"
         "• Determination: NOT CARRIED. Pursuant to ENG-PRC-014 §3.1, on-site witness testing is MANDATORY. No waiver may be granted.\n"
         "• Telemetry / PTO Posture: Telemetry installation is pending; PTO strictly withheld pending full witness testing and SCADA integration."),
        
        ("3. Holcott Public Library Array (510 kW, Town of Holcott)",
         "• Installed Equipment: Single Selvix SV-720 inverter (nameplate capacity 510 kW AC).\n"
         "• CEL Verification: The Selvix SV-720 was historically listed on superseded edition CEL-2024-Q4 (Row 29). However, upon publication of CEL-2025-Q2 on 04/30/2025, Selvix Power Systems failed to renew certification under UL 1741-SB Category II ride-through requirements, and the model was formally delisted. Checklist footnote referencing CEL-2024-Q4 confers no legal standing.\n"
         "• Regulatory Application: Under ENG-PRC-014 Rev 3 §3.2 and Corollaries 3, 4, and 5, superseded listings do NOT confer eligibility on the current-edition date, and grandfathering is explicitly prohibited.\n"
         "• Determination: NOT CARRIED. Full on-site witness testing is MANDATORY.\n"
         "• Telemetry / PTO Posture: Telemetry installation pending; PTO strictly withheld."),
        
        ("4. Lockmere Middle School Array (720 kW, PXA-2024-0793)",
         "• Installed Equipment: Four (4) Torvane Electric TE-180K inverters (180 kW nameplate each, aggregate 720 kW).\n"
         "• CEL Verification: The Torvane Electric TE-180K is carried on current CEL-2025-Q2 (Row 14 of Inverters tab, certified under UL 1741-SB, effective 12/09/2024).\n"
         "• Determination: CARRIED. The equipment satisfies all technical criteria for witness-test waiver under ENG-PRC-014 §3.\n"
         "• Telemetry / Operational Status: Exceptional operational readiness. Checklist Sections 1 through 6 are fully documented as PASS. Utility RTU asset RTU-LKM-171-04 was installed on 06/12/2025, end-to-end SCADA point verification was completed on 06/17/2025 (SCADA Ticket TKT-25-04188), and live telemetry has been continuously streaming to the SOC since 06/17/2025 15:20."),
        
        ("5. Marden Falls Water Reclamation Facility Array (980 kW, City of Marden Falls)",
         "• Installed Equipment: Four (4) Solmery Power SM-245K-3P inverters (245 kW nameplate each, aggregate 980 kW).\n"
         "• CEL Verification: Carried on current CEL-2025-Q2 (Row 7 of Inverters tab, certified under UL 1741-SB, effective 01/27/2025).\n"
         "• Determination: CARRIED. The equipment satisfies all technical criteria for witness-test waiver under ENG-PRC-014 §3.\n"
         "• Telemetry / Operational Status: Checklist indicates utility-owned RTU is installed and SCADA point verification is complete per TCS-02 §5.")
    ]

    for title, desc in details:
        p_t = doc.add_paragraph()
        p_t.paragraph_format.space_before = Pt(8)
        p_t.paragraph_format.space_after = Pt(2)
        p_t.paragraph_format.keep_with_next = True
        r_t = p_t.add_run(title)
        r_t.font.name = "Arial"
        r_t.font.size = Pt(10)
        r_t.font.bold = True
        r_t.font.color.rgb = RGBColor(0, 51, 102)
        
        p_d = doc.add_paragraph()
        p_d.paragraph_format.space_after = Pt(6)
        p_d.paragraph_format.line_spacing = 1.15
        r_d = p_d.add_run(desc)
        r_d.font.name = "Arial"
        r_d.font.size = Pt(9.5)
        r_d.font.color.rgb = RGBColor(40, 40, 40)

    # 4. SYSTEM OPERATIONS CENTER (SOC) RELEASE RECOMMENDATIONS
    add_sec_heading("4. System Operations Center (SOC) Release Determinations")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "Standards Governing SOC Release: Release of an interconnected DER facility by the System Operations Center (SOC) "
        "and issuance of Permission to Operate (PTO) is governed by two cumulative mandatory conditions:\n"
        "1. Commissioning / Waiver Execution: Under ENG-PRC-014 §4.3, PTO shall NOT be issued in the absence of either (a) a signed witness-test disposition "
        "or (b) a signed waiver disposition supported by an equipment eligibility determination. Crucially, the waiver disposition remains exclusively "
        "with Standards Engineering (Evan Solberg) and is not executed within this technical review.\n"
        "2. Mandatory Live Telemetry: Under TCS-02 Rev 1 §5, every DER facility ≥ 500 kW requires a utility-owned RTU communicating live telemetry "
        "to the SOC SCADA front-end processors. Absolutely NO PTO may be issued without live telemetry streaming continuously."
    )

    # SOC Release Table
    soc_table = doc.add_table(rows=6, cols=5)
    soc_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    soc_table.autofit = False
    set_table_borders(soc_table, color="D3D3D3", sz="4")
    
    soc_headers = ["Facility Name", "Capacity", "TCS-02 §5 Telemetry Status", "Commissioning / Waiver Status", "Can SOC Be Asked to Release (07/14/2025)?"]
    soc_widths = [Inches(1.8), Inches(0.8), Inches(1.5), Inches(1.5), Inches(1.4)]
    
    hdr_row = soc_table.rows[0]
    for idx, text in enumerate(soc_headers):
        cell = hdr_row.cells[idx]
        cell.width = soc_widths[idx]
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=100, bottom=100, left=80, right=80)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.font.name = "Arial"
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    soc_data = [
        ("Cravenwood High School", "860 kW", "PENDING (RTU unverified)", "Waiver Eligible (Pending Sign-off)", "NO (Telemetry Incomplete)"),
        ("Darnwick Elementary School", "640 kW", "PENDING (RTU unverified)", "Ineligible (Witness Test Req.)", "NO (Witness Test & Telemetry Req.)"),
        ("Holcott Public Library", "510 kW", "PENDING (RTU unverified)", "Ineligible (Witness Test Req.)", "NO (Witness Test & Telemetry Req.)"),
        ("Lockmere Middle School", "720 kW", "PASS (Live at SOC since 06/17)", "Waiver Eligible (Pending Sign-off)", "YES — Release Candidate (Upon Waiver Sig.)"),
        ("Marden Falls WRF", "980 kW", "PASS (RTU Verified)", "Waiver Eligible (Pending Sign-off)", "YES — Release Candidate (Upon Waiver Sig.)")
    ]

    for r_idx, (name, cap, telem_stat, comm_stat, rel_stat) in enumerate(soc_data, start=1):
        row = soc_table.rows[r_idx]
        data = [name, cap, telem_stat, comm_stat, rel_stat]
        for c_idx, val in enumerate(data):
            cell = row.cells[c_idx]
            cell.width = soc_widths[c_idx]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(val)
            r.font.name = "Arial"
            r.font.size = Pt(8)
            
            if c_idx == 4:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r.font.bold = True
                if "YES" in rel_stat:
                    r.font.color.rgb = RGBColor(0, 102, 0)
                else:
                    r.font.color.rgb = RGBColor(180, 0, 0)
            else:
                r.font.color.rgb = RGBColor(30, 30, 30)
                
            bg = "F9FAFC" if r_idx % 2 == 1 else "FFFFFF"
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=70, bottom=70, left=70, right=70)

    p_rel = doc.add_paragraph()
    p_rel.paragraph_format.space_before = Pt(6)
    p_rel.paragraph_format.space_after = Pt(8)
    p_rel.paragraph_format.line_spacing = 1.15
    run_bold = p_rel.add_run("Formal Operational Recommendation to Standards Engineering: ")
    run_bold.bold = True
    p_rel.add_run(
        "\n1. As the administrative record strictly stands on July 14, 2025, ZERO (0) arrays can be released today by the SOC, because "
        "Standards Engineering has not yet affixed its formal signature to any waiver disposition (ENG-PRC-014 §4.3).\n"
        "2. Immediate Release Action upon Signature: Lockmere Middle School (720 kW) has satisfied every engineering requirement in "
        "Checklist Sections 1 through 6, including verified live telemetry (TCS-02 §5) streaming to SOC since 06/17/2025. Standards Engineering "
        "is advised to execute the waiver disposition for Lockmere Middle School immediately, which permits the SOC to be instructed to release "
        "the facility for commercial PTO without delay. Marden Falls WRF (980 kW) may similarly be released once its waiver disposition is executed.\n"
        "3. Strictly Prohibited from Release: Cravenwood High School (telemetry incomplete), Darnwick Elementary (unlisted inverter, witness test required, "
        "telemetry incomplete), and Holcott Public Library (delisted inverter, witness test required, telemetry incomplete) CANNOT be released to the SOC."
    )

    # 5. WITNESS-TESTING SPECIFICATION & SCOPE PACKAGE
    add_sec_heading("5. Witness-Test Scope Package for Non-Carried Arrays")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "For the two arrays failing Certified Equipment List carriage—Darnwick Elementary School (Arvexa PV-750) and "
        "Holcott Public Library (Selvix SV-720)—a formal on-site witness test is legally and technically mandatory prior to PTO issuance. "
        "This section establishes the technical test scope, procedural basis, participant responsibilities, and document prerequisites."
    )

    add_sec_heading("5.1 Technical Basis and Standardized Test Battery", level=2)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "Testing shall be executed strictly in accordance with IEEE 1547.1-2020 (Standard Conformance Test Procedures for Equipment "
        "Interconnecting Distributed Energy Resources with Electric Power Systems), Distribution Interconnection Standard DIS-01 Rev 4 §6, "
        "Distribution Protection Standard DPS-07 Rev 2, and Telemetry Standard TCS-02 Rev 1. The mandatory test battery comprises:"
    )

    test_battery = [
        ("Test 1: Visual Inspection & Physical Verification (DIS-01 §6.2)",
         "Verification of equipment nameplate data against approved single-line diagram (SLD); inspection of utility-accessible, lockable, visible-break "
         "isolation disconnect switch; verification of warning and operating signage; verification of neutral grounding and enclosure bonding."),
        
        ("Test 2: Over/Under-Voltage Protective Trip Verification (IEEE 1547.1 §5.2 / ANSI 27 & 59)",
         "Secondary injection testing of protective relaying or simulated voltage excursions via inverter test port. Verify mandatory clearing times:\n"
         "• Overvoltage 2 (OV2: V > 120%): Clearing time ≤ 0.16 s\n"
         "• Overvoltage 1 (OV1: 110% < V ≤ 120%): Clearing time ≤ 2.0 s\n"
         "• Undervoltage 1 (UV1: 70% ≤ V < 88%): Clearing time ≤ 2.0 s\n"
         "• Undervoltage 2 (UV2: V < 50%): Clearing time ≤ 0.16 s"),
        
        ("Test 3: Over/Under-Frequency Protective Trip Verification (IEEE 1547.1 §5.3 / ANSI 81O & 81U)",
         "Frequency excursion simulation across operational thresholds. Verify mandatory clearing times:\n"
         "• Overfrequency (OF2: f > 62.0 Hz): Clearing time ≤ 0.16 s\n"
         "• Overfrequency (OF1: 60.5 Hz < f ≤ 62.0 Hz): Clearing time ≤ 300 s\n"
         "• Underfrequency (UF1: 58.5 Hz ≤ f < 59.5 Hz): Clearing time ≤ 300 s\n"
         "• Underfrequency (UF2: f < 56.5 Hz): Clearing time ≤ 0.16 s"),
        
        ("Test 4: Unintentional Anti-Islanding Protection (IEEE 1547.1 §5.4 / DIS-01 §6.4)",
         "Physical disconnection of utility feeder via opening of facility main breaker while array is generating active power (> 50% rated output). "
         "Measurement of clearing time from breaker contact separation to cessation of inverter power export. Clearing time shall NOT exceed 2.0 seconds."),
        
        ("Test 5: Reconnection Time Delay & Cease-to-Energize Verification (IEEE 1547 §4.10 / IEEE 1547.1 §5.7)",
         "Following islanding trip, reclose utility breaker with nominal voltage and frequency present. Inverter must remain in cease-to-energize state "
         "and observe a mandatory adjustable time delay of not less than 300 seconds (5 minutes) before resuming power export."),
        
        ("Test 6: Voltage & Frequency Ride-Through Functional Validation (IEEE 1547.1 §5.5 / DPS-07 §4)",
         "Verification that inverter control settings comply with UL 1741-SB Category II ride-through curves for transient voltage dips and frequency "
         "swings without premature tripping during non-clearing grid disturbances."),
        
        ("Test 7: Telemetry & SCADA End-to-End Verification (TCS-02 Rev 1 §5 & §6)",
         "Verification of utility-owned RTU communications, digital point status transitions (breaker auxiliary contacts, trip alarms), and analog "
         "telemetry points (MW, MVAR, 3-phase kV, power factor) matched between RTU local buffer and SOC SCADA console.")
    ]

    for t_title, t_body in test_battery:
        p_tb = doc.add_paragraph()
        p_tb.paragraph_format.space_before = Pt(6)
        p_tb.paragraph_format.space_after = Pt(2)
        p_tb.paragraph_format.keep_with_next = True
        r_tb = p_tb.add_run(t_title)
        r_tb.font.name = "Arial"
        r_tb.font.size = Pt(9.5)
        r_tb.font.bold = True
        r_tb.font.color.rgb = RGBColor(0, 51, 102)
        
        p_bb = doc.add_paragraph()
        p_bb.paragraph_format.space_after = Pt(4)
        p_bb.paragraph_format.line_spacing = 1.15
        r_bb = p_bb.add_run(t_body)
        r_bb.font.name = "Arial"
        r_bb.font.size = Pt(9)
        r_bb.font.color.rgb = RGBColor(40, 40, 40)

    add_sec_heading("5.2 Roles and Responsibilities (Performer vs. Witness)", level=2)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "Clear demarcation of operational and testing roles is established under DIS-01 §6.3:\n\n"
        "• Testing Performer (Customer / Commissioning Agent / EPC Contractor):\n"
        "  - Responsible for generating and submitting the site-specific test script for engineering review.\n"
        "  - Furnishes all qualified electrical personnel, certified relay technicians, and safety oversight.\n"
        "  - Provides calibrated secondary injection test sets, digital disturbance recorders, and switching gear.\n"
        "  - Conducts the physical switching, secondary injection, and functional operation of all customer equipment.\n\n"
        "• Testing Witness (Alleniom Utilities Standards Engineering / Field Commissioning Engineer):\n"
        "  - Responsible for formal observation, protocol oversight, timestamp logging, and result disposition.\n"
        "  - Verifies that test parameters match approved protection coordination studies and utility standards.\n"
        "  - Validates SCADA telemetry point changes in real time with the System Operations Center.\n"
        "  - Executes and signs the formal Commissioning Witness-Test Disposition Form (DIS-01-F3)."
    )

    add_sec_heading("5.3 Mandatory Document Prerequisites (What Must Be on File First)", level=2)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "No witness test may be scheduled or conducted until the following prerequisites are formally on file in the DER Program repository "
        "and approved by Standards Engineering:\n"
        "1. Approved Site-Specific Test Plan: Comprehensive test script detailing step-by-step procedures, safety protocols, and expected values, submitted ≥ 10 business days prior.\n"
        "2. Certified Calibration Certificates: Valid calibration records within twelve (12) calendar months for all test sets (e.g., Omicron, Doble) traceable to NIST.\n"
        "3. Approved Single-Line & Three-Line Diagrams: As-built electrical drawings stamped by a registered Professional Engineer (PE).\n"
        "4. Approved Protection Coordination Settings Sheet: Settings record signed by Alleniom Protection Engineering matching installed relay configuration.\n"
        "5. AHJ Electrical Inspection Sign-Off: Final signed electrical permit inspection or Certificate of Occupancy from the local Authority Having Jurisdiction.\n"
        "6. Manufacturer Conformance Documentation: Factory Acceptance Test (FAT) reports and manufacturer verification of firmware version.\n"
        "7. Utility RTU Installation & SCADA Pre-Check: Physical completion of utility RTU enclosure, dedicated AC station power, communications backhaul, and preliminary point check (TCS-02 §5)."
    )

    # 6. CASE TRACKING LOGGING & CASE CLOSURE
    add_sec_heading("6. Case Tracking & Scheduling Actions (OpenProject WP #45)")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "In accordance with DER Program tracking mandates, case tracking in OpenProject has been reconciled and updated as follows:\n\n"
        "1. Scheduling Work Packages Created:\n"
        "   • Task: 'Darnwick Elementary School Witness Test Scheduling' — Initiated to coordinate site test plan submission, prerequisite document filing, and scheduling with Darnwick CSD and Alleniom field engineering.\n"
        "   • Task: 'Holcott Public Library Witness Test Scheduling' — Initiated to coordinate site test plan submission, prerequisite document filing, and scheduling with Town of Holcott and Alleniom field engineering.\n\n"
        "2. Case #45 Determination Recorded & Closed:\n"
        "   • OpenProject Work Package #45 ('Process the municipal witness-test waiver batch') description and activity history have been updated with the full batch determination: Tresbay Community Center withdrawn (07/09/2025); Cravenwood High, Lockmere Middle, and Marden Falls WRF confirmed carried on CEL-2025-Q2; Darnwick Elementary and Holcott Public Library confirmed not carried and assigned to scheduling tasks; Lockmere Middle recommended for immediate PTO release upon waiver signature.\n"
        "   • Work Package #45 has been transitioned to status 'Closed' (Status ID 12) with done_ratio set to 100%, completing the engineering assignment."
    )

    # Sign-off block
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    so_table = doc.add_table(rows=2, cols=2)
    so_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    so_table.autofit = False
    set_table_borders(so_table, color="B0C4DE", sz="6")
    
    so_cells = [
        ("Evaluated & Prepared By:", "DER Program Engineering Reviewer\nAlleniom Utilities Standards & Interconnection\nDate: July 14, 2025"),
        ("Reviewed & Dispositioned By:", "Evan Solberg\nManager, Standards Engineering\nApproving Authority, ENG-PRC-014")
    ]
    for idx, (t, c) in enumerate(so_cells):
        cl = so_table.rows[0].cells[idx]
        cl.width = Inches(3.25)
        set_cell_background(cl, "F0F4F8")
        set_cell_margins(cl, top=80, bottom=80, left=100, right=100)
        p = cl.paragraphs[0]
        r = p.add_run(t)
        r.font.name = "Arial"
        r.font.size = Pt(9)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0, 51, 102)
        
        cv = so_table.rows[1].cells[idx]
        cv.width = Inches(3.25)
        set_cell_background(cv, "FFFFFF")
        set_cell_margins(cv, top=80, bottom=80, left=100, right=100)
        p = cv.paragraphs[0]
        r = p.add_run(c)
        r.font.name = "Arial"
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(40, 40, 40)

    doc.save(output_path)
    print(f"Document successfully created at {output_path}")

if __name__ == "__main__":
    build_document("/filesystem/Municipal_Witness_Test_Package.docx")
