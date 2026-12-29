import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def create_letter():
    doc = docx.Document()
    
    # Page setup - 1 inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
    # Styles & Fonts
    # Normal Style
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x33, 0x33, 0x33) # Charcoal
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(4)

    # Palette
    NAVY = RGBColor(0x1B, 0x36, 0x5D)
    SLATE = RGBColor(0x4A, 0x55, 0x68)
    BLACK = RGBColor(0x11, 0x18, 0x27)
    RED = RGBColor(0x99, 0x1B, 0x1B)
    GREEN = RGBColor(0x16, 0x65, 0x34)
    HEX_NAVY = "1B365D"
    HEX_LIGHT_BLUE = "F0F4F8"
    HEX_BORDER = "CBD5E1"
    HEX_HIGHLIGHT = "FEF3C7"

    # Header / Letterhead
    header_p1 = doc.add_paragraph()
    header_p1.paragraph_format.space_after = Pt(1)
    run_org = header_p1.add_run("ALLENIOM UTILITIES")
    run_org.font.name = 'Calibri'
    run_org.font.size = Pt(15)
    run_org.font.bold = True
    run_org.font.color.rgb = NAVY

    run_sub = header_p1.add_run("  |  DISTRIBUTION OPERATIONS & DER PROGRAM OFFICE")
    run_sub.font.name = 'Calibri'
    run_sub.font.size = Pt(10)
    run_sub.font.bold = True
    run_sub.font.color.rgb = SLATE

    header_p2 = doc.add_paragraph()
    header_p2.paragraph_format.space_after = Pt(14)
    run_addr = header_p2.add_run("4200 Veldmere Boulevard, Halston, Alleron 01HA  •  Main: (612) 555-0100  •  der.program@alleniom.com  •  alleniom.com")
    run_addr.font.name = 'Calibri'
    run_addr.font.size = Pt(8.5)
    run_addr.font.color.rgb = SLATE

    # Thin decorative divider line
    div_p = doc.add_paragraph()
    div_p.paragraph_format.space_after = Pt(12)
    pPr = div_p._p.get_or_add_pPr()
    pbdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="1" w:color="{HEX_NAVY}"/></w:pBdr>')
    pPr.append(pbdr)

    # Date
    p_date = doc.add_paragraph()
    p_date.paragraph_format.space_after = Pt(12)
    r_date = p_date.add_run("July 14, 2025")
    r_date.font.bold = True
    r_date.font.size = Pt(10.5)

    # Addressee Block
    p_addr = doc.add_paragraph()
    p_addr.paragraph_format.space_after = Pt(12)
    p_addr.add_run("Imogen Strathe, Project Manager\n").bold = True
    p_addr.add_run("Halbray Community Solar LP\n")
    p_addr.add_run("6120 Halbray Road\n")
    p_addr.add_run("Kelloway Township, Alleron 07KT\n")
    p_addr.add_run("Project Office: (612) 555-0784")

    # Subject Line Block
    p_subj = doc.add_paragraph()
    p_subj.paragraph_format.space_before = Pt(6)
    p_subj.paragraph_format.space_after = Pt(12)
    r_subj_label = p_subj.add_run("SUBJECT: ")
    r_subj_label.bold = True
    r_subj_label.font.color.rgb = NAVY
    r_subj_text = p_subj.add_run("PRE-PTO BACKFEED ENERGIZATION REQUEST — CONDITIONAL CONFIRMATION & PREREQUISITE CLEARANCE\nFacility: Halbray Field Solar Site 3 (Application No. PXA-2024-0002)  |  Feeder: ALN-159 (13.2 kV)")
    r_subj_text.bold = True

    # Salutation
    p_sal = doc.add_paragraph()
    p_sal.paragraph_format.space_after = Pt(8)
    p_sal.add_run("Dear Ms. Strathe:")

    # 1. Plain Statement and Determination
    p_det = doc.add_paragraph()
    p_det.paragraph_format.space_after = Pt(8)
    r_det = p_det.add_run("In response to your letter dated July 9, 2025, requesting that Alleniom Utilities energize the customer-side step-up transformer (T-1) and 800 V ac collection system at Halbray Field Solar Site 3 from distribution feeder ALN-159 on ")
    r_det = p_det.add_run("July 29, 2025")
    r_det.bold = True
    p_det.add_run(" for pre-PTO backfeed, we are writing to state our formal determination plainly:")

    # Callout Box: The Determination
    box_table = doc.add_table(rows=1, cols=1)
    box_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    box_table.autofit = False
    box_table.columns[0].width = Inches(6.5)
    cell = box_table.cell(0, 0)
    set_cell_background(cell, HEX_LIGHT_BLUE)
    set_cell_margins(cell, top=140, bottom=140, left=200, right=200)
    
    # Border for table
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:top w:val="single" w:sz="6" w:color="{HEX_NAVY}"/><w:left w:val="single" w:sz="24" w:color="{HEX_NAVY}"/><w:bottom w:val="single" w:sz="6" w:color="{HEX_NAVY}"/><w:right w:val="single" w:sz="6" w:color="{HEX_NAVY}"/></w:tcBorders>')
    tcPr.append(tcBorders)

    cp = cell.paragraphs[0]
    cp.paragraph_format.space_after = Pt(4)
    r_callout_title = cp.add_run("DETERMINATION: CONDITIONAL CONFIRMATION FOR JULY 29, 2025 ENERGIZATION")
    r_callout_title.bold = True
    r_callout_title.font.size = Pt(11)
    r_callout_title.font.color.rgb = NAVY

    cp2 = cell.add_paragraph()
    cp2.paragraph_format.space_after = Pt(0)
    cp2.paragraph_format.line_spacing = 1.15
    cp2.add_run("Alleniom Utilities ").font.color.rgb = BLACK
    cp2.add_run("CAN energize").bold = True
    cp2.add_run(" Halbray Field Solar Site 3 on ")
    cp2.add_run("July 29, 2025").bold = True
    cp2.add_run(" for the requested pre-PTO backfeed, ")
    cp2.add_run("PROVIDED THAT").bold = True
    cp2.add_run(" the Kelloway Township final electrical approval is delivered to the DER Program Office prior to the scheduled switching operation, and the site generation remains physically locked out and isolated in compliance with interconnection rules. ")
    cp2.add_run("As of our review on July 14, 2025, unconditional energization cannot take place today because final Authority Having Jurisdiction (AHJ) electrical inspection sign-off has not yet occurred; however, because your final inspection is booked for July 24, 2025, there is sufficient time to satisfy this prerequisite before July 29, 2025.")

    p_spacer = doc.add_paragraph()
    p_spacer.paragraph_format.space_after = Pt(6)

    # 2. Engineering Basis and Prerequisite Requirements
    h1 = doc.add_paragraph()
    h1.paragraph_format.space_before = Pt(8)
    h1.paragraph_format.space_after = Pt(4)
    r_h1 = h1.add_run("1. Technical Basis and What Stands on the Record")
    r_h1.bold = True
    r_h1.font.size = Pt(12)
    r_h1.font.color.rgb = NAVY

    p_basis = doc.add_paragraph()
    p_basis.paragraph_format.space_after = Pt(6)
    p_basis.add_run("As a licensed Professional Engineer reviewing the facility records as they stand on July 14, 2025, the requested backfeed energization touches the physical boundary between utility distribution assets and customer premises wiring. Under the executed Interconnection Service Agreement (ISA-Halbray-Field-Site-3), Alleniom Utilities may energize customer facilities from feeder ALN-159 for construction and pre-commissioning power prior to Permission to Operate (PTO), provided all safety, code, and contractual conditions are met. On the record, the following item stands between the current status and backfeed energization:")

    # Prerequisite details
    p_req1 = doc.add_paragraph()
    p_req1.paragraph_format.left_indent = Inches(0.25)
    p_req1.paragraph_format.space_after = Pt(4)
    r_req1_title = p_req1.add_run("A. Kelloway Township Electrical Permit EP-25-0418 Final Approval\n")
    r_req1_title.bold = True
    r_req1_title.font.color.rgb = BLACK
    p_req1.add_run("• What It Rests On: ").bold = True
    p_req1.add_run("Kelloway Township Building Department issued Electrical Permit EP-25-0418 on 05/12/2025 to Tamsworth Electrical Constructors Inc. (Alleron Electrical Contractor Lic. #EC-11847) covering the full scope of work: the 2.3 MW ac ground-mounted PV array, four inverter skids, the 800 V ac collection system, the 2,500 kVA pad-mounted step-up transformer (T-1), and its 13.2 kV interconnection switchgear. The permit governs installations under NFPA 70 (National Electrical Code, 2023 edition, adopted by Township Ordinance 2024-03). The permit contains an explicit statutory condition:\n")
    p_req1_quote = doc.add_paragraph()
    p_req1_quote.paragraph_format.left_indent = Inches(0.5)
    p_req1_quote.paragraph_format.space_after = Pt(4)
    r_quote = p_req1_quote.add_run('“No permitted work shall be energized before final approval.”')
    r_quote.bold = True
    r_quote.font.italic = True
    r_quote.font.color.rgb = RED

    p_req1_action = doc.add_paragraph()
    p_req1_action.paragraph_format.left_indent = Inches(0.25)
    p_req1_action.paragraph_format.space_after = Pt(6)
    p_req1_action.add_run("• Current Status: ").bold = True
    p_req1_action.add_run("Construction completed on 07/03/2025. Final inspection is booked for ")
    p_req1_action.add_run("July 24, 2025").bold = True
    p_req1_action.add_run(", with Electrical Inspector Graham Telford.\n")
    p_req1_action.add_run("• Action Required Before 07/29/2025: ").bold = True
    p_req1_action.add_run("The permit holder must successfully pass the inspection on 07/24/2025, obtain written Certificate of Final Electrical Approval from the Kelloway Township Building Department, and deliver a formal copy to the Alleniom DER Program Office (Commissioning) no later than close of business on ")
    p_req1_action.add_run("July 28, 2025").bold = True
    p_req1_action.add_run(".\n")
    p_req1_action.add_run("• Responsibility: ").bold = True
    p_req1_action.add_run("Tamsworth Electrical Constructors Inc. (EC-11847) and Halbray Community Solar LP.")

    # Prerequisite 2: Operational Lockout
    p_req2 = doc.add_paragraph()
    p_req2.paragraph_format.left_indent = Inches(0.25)
    p_req2.paragraph_format.space_after = Pt(4)
    r_req2_title = p_req2.add_run("B. Generation Lockout and Non-Parallel Isolation Verification\n")
    r_req2_title.bold = True
    r_req2_title.font.color.rgb = BLACK
    p_req2.add_run("• What It Rests On: ").bold = True
    p_req2.add_run("Executed Interconnection Service Agreement (ISA-Halbray-Field-Site-3), Pre-PTO Backfeed Term; Alleniom Distribution Protection Standard DPS-07 §4.1; and IEEE 1547-2018. Under the ISA, backfeed energization is restricted strictly to auxiliary power for contractor pre-start testing; generation facilities must remain completely disabled and isolated from parallel operation. Parallel operation prior to formal PTO is strictly prohibited under APUC Tariff Vol. III §12.6.\n")
    p_req2.add_run("• Current Status: ").bold = True
    p_req2.add_run("Contractor schedules E-201 and E-301 indicate disconnects and breakers are installed. As-built verification of open/locked status is required at the time of switching.\n")
    p_req2.add_run("• Action Required Before 07/29/2025: ").bold = True
    p_req2.add_run("Tamsworth Electrical Constructors must ensure that all PV system disconnects (fused switches AD-1 through AD-4 at each skid) and/or inverter circuit breakers within combiner panels ACP-1 through ACP-4 are open and tagged/locked out (LOTO). Feeder breakers C-1 through C-4 at switchboard CSB-1 must remain open until pre-start checks commence. Only T-1, CSB-1 main, and auxiliary panel AUX-1 (supplying single-axis tracker controllers TC-1 to TC-8) shall be energized. Written confirmation of LOTO readiness must be provided at the pre-switching tailboard.\n")
    p_req2.add_run("• Responsibility: ").bold = True
    p_req2.add_run("Tamsworth Electrical Constructors Inc. and Halbray Community Solar LP.")

    # Prerequisite 3: Switching Coordination
    p_req3 = doc.add_paragraph()
    p_req3.paragraph_format.left_indent = Inches(0.25)
    p_req3.paragraph_format.space_after = Pt(6)
    r_req3_title = p_req3.add_run("C. Utility Switching Order and Field Execution\n")
    r_req3_title.bold = True
    r_req3_title.font.color.rgb = BLACK
    p_req3.add_run("• What It Rests On: ").bold = True
    p_req3.add_run("ISA Pre-PTO Backfeed Term: “Distribution Operations performs the switching for a backfeed under its own switching order.”\n")
    p_req3.add_run("• Current Status: ").bold = True
    p_req3.add_run("Distribution Operations has entered the backfeed request into the switching schedule for feeder ALN-159 for 07/29/2025, pending release of the township electrical permit approval.\n")
    p_req3.add_run("• Action Required on 07/29/2025: ").bold = True
    p_req3.add_run("Halbray’s electrical contractor must provide authorized, licensed electrical personnel on site at 6120 Halbray Road at the scheduled switching time (tentatively 09:00 EDT) to participate in the tailboard conference with the Alleniom switching crew, provide access to pad-mounted primary switch PSW-1 and transformer T-1, confirm phase rotation and secondary voltage (800Y/462 V) at CSB-1 upon energization, and verify ground integrity.\n")
    p_req3.add_run("• Responsibility: ").bold = True
    p_req3.add_run("Alleniom Distribution Operations (switching execution) and Tamsworth Electrical Constructors Inc. (site acceptance).")

    # 3. Status of Items Under Separate Review
    h2 = doc.add_paragraph()
    h2.paragraph_format.space_before = Pt(8)
    h2.paragraph_format.space_after = Pt(4)
    r_h2 = h2.add_run("2. Status of Items Under Separate Review")
    r_h2.bold = True
    r_h2.font.size = Pt(12)
    r_h2.font.color.rgb = NAVY

    p_sep_intro = doc.add_paragraph()
    p_sep_intro.paragraph_format.space_after = Pt(6)
    p_sep_intro.add_run("To ensure complete transparency regarding the project's regulatory and engineering standing across all utility departments, we have confirmed the status of key program elements administered under separate review outside these commissioning records. None of these items obstruct the July 29, 2025 backfeed:")

    # Table of Separate Review Items
    table_sep = doc.add_table(rows=6, cols=3)
    table_sep.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_sep.autofit = False
    
    col_widths_sep = [Inches(1.8), Inches(1.8), Inches(2.9)]
    for r in table_sep.rows:
        for idx, w in enumerate(col_widths_sep):
            r.cells[idx].width = w

    headers_sep = ["Interconnection Element", "Reviewing Group & Authority", "Current Status & Finding"]
    for idx, text in enumerate(headers_sep):
        c = table_sep.cell(0, idx)
        set_cell_background(c, HEX_NAVY)
        set_cell_margins(c, top=80, bottom=80, left=100, right=100)
        p = c.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    data_sep = [
        ("Utility RTU & POI Recloser Facilities", 
         "SCADA/EMS Engineering (M. Deele) &\nDistribution Protection Engineering",
         "ACCEPTED. Utility RTU point-to-point end-to-end test accepted 07/02/2025 per TCS-02 §3.6. POI recloser site acceptance testing (items 1–7) complete and accepted in writing 07/07/2025 per DPS-07 §6.2."),
        ("POI Recloser Settings & Protection Coordination Study", 
         "Distribution Protection Engineering\n(N. Achterberg, P.E.)",
         "ISSUED & ACCEPTED. Settings sheet and coordination study formally issued 06/16/2025 per DPS-07 §5.1. Records maintained by Protection Engineering; settings active in recloser control."),
        ("Backfeed Switching Procedure", 
         "Distribution Operations\n(D. Whitcomb, VP)",
         "IN PROGRESS. Switching scheduled under dedicated utility switching order for 07/29/2025. Crew assignment pending transmission of AHJ final permit release."),
        ("Interconnection Queue Standing", 
         "Interconnection Studies\n(Meera Vellanki, Manager)",
         "ACTIVE & IN GOOD STANDING. Project holds queue position PXA-2024-0002. Executed ISA (11/18/2024) in full effect. Not subject to non-payment holds or withdrawal notices."),
        ("System Impact Study (SIS) & Conditions", 
         "Interconnection Studies &\nDER Planning Group (I. Grantham)",
         "SATISFIED. Feeder ALN-159 study conditions incorporated into executed ISA and protective device design. No outstanding SIS pre-backfeed mitigation required.")
    ]

    for row_idx, data_row in enumerate(data_sep, start=1):
        bg = HEX_LIGHT_BLUE if row_idx % 2 == 1 else "FFFFFF"
        for col_idx, cell_value in enumerate(data_row):
            c = table_sep.cell(row_idx, col_idx)
            set_cell_background(c, bg)
            set_cell_margins(c, top=60, bottom=60, left=100, right=100)
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.1
            r = p.add_run(cell_value)
            r.font.size = Pt(9)
            if col_idx == 0:
                r.bold = True

    # Thin border for table
    for row in table_sep.rows:
        for cell in row.cells:
            tcPr = cell._tc.get_or_add_tcPr()
            tcBorders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:top w:val="single" w:sz="4" w:color="{HEX_BORDER}"/><w:left w:val="single" w:sz="4" w:color="{HEX_BORDER}"/><w:bottom w:val="single" w:sz="4" w:color="{HEX_BORDER}"/><w:right w:val="single" w:sz="4" w:color="{HEX_BORDER}"/></w:tcBorders>')
            tcPr.append(tcBorders)

    p_spacer2 = doc.add_paragraph()
    p_spacer2.paragraph_format.space_after = Pt(6)

    # 4. Engineering Verification and Construction Records Review
    h3 = doc.add_paragraph()
    h3.paragraph_format.space_before = Pt(8)
    h3.paragraph_format.space_after = Pt(4)
    r_h3 = h3.add_run("3. Facility Construction Records Verification")
    r_h3.bold = True
    r_h3.font.size = Pt(12)
    r_h3.font.color.rgb = NAVY

    p_eng = doc.add_paragraph()
    p_eng.paragraph_format.space_after = Pt(6)
    p_eng.add_run("In our engineering review of the electrical construction schedules submitted by Tamsworth Electrical Constructors Inc. (Drawings E-201 Rev B, E-202 Rev B, E-203 Rev B, and E-301 Rev B, dated 06/20/2025), Alleniom has verified that the equipment ratings, conductor ampacities, short-circuit withstand capabilities, and protective device configurations align with utility standards and the National Electrical Code (NEC 2023). A detailed verification summary is set forth below:")

    # Detailed Verification Table
    table_eng = doc.add_table(rows=8, cols=6)
    table_eng.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_eng.autofit = False

    col_widths_eng = [Inches(1.1), Inches(1.1), Inches(1.1), Inches(1.1), Inches(0.9), Inches(1.2)]
    for r in table_eng.rows:
        for idx, w in enumerate(col_widths_eng):
            r.cells[idx].width = w

    headers_eng = ["Subsystem / Item", "Governing Standard", "Design Demand", "Installed Capacity", "Margin / Ratio", "Engineering Finding"]
    for idx, text in enumerate(headers_eng):
        c = table_eng.cell(0, idx)
        set_cell_background(c, HEX_NAVY)
        set_cell_margins(c, top=80, bottom=80, left=80, right=80)
        p = c.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    data_eng = [
        ("Step-Up Transformer (T-1)", 
         "ISA §4.1 / IEEE C57.12", 
         "2,300 kW (1,804 A sec / 109 A pri)", 
         "2,500 kVA, 13.2 kV to 800Y/462 V, 5.75% Z", 
         "Demand / Cap = 92.0%", 
         "Adequate. Pad-mounted liquid filled, close-coupled to CSB-1."),
        ("Primary Switch & Fuses (PSW-1)", 
         "DPS-07 / NEC 450.3", 
         "109 A continuous", 
         "15 kV, 600 A load-break; 150E limiting fuses", 
         "109 A / 150 A = 72.7%", 
         "Adequate. Provides visible utility break and primary protection."),
        ("Collection Switchboard (CSB-1)", 
         "NEC 408 / DIS-01 §5", 
         "1,804 A full load; 31.4 kA avail. fault", 
         "2,500 A bus, 2,000 A main; 65 kA SCCR rated", 
         "Fault: 31.4 kA / 65 kA = 48.3%", 
         "Adequate. 65 kA SCCR exceeds available fault. Arc-flash labeled 07/02/2025."),
        ("Collection Feeders (C-1 to C-4)", 
         "NEC 310 / NEC 690.8", 
         "415 A continuous per skid (518.8 A @ 125%)", 
         "2 x (3x350 kcmil Cu RHW-2), 600 A breaker", 
         "Ampacity: 620 A / 518.8 A = 1.20", 
         "Adequate. Max length 275 m (C-4); max voltage drop 1.49% (<2% limit)."),
        ("Inverter Skids (SK-1 to SK-4)", 
         "DIS-01 §5 / CEL-2025-Q2", 
         "575 kW ac per skid (415 A @ 800 V)", 
         "2x NG-XT-225 + 1x NG-XT-125 (total 2.3 MW)", 
         "Nameplate = 2,300 kW exact", 
         "Verified. Inverters listed on CEL-2025-Q2. Breakers & USE-2 sized >125%."),
        ("PV Disconnects (AD-1 to AD-4)", 
         "NEC 690.13 / DIS-01 §5", 
         "415 A skid output", 
         "600 A, 1000 V ac fused switch, 65 kA int.", 
         "Rating / Demand = 144%", 
         "Adequate. Lockable visible break. MUST BE LOCKED OPEN during backfeed."),
        ("Grounding & Bonding (GND)", 
         "NEC 250 / DPS-07 §4.2", 
         "Resistance to earth < 5.0 ohms", 
         "4/0 Cu GEC to 2 AWG bare Cu ring; measured 3.1 Ω", 
         "Measured = 3.1 Ω (< 5.0 Ω)", 
         "Adequate. Neutral bonded at CSB-1 main; measured 06/2025.")
    ]

    for row_idx, data_row in enumerate(data_eng, start=1):
        bg = HEX_LIGHT_BLUE if row_idx % 2 == 1 else "FFFFFF"
        for col_idx, cell_value in enumerate(data_row):
            c = table_eng.cell(row_idx, col_idx)
            set_cell_background(c, bg)
            set_cell_margins(c, top=50, bottom=50, left=60, right=60)
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.05
            r = p.add_run(cell_value)
            r.font.size = Pt(8)
            if col_idx == 0:
                r.bold = True

    for row in table_eng.rows:
        for cell in row.cells:
            tcPr = cell._tc.get_or_add_tcPr()
            tcBorders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:top w:val="single" w:sz="4" w:color="{HEX_BORDER}"/><w:left w:val="single" w:sz="4" w:color="{HEX_BORDER}"/><w:bottom w:val="single" w:sz="4" w:color="{HEX_BORDER}"/><w:right w:val="single" w:sz="4" w:color="{HEX_BORDER}"/></w:tcBorders>')
            tcPr.append(tcBorders)

    p_spacer3 = doc.add_paragraph()
    p_spacer3.paragraph_format.space_after = Pt(6)

    # 5. Roadmap from Pre-PTO Backfeed to Permission to Operate (PTO)
    h4 = doc.add_paragraph()
    h4.paragraph_format.space_before = Pt(8)
    h4.paragraph_format.space_after = Pt(4)
    r_h4 = h4.add_run("4. Milestones from Backfeed to Permission to Operate (PTO)")
    r_h4.bold = True
    r_h4.font.size = Pt(12)
    r_h4.font.color.rgb = NAVY

    p_road = doc.add_paragraph()
    p_road.paragraph_format.space_after = Pt(6)
    p_road.add_run("To assist Halbray Community Solar LP in planning its subsequent commissioning activities following the July 29, 2025 energization, the following sequence governs the transition from backfeed testing to commercial operation:")

    steps = [
        ("Step 1 — Pre-PTO Backfeed Energization (Target: 07/29/2025): ", 
         "Upon verification of the Kelloway Township final electrical approval and generation lockout, Alleniom Distribution Operations executes switching order DO-2025-XXXX to close the 13.2 kV POI recloser / primary disconnect, energizing T-1, CSB-1, and AUX-1. Auxiliary power is supplied for single-axis tracker testing and inverter control circuit pre-start checks. Inverters remain non-parallel."),
        ("Step 2 — Inverter Pre-Start & Field Testing: ", 
         "Tamsworth Electrical Constructors completes pre-start functional checks on utility backfeed power. All 12 installed inverters (8 x Nordreem NG-XT-225 and 4 x Nordreem NG-XT-125) are verified as listed in the current Certified Equipment List (CEL-2025-Q2, Inverters tab, rows 14 & 15)."),
        ("Step 3 — Formal PTO Request & Witness Test Determination: ", 
         "Following contractor pre-start completion, Halbray submits its formal written Request for Permission to Operate (PTO). Standards Engineering and Commissioning will make the formal witness-test determination under ENG-PRC-014 §4.1. Because the inverters are CEL-listed, review will evaluate whether customer-side switchboard/combiner protective devices require a field witness test or are eligible for waiver."),
        ("Step 4 — Live Telemetry Confirmation at SOC (TCS-02 §5): ", 
         "At the moment PTO is formally requested, the Alleniom System Operations Center (SOC) Shift Supervisor will confirm that all analog and status telemetry points from the on-site utility RTU are communicating online, unforced, and valid per TCS-02 §6. Live telemetry is a strict non-waivable prerequisite to PTO."),
        ("Step 5 — Issuance of Permission to Operate & Initial Parallel Operation: ", 
         "Upon satisfactory completion of Steps 1–4, Alleniom Utilities issues written Permission to Operate. The facility's initial parallel operation will be observed by the System Operations Center with the POI recloser under active SCADA supervision in accordance with DPS-07 §6.3.")
    ]

    for title, text in steps:
        p_step = doc.add_paragraph()
        p_step.paragraph_format.left_indent = Inches(0.25)
        p_step.paragraph_format.space_after = Pt(4)
        r_st = p_step.add_run(title)
        r_st.bold = True
        r_st.font.color.rgb = BLACK
        p_step.add_run(text)

    # 6. Action Summary and Conclusion
    h5 = doc.add_paragraph()
    h5.paragraph_format.space_before = Pt(8)
    h5.paragraph_format.space_after = Pt(4)
    r_h5 = h5.add_run("5. Summary of Actions Required Before July 29, 2025")
    r_h5.bold = True
    r_h5.font.size = Pt(12)
    r_h5.font.color.rgb = NAVY

    p_act = doc.add_paragraph()
    p_act.paragraph_format.space_after = Pt(6)
    p_act.add_run("In summary, we look forward to energizing Halbray Field Solar Site 3 on July 29, 2025. To ensure seamless execution without operational delays, please ensure the following actions are completed:")

    p_a1 = doc.add_paragraph()
    p_a1.paragraph_format.left_indent = Inches(0.25)
    p_a1.paragraph_format.space_after = Pt(3)
    p_a1.add_run("1. Final Inspection (07/24/2025): ").bold = True
    p_a1.add_run("Tamsworth Electrical Constructors hosts Inspector Graham Telford for the booked final electrical inspection under Permit EP-25-0418.")

    p_a2 = doc.add_paragraph()
    p_a2.paragraph_format.left_indent = Inches(0.25)
    p_a2.paragraph_format.space_after = Pt(3)
    p_a2.add_run("2. Permit Clearance Submission (by 07/28/2025): ").bold = True
    p_a2.add_run("Transmit a digital copy of the signed Certificate of Final Electrical Approval / permit sign-off to ")
    p_a2.add_run("der.program@alleniom.com").bold = True
    p_a2.add_run(" (Attn: S. Rennick, Commissioning Coordinator).")

    p_a3 = doc.add_paragraph()
    p_a3.paragraph_format.left_indent = Inches(0.25)
    p_a3.paragraph_format.space_after = Pt(3)
    p_a3.add_run("3. Generation Lockout & Site Readiness (by 07/29/2025, 08:30 EDT): ").bold = True
    p_a3.add_run("Verify that PV disconnects AD-1 through AD-4 are locked open, CSB-1 feeder breakers are open, and site personnel are on hand at 6120 Halbray Road for switching coordination.")

    p_close = doc.add_paragraph()
    p_close.paragraph_format.space_before = Pt(6)
    p_close.paragraph_format.space_after = Pt(14)
    p_close.add_run("If you have any technical questions concerning the switching protocol or inspection coordination, please contact the Commissioning Desk directly at (612) 555-0100 or der.program@alleniom.com.")

    # Sign-off Block
    p_sign = doc.add_paragraph()
    p_sign.paragraph_format.space_after = Pt(2)
    p_sign.add_run("Sincerely,")

    p_sig_lines = doc.add_paragraph()
    p_sig_lines.paragraph_format.space_before = Pt(20)
    p_sig_lines.paragraph_format.space_after = Pt(2)
    p_sig_lines.add_run("S. Rennick\n").bold = True
    p_sig_lines.add_run("Commissioning Coordinator, DER Program Office\n")
    p_sig_lines.add_run("Alleniom Utilities — Distribution Operations\n")
    p_sig_lines.add_run("4200 Veldmere Boulevard, Halston, Alleron 01HA\n")
    p_sig_lines.add_run("der.program@alleniom.com  •  (612) 555-0100")

    p_pe = doc.add_paragraph()
    p_pe.paragraph_format.space_before = Pt(6)
    p_pe.paragraph_format.space_after = Pt(14)
    r_pe = p_pe.add_run("Technical & Engineering Review Concurrence:\nDistribution Engineering & Protection Review — Licensed Professional Engineer (P.E.), State of Alleron")
    r_pe.font.size = Pt(9)
    r_pe.font.italic = True
    r_pe.font.color.rgb = SLATE

    # Distribution / CC Block
    p_cc = doc.add_paragraph()
    p_cc.paragraph_format.space_after = Pt(2)
    r_cc_title = p_cc.add_run("cc (via electronic delivery):\n")
    r_cc_title.bold = True
    r_cc_title.font.size = Pt(8.5)
    
    cc_list = [
        "Dana Whitcomb, Vice President, Distribution Operations, Alleniom Utilities",
        "Meera Vellanki, Manager, Interconnection Studies, Alleniom Utilities",
        "Marcus Deele, SCADA/EMS Engineering, Alleniom Utilities",
        "N. Achterberg, P.E., Distribution Protection Engineering, Alleniom Utilities",
        "Distribution Operations Switching Desk (Feeder ALN-159 Operations)",
        "Graham Telford, Electrical Inspector, Kelloway Township Building Department",
        "R. Vance, Electrical Engineer, Tamsworth Electrical Constructors Inc. (Permit EP-25-0418)"
    ]
    p_cc_text = p_cc.add_run("\n".join(f"•  {c}" for c in cc_list))
    p_cc_text.font.size = Pt(8.5)
    p_cc_text.font.color.rgb = SLATE

    # Save document
    doc.save('/filesystem/Halbray_Backfeed_Reply.docx')
    print("Document successfully created at /filesystem/Halbray_Backfeed_Reply.docx")

if __name__ == '__main__':
    create_letter()
