import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def create_element(name):
    return OxmlElement(name)

def set_cell_background(cell, fill_hex):
    tcPr = cell._element.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._element.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
    tblPr = table._element.xpath('w:tblPr')
    if tblPr:
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>\n'
            f'  <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>\n'
            f'  <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>\n'
            f'  <w:left w:val="none"/>\n'
            f'  <w:right w:val="none"/>\n'
            f'  <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>\n'
            f'  <w:insideV w:val="none"/>\n'
            f'</w:tblBorders>'
        )
        tblPr[0].append(borders)

def build_memo():
    doc = docx.Document()
    
    # Page setup - 1 inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
    # Styles
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x33, 0x33, 0x33) # Charcoal
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(4)
    
    # Header branding
    p_comp = doc.add_paragraph()
    p_comp.paragraph_format.space_after = Pt(1)
    r_comp = p_comp.add_run("ALLENIOM UTILITIES — DER PROGRAM OFFICE")
    r_comp.bold = True
    r_comp.font.size = Pt(12)
    r_comp.font.color.rgb = RGBColor(0x00, 0x33, 0x66) # Deep Navy
    
    p_addr = doc.add_paragraph()
    p_addr.paragraph_format.space_after = Pt(12)
    r_addr = p_addr.add_run("4200 Veldmere Boulevard, Halston, Alleron 01HA  ·  (612) 555-0100  ·  alleniom.com")
    r_addr.font.size = Pt(8.5)
    r_addr.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    
    # Memo Title
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(10)
    r_title = p_title.add_run("INTERNAL MEMORANDUM")
    r_title.bold = True
    r_title.font.size = Pt(15)
    r_title.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    
    # Metadata Control Box
    meta_table = doc.add_table(rows=2, cols=4)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    
    col_widths = [Inches(1.6), Inches(1.6), Inches(1.6), Inches(1.7)]
    headers = ["Doc No.", "Revision", "Date of Record", "Originating Office"]
    vals = ["DER-MEMO-2025-0714-CW", "Rev 0 (Final)", "07/14/2025", "DER Program Office"]
    
    for c_idx, cell in enumerate(meta_table.rows[0].cells):
        cell.width = col_widths[c_idx]
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(headers[c_idx])
        run.bold = True
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        
    for c_idx, cell in enumerate(meta_table.rows[1].cells):
        cell.width = col_widths[c_idx]
        set_cell_background(cell, "F0F4F8")
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(vals[c_idx])
        run.font.size = Pt(9.0)
        run.bold = True
        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    
    # Memo Routing Fields
    routing_data = [
        ("TO:", "Lena Kovalchuk, Shift Supervisor, System Operations Center (SOC)"),
        ("FROM:", "Reviewing Engineer (P.E.), DER Program Office"),
        ("DATE:", "July 14, 2025"),
        ("SUBJECT:", "Permission to Operate (PTO) Review Determination — Corwyn Office Complex PV (Application PXA-2023-0629, Feeder ALN-072)"),
        ("COPIES TO:", "Dana Whitcomb, VP Distribution Operations; Harriet Ngoyi, Director Regulatory Affairs; Meera Vellanki, Manager Interconnection Studies; Marcus Deele, SCADA/EMS Engineering; Nolan Achterberg, P.E., Distribution Protection Engineering; S. Rennick, Commissioning Coordinator")
    ]
    
    rt_table = doc.add_table(rows=len(routing_data), cols=2)
    rt_table.autofit = False
    for r_idx, (label, val) in enumerate(routing_data):
        row = rt_table.rows[r_idx]
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.width = Inches(1.2)
        cell_val.width = Inches(5.3)
        set_cell_margins(cell_lbl, top=40, bottom=40, left=40, right=60)
        set_cell_margins(cell_val, top=40, bottom=40, left=60, right=40)
        
        p0 = cell_lbl.paragraphs[0]
        p0.paragraph_format.space_after = Pt(1)
        r0 = p0.add_run(label)
        r0.bold = True
        r0.font.size = Pt(9.5)
        r0.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
        
        p1 = cell_val.paragraphs[0]
        p1.paragraph_format.space_after = Pt(1)
        r1 = p1.add_run(val)
        r1.font.size = Pt(9.5)
        if label == "SUBJECT:":
            r1.bold = True
            
    doc.add_paragraph().paragraph_format.space_after = Pt(8)
    
    # Horizontal Divider Line
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_after = Pt(10)
    p_div_border = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="1" w:color="003366"/></w:pBdr>')
    p_div._element.get_or_add_pPr().append(p_div_border)
    
    # Section 1: Executive Determination
    h1 = doc.add_paragraph()
    h1.paragraph_format.space_before = Pt(8)
    h1.paragraph_format.space_after = Pt(4)
    r_h1 = h1.add_run("1. EXECUTIVE DETERMINATION: PTO STATUS FOR AUGUST 4, 2025")
    r_h1.bold = True
    r_h1.font.size = Pt(11.5)
    r_h1.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    
    p_det = doc.add_paragraph()
    p_det.add_run("This memorandum responds formally to the inquiry from Lena Kovalchuk, Shift Supervisor in the System Operations Center (SOC), regarding whether Permission to Operate (PTO) may be issued on ").font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    r_date = p_det.add_run("August 4, 2025")
    r_date.bold = True
    p_det.add_run(" for the ").font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    p_det.add_run("Corwyn Office Complex PV").bold = True
    p_det.add_run(" generating facility (Interconnection Application PXA-2023-0629, Feeder ALN-072), as requested by the interconnection customer, ").font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    p_det.add_run("Corwyn Realty Partners").bold = True
    p_det.add_run(".")
    
    p_box = doc.add_paragraph()
    p_box.paragraph_format.left_indent = Inches(0.2)
    p_box.paragraph_format.right_indent = Inches(0.2)
    p_box.paragraph_format.space_before = Pt(4)
    p_box.paragraph_format.space_after = Pt(6)
    r_box_bold = p_box.add_run("DETERMINATION: PERMISSION TO OPERATE CAN ISSUE ON 08/04/2025.\n")
    r_box_bold.bold = True
    r_box_bold.font.size = Pt(11)
    r_box_bold.font.color.rgb = RGBColor(0x00, 0x55, 0x22) # Dark green
    r_box_text = p_box.add_run(
        "Based on an exhaustive engineering review of the administrative, contractual, technical, and commissioning record "
        "as it stands on July 14, 2025, NOTHING ON THE RECORD STANDS IN THE WAY of issuing Permission to Operate on August 4, 2025. "
        "All governing technical standards, tariff requirements, executed agreement covenants, inspection sign-offs, and witness testing "
        "milestones within the Program Office's purview have been fully satisfied. Corwyn Realty Partners has no outstanding cure items, "
        "financial defaults, or submittals to settle."
    )
    r_box_text.font.size = Pt(10)
    
    # Section 2: Jurisdictional Boundaries & Matters Under Separate Review
    h2 = doc.add_paragraph()
    h2.paragraph_format.space_before = Pt(8)
    h2.paragraph_format.space_after = Pt(4)
    r_h2 = h2.add_run("2. JURISDICTIONAL SCOPE AND MATTERS UNDER SEPARATE REVIEW")
    r_h2.bold = True
    r_h2.font.size = Pt(11.5)
    r_h2.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    
    p_sc = doc.add_paragraph()
    p_sc.add_run(
        "In accordance with established program governance and standard operating procedures, four specific engineering and queue matters "
        "are under separate review by specialized groups within Alleniom Utilities and are expressly outside the scope of this Program Office memorandum. "
        "Nothing else is under separate review. Specifically:"
    )
    
    sep_matters = [
        ("Installation, configuration, and commissioning tests of Company RTU and POI recloser:",
         "These field and telemetry activities are under separate review and administration by SCADA/EMS Engineering (Marcus Deele) and Distribution Protection Engineering (Nolan Achterberg, P.E.). As reflected in the project commissioning checklist (Doc no. CX-CW-01 Rev 2), SCADA/EMS Engineering completed and accepted the end-to-end RTU point-to-point test and verified points at SCADA on 07/08/2025 per TCS-02 §3.6 and §6. Distribution Protection Engineering verified and accepted POI recloser site acceptance items 1 through 7 on 07/08/2025 per DPS-07 §6.2."),
        ("POI recloser settings and protection coordination study:",
         "Protection settings and the underlying coordination study are developed, issued, and retained by Distribution Protection Engineering outside these records. Nolan Achterberg, P.E., issued the settings sheet and DER-side protection review sign-off on 06/18/2025 pursuant to DPS-07 §5.1 and §4.3."),
        ("Queue position and queue reporting:",
         "Administrative tracking of the site's queue position is maintained by Meera Vellanki (Manager, Interconnection Studies) under the weekly queue reports. Corwyn Office Complex PV (Application PXA-2023-0629, queue date 07/11/2023) is in good standing and classified at status 'commissioning' in the Active Queue Report as of 07/14/2025."),
        ("System impact study and conditions:",
         "The system impact study and its associated technical conditions are retained and administered by Ivo Grantham's DER Planning Group outside these records. All study conditions requiring pre-parallel verification were incorporated into the Interconnection Service Agreement and successfully validated.")
    ]
    
    for title, desc in sep_matters:
        p_m = doc.add_paragraph()
        p_m.paragraph_format.left_indent = Inches(0.25)
        p_m.paragraph_format.space_after = Pt(3)
        r_t = p_m.add_run(f"•  {title} ")
        r_t.bold = True
        p_m.add_run(desc)
        
    # Section 3: Engineering Basis & Comprehensive Record Audit
    h3 = doc.add_paragraph()
    h3.paragraph_format.space_before = Pt(8)
    h3.paragraph_format.space_after = Pt(4)
    r_h3 = h3.add_run("3. DETAILED ENGINEERING BASIS & RECORD AUDIT (AS OF 07/14/2025)")
    r_h3.bold = True
    r_h3.font.size = Pt(11.5)
    r_h3.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    
    p_aud = doc.add_paragraph()
    p_aud.add_run(
        "A rigorous, item-by-item audit of the project documentation was conducted against the conditions precedent for Permission to Operate set forth in "
        "Article 6.2 of the Interconnection Service Agreement (ISA-Corwyn-Office-Complex), DIS-01 Rev 4, TCS-02, DPS-07 Rev 2, and APUC Electric Tariff Section 12. "
        "The evidentiary status of each requirement as of July 14, 2025, is tabulated below:"
    )
    
    # Audit Table
    audit_data = [
        ("Interconnection Service Agreement (ISA)", "ISA-Corwyn-Office-Complex; Tariff §12.6", "Executed 09/12/2024 by Dana Whitcomb (VP Dist. Ops) and Nadia Ferreira-Holt (CRP). Governs 700 kW ac export on Feeder ALN-072.", "SATISFIED"),
        ("AHJ Electrical Permit & Final Approval", "City of Wrenford Dept. of Inspections; Permit WEP-25-0317; NEC 2023", "Permit issued 05/27/2025. Rough-ins approved 06/03, 06/09, 06/16, 06/23. Certificate of Final Approval signed 07/02/2025 by Chief Inspector Dolores Achebe with zero corrections.", "SATISFIED"),
        ("Inverter Equipment Certification & Listing", "CEL-2025-Q2; DIS-01 §2, §3.6; ENG-PRC-014 §4.1", "Five Vexlar VX-140C inverters (140 kW ac each, 700 kW total) verified on CEL-2025-Q2 Inverters tab, row 18. Certificate of Conformance VX-CC-25-0522 (UL 1741-SB; IEEE 1547-2018 Cat. III) on file.", "SATISFIED"),
        ("Witness Test Determination & Conduct", "ENG-PRC-014 Rev 3 §4.1-§4.3; IEEE 1547.1-2020", "Witness test required because SWBD-PV breakers are not on CEL. Test conducted 07/08/2025 under switching order DO-2025-0677 by M. Halbrook, P.E. Record WT-0629-01 signed; all trip & ride-through tests PASSED.", "SATISFIED"),
        ("Anti-Islanding & Cease-to-Energize", "ISA §8.2; DPS-07 §5.1; WT-0629-01 Sheet 6", "Tested under 608 kW export on 07/08/2025. POI recloser opened: inverters cleared in 0.39-0.46 s (limit 2.0 s). Reconnection delay verified at 301-304 s (minimum 300 s).", "SATISFIED"),
        ("Revenue Metering Installation & Verification", "ISA §5.1, §7.1; TCS-02", "Utility revenue meter RM-0629 (13.2 kV primary metering) set and tested by Alleniom Metering on 07/08/2025; delivered and received registers verified active.", "SATISFIED"),
        ("Telemetry Installation & End-to-End Validation", "TCS-02 §3.6, §6; ISA §7.2", "Company RTU installed on POI pole; point-to-point test accepted and SCADA points verified by Marcus Deele (SCADA/EMS Engineering) on 07/08/2025.", "SATISFIED"),
        ("SOC Live Telemetry Confirmation", "TCS-02 §5; ISA §6.2, §7.2; SOC PTO-Hold Log", "Live telemetry confirmed active at the SOC display by Shift Supervisor Lena Kovalchuk on 07/08/2025. Facility is clean; NOT listed on SOC PTO-Hold Log.", "SATISFIED"),
        ("Commercial Payments & Ledger Status", "Tariff §12.5; Construction WO Payment Ledger", "Project has no outstanding balance, unpaid CWO invoices, or financial holds. Zero ledger entries in default as of 07/14/2025.", "SATISFIED"),
        ("Formal Customer Request for PTO", "ISA §6.2; Corwyn Written Request (07/10/2025)", "Written request submitted 07/10/2025 by Nadia Ferreira-Holt, Director of Property Operations, requesting PTO effective 08/04/2025.", "SATISFIED")
    ]
    
    table = doc.add_table(rows=len(audit_data) + 1, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    
    t_widths = [Inches(1.8), Inches(1.3), Inches(2.5), Inches(0.9)]
    t_headers = ["Audit Item", "Governing Standard", "Record Finding (07/14/2025)", "Status"]
    
    for c_idx, cell in enumerate(table.rows[0].cells):
        cell.width = t_widths[c_idx]
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=70, bottom=70, left=70, right=70)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(t_headers[c_idx])
        run.bold = True
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        
    for r_idx, (item, std, finding, status) in enumerate(audit_data):
        row = table.rows[r_idx + 1]
        for c_idx, text_val in enumerate([item, std, finding, status]):
            cell = row.cells[c_idx]
            cell.width = t_widths[c_idx]
            bg_col = "FFFFFF" if r_idx % 2 == 0 else "F9FBFD"
            set_cell_background(cell, bg_col)
            set_cell_margins(cell, top=50, bottom=50, left=70, right=70)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(text_val)
            run.font.size = Pt(8.5)
            if c_idx == 0:
                run.bold = True
            elif c_idx == 3:
                run.bold = True
                run.font.color.rgb = RGBColor(0x00, 0x66, 0x22) # Green
                
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    
    # Section 4: Operational Sequencing for Go-Live on August 4, 2025
    h4 = doc.add_paragraph()
    h4.paragraph_format.space_before = Pt(8)
    h4.paragraph_format.space_after = Pt(4)
    r_h4 = h4.add_run("4. OPERATIONAL ACTIONS AND RESPONSIBILITIES FOR AUGUST 4, 2025")
    r_h4.bold = True
    r_h4.font.size = Pt(11.5)
    r_h4.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    
    p_op = doc.add_paragraph()
    p_op.add_run(
        "Because nothing on the record stands in the way of PTO issuance, no corrective actions, cure filings, or deficiency remediations "
        "are required from Corwyn Realty Partners or utility engineering groups prior to August 4, 2025. "
        "The remaining actions are standard day-of-energization operational steps governing first parallel operation under the executed agreement and operating standards:"
    )
    
    actions = [
        ("Action 1: Formal Issuance of Permission to Operate Letter",
         "Responsible Party: Lena Kovalchuk / SOC (with DER Program Office coordination).",
         "Timing: On or before morning of August 4, 2025.",
         "Details: SOC issues the formal written Permission to Operate notice to Corwyn Realty Partners (attention: Nadia Ferreira-Holt, Director of Property Operations) authorizing commercial parallel operation pursuant to ISA Article 6.2."),
        ("Action 2: Operational Dispatch Coordination and Contact Verification",
         "Responsible Party: Corwyn Realty Partners Operating Representative & SOC Generation Dispatch Desk.",
         "Timing: August 4, 2025, prior to closing the POI recloser.",
         "Details: In accordance with ISA Article 8.1, operating representatives establish direct communication. Corwyn's 24/7 operating representative is confirmed as the Property Management Office at (612) 555-0827. Corwyn confirms that on-site personnel and contractor Brantley Electric are ready for live parallel operation."),
        ("Action 3: Supervised First Parallel Operation via SCADA",
         "Responsible Party: System Operations Center (SOC Dispatch) & Distribution Operations.",
         "Timing: August 4, 2025, during the scheduled switching window.",
         "Details: Pursuant to ISA Article 6.3 and DPS-07 §6.3, the first parallel operation after PTO is observed and executed under SCADA supervision by the SOC. The SOC operator verifies live bus voltage, synchronism check supervision (Device 25), and issues the close command to the utility POI recloser. Generation telemetry (active power, reactive power, feeder voltage, and recloser status) is monitored in real-time as the five inverters ramp output.")
    ]
    
    for act_title, resp, tim, det in actions:
        p_act = doc.add_paragraph()
        p_act.paragraph_format.left_indent = Inches(0.2)
        p_act.paragraph_format.space_after = Pt(2)
        r_at = p_act.add_run(f"•  {act_title}\n")
        r_at.bold = True
        r_at.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
        p_act.add_run(f"   {resp}\n").bold = True
        p_act.add_run(f"   {tim}\n").italic = True
        p_act.add_run(f"   {det}")
        
    # Section 5: Reviewing Engineer Recommendation & Sign-Off Block
    h5 = doc.add_paragraph()
    h5.paragraph_format.space_before = Pt(8)
    h5.paragraph_format.space_after = Pt(4)
    r_h5 = h5.add_run("5. REVIEWING ENGINEER RECOMMENDATION AND FORMAL SIGN-OFF")
    r_h5.bold = True
    r_h5.font.size = Pt(11.5)
    r_h5.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
    
    p_rec = doc.add_paragraph()
    p_rec.add_run(
        "CONCLUSION: The DER Program Office confirms that all technical, safety, operational, and documentary prerequisites "
        "for the Corwyn Office Complex PV facility (PXA-2023-0629) are fully met on the record as of July 14, 2025. "
        "The System Operations Center is advised that Permission to Operate may issue on August 4, 2025, as scheduled, "
        "and first parallel operation may proceed under SOC SCADA supervision in accordance with the executed Interconnection Service Agreement."
    )
    
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    
    # Signature Block Table
    sig_table = doc.add_table(rows=1, cols=2)
    sig_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_table.autofit = False
    
    c_left, c_right = sig_table.rows[0].cells[0], sig_table.rows[0].cells[1]
    c_left.width = Inches(3.2)
    c_right.width = Inches(3.3)
    set_cell_margins(c_left, top=60, bottom=60, left=60, right=60)
    set_cell_margins(c_right, top=60, bottom=60, left=60, right=60)
    
    p_sl = c_left.paragraphs[0]
    p_sl.paragraph_format.space_after = Pt(2)
    p_sl.add_run("PREPARED AND SUBMITTED BY:\n\n").font.size = Pt(9.0)
    p_sl.add_run("/s/ M. Halbrook, P.E.\n").bold = True
    p_sl.add_run("M. Halbrook, P.E.\n").bold = True
    p_sl.add_run("Reviewing Field Engineer, DER Program Office\nAlleniom DER Field Engineering (AFE-1042)\nAlleron Professional Engineer License #PE-1042\nDate: 07/14/2025\n").font.size = Pt(8.5)
    
    p_sr = c_right.paragraphs[0]
    p_sr.paragraph_format.space_after = Pt(2)
    p_sr.add_run("CONCURRENCE AND ACKNOWLEDGMENT:\n\n").font.size = Pt(9.0)
    p_sr.add_run("/s/ S. Rennick\n").bold = True
    p_sr.add_run("S. Rennick\n").bold = True
    p_sr.add_run("Commissioning Coordinator, DER Program Office\nAlleniom Utilities — Distribution Operations\nDate: 07/14/2025\n").font.size = Pt(8.5)

    doc.save('/filesystem/Corwyn_PTO_Memo.docx')
    print("Successfully built /filesystem/Corwyn_PTO_Memo.docx")

if __name__ == '__main__':
    build_memo()
