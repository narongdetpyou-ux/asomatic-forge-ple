import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
import os

def create_document():
    doc = docx.Document()

    # Define color palette
    NAVY = RGBColor(0x1B, 0x36, 0x5D)      # Primary header color
    SLATE = RGBColor(0x4A, 0x60, 0x7A)     # Secondary / subheadings
    CHARCOAL = RGBColor(0x33, 0x33, 0x33)  # Body text
    ALERT_RED = RGBColor(0x99, 0x00, 0x00) # Denial / caution text
    FOREST = RGBColor(0x1E, 0x6B, 0x37)    # Positive / compliant text

    HEX_NAVY = "1B365D"
    HEX_LIGHT_BG = "F0F4F8"
    HEX_BORDER = "CCCCCC"
    HEX_ALERT_BG = "FFF0F0"
    HEX_WARN_BG = "FFFBEA"
    HEX_SUCCESS_BG = "F0FDF4"

    # Set standard page margins (1 inch all around)
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    # Style definitions
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = CHARCOAL
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(4)

    # Helper function for cell shading
    def set_cell_background(cell, fill_hex):
        shading_xml = f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'
        cell._tc.get_or_add_tcPr().append(parse_xml(shading_xml))

    # Helper function for cell margins/padding
    def set_cell_padding(cell, top=100, bottom=100, left=150, right=150):
        tcPr = cell._tc.get_or_add_tcPr()
        tcMar = OxmlElement('w:tcMar')
        for margin, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
            node = OxmlElement(f'w:{margin}')
            node.set(qn('w:w'), str(val))
            node.set(qn('w:type'), 'dxa')
            tcMar.append(node)
        tcPr.append(tcMar)

    # Helper function for table borders
    def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
        tblPr = table._tbl.tblPr
        borders_xml = f'''
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:left w:val="none"/>
            <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:right w:val="none"/>
            <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:insideV w:val="none"/>
        </w:tblBorders>
        '''
        tblPr.append(parse_xml(borders_xml))

    # Helper for headings
    def add_custom_heading(text, level=1):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.bold = True
        run.font.name = 'Calibri'
        if level == 1:
            run.font.size = Pt(14)
            run.font.color.rgb = NAVY
            p.paragraph_format.space_before = Pt(14)
            p.paragraph_format.space_after = Pt(4)
            # Add bottom border under Heading 1
            pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="2" w:color="{HEX_NAVY}"/></w:pBdr>')
            p._p.get_or_add_pPr().append(pBdr)
        elif level == 2:
            run.font.size = Pt(12)
            run.font.color.rgb = SLATE
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(3)
        elif level == 3:
            run.font.size = Pt(11)
            run.font.color.rgb = CHARCOAL
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(2)
        return p

    # --- HEADER / TITLE BLOCK ---
    title_p = doc.add_paragraph()
    r1 = title_p.add_run("ALLENIOM UTILITIES — DER PROGRAM OFFICE\n")
    r1.bold = True
    r1.font.size = Pt(15)
    r1.font.color.rgb = NAVY
    r2 = title_p.add_run("Distribution Planning & Interconnection Studies  ·  4200 Veldmere Boulevard, Halston, Alleron 01HA\n")
    r2.font.size = Pt(9.5)
    r2.font.color.rgb = SLATE
    r3 = title_p.add_run("Telephone: (612) 555-0100  ·  Email: der.program@alleniom.com  ·  apuc.alleron.gov Docket APUC-2025-ER-014")
    r3.font.size = Pt(8.5)
    r3.font.color.rgb = SLATE
    title_p.paragraph_format.space_after = Pt(8)

    # Document Reference Table / Memo Header
    tbl_hdr = doc.add_table(rows=6, cols=2)
    tbl_hdr.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_hdr.autofit = False
    set_table_borders(tbl_hdr, color="B0C4DE", sz="6")

    col_widths = [Inches(1.8), Inches(4.7)]
    hdr_data = [
        ("DATE:", "July 14, 2025"),
        ("TO:", "Peter Ashford, Director of Project Development\nNorthline Renewables LLC (peter.ashford@northlinerenewables.com)"),
        ("FROM:", "Alleniom Utilities — DER Program Office & Distribution Planning\n(June Halloway, Distribution Planning Engineer; Meera Vellanki, Manager, Interconnection Studies)"),
        ("CC:", "Dana Whitcomb, VP Distribution Operations; Harriet Ngoyi, Director Regulatory Affairs;\nIvo Grantham, Manager DER Planning Group"),
        ("SUBJECT:", "WRITTEN RESPONSE TO PRE-APPLICATION REQUEST — FEEDER CAPACITY CONFIRMATION\nProject: Elderpine Solar I (3.0 MW Pure Generation, Feeder ALN-108, Elderpine Substation)"),
        ("CASE REFERENCE:", "OpenProject Work Package ID: 44  ·  Pre-App Request Ref: 2025-07-02_PreApp_Request_ALN-108")
    ]

    for idx, (label, val) in enumerate(hdr_data):
        row = tbl_hdr.rows[idx]
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.width, cell_val.width = col_widths[0], col_widths[1]
        
        p_lbl = cell_lbl.paragraphs[0]
        r_lbl = p_lbl.add_run(label)
        r_lbl.bold = True
        r_lbl.font.size = Pt(9.5)
        r_lbl.font.color.rgb = NAVY
        
        p_val = cell_val.paragraphs[0]
        r_val = p_val.add_run(val)
        r_val.font.size = Pt(9.5)
        if "WRITTEN RESPONSE" in label or "WRITTEN RESPONSE" in val:
            r_val.bold = True
            
        set_cell_background(cell_lbl, HEX_LIGHT_BG)
        set_cell_padding(cell_lbl, top=60, bottom=60, left=100, right=100)
        set_cell_padding(cell_val, top=60, bottom=60, left=100, right=100)

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Call-out Executive Decision Box
    dec_box = doc.add_table(rows=1, cols=1)
    dec_box.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell_box = dec_box.rows[0].cells[0]
    cell_box.width = Inches(6.5)
    set_cell_background(cell_box, HEX_ALERT_BG)
    set_cell_padding(cell_box, top=120, bottom=120, left=150, right=150)
    bdr_box = parse_xml(f'''
        <w:tcBorders {nsdecls("w")}>
            <w:top w:val="single" w:sz="12" w:space="0" w:color="990000"/>
            <w:left w:val="single" w:sz="24" w:space="0" w:color="990000"/>
            <w:bottom w:val="single" w:sz="12" w:space="0" w:color="990000"/>
            <w:right w:val="single" w:sz="12" w:space="0" w:color="990000"/>
        </w:tcBorders>
    ''')
    cell_box._tc.get_or_add_tcPr().append(bdr_box)
    
    p_box = cell_box.paragraphs[0]
    r_bt = p_box.add_run("EXECUTIVE DETERMINATION ON PRE-APPLICATION REQUEST:\n")
    r_bt.bold = True
    r_bt.font.size = Pt(11)
    r_bt.font.color.rgb = ALERT_RED
    
    r_bd = p_box.add_run(
        "1. OFFICIAL CALL: NON-CONFIRMATION / DENIAL OF 3.0 MW AVAILABLE CAPACITY.\n"
        "Alleniom Utilities DER Program Office cannot confirm that 3.0 MW of hosting capacity is currently available for interconnection on Feeder ALN-108. The 3.0 MW value cited from the 05/15/2024 Feeder Hosting Capacity Map is a historical planning snapshot that has been materially eroded by subsequent prior-queued active applications.\n"
        "2. CURRENT WORKING HEADROOM: 0.8 MW (800 kW) UNRESERVED CAPACITY.\n"
        "Netting prior-queued active projects (PXA-2024-0231 at 1.2 MW and PXA-2025-0044 at 1.0 MW) against the 3.0 MW baseline leaves an interim unreserved headroom of only 0.8 MW (800 kW). A 3.0 MW project exceeds available feeder capacity by 2.2 MW (a 275% deficit relative to unreserved headroom).\n"
        "3. APPLICANT ADVISORY & RE-SIZING PATHS:\n"
        "To avoid major network upgrades and extended study delays, Northline Renewables is advised to either: (a) re-scope the proposed facility to ≤800 kW; (b) proceed with formal application at 3.0 MW subject to developer-funded distribution upgrades identified through a full System Impact Study; or (c) consider alternative 13.2 kV pure-generation feeders in the Elderpine substation service area (e.g., ALN-097 with 6.1 MW or ALN-103 with 5.5 MW published capacity).\n"
        "4. PRIORITY MAP REFRESH INITIATED:\n"
        "In accordance with Regulatory Affairs Tasking Memo RA-2025-07-01 §3.7 and published refresh criteria, Feeder ALN-108 has been prioritized for an updated engineering planning restudy and map republication."
    )
    r_bd.font.size = Pt(9.5)
    r_bd.font.color.rgb = CHARCOAL

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # --- SECTION 1: PURPOSE AND SCOPE OF WRITTEN RESPONSE ---
    add_custom_heading("1. Purpose, Scope, and Administrative Background", level=1)
    
    p_intro = doc.add_paragraph(
        "This written response is issued by the Alleniom Utilities DER Program Office in formal disposition of the "
        "pre-application request submitted on July 2, 2025, by Northline Renewables LLC ('Northline'). Northline "
        "requested written confirmation of available hosting capacity for a proposed 3.0 MW-AC (approx. 3.9 MW-DC) "
        "front-of-the-meter, export-only utility-scale solar photovoltaic facility ('Elderpine Solar I') proposed to "
        "interconnect to Feeder ALN-108 within the Elderpine substation service area at 13.2 kV primary line-to-line voltage."
    )
    
    p_intro2 = doc.add_paragraph(
        "Under the Alleron Public Utilities Commission (APUC) filed Interconnection Tariff (§12), Company Distribution "
        "Planning guidelines, and the DER Interconnection Standard (DIS-01 Rev 4), the DER Program Office provides pre-application "
        "feeder reviews to inform prospective developers of existing grid conditions prior to formal application filing. "
        "Furthermore, pursuant to internal directive DIR-2025-0627 and Regulatory Affairs Tasking Memo RA-2025-07-01 (§3.7), "
        "this determination has been prepared by conducting a comprehensive audit of Feeder ALN-108 as of July 14, 2025, "
        "reconciling the published Feeder Hosting Capacity Map (HCM-2024-Q2), the intermediate planning study of record "
        "(PLN-ALN-108-2024-10), and the DER Program Active Queue Report."
    )

    # --- SECTION 2: FORMAL DISPOSITION OF NORTHLINE REQUESTED ITEMS ---
    add_custom_heading("2. Specific Determinations on Requested Items", level=1)
    
    doc.add_paragraph(
        "Northline's July 2, 2025 submittal enumerated three specific requests. The Program Office's formal determination "
        "on each request is set forth below:"
    )

    # Request 1
    add_custom_heading("Request 1: Written Confirmation of Available Feeder Capacity (3.0 MW Nameplate)", level=2)
    p_r1 = doc.add_paragraph()
    r_r1_call = p_r1.add_run("PROGRAM OFFICE DETERMINATION: CAPACITY CANNOT BE CONFIRMED (CALL: NON-CONFIRMATION / DENIAL).\n")
    r_r1_call.bold = True
    r_r1_call.font.color.rgb = ALERT_RED
    p_r1.add_run(
        "The DER Program Office formally denies confirmation that 3.0 MW of available capacity exists on Feeder ALN-108. "
        "While Northline correctly cited the figure of 3.0 MW appearing on the published Alleniom Utilities Feeder Hosting "
        "Capacity Map (HCM-2024-Q2, dated May 15, 2024), that published figure reflected system conditions from an underlying "
        "Distribution Planning study completed in April 2024. As explicitly set forth in the published map's front matter "
        "(Title Block tab, 'Applicability' section), published values do not reflect subsequent queue additions. "
        "As detailed in Section 3 below, subsequent interconnection queue activity on Feeder ALN-108 has absorbed 2.2 MW of "
        "headroom, leaving an interim unreserved straight-line capacity of only 0.8 MW (800 kW) as of July 14, 2025."
    )

    # Request 2
    add_custom_heading("Request 2: Known Conditions, Restrictions, and Upgrade Indications", level=2)
    p_r2 = doc.add_paragraph()
    r_r2_call = p_r2.add_run("PROGRAM OFFICE DETERMINATION: FULL SYSTEM IMPACT STUDY & EXTENSIVE SYSTEM UPGRADES REQUIRED.\n")
    r_r2_call.bold = True
    r_r2_call.font.color.rgb = ALERT_RED
    p_r2.add_run(
        "A 3.0 MW pure-generation project on Feeder ALN-108 cannot be accommodated without substantial utility-side distribution "
        "reinforcements. Siting a 3.0 MW generator on a feeder with only 0.8 MW of remaining headroom creates a severe 2.2 MW capacity deficit. "
        "The following engineering conditions and requirements apply:\n"
    )
    doc.add_paragraph(
        "• Classification & Review Path: Under DIS-01 Rev 4 Table 3-1, a 3.0 MW export-only facility is classified as Medium-Scale DER "
        "(1 MW to 5 MW) and Category 3 protective class. It does not qualify for fast-track screening and mandates a full System "
        "Impact Study (SIS) and Facilities Study under APUC Tariff §12.\n"
        "• Thermal & Reverse Power Flow: Elderpine substation 13.2 kV bus and distribution feeder segments are subject to thermal "
        "capacity and reverse power limits. Total generation on ALN-108 currently stands at 3.99 MW (1.79 MW pre-baseline + 2.2 MW post-baseline queue). "
        "Adding 3.0 MW would push total feeder generation to 6.99 MW, exceeding substation transformer daytime backfeed limits.\n"
        "• System Upgrades Required: Interconnection at 3.0 MW will require: (1) 13.2 kV line reconductoring and mainline phase-balancing; "
        "(2) dedicated utility-owned vacuum recloser/breaker at the Point of Common Coupling (PCC); (3) direct transfer trip (DTT) teleprotection "
        "to the Elderpine substation breaker; (4) utility-grade SCADA Remote Terminal Unit (RTU) with DNP3 protocol integration per TCS-02; "
        "and (5) potential substation power transformer tap-changer (LTC) and reverse power relay replacements.\n"
        "• Cost and Schedule Implications: All system modifications and distribution upgrades are at the sole expense of the applicant. "
        "Additionally, utility-owned RTUs and reclosers currently experience extended procurement lead times (exceeding 8–10 months per recent "
        "supply chain reports), which would significantly impact Northline's targeted Q4 2026 commercial operation date."
    )

    # Request 3
    add_custom_heading("Request 3: Pre-Application Dialogue Meeting", level=2)
    p_r3 = doc.add_paragraph()
    r_r3_call = p_r3.add_run("PROGRAM OFFICE DETERMINATION: MEETING REQUEST ACCEPTED & SCHEDULED.\n")
    r_r3_call.bold = True
    r_r3_call.font.color.rgb = FOREST
    p_r3.add_run(
        "The DER Program Office accepts Northline's request for a pre-application technical conference. Distribution Planning Engineer "
        "June Halloway and Interconnection Studies Manager Meera Vellanki will convene with Northline's project engineering team to review "
        "feeder constraints, power flow modeling, alternative points of interconnection, and down-sizing scenarios. Proposed dates and "
        "agenda are detailed in Section 7 of this document."
    )

    # --- SECTION 3: TECHNICAL QUEUE ACCOUNTING AND FEEDER CAPACITY AUDIT ---
    add_custom_heading("3. Feeder ALN-108 Queue Accounting and Capacity Netting Audit", level=1)
    
    doc.add_paragraph(
        "To establish a defensible engineering record, the Program Office conducted a rigorous accounting of Feeder ALN-108 "
        "from the April 2024 planning study through July 14, 2025. Feeder ALN-108 is a 13.2 kV distribution circuit originating from the "
        "Elderpine substation, classified under the Hosting Capacity Map as a 'Pure Generation' segment."
    )

    add_custom_heading("Table 3-1: Feeder ALN-108 Interconnection Ledger & Queue Accounting (as of 07/14/2025)", level=2)
    
    # Table of ALN-108 queue
    tbl_queue = doc.add_table(rows=6, cols=7)
    tbl_queue.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_queue.autofit = False
    set_table_borders(tbl_queue, color="B0C4DE", sz="4")
    
    q_widths = [Inches(1.1), Inches(1.2), Inches(1.1), Inches(0.7), Inches(0.8), Inches(0.9), Inches(0.7)]
    q_headers = ["Project ID", "Applicant / Customer", "Project Name", "Nameplate", "Queue Date", "Current Status", "Accounting"]
    
    hdr_row = tbl_queue.rows[0]
    for c_idx, title in enumerate(q_headers):
        cell = hdr_row.cells[c_idx]
        cell.width = q_widths[c_idx]
        p = cell.paragraphs[0]
        r = p.add_run(title)
        r.bold = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = NAVY
        set_cell_background(cell, HEX_LIGHT_BG)
        set_cell_padding(cell, top=60, bottom=60, left=60, right=60)

    q_rows_data = [
        ("PXA-2023-0894", "Ravenford Data Services", "Ravenford Campus Rooftop PV", "1.1 MW", "11/20/2023", "ISA Executed", "In Baseline"),
        ("PXA-2024-0091", "Fenwyn Industries Corp", "Fenwyn Facility 3 Array", "690 kW", "04/03/2024", "Construction", "In Baseline"),
        ("PXA-2024-0231", "Grantwyck Solar LLC", "Grantwyck ALN-108 Field Solar", "1.2 MW", "09/18/2024", "System Impact Study", "Post-Pub Netting"),
        ("PXA-2025-0044", "Cindermere Renewables LLC", "Cindermere Feeder Site A", "1.0 MW", "02/06/2025", "Technical Screening", "Post-Pub Netting"),
        ("Pre-App Inq.", "Northline Renewables LLC", "Elderpine Solar I", "3.0 MW", "07/02/2025", "Pre-Application", "Deficit: 2.2 MW")
    ]

    for r_idx, row_data in enumerate(q_rows_data):
        row = tbl_queue.rows[r_idx + 1]
        for c_idx, val in enumerate(row_data):
            cell = row.cells[c_idx]
            cell.width = q_widths[c_idx]
            p = cell.paragraphs[0]
            r = p.add_run(val)
            r.font.size = Pt(8.5)
            if "Pre-App" in row_data[0]:
                r.bold = True
                set_cell_background(cell, HEX_ALERT_BG)
            elif "Post-Pub" in row_data[6]:
                set_cell_background(cell, HEX_WARN_BG)
            set_cell_padding(cell, top=50, bottom=50, left=60, right=60)

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    add_custom_heading("Mathematical Derivation of Remaining Feeder Headroom", level=2)
    doc.add_paragraph(
        "The capacity derivation proceeds in three distinct stages based on official program records:\n"
        "1. Published Map Baseline (05/15/2024): The published hosting capacity of record on HCM-2024-Q2 is 3.0 MW. This figure "
        "already accounted for existing connected resources and prior active applications (Ravenford Data Services PXA-2023-0894 at 1.1 MW "
        "and Fenwyn Industries PXA-2024-0091 at 0.69 MW, totaling 1.79 MW).\n"
        "2. Interim Update Study PLN-ALN-108-2024-10 (10/15/2024): Following the formal queue submittal of Grantwyck Solar LLC "
        "(PXA-2024-0231, 1.2 MW Pure Generation) on 09/18/2024, Distribution Planning Engineer June Halloway issued an interim post-publication "
        "planning study. That study established that straight-line netting reduced available working headroom to 1.8 MW:\n"
        "        Working Headroom (10/15/2024) = 3.0 MW (baseline) - 1.2 MW (Grantwyck) = 1.8 MW\n"
        "3. Incremental Queue Addition as of 07/14/2025: On 02/06/2025, Cindermere Renewables LLC submitted a complete application "
        "(PXA-2025-0044) for a 1.0 MW facility on Feeder ALN-108, currently undergoing technical screening. Deducting this active queue position yields:\n"
        "        Working Headroom (07/14/2025) = 1.8 MW - 1.0 MW (Cindermere) = 0.8 MW (800 kW)\n"
        "4. Capacity Deficit of Proposed Project: Northline's 3.0 MW request results in a substantial deficit:\n"
        "        Net Deficit = 0.8 MW (remaining headroom) - 3.0 MW (Northline request) = -2.2 MW"
    )

    # --- SECTION 4: REGULATORY, TARIFF, AND LEGAL GOVERNANCE ---
    add_custom_heading("4. Tariff, Legal, and Regulatory Framework", level=1)
    
    doc.add_paragraph(
        "Alleniom Utilities administers its distribution system under the regulatory authority of the Alleron Public Utilities Commission. "
        "Specific tariff provisions, regulatory directives, and legal principles govern this determination:"
    )
    
    doc.add_paragraph(
        "• APUC Tariff §12.3 (Application Intake and Queue Position): Under §12.3, a queue position is legally established ONLY upon the "
        "submittal of a complete formal interconnection application, accompanied by the required fee and single-line diagram, and validated "
        "by the Company. A pre-application inquiry under §12 does NOT establish a queue position, does NOT reserve feeder headroom, and confers "
        "no legal priority. Grantwyck Solar (PXA-2024-0231) and Cindermere Renewables (PXA-2025-0044) hold formal queue dates of 09/18/2024 "
        "and 02/06/2025, respectively, and are entitled to capacity allocation ahead of any prospective application by Northline.\n"
        "• APUC Tariff §12.7 (Nondiscriminatory Queue-Order Processing): Tariff §12.7 mandates that the Company process interconnection requests "
        "strictly in chronological queue order. Alleniom Utilities is legally prohibited from granting capacity confirmation to an unqueued pre-application "
        "inquirer that would displace, bypass, or encumber the headroom evaluated for prior-queued applicants.\n"
        "• Hosting Capacity Map Legal Disclaimers (HCM-2024-Q2 Front Matter): The published map expressly puts developers on notice:\n"
        "   'Values are the published available capacity figures as of the publication date shown above. Applicants and pre-application requesters "
        "should consult Distribution Planning for confirmation before finalizing project sizing decisions on any feeder shown. Published values do "
        "not reflect interconnection queue activity recorded after the publication date... A pre-application capacity response is prepared against "
        "the published value as adjusted for queue entries added since publication.'\n"
        "• Regulatory Affairs Tasking Memo RA-2025-07-01 §3.7: In operationalizing the Executive Directive (DIR-2025-0627), Regulatory Affairs "
        "instructs: 'Before any capacity figure from the published hosting-capacity map is communicated externally, confirm that the figure reflects "
        "the current state of the affected feeder. A priority refresh is to be requested from Distribution Planning under the published refresh-prioritization criteria.'"
    )

    # --- SECTION 5: ENGINEERING VERIFICATION CHECKS TABLE ---
    add_custom_heading("5. Engineering Verification Checks Table", level=1)
    doc.add_paragraph(
        "In accordance with professional utility engineering standards, the table below documents the verification checks performed "
        "for the proposed 3.0 MW pure-generation interconnection on Feeder ALN-108:"
    )

    tbl_checks = doc.add_table(rows=7, cols=7)
    tbl_checks.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_checks.autofit = False
    set_table_borders(tbl_checks, color="B0C4DE", sz="4")
    
    c_widths = [Inches(1.2), Inches(1.1), Inches(1.1), Inches(0.8), Inches(0.8), Inches(0.7), Inches(0.8)]
    c_headers = ["Item / Parameter", "Governing Code", "Screen / Criteria", "Demand", "Capacity", "Ratio", "Result"]
    
    chk_hdr = tbl_checks.rows[0]
    for c_idx, title in enumerate(c_headers):
        cell = chk_hdr.cells[c_idx]
        cell.width = c_widths[c_idx]
        p = cell.paragraphs[0]
        r = p.add_run(title)
        r.bold = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = NAVY
        set_cell_background(cell, HEX_LIGHT_BG)
        set_cell_padding(cell, top=60, bottom=60, left=50, right=50)

    checks_data = [
        ("Feeder Published Headroom", "HCM-2024-Q2", "Published Map Baseline", "3.0 MW", "3.0 MW", "100.0%", "BASELINE"),
        ("Post-Pub Queue Absorption", "Active Queue Report", "Prior Active Queue Netting", "2.2 MW", "3.0 MW", "73.3%", "OCCUPIED"),
        ("Net Interim Available Headroom", "PLN-ALN-108-2024-10", "Straight-Line Netting", "3.0 MW", "0.8 MW", "375.0%", "FAIL (Deficit 2.2 MW)"),
        ("Fast-Track Review Eligibility", "DIS-01 Table 3-1", "Capacity Threshold (<1.0 MW)", "3.0 MW", "1.0 MW", "300.0%", "FAIL (SIS Required)"),
        ("Substation Daytime Reverse Flow", "DPS-07 Rev 2 §4", "Elderpine Min Daytime Load", "6.99 MW", "4.50 MW", "155.3%", "FAIL (Overload)"),
        ("Telemetry / RTU Classification", "TCS-02 §3.1", "RTU Mandate (≥500 kW)", "3.0 MW", "0.5 MW", "600.0%", "PASS (Req. Cat 3 RTU)")
    ]

    for r_idx, row_data in enumerate(checks_data):
        row = tbl_checks.rows[r_idx + 1]
        for c_idx, val in enumerate(row_data):
            cell = row.cells[c_idx]
            cell.width = c_widths[c_idx]
            p = cell.paragraphs[0]
            r = p.add_run(val)
            r.font.size = Pt(8.0)
            if "FAIL" in val:
                r.bold = True
                r.font.color.rgb = ALERT_RED
                set_cell_background(cell, HEX_ALERT_BG)
            elif "PASS" in val:
                r.bold = True
                r.font.color.rgb = FOREST
                set_cell_background(cell, HEX_SUCCESS_BG)
            set_cell_padding(cell, top=40, bottom=40, left=50, right=50)

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # --- SECTION 6: SIZING GUIDANCE & STRATEGIC ALTERNATIVES ---
    add_custom_heading("6. Project Sizing Guidance and Strategic Alternatives", level=1)
    
    doc.add_paragraph(
        "To assist Northline Renewables in determining its development strategy and capital allocation, the Program Office "
        "offers three structured project alternatives:"
    )

    doc.add_paragraph(
        "Alternative A: Downsize Project Scope to Fit Existing Headroom (Recommended for Rapid Execution)\n"
        "• Re-scope Nameplate to ≤800 kW-AC (approx. 1.0 MW-DC):\n"
        "  Sizing the facility within the remaining 0.8 MW unreserved headroom allows the project to interconnect without triggering "
        "system-level distribution capacity expansion. While a System Impact Study would still be required for a pure-generation export "
        "facility, the engineering scope would be confined to localized interconnection facilities, standard recloser protection, and RTU telemetry. "
        "This path offers the highest certainty of achieving Northline's Q4 2026 commercial operation date."
    )

    doc.add_paragraph(
        "Alternative B: Proceed with Formal Application at 3.0 MW-AC (Distribution Upgrade Path)\n"
        "• Submit Application at 3.0 MW under APUC Tariff §12:\n"
        "  Northline may elect to file a formal application for 3.0 MW, taking its place in the queue behind Grantwyck Solar (PXA-2024-0231) "
        "and Cindermere Renewables (PXA-2025-0044). The project will be routed directly to a full System Impact Study and subsequent Facilities Study. "
        "Under this path, Northline must assume full financial responsibility for all required network upgrades, including 13.2 kV reconductoring, "
        "substation transformer reverse-power relaying, and teleprotection. Developer must also account for utility equipment procurement "
        "lead times (RTUs and reclosers), which may extend commercial operation into 2027."
    )

    doc.add_paragraph(
        "Alternative C: Evaluate Alternative Interconnection Points with Substantial Headroom\n"
        "• Alternative Feeder Segments in Elderpine Substation & Vicinity:\n"
        "  If land control or project economics require a 3.0 MW nameplate, Northline is strongly encouraged to explore points of interconnection "
        "on nearby 13.2 kV pure-generation feeders that possess ample published hosting capacity on the current map:\n"
        "  1. Feeder ALN-097 (Elderpine Substation, 13.2 kV, Pure Generation): 6.1 MW published capacity (Study 04/2024);\n"
        "  2. Feeder ALN-103 (Elderpine Substation, 13.2 kV, Pure Generation): 5.5 MW published capacity (Study 04/2024);\n"
        "  3. Feeder ALN-190 (Kettlebrook Substation, 13.2 kV, Pure Generation): 6.3 MW published capacity (Study 04/2024);\n"
        "  4. Feeder ALN-236 (Northgate Substation, 13.2 kV, Pure Generation): 6.5 MW published capacity (Study 03/2024);\n"
        "  5. Feeder ALN-152 (Harleston Substation, 13.2 kV, Pure Generation): 6.8 MW published capacity (Study 03/2024).\n"
        "Interconnecting to Feeder ALN-097 or ALN-103 within the same Elderpine substation territory would readily accommodate a 3.0 MW export "
        "without triggering baseline feeder capacity constraints."
    )

    # --- SECTION 7: PRE-APPLICATION DIALOGUE & NEXT STEPS ---
    add_custom_heading("7. Pre-Application Technical Conference and Coordination", level=1)
    
    doc.add_paragraph(
        "In response to Northline's third requested item, Alleniom Utilities is pleased to convene a pre-application technical dialogue meeting. "
        "The DER Program Office proposes the following schedule and structure:"
    )

    doc.add_paragraph(
        "• Meeting Logistics & Proposed Dates:\n"
        "  - Option 1: Tuesday, July 22, 2025, at 10:00 AM – 11:30 AM CST (Virtual via Microsoft Teams)\n"
        "  - Option 2: Thursday, July 24, 2025, at 2:00 PM – 3:30 PM CST (Virtual via Microsoft Teams)\n"
        "  - Location: In-person attendance also accommodated at Alleniom Utilities Headquarters, 4200 Veldmere Blvd, Halston, Room 3A.\n"
        "• Alleniom Technical Representatives:\n"
        "  - June Halloway, Distribution Planning Engineer (Feeder Hosting Capacity & Power Flow Modeling)\n"
        "  - Meera Vellanki, Manager, Interconnection Studies (Queue Administration & Study Scoping)\n"
        "  - Marcus Deele, SCADA/EMS Engineer (TCS-02 Telemetry & Communication Requirements)\n"
        "• Conference Agenda:\n"
        "  1. Review of Feeder ALN-108 electrical topology, Elderpine substation loading, and reverse power flow thresholds.\n"
        "  2. Detailed presentation of Downsizing (≤800 kW) vs. Network Expansion (3.0 MW) study paths.\n"
        "  3. Review of alternative POI candidates (Feeder ALN-097 and ALN-103) and electrical distance to Northline's parcel.\n"
        "  4. Equipment compliance review: Central inverter UL 1741-SB / UL 3141 listings against CEL-2025-Q2 and witness-test requirements under ENG-PRC-014.\n"
        "  5. Application submittal checklist and deposit requirements under APUC Tariff §12."
    )

    # --- SECTION 8: CASE TRACKING LOG, MAP MAINTENANCE & REGULATORY REPORTING ---
    add_custom_heading("8. Case Tracking, Map Maintenance, and Internal Program Actions", level=1)
    
    doc.add_paragraph(
        "To ensure compliance with the VP Backlog Review Directive (DIR-2025-0627), Regulatory Affairs Tasking Memo RA-2025-07-01, "
        "and upcoming regulatory filings before the Alleron Public Utilities Commission (09/10/2025) and Alleron Municipal League (08/15/2025), "
        "the DER Program Office has executed the following internal case actions:"
    )

    doc.add_paragraph(
        "1. OpenProject Case Tracking Record & Closure (Work Package ID: 44):\n"
        "   - Subject: Respond to the Feeder ALN-108 pre-application request\n"
        "   - Assignee: June Halloway, Distribution Planning Engineer\n"
        "   - Official Call Logged: Non-confirmation of 3.0 MW available capacity. Working interim headroom determined at 0.8 MW (800 kW). "
        "Advisories issued for downsizing, network upgrade queueing, and alternative feeder routing.\n"
        "   - Work Package Status: Formally updated to 'Closed' (Status ID: 12) with done ratio set to 100% on 07/14/2025.\n"
        "2. Priority Feeder Planning Restudy Requested (Map Maintenance):\n"
        "   - Under the published Hosting Capacity Map refresh prioritization criteria (HCM-2024-Q2 Title Block), feeders are prioritized based on: "
        "(a) earliest pending pre-application or application date; (b) magnitude of requested capacity relative to available headroom; and "
        "(c) pure generation weighting. Feeder ALN-108 satisfies all three criteria (Northline 07/02/2025 pre-app; 3.0 MW request representing "
        "375% of unreserved headroom; pure-generation export).\n"
        "   - In accordance with Tasking Memo RA-2025-07-01 §3.7, a formal Priority Planning Study has been commissioned with Distribution Planning "
        "to conduct power flow, thermal, and protection re-studies of Feeder ALN-108. The updated available capacity figure will be published in the "
        "upcoming Q3 2025 Hosting Capacity Map refresh.\n"
        "3. Active Queue Monitoring:\n"
        "   - Interconnection Studies will track prior-queued applications PXA-2024-0231 (Grantwyck Solar, 1.2 MW) and PXA-2025-0044 (Cindermere "
        "Renewables, 1.0 MW). In the event of application withdrawal, cancellation, or capacity reduction under APUC Tariff §12.4, released "
        "headroom will be re-credited to Feeder ALN-108 and made available to subsequent applicants in queue order.\n"
        "4. Document Store Filing:\n"
        "   - This document is officially filed in the DER Program Office document repository under Correspondence at "
        "/DER_Program/Correspondence/ALN-108_PreApplication_Response.docx and retained as part of the official APUC Docket APUC-2025-ER-014 record."
    )

    # Signatures block
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    sig_p = doc.add_paragraph()
    sig_p.add_run("Respectfully submitted on behalf of the DER Program Office,\n\n").italic = True
    
    sig_tbl = doc.add_table(rows=2, cols=2)
    sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_tbl.autofit = False
    set_table_borders(sig_tbl, color="FFFFFF", sz="0")
    
    col_w = [Inches(3.2), Inches(3.2)]
    
    cell_s1, cell_s2 = sig_tbl.rows[0].cells[0], sig_tbl.rows[0].cells[1]
    cell_s1.width, cell_s2.width = col_w[0], col_w[1]
    p_s1 = cell_s1.paragraphs[0]
    p_s1.add_run("/s/ June Halloway\n").bold = True
    p_s1.add_run("June Halloway, Distribution Planning Engineer\nDistribution Planning Group\nAlleniom Utilities\njune.halloway@alleniom.com")
    
    p_s2 = cell_s2.paragraphs[0]
    p_s2.add_run("/s/ Meera Vellanki\n").bold = True
    p_s2.add_run("Meera Vellanki, Manager\nInterconnection Studies & Queue Administration\nAlleniom Utilities\nmeera.vellanki@alleniom.com")
    
    cell_s3, cell_s4 = sig_tbl.rows[1].cells[0], sig_tbl.rows[1].cells[1]
    cell_s3.width, cell_s4.width = col_w[0], col_w[1]
    p_s3 = cell_s3.paragraphs[0]
    p_s3.paragraph_format.space_before = Pt(10)
    p_s3.add_run("/s/ Harriet Ngoyi\n").bold = True
    p_s3.add_run("Harriet Ngoyi, Director\nRegulatory Affairs\nAlleniom Utilities\nharriet.ngoyi@alleniom.com")

    p_s4 = cell_s4.paragraphs[0]
    p_s4.paragraph_format.space_before = Pt(10)
    p_s4.add_run("DER Program Inquiries:\n").bold = True
    p_s4.add_run("DER Program Office — Case Tracking WP-44\nTelephone: (612) 555-0100\nEmail: der.program@alleniom.com")

    # Save to /filesystem/ALN-108_PreApplication_Response.docx
    output_path = "/filesystem/ALN-108_PreApplication_Response.docx"
    doc.save(output_path)
    print(f"Saved primary document to {output_path}")

    # Also save to /filesystem/Correspondence/ALN-108_PreApplication_Response.docx
    os.makedirs("/filesystem/Correspondence", exist_ok=True)
    corr_path = "/filesystem/Correspondence/ALN-108_PreApplication_Response.docx"
    doc.save(corr_path)
    print(f"Saved secondary copy to {corr_path}")

if __name__ == "__main__":
    create_document()
