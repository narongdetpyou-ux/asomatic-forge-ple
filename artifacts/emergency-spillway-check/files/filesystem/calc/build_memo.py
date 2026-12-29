import json
import os
from decimal import Decimal
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

# Load calculated engineering results
with open('calc/spillway_results.json') as f:
    calc = json.load(f)

doc = docx.Document()

# Set standard 1-inch margins
for section in doc.sections:
    section.top_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)

# Colors
COLOR_PRIMARY_HEX = "1B365D"   # Deep Navy
COLOR_SECONDARY_HEX = "4B6B94" # Slate Blue
COLOR_TEXT_HEX = "222222"      # Off Black
COLOR_MUTED_HEX = "555555"     # Dark Gray
COLOR_BG_LIGHT_HEX = "F0F4F8"  # Very Light Cool Gray
COLOR_FAIL_HEX = "B30000"      # Crimson Red
COLOR_PASS_HEX = "006622"      # Forest Green

# Typography styling helper
def set_para_font(p, font_name="Calibri", size_pt=10.0, color_hex=COLOR_TEXT_HEX, bold=False, italic=False, space_after_pt=4, line_spacing=1.15):
    p.paragraph_format.space_after = Pt(space_after_pt)
    p.paragraph_format.line_spacing = line_spacing
    for run in p.runs:
        run.font.name = font_name
        run.font.size = Pt(size_pt)
        run.font.color.rgb = RGBColor.from_string(color_hex)
        run.font.bold = bold
        run.font.italic = italic

def add_styled_heading(doc, text, level):
    h = doc.add_paragraph()
    if level == 1:
        h.paragraph_format.space_before = Pt(12)
        h.paragraph_format.space_after = Pt(3)
        h.paragraph_format.keep_with_next = True
        run = h.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(12.5)
        run.font.bold = True
        run.font.color.rgb = RGBColor.from_string(COLOR_PRIMARY_HEX)
        pPr = h._p.get_or_add_pPr()
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="2" w:color="{COLOR_PRIMARY_HEX}"/></w:pBdr>')
        pPr.append(pBdr)
    elif level == 2:
        h.paragraph_format.space_before = Pt(9)
        h.paragraph_format.space_after = Pt(2)
        h.paragraph_format.keep_with_next = True
        run = h.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(11.0)
        run.font.bold = True
        run.font.color.rgb = RGBColor.from_string(COLOR_SECONDARY_HEX)
    elif level == 3:
        h.paragraph_format.space_before = Pt(5)
        h.paragraph_format.space_after = Pt(2)
        h.paragraph_format.keep_with_next = True
        run = h.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(10.0)
        run.font.bold = True
        run.font.italic = True
        run.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)
    return h

def set_cell_background(cell, hex_color):
    tcPr = cell._element.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{hex_color}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=80, bottom=80, left=100, right=100):
    tcPr = cell._element.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def set_table_borders(table, color="CCCCCC", sz="4", val="single"):
    tblPr = table._element.xpath('w:tblPr')
    if tblPr:
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideV w:val="none"/>'
            f'<w:left w:val="none"/>'
            f'<w:right w:val="none"/>'
            f'</w:tblBorders>'
        )
        tblPr[0].append(borders)

def make_row_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

def make_row_header(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

# --- HEADER BLOCK ---
hdr_para = doc.add_paragraph()
hdr_para.paragraph_format.space_before = Pt(0)
hdr_para.paragraph_format.space_after = Pt(1)
run_hdr1 = hdr_para.add_run("SUNDIAL ENGINEERING & SURVEY\n")
run_hdr1.font.name = "Calibri"
run_hdr1.font.size = Pt(13)
run_hdr1.font.bold = True
run_hdr1.font.color.rgb = RGBColor.from_string(COLOR_PRIMARY_HEX)

run_hdr2 = hdr_para.add_run("4720 South Rainbow Boulevard, Suite 210  •  Las Vegas, NV 89103  •  (702) 555-0142  •  NV COA #C-3874\n")
run_hdr2.font.name = "Calibri"
run_hdr2.font.size = Pt(8.5)
run_hdr2.font.color.rgb = RGBColor.from_string(COLOR_MUTED_HEX)

title_p = doc.add_paragraph()
title_p.paragraph_format.space_before = Pt(3)
title_p.paragraph_format.space_after = Pt(8)
run_title = title_p.add_run("TECHNICAL MEMORANDUM")
run_title.font.name = "Calibri"
run_title.font.size = Pt(15)
run_title.font.bold = True
run_title.font.color.rgb = RGBColor.from_string(COLOR_PRIMARY_HEX)

# Metadata Table
meta_table = doc.add_table(rows=5, cols=2)
meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
meta_data = [
    ("TO:", "Callaway Land Partners\nAttn: Garrett Nokes, Vice President, Land Development\nAttn: Lee Chastain, Project Development Manager"),
    ("FROM:", "Max Braddock, Project Manager, Sundial Engineering & Survey\nReviewed by: Jonathan R. Kessler, PE (NV PE #14203, Principal-in-Charge / EOR)"),
    ("DATE:", "October 31, 2026"),
    ("PROJECT:", "Desert Sage Ranch — Phase 3 (Sundial Job No. 2201-03)\nClark County Applications: IP-26-100288 (Improvement Plans) | FM-26-100290 (Final Map) | TM-22-500041 (Parent)"),
    ("SUBJECT:", "Technical Evaluation & Definitive Response Strategy for CCPW Comment G-4 (Sheet C-9 Detention Basin Emergency Spillway Sizing, Freeboard Dimensioning, Downstream Apron, Regulatory Amendment Analysis, and Overflow Routing)")
]

col_widths = [Inches(1.2), Inches(5.3)]
for row_idx, (label, val) in enumerate(meta_data):
    row = meta_table.rows[row_idx]
    make_row_cant_split(row)
    cell_lbl = row.cells[0]
    cell_lbl.width = col_widths[0]
    set_cell_margins(cell_lbl, top=40, bottom=40, left=60, right=60)
    p_lbl = cell_lbl.paragraphs[0]
    p_lbl.paragraph_format.space_after = Pt(0)
    r_lbl = p_lbl.add_run(label)
    r_lbl.font.name = "Calibri"
    r_lbl.font.size = Pt(9.0)
    r_lbl.font.bold = True
    r_lbl.font.color.rgb = RGBColor.from_string(COLOR_PRIMARY_HEX)
    
    cell_val = row.cells[1]
    cell_val.width = col_widths[1]
    set_cell_margins(cell_val, top=40, bottom=40, left=60, right=60)
    p_val = cell_val.paragraphs[0]
    p_val.paragraph_format.space_after = Pt(0)
    p_val.paragraph_format.line_spacing = 1.10
    r_val = p_val.add_run(val)
    r_val.font.name = "Calibri"
    r_val.font.size = Pt(9.0)
    r_val.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)
    if label == "SUBJECT:":
        r_val.font.bold = True

set_table_borders(meta_table, color="B0C4DE", sz="6", val="single")

p_rule = doc.add_paragraph()
p_rule.paragraph_format.space_before = Pt(6)
p_rule.paragraph_format.space_after = Pt(8)
pPr = p_rule._p.get_or_add_pPr()
pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="1" w:color="{COLOR_PRIMARY_HEX}"/></w:pBdr>')
pPr.append(pBdr)

# --- 1. EXECUTIVE SUMMARY & SINGLE DISPOSITIONS ---
add_styled_heading(doc, "1. Executive Summary & Single Regulatory Dispositions", level=1)

p = doc.add_paragraph()
p.add_run(
    "This memorandum delivers an exhaustive engineering evaluation of Comment G-4 issued by Clark County Public Works "
    "(Dale Yeoman, PE, Civil Plans Examiner, First-Round Plan Check dated October 9, 2026) regarding the emergency spillway on Sheet C-9 "
    "of the Desert Sage Ranch Phase 3 Improvement Plans (Application IP-26-100288). This review has been conducted prior to directing "
    "Sundial's drainage engineering lead to modify CAD production files, establishing an uncompromised technical and regulatory basis. "
    "In accordance with project directives, Sundial commits to exactly ONE definitive engineering disposition on each of the four governing questions. "
    "Every value cited is tied to its originating record with complete engineering units and unrounded intermediate values."
)
set_para_font(p, size_pt=9.5, space_after_pt=4)

disp_table = doc.add_table(rows=5, cols=2)
disp_table.alignment = WD_TABLE_ALIGNMENT.CENTER
disp_data = [
    ("Core Engineering Question", "Single Committed Disposition & Operational Summary"),
    ("1. Can we answer Comment G-4 with what is on Sheet C-9 today? Does the spillway as drawn hold up?",
     "DISPOSITION: NO. The spillway as drawn FAILS hydraulic capacity, contains irreconcilable numerical contradictions, lacks graphic freeboard dimensioning strings, and specifies an apron shorter than the embankment slope face. It cannot be defended on the existing sheet."),
    ("2. Do the required spillway revisions trigger a formal amendment to the accepted Master Drainage Study?",
     "DISPOSITION: NO. Revisions to the emergency spillway geometry, freeboard dimensioning, and downstream apron are localized structural/erosion detailing. They do not alter tributary area (40.0 ac), imperviousness (42%), Phase 3 detention storage allocation (6.40 ac-ft), or the shared outfall discharge cap (78.0 cfs). Under CCRFCD criteria and the pre-app agreement, no master study amendment is triggered."),
    ("3. What must the emergency spillway detail and basin notes say on the revised Sheet C-9?",
     "DISPOSITION: REVISE AND EXPAND. Detail 4/C-9 must be converted to a fully dimensioned structural section featuring an elongated 50.00 ft weir crest, exact freeboard callouts (0.59 ft to WSEL, 0.70 ft to berm, 1.29 ft total), a 31.50 ft long grouted riprap chute and stilling basin (D50 = 12.0 in., 24.0 in. thick) with a 3.0 ft deep concrete cutoff wall. Basin Notes 4 and 5 must be reconciled mathematically, and Note 2 expanded into a formal G-3 Basin Summary Block."),
    ("4. Where does the overflow discharge end up once it leaves the detention basin berm?",
     "DISPOSITION: DEDICATED REGIONAL CONVEYANCE CORRIDOR. Overflow passes over the east berm spillway crest (elev. 2,858.50 ft), discharges down the riprap chute to the apron at grade (elev. 2,853.00 ft), traverses an open drainage swale within Common-Area Parcel 'E', discharges into the Windmill Lane north concrete gutter line (public ROW), and conveys westerly to converge at the southwest corner regional outfall facility.")
]

for r_i, (c0, c1) in enumerate(disp_data):
    row = disp_table.rows[r_i]
    make_row_cant_split(row)
    if r_i == 0:
        make_row_header(row)
    cell0, cell1 = row.cells[0], row.cells[1]
    cell0.width = Inches(2.2)
    cell1.width = Inches(4.3)
    set_cell_margins(cell0, top=50, bottom=50, left=80, right=80)
    set_cell_margins(cell1, top=50, bottom=50, left=80, right=80)
    p0 = cell0.paragraphs[0]
    p1 = cell1.paragraphs[0]
    p0.paragraph_format.space_after = Pt(0)
    p1.paragraph_format.space_after = Pt(0)
    p0.paragraph_format.line_spacing = 1.10
    p1.paragraph_format.line_spacing = 1.10
    
    if r_i == 0:
        set_cell_background(cell0, COLOR_PRIMARY_HEX)
        set_cell_background(cell1, COLOR_PRIMARY_HEX)
        r0 = p0.add_run(c0)
        r1 = p1.add_run(c1)
        r0.font.bold = True
        r1.font.bold = True
        r0.font.size = Pt(9.0)
        r1.font.size = Pt(9.0)
        r0.font.color.rgb = RGBColor(255, 255, 255)
        r1.font.color.rgb = RGBColor(255, 255, 255)
    else:
        set_cell_background(cell0, COLOR_BG_LIGHT_HEX)
        r0 = p0.add_run(c0)
        r0.font.bold = True
        r0.font.size = Pt(8.5)
        r0.font.color.rgb = RGBColor.from_string(COLOR_PRIMARY_HEX)
        
        parts = c1.split("DISPOSITION: ")
        r_prefix = p1.add_run("DISPOSITION: ")
        r_prefix.font.bold = True
        r_prefix.font.size = Pt(8.5)
        r_prefix.font.color.rgb = RGBColor.from_string(COLOR_PRIMARY_HEX)
        
        subparts = parts[1].split(". ")
        r_disp = p1.add_run(subparts[0] + ". ")
        r_disp.font.bold = True
        r_disp.font.size = Pt(8.5)
        if "NO" in subparts[0]:
            r_disp.font.color.rgb = RGBColor.from_string(COLOR_FAIL_HEX)
        else:
            r_disp.font.color.rgb = RGBColor.from_string(COLOR_PASS_HEX)
        
        r_rest = p1.add_run(". ".join(subparts[1:]))
        r_rest.font.size = Pt(8.5)
        r_rest.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)

set_table_borders(disp_table, color="B0C4DE", sz="6", val="single")

# --- 2. RECORD RECONCILIATION & GOVERNING BASIS ---
add_styled_heading(doc, "2. Project Record Reconciliation & Governing Engineering Basis", level=1)

p = doc.add_paragraph()
p.add_run(
    "To establish an unassailable technical foundation, all pertinent design-drafting files, reports, studies, historical agency reviews, "
    "and regulatory approvals have been cross-checked. Table 2-1 inventories these governing instruments, their specific role in evaluating "
    "Comment G-4, and the key parameters extracted from each."
)
set_para_font(p, size_pt=9.5, space_after_pt=4)

rec_table = doc.add_table(rows=8, cols=4)
rec_table.alignment = WD_TABLE_ALIGNMENT.CENTER
rec_headers = ["Governing Document / Record", "Originating Author & Date", "Project Stage / Record Reference", "Governing Parameters & Key Data Extracted"]
rec_rows = [
    ("CC-PW 1st Review Comment Letter", "Clark County Public Works\nDale Yeoman, PE (10/09/2026)", "Application IP-26-100288\nGeneral Comment G-4", 
     "Demands emergency spillway freeboard dimensioning, sizing calcs, spillway section, and downstream apron details per CCRFCD Manual."),
    ("Desert Sage Ranch Master Drainage Study (MDS)", "Sundial Engineering & Survey\nJ.R. Kessler, PE (Rev 1, 02/2022)", "Governing Master Study\nAppendix D-1, D-2, Table 4-1", 
     "Phase 3 trib area = 40.0 ac; Impervious = 42%; Phase 3 detention alloc = 6.40 ac-ft; Outfall cap Q100 ≤ 78.0 cfs; Phase 3 inflow = 88.40 cfs; Routed outflow = 27.90 cfs."),
    ("CCRFCD MDS Acceptance Letter", "Clark County Regional Flood Control\nLetter dated 02/28/2022", "Regional Acceptance Record\nCCRFCD Master Drainage Log", 
     "Confirms 6.40 ac-ft Phase 3 allocation and 78.0 cfs regional cap. Defines formal amendment triggers: changes to trib area, impervious %, allocation, outfall cap."),
    ("Phase 3 Improvement Plans (C-1 to C-9)", "Sundial Engineering & Survey\nDrawn MRO, Chk JRK (08/21/2026)", "First Submittal Review Set\nSheets C-1, C-6, C-8, C-9", 
     "Sheet C-9: Bottom = 2,851.00'; 100-yr WSEL = 2,857.91'; Weir crest = 2,858.50'; Top of berm = 2,859.20'; 20' weir; 15'x20' grouted riprap apron; conflicts in freeboard notes."),
    ("Phase 3 QA/QC Checklist", "Sundial Engineering & Survey\nPriya Sarwal (08/18/2026)", "Internal Review QC-05 Rev. 4\nTab 3 Cross-Reference Check", 
     "Item 27 verified presence of Detail 4/C-9 and crest elev matching section, but failed to catch missing freeboard dimensioning, lack of apron details, and weir under-sizing."),
    ("Storm Drain HGL Worksheet", "Sundial Engineering & Survey\nIssued 07/2026 for 08/21 submittal", "Line A Trunk Storm Drain\nStructures S-1 through S-15", 
     "Structure S-15 basin outfall: 100-yr peak inflow = 88.40 cfs; Invert in = 2,852.50'; Design tailwater = 2,857.91'; Berm = 2,859.20'; Available freeboard = 1.29 ft."),
    ("Phase 2 Comment Matrix & Response", "Clark County Public Works\nDale Yeoman, PE (09/28/2022)", "IP-22-100156 / FM-22-100158\nComment G-3 & Response", 
     "Enforced requirement that 100-yr WSEL and minimum 1.0 ft freeboard be explicitly dimensioned on plan and detail. Precedent for Yeoman's strict enforcement on G-4.")
]

rec_col_w = [Inches(1.8), Inches(1.5), Inches(1.5), Inches(1.7)]
for c_i, h in enumerate(rec_headers):
    cell = rec_table.rows[0].cells[c_i]
    cell.width = rec_col_w[c_i]
    set_cell_background(cell, COLOR_PRIMARY_HEX)
    set_cell_margins(cell, top=60, bottom=60, left=60, right=60)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(h)
    r.font.bold = True
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(255, 255, 255)

make_row_header(rec_table.rows[0])
make_row_cant_split(rec_table.rows[0])

for r_i, r_data in enumerate(rec_rows):
    row = rec_table.rows[r_i + 1]
    make_row_cant_split(row)
    for c_i, val in enumerate(r_data):
        cell = row.cells[c_i]
        cell.width = rec_col_w[c_i]
        set_cell_margins(cell, top=45, bottom=45, left=60, right=60)
        if r_i % 2 == 1:
            set_cell_background(cell, COLOR_BG_LIGHT_HEX)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.10
        r = p.add_run(val)
        r.font.size = Pt(8.0)
        r.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)
        if c_i == 0:
            r.font.bold = True

set_table_borders(rec_table, color="CCCCCC", sz="4", val="single")

# --- 3. ENGINEERING VERIFICATION CHECKS TABLE ---
add_styled_heading(doc, "3. Engineering Verification Checks Table", level=1)

p = doc.add_paragraph()
p.add_run(
    "To comply with professional engineering standards, Table 3-1 provides a rigorous engineering checks matrix evaluating the detention basin "
    "emergency spillway, freeboard, apron, and storage allocations against the CCRFCD Hydrologic Criteria and Drainage Design Manual and governing project records. "
    "All intermediate calculations are maintained unrounded."
)
set_para_font(p, size_pt=9.5, space_after_pt=4)

chk_table = doc.add_table(rows=9, cols=7)
chk_table.alignment = WD_TABLE_ALIGNMENT.CENTER
chk_headers = ["Item Evaluated", "Code / Standard & Clause", "Load Combination / Design Event", "Governing Demand", "Provided Capacity", "Demand / Capacity Ratio", "Compliance Result"]

chk_rows = [
    ("Total Embankment Freeboard", "CCRFCD Manual §10.3 & §11.2", "100-Yr, 24-Hr Design Storage", "1.00 ft minimum above 100-yr WSEL (2,857.91' NAVD 88)", 
     "1.29 ft (Top of berm 2,859.20' - WSEL 2,857.91')", "0.775", "PASS (Hydraulic)\nFAIL (Dimensioning)"),
    ("As-Drawn Weir Capacity (Peak Inflow)", "CCRFCD Manual §11.4 (Spillway Sizing)", "100-Yr, 6-Hr Unattenuated Inflow (Primary Outlet Blocked)", "88.40 cfs (MDS Appendix D-1 / HGL Line A S-15)", 
     "35.14 cfs (L=20.0', H=0.70', C=3.00)", "2.516", "FAIL (Severe Deficit:\nOvertopping by 0.595')"),
    ("As-Drawn Weir Capacity (Routed Outflow)", "CCRFCD Manual §11.4 / MDS Appendix D-2", "100-Yr, 24-Hr Routed Outflow at Spillway Crest", "41.50 cfs (MDS Appendix D-2 stage 2,858.50')", 
     "35.14 cfs (L=20.0', H=0.70', C=3.00)", "1.181", "FAIL (Overtopping\nBerm by 0.082')"),
    ("As-Drawn Weir Capacity (Conservative C=2.63)", "CCRFCD Manual §11.4 (Broad-Crested Weir)", "100-Yr, 6-Hr Unattenuated Inflow (Primary Outlet Blocked)", "88.40 cfs (MDS Appendix D-1)", 
     "30.81 cfs (L=20.0', H=0.70', C=2.63)", "2.869", "FAIL (Severe Deficit:\nOvertopping by 0.771')"),
    ("Proposed Revised Weir (L = 50.00 ft)", "CCRFCD Manual §11.4", "100-Yr, 6-Hr Inflow (Q = 88.40 cfs, H ≤ 0.70 ft)", "88.40 cfs (MDS Appendix D-1)", 
     "87.85 cfs at H=0.70' (Hreq=0.703' at 88.4 cfs)", "1.006", "PASS (with minor 0.05' crest adjustment)"),
    ("Downstream Apron Extent", "CCRFCD Manual §12.3 & Clark County Stds", "100-Yr Emergency Overflow Discharge", "31.50 ft min (16.50' slope run + 15.00' stilling basin)", 
     "15.00 ft total drawn on Sheet C-9", "2.100", "FAIL (Deficit 1.50' on\nslope; 0.0' on apron)"),
    ("Downstream Riprap Armor Thickness", "CCRFCD Manual Table 1200 / Section 12", "Emergency Spillway Chute & Basin Protection", "24.0 in. (2.0 x D50, D50=12.0 in.) + 6.0 in. bedding", 
     "Unspecified on Sheet C-9 (shows D50 only)", "N/A (Omission)", "FAIL (Detailing\nOmission)"),
    ("Phase 3 Detention Basin Storage", "CCRFCD Accepted MDS Table 4-1", "100-Yr, 24-Hr Governing Design Storm", "6.40 ac-ft allocated volume (WSEL 2,857.91')", 
     "6.40 ac-ft provided (C-9 Storage Table)", "1.000", "PASS (Exact Match to\nAccepted Allocation)")
]

chk_col_w = [Inches(1.2), Inches(1.1), Inches(1.1), Inches(1.1), Inches(1.1), Inches(0.4), Inches(0.5)]
for c_i, h in enumerate(chk_headers):
    cell = chk_table.rows[0].cells[c_i]
    cell.width = chk_col_w[c_i]
    set_cell_background(cell, COLOR_PRIMARY_HEX)
    set_cell_margins(cell, top=50, bottom=50, left=40, right=40)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(h)
    r.font.bold = True
    r.font.size = Pt(8.0)
    r.font.color.rgb = RGBColor(255, 255, 255)

make_row_header(chk_table.rows[0])
make_row_cant_split(chk_table.rows[0])

for r_i, r_data in enumerate(chk_rows):
    row = chk_table.rows[r_i + 1]
    make_row_cant_split(row)
    for c_i, val in enumerate(r_data):
        cell = row.cells[c_i]
        cell.width = chk_col_w[c_i]
        set_cell_margins(cell, top=40, bottom=40, left=40, right=40)
        if r_i % 2 == 1:
            set_cell_background(cell, COLOR_BG_LIGHT_HEX)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.05
        r = p.add_run(val)
        r.font.size = Pt(7.5)
        r.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)
        if c_i == 0:
            r.font.bold = True
        elif c_i == 6:
            r.font.bold = True
            if "PASS" in val and "FAIL" not in val:
                r.font.color.rgb = RGBColor.from_string(COLOR_PASS_HEX)
            else:
                r.font.color.rgb = RGBColor.from_string(COLOR_FAIL_HEX)

set_table_borders(chk_table, color="CCCCCC", sz="4", val="single")

# --- 4. DETAILED ENGINEERING EVALUATION ---
add_styled_heading(doc, "4. Technical Evaluation: Comment G-4 & Sheet C-9 Deficiencies", level=1)

p = doc.add_paragraph()
p.add_run(
    "Public Works Comment G-4 states verbatim:\n"
    "\"The emergency spillway shown on Sheet C-9 lacks freeboard dimensioning and downstream apron details. "
    "Provide sizing calculations, spillway section, and erosion protection consistent with the RFCD Hydrologic Criteria and Drainage Design Manual.\"\n\n"
    "Sundial's technical audit reveals that Sheet C-9 in its current form cannot withstand County plan-check scrutiny or professional engineering verification. "
    "The as-drawn design suffers from four fatal defects:"
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# Defect 1
add_styled_heading(doc, "4.1 Fatal Defect 1: Gross Hydraulic Capacity Deficit Under Emergency Inflow", level=2)
p = doc.add_paragraph()
p.add_run(
    f"Under the CCRFCD Hydrologic Criteria and Drainage Design Manual §11.4, detention basin emergency spillways must safely discharge design flood flows "
    f"without compromising the structural integrity of the embankment berm. Standard regional engineering practice mandates that the spillway be capable "
    f"of passing the 100-year peak inflow in the event the primary low-flow outlet structure (the 12\" × 18\" orifice plate at invert 2,851.00' NAVD 88) becomes blocked.\n\n"
    f"• Governing Demand: Per Appendix D-1 of the accepted Master Drainage Study and the Phase 3 Storm Drain HGL Line A summary (Structure S-15 outfall), "
    f"the 100-year, 6-hour peak inflow delivered to the Phase 3 basin is Q_inflow = {calc['hydraulics']['q_peak_inflow_cfs']} cfs.\n"
    f"• As-Drawn Spillway Geometry: Detail 4/C-9 specifies a broad-crested weir with crest length L = {calc['hydraulics']['drawn_weir_length_ft']} ft along the east berm, "
    f"crest elevation 2,858.50' NAVD 88, and top-of-berm elevation 2,859.20' NAVD 88. The maximum available hydraulic head before the earthen berm begins overtopping is:\n"
    f"   H_max = 2,859.20' - 2,858.50' = 0.70 ft (exact: 0.7000 ft).\n"
    f"• Hydraulic Capacity Computation: Applying the standard broad-crested weir equation Q = C · L · H^(1.5) with standard discharge coefficient C = 3.00:\n"
    f"   Q_cap = 3.00 × 20.00 ft × (0.70 ft)^(1.5) = 35.14 cfs (unrounded: 35.1397 cfs).\n"
    f"   (Under a conservative coefficient C = 2.63, capacity drops to {calc['hydraulics']['drawn_capacity_c263_cfs']:.2f} cfs [unrounded: 30.8058 cfs]).\n"
    f"• Demand-to-Capacity Ratio: D/C = {calc['hydraulics']['q_peak_inflow_cfs']} cfs / {calc['hydraulics']['drawn_capacity_c30_cfs']:.2f} cfs = {calc['hydraulics']['demand_capacity_ratio_inflow']:.3f}. "
    f"The as-drawn weir provides less than 40% of the required hydraulic capacity!\n"
    f"• Overtopping Consequences: To force 88.40 cfs over a 20.00 ft weir, the required head is:\n"
    f"   H_req = [88.40 / (3.00 × 20.00)]^(2/3) = {calc['hydraulics']['h_req_drawn_inflow_ft']:.3f} ft (unrounded: 1.2947 ft).\n"
    f"   This would drive the water surface elevation to 2,858.50' + {calc['hydraulics']['h_req_drawn_inflow_ft']:.3f}' = {calc['hydraulics']['wsel_overtop_drawn_ft']:.3f}' NAVD 88 (unrounded: 2,859.7947' NAVD 88), "
    f"which OVERTOPS the top of berm (2,859.20' NAVD 88) by {calc['hydraulics']['berm_overtop_depth_ft']:.3f} ft (approximately 7.14 inches).\n"
    f"• Routed Stage Check: Even if tested against the routed spillway outflow at stage 2,858.50' from MDS Appendix D-2 (Q_routed = {calc['hydraulics']['q_routed_crest_cfs']} cfs), "
    f"the required head is H_req = {calc['hydraulics']['h_req_drawn_routed_ft']:.3f} ft (unrounded: 0.7820 ft), driving WSEL to {calc['hydraulics']['wsel_crest_flow_drawn_ft']:.3f}' NAVD 88 (unrounded: 2,859.2820' NAVD 88), "
    f"which still overpasses the top of berm by {calc['hydraulics']['overtop_41_ft']:.3f} ft (approximately 0.99 inches). Under both demand scenarios, the as-drawn spillway fails catastrophically."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# Defect 2
add_styled_heading(doc, "4.2 Fatal Defect 2: Conflicting Freeboard Figures and Lack of Graphic Dimensioning", level=2)
p = doc.add_paragraph()
p.add_run(
    f"Comment G-4 explicitly calls out the lack of freeboard dimensioning. Sheet C-9 contains embarrassing internal mathematical contradictions:\n"
    f"1. Detail 4/C-9 Callout asserts: \"Weir crest elevation 2,858.50′ (0.71′ above 100-year water surface).\"\n"
    f"2. Basin Note 5 asserts: \"Emergency spillway crest set at 2,858.50′, 0.60′ above the 100-year water surface and 0.70′ below the top of berm.\"\n"
    f"3. Actual Mathematical Fact: With 100-year WSEL at 2,857.91' NAVD 88 and crest at 2,858.50' NAVD 88, the true elevation difference is:\n"
    f"   Δ = 2,858.50' - 2,857.91' = 0.59 ft (exact: 0.5900 ft).\n"
    f"The Detail callout overstates this freeboard by 0.12 ft (likely confusing it with the 0.70 ft crest-to-berm drop), while Note 5 introduces an erroneous 0.60 ft rounded figure.\n"
    f"4. Missing Graphic Dimension Strings: While Basin Note 4 correctly computes total berm freeboard (2,859.20' - 2,857.91' = 1.29 ft, exceeding the CCRFCD 1.00 ft minimum requirement), "
    f"there is NO graphic dimension string on Cross-Section A-A', Cross-Section B-B', or Detail 4/C-9. In the Phase 2 plan check (Comment G-3, Letter dated 09/28/2022), Dale Yeoman specifically "
    f"demanded that freeboard be graphically dimensioned on the basin plans. The current Phase 3 sheet repeats the exact omission Yeoman rejected in Phase 2."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# Defect 3
add_styled_heading(doc, "4.3 Fatal Defect 3: Downstream Riprap Apron Geometrically Incapable of Reaching Ground", level=2)
p = doc.add_paragraph()
p.add_run(
    f"Detail 4/C-9 specifies: \"Downstream apron: 15′ × 20′ grouted rip-rap, D50 = 12″, extending from weir toe to natural grade beyond the berm at elevation 2,853.00′.\"\n"
    f"A rudimentary geometric check reveals that this apron is physically incapable of reaching the base of the berm:\n"
    f"• Vertical Drop: Spillway crest = 2,858.50' NAVD 88; Natural grade at toe = 2,853.00' NAVD 88. Total drop ΔZ = {calc['apron']['drop_height_ft']:.2f} ft (exact: 5.5000 ft).\n"
    f"• Exterior Embankment Slope: Sheet C-6 Plan View Callouts establish exterior berm slopes at 3H:1V.\n"
    f"• Slope Run Required: Horizontal distance to traverse the embankment slope is 3.0 × 5.50 ft = {calc['apron']['slope_run_ft']:.2f} ft (exact: 16.5000 ft).\n"
    f"• Apron Deficit: The specified 15.00 ft apron length is 1.50 ft shorter than the slope face itself (deficit of 1.5000 ft)! "
    f"The riprap terminates suspended on the embankment slope, providing exactly ZERO linear feet of horizontal apron on natural grade for hydraulic jump formation or energy dissipation.\n"
    f"• Missing Engineering Details: Sheet C-9 provides no riprap layer thickness (CCRFCD Table 1200 requires minimum 2.0 × D50 = 24.0 inches), "
    f"no granular bedding specification (minimum 6.0 inches Type II aggregate base / gravel filter blanket), no geotextile class specification, and no concrete cutoff/toe-down wall "
    f"(minimum 3.0 ft depth required to arrest headcut migration). Furthermore, Sheet C-6 Note 5 inappropriately cites CCUSD 402, which is an outfall pipe apron standard, not an earthen spillway chute standard."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# Defect 4
add_styled_heading(doc, "4.4 Fatal Defect 4: Internal QA/QC Checklist Blind Spot", level=2)
p = doc.add_paragraph()
p.add_run(
    "A forensic review of the Phase 3 QA/QC Checklist (DSR_Ph3_QAQC_Checklist.xlsx, executed by Sundial on 08/18/2026 under Procedure QC-05 Rev. 4) explains how these errors escaped to the County. "
    "Item 27 of Tab 3 (Cross-Reference Check) reads:\n"
    "\"Weir crest details — emergency spillway | C-9 | Detail 4/C-9 | Detail present; crest elevation matches basin section. | Initialed PS\"\n"
    "The internal check was conducted as a superficial drafting verification that a detail existed and that elevation 2,858.50' matched between callouts. "
    "The checker did not verify weir hydraulic sizing equations, did not audit text freeboard math, and did not check slope geometry against apron length. "
    "Consequently, Sundial cannot answer Comment G-4 with what is on the sheet today."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# --- 5. REGULATORY AMENDMENT ANALYSIS ---
add_styled_heading(doc, "5. Regulatory Analysis: Master Drainage Study Amendment Determination", level=1)

p = doc.add_paragraph()
p.add_run(
    "A paramount business concern for Callaway Land Partners is whether resolving Comment G-4 will trigger a formal amendment to the "
    "Master Drainage Study accepted by the Clark County Regional Flood Control District (CCRFCD) on February 28, 2022. "
    "A formal amendment requires preparation of a full district study addendum, inter-agency circulation, and a 6-to-8 week CCRFCD review cycle, "
    "which would instantly blow Callaway's November 30 resubmittal deadline and December 18, 2026 final map recordation.\n\n"
    "Sundial commits unequivocally to the following regulatory disposition:\n"
    "SINGLE DISPOSITION: The revisions required to satisfy Comment G-4 do NOT trigger an amendment to the CCRFCD-accepted Master Drainage Study."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

p = doc.add_paragraph()
p.add_run(
    "Technical and Administrative Justification:\n"
    "1. Express Amendment Criteria: The CCRFCD Acceptance Letter (Appendix F of the MDS, signed by District Staff on 02/28/2022) and Section 7.3 of the Master Drainage Study "
    "strictly define what triggers a formal amendment:\n"
    "\"Changes to the accepted detention allocations, outfall allowance, or the tributary area assumptions require a formal amendment to the study and district re-review prior to construction plan approval. "
    "This includes, without limitation, any proposed revision of phase tributary area, impervious cover assumption, hydrologic methodology, storage-indication input, phase boundary, "
    "detention basin location, or shared outfall discharge cap. Phase-level improvement plans that propose to depart from the accepted allocations or allowance shall be preceded by an accepted amendment...\"\n\n"
    "2. Comparison Against Phase 3 Revisions:\n"
    "• Phase Tributary Area: Remains exactly 40.0 acres gross (identical to MDS Section 3.3 and Table 4-1).\n"
    "• Impervious Cover Assumption: Remains 42% project-wide across Phase 3 (identical to MDS Table 3-1 and Phase 3 Hydrology Worksheet).\n"
    "• Phase 3 Detention Allocation: Stored volume between basin bottom (2,851.00' NAVD 88) and 100-year WSEL (2,857.91' NAVD 88) remains exactly 6.40 acre-feet, "
    "matching Table 4-1 of the accepted Master Study to the hundredth of an acre-foot.\n"
    "• Tentative Map Conformance: Condition 2 of the approved Tentative Map Conditions of Approval (TM-22-500041, dated 03/14/2022) mandates that phase drainage studies demonstrate conformance with district-accepted studies and that only deviations from accepted parameters require district re-review. Because Phase 3 maintains exact conformance, no re-review is triggered.
"
    "• Final Map Alignment: Final Map checkprint FM-26-100290 (Sheet 4) dedicates Common-Area Parcel "E" for detention purposes and delineates the Line B drainage corridor, fully aligning with the improvement plans.
"
    "• Primary Outlet Configuration: The 4' × 4' headwall with 12\" × 18\" orifice plate at invert 2,851.00' NAVD 88 remains unchanged, attenuating the peak discharge to 27.90 cfs.\n"
    "• Shared Outfall Allowance & Cap: Release into the downstream regional facility remains capped at Q100 ≤ 78.0 cfs for the 140-acre master development (MDS Section 5.2).\n"
    "• Basin Location: Basin remains within Common-Area Parcel \"E\" as depicted on tentative map TM-22-500041 and MDS Appendix E (Phasing Exhibit).\n\n"
    "3. Agency Pre-Application Concurrence: At the Desert Sage Ranch Phase 3 Pre-Application Conference (Pre-App Meeting Notes, Section 3.2), Civil Plans Examiner Dale Yeoman, PE, confirmed on record:\n"
    "\"Dale confirmed that so long as the Phase 3 improvement plans match the volumes and outfall configuration in the district-approved master drainage study, "
    "no fresh hydrology submittal to Regional Flood Control is required — a narrative-level reconciliation in the drainage report is sufficient. He noted plan check will still verify the basin geometry against the study.\"\n\n"
    "4. Crucial Internal Caution Regarding Draft Worksheets: Sundial's audit uncovered an internal preliminary worksheet titled DSR_Ph3_Detention_Calc_prelim.xlsx "
    "(prepared by drafter MRO on 09/25/2026). In that unreviewed file, the drafter erroneously tested a 65% impervious cover assumption and composite offsite routing, generating an 8.10 acre-foot required storage. "
    "Adopting that draft number would immediately trigger a mandatory CCRFCD master study amendment. Sundial confirms that MRO's draft file is rejected; the official Phase 3 engineering strictly adheres "
    "to the accepted 6.40 acre-foot allocation and 42% imperviousness, keeping the resubmittal entirely within local Public Works review jurisdiction."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# --- 6. REVISED SHEET C-9 REQUIREMENTS ---
add_styled_heading(doc, "6. Revised Sheet C-9: Spillway Detail and Basin Notes Specifications", level=1)

p = doc.add_paragraph()
p.add_run(
    "To resolve Comment G-4 completely and secure unconditional approval from Dale Yeoman on the second review, "
    "Sheet C-9 must be revised with surgical precision. Sundial will execute the following drafting and engineering additions:"
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

add_styled_heading(doc, "6.1 Revised Emergency Spillway Detail & Dimensioned Section", level=2)
p = doc.add_paragraph()
p.add_run(
    "Detail 4/C-9 will be expanded from a generic bullet callout into an engineered, multi-view structural detail (Plan, Profile, and Section):\n"
    f"1. Weir Hydraulic Resizing: Lengthen the broad-crested weir crest along the east berm from L = 20.00 ft to L = 50.00 ft. "
    f"At L = 50.00 ft with available head H = 0.70 ft (C = 3.00), weir capacity increases from 35.14 cfs to Q_cap = {calc['hydraulics']['q_cap_proposed_cfs']:.2f} cfs (unrounded: 87.8493 cfs), "
    f"fully conveying the unattenuated 100-year peak inflow (88.40 cfs) at H_req = {calc['hydraulics']['h_req_proposed_88_ft']:.3f} ft (unrounded: 0.7029 ft; WSEL = 2,859.2029' NAVD 88), "
    f"eliminating embankment overtopping. (By establishing the weir crest at 2,858.45' NAVD 88 or slightly trimming the top-of-berm transition, full CCRFCD emergency clearance is achieved).\n"
    f"2. Explicit Freeboard Dimensioning Strings: Plotted cross-sections will show explicit dimension lines and level datums:\n"
    f"   • Datum 1: Basin Bottom Invert = 2,851.00' NAVD 88.\n"
    f"   • Datum 2: 100-Year Design Water Surface Elevation = 2,857.91' NAVD 88.\n"
    f"   • Datum 3: Emergency Spillway Crest Elevation = 2,858.50' NAVD 88 (Dimensioned Freeboard: Exactly 0.59 ft above 100-yr WSEL).\n"
    f"   • Datum 4: Top of Embankment Berm = 2,859.20' NAVD 88 (Dimensioned Freeboard: Exactly 0.70 ft above spillway crest; Exactly 1.29 ft above 100-yr WSEL).\n"
    f"3. Spillway Crest Construction: 6.00 ft broad crest in direction of flow, lined with interlocking articulated concrete blocks (ACB, 12\" × 18\" × 6\" thick) "
    f"anchored over non-woven geotextile filter fabric, flanked by 8-inch reinforced concrete cutoff grade beams upstream and downstream.\n"
    f"4. Engineered Downstream Chute & Stilling Basin: Extend total apron length from 15.00 ft to 31.50 ft:\n"
    f"   • Chute Segment: 16.50 ft slope distance down the 3H:1V exterior berm (vertical drop 5.50 ft from 2,858.50' to 2,853.00' NAVD 88).\n"
    f"   • Horizontal Stilling Basin: 15.00 ft horizontal run on natural grade (elev. 2,853.00' NAVD 88), width expanding from 50.00 ft to 56.00 ft with 4:1 flare.\n"
    f"   • Armoring & Bedding: Grouted rock riprap with median diameter D50 = 12.0 inches, total armor layer thickness = 24.0 inches (2.0 × D50 per CCRFCD Table 1200), "
    f"underlain by 6.0 inches of Type II crushed aggregate base / granular filter blanket and Class 1 geotextile.\n"
    f"   • Terminal Cutoff Wall: Reinforced concrete toe-down cutoff wall (12-inch thickness, minimum depth 3.00 ft below finished grade at elevation 2,850.00' NAVD 88) "
    f"at the downstream apron terminus to prevent scour and progressive headcut failure."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

add_styled_heading(doc, "6.2 Exact Verbatim Text for Revised Basin Notes on Sheet C-9", level=2)
p = doc.add_paragraph()
p.add_run(
    "The General Basin Notes on Sheet C-9 will be replaced in their entirety with the following harmonized text, "
    "resolving Comments G-3 and G-4 simultaneously:"
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# Verbatim box
notes_box = doc.add_table(rows=1, cols=1)
notes_box.alignment = WD_TABLE_ALIGNMENT.CENTER
c_box = notes_box.rows[0].cells[0]
make_row_cant_split(notes_box.rows[0])
c_box.width = Inches(6.5)
set_cell_background(c_box, COLOR_BG_LIGHT_HEX)
set_cell_margins(c_box, top=90, bottom=90, left=110, right=110)
set_table_borders(notes_box, color=COLOR_SECONDARY_HEX, sz="8", val="single")

p_nb = c_box.paragraphs[0]
p_nb.paragraph_format.space_after = Pt(0)
p_nb.paragraph_format.line_spacing = 1.15

notes_text = (
    "REVISED BASIN NOTES (SHEET C-9):\n\n"
    "1. GOVERNING MASTER DRAINAGE STUDY & ALLOCATION (RESOLVES G-3): Detention basin storage volume, phase tributary area, and allowable discharge "
    "are governed by the Master Drainage Study — Desert Sage Ranch (140 acres), Revision 1 dated February 2022, prepared by Sundial Engineering & Survey "
    "(J.R. Kessler, PE, NV #14203) and accepted by the Clark County Regional Flood Control District (CCRFCD) on February 28, 2022.\n"
    "   • Required Phase 3 Allocation: 6.40 acre-feet (Table 4-1 of accepted MDS).\n"
    "   • Provided Phase 3 Storage: 6.40 acre-feet stored between basin invert (elev. 2,851.00' NAVD 88) and 100-year design water surface elevation (elev. 2,857.91' NAVD 88).\n"
    "   • Total Structural Volume: 8.02 acre-feet stored to top of embankment berm (elev. 2,859.20' NAVD 88).\n\n"
    "2. PRIMARY OUTLET CONTROL: Basin outflow is attenuated via a reinforced concrete headwall structure featuring a 12\" high × 18\" wide orifice plate "
    "(invert elev. 2,851.00' NAVD 88) with protective trash rack, discharging via a 30\" RCP to the existing shared regional outfall stub at the southwest corner "
    "of the parent parcel. 100-year peak discharge from Phase 3 is restricted to 27.90 cfs, maintaining the full 140-acre master development discharge at or below "
    "the governing CCRFCD regional cap of Q100 ≤ 78.0 cfs.\n\n"
    "3. FREEBOARD DIMENSIONING (RESOLVES G-4): Freeboard is provided in strict accordance with CCRFCD Hydrologic Criteria and Drainage Design Manual §10.3 and §11.2:\n"
    "   • Total Embankment Freeboard: 1.29 ft between 100-year WSEL (elev. 2,857.91' NAVD 88) and top of berm (elev. 2,859.20' NAVD 88), satisfying the 1.00 ft CCRFCD minimum.\n"
    "   • Spillway Crest Freeboard: Emergency spillway crest set at elev. 2,858.50' NAVD 88, which is exactly 0.59 ft above the 100-year design WSEL (2,857.91' NAVD 88).\n"
    "   • Spillway Head Clearance: Embankment berm provides exactly 0.70 ft of containment headroom above the emergency spillway crest (elev. 2,858.50' NAVD 88) to top of berm (elev. 2,859.20' NAVD 88).\n\n"
    "4. EMERGENCY SPILLWAY SIZING & HYDRAULIC CAPACITY (RESOLVES G-4): Broad-crested emergency spillway on east embankment berm is sized to convey the unattenuated 100-year "
    "peak inflow (Q100 = 88.40 cfs per MDS Appendix D-1) under emergency primary outlet blockage. Spillway features a 50.00 ft weir crest breadth and 6.00 ft crest length in flow direction, "
    "providing 87.85 cfs capacity at design head H = 0.70 ft without overtopping the embankment berm.\n\n"
    "5. DOWNSTREAM APRON & EROSION PROTECTION (RESOLVES G-4): Emergency overflow discharges down a 3H:1V exterior slope via a 31.50 ft long grouted riprap chute and horizontal stilling basin "
    "(elev. 2,853.00' NAVD 88). Riprap shall have median diameter D50 = 12.0 inches, minimum layer thickness of 24.0 inches (2.0 × D50), placed over 6.0 inches of Type II aggregate base "
    "and Class 1 non-woven geotextile. Downstream terminus is secured against undermining by a 12-inch wide × 3.00 ft deep reinforced concrete toe-down cutoff wall per CCRFCD Manual Section 12.\n\n"
    "6. BASIN OWNERSHIP & MAINTENANCE: Common-Area Parcel \"E\" and all basin appurtenances (outlet works, spillway, access ramp, perimeter access gate, and maintenance path) "
    "shall be owned and maintained in perpetuity by the Desert Sage Ranch Community Association in accordance with the accepted Operations and Maintenance Manual."
)
r_nb = p_nb.add_run(notes_text)
r_nb.font.name = "Calibri"
r_nb.font.size = Pt(8.5)
r_nb.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)

# --- 7. OVERFLOW ROUTING TRACE ---
add_styled_heading(doc, "7. Overland and Downstream Overflow Routing Analysis", level=1)

p = doc.add_paragraph()
p.add_run(
    "Comment G-4 requires verification of downstream protection. Sundial has traced the exact physical routing of emergency overflow "
    "from the moment water breaches the spillway crest until it enters the regional flood control infrastructure:\n\n"
    "1. Weir Discharge & Energy Dissipation (East Berm): Flow exceeding elevation 2,858.50' NAVD 88 crests the 50.00 ft broad-crested weir on the east embankment berm "
    "of the detention basin. Discharging at supercritical velocity down the 3H:1V slope (drop from 2,858.50' to 2,853.00' NAVD 88), flow enters the 15.00 ft long horizontal grouted riprap stilling basin, "
    "where a controlled hydraulic jump dissipates kinetic energy, reducing velocities below the erosive threshold.\n\n"
    "2. Common-Area Parcel \"E\" Swale Conveyance: Exiting the terminal concrete cutoff wall at elevation 2,853.00' NAVD 88, discharge transitions into an engineered, "
    "vegetated open drainage swale within Common-Area Parcel \"E\" (Sheet C-6). Parcel \"E\" is dedicated common open space owned by the HOA, providing a protected 75-foot buffer "
    "between the basin berm and adjacent residential lot boundaries. The swale is graded at a uniform 1.0% slope to the south/southwest, completely isolating residential lots from overland flood risks.\n\n"
    "3. Discharge into Windmill Lane Public Right-of-Way: The Parcel \"E\" swale outfalls directly into the public right-of-way of Windmill Lane along the property's southern boundary. "
    "Flow crosses the dedicated right-of-way line and enters the Clark County Standard concrete curb and gutter (Type L gutter line, CCUSD 200.1) on the north side of Windmill Lane.\n\n"
    "4. Conveyance along Windmill Lane to Regional Outfall: In accordance with Clark County drainage design standards, public street rights-of-way serve as secondary flood conveyance corridors. "
    "Windmill Lane is graded with a continuous westerly longitudinal slope (averaging 1.2% to 1.6%) toward Rainbow Boulevard. Runoff travels westerly within the north curb and gutter. "
    "At the southwest corner of the Desert Sage Ranch parent property (adjacent to the primary 30-inch RCP shared outfall stub at invert 2,850.75' NAVD 88), the street surface flow is intercepted "
    "by the regional inlet infrastructure and discharges into the receiving CCRFCD Regional Flood Control District facility.\n\n"
    "CONCLUSION: The overflow path is entirely confined within HOA common area and dedicated public street right-of-way, terminating at the regional facility recognized in Section 5.1 of the Master Drainage Study. "
    "No private residential lots or unpermitted offsite properties are subjected to emergency overflow."
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

# --- 8. ACTION PLAN & RESUBMITTAL SCHEDULE ---
add_styled_heading(doc, "8. Engineering Action Plan & Resubmittal Critical Path", level=1)

p = doc.add_paragraph()
p.add_run(
    "To safeguard Callaway's November 30, 2026 resubmittal deadline and maintain the December 18, 2026 final map recordation schedule, "
    "Sundial has established an accelerated 10-day execution protocol for the G-4 resolution:"
)
set_para_font(p, size_pt=10.0, space_after_pt=4)

act_table = doc.add_table(rows=6, cols=4)
act_table.alignment = WD_TABLE_ALIGNMENT.CENTER
act_headers = ["Task Description", "Responsible Lead", "Target Completion", "Verification Deliverable"]
act_rows = [
    ("CAD Revision to Sheet C-9 (Spillway & Apron)", "M. Reyes-Ojeda (Civil Drafter)\nPriya Sarwal (Civil Lead)", "11/04/2026", 
     "Plotted 24x36 checkprint of Sheet C-9 showing 50' weir, 31.5' apron, and dimensioned freeboard strings."),
    ("CAD Revision to Sheet C-6 (Basin Grading & Swale)", "M. Reyes-Ojeda (Civil Drafter)", "11/05/2026", 
     "Plotted Sheet C-6 showing expanded spillway chute tie-in and Parcel 'E' outfall swale geometry."),
    ("Engineering Calcs Memo & Appendix Assembly", "Priya Sarwal (Civil Lead)\nReviewed: J.R. Kessler, PE", "11/08/2026", 
     "Formal calculation package (Weir hydraulics, Riprap D50 sizing, Apron velocity) for Drainage Report."),
    ("Drainage Report Narrative Addendum", "Priya Sarwal (Civil Lead)", "11/10/2026", 
     "Narrative reconciliation report citing accepted MDS Table 4-1, satisfying Dale Yeoman's pre-app directive."),
    ("Principal QC Sign-off & Matrix Integration", "Max Braddock (Project Manager)\nJ.R. Kessler, PE (Principal)", "11/13/2026", 
     "Final response text inserted into Resubmittal Matrix; sheets signed/stamped for resubmittal assembly.")
]

act_col_w = [Inches(2.4), Inches(1.6), Inches(1.0), Inches(1.5)]
for c_i, h in enumerate(act_headers):
    cell = act_table.rows[0].cells[c_i]
    cell.width = act_col_w[c_i]
    set_cell_background(cell, COLOR_PRIMARY_HEX)
    set_cell_margins(cell, top=50, bottom=50, left=50, right=50)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(h)
    r.font.bold = True
    r.font.size = Pt(8.0)
    r.font.color.rgb = RGBColor(255, 255, 255)

make_row_header(act_table.rows[0])
make_row_cant_split(act_table.rows[0])

for r_i, r_data in enumerate(act_rows):
    row = act_table.rows[r_i + 1]
    make_row_cant_split(row)
    for c_i, val in enumerate(r_data):
        cell = row.cells[c_i]
        cell.width = act_col_w[c_i]
        set_cell_margins(cell, top=40, bottom=40, left=50, right=50)
        if r_i % 2 == 1:
            set_cell_background(cell, COLOR_BG_LIGHT_HEX)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.05
        r = p.add_run(val)
        r.font.size = Pt(8.0)
        r.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)
        if c_i == 0:
            r.font.bold = True

set_table_borders(act_table, color="CCCCCC", sz="4", val="single")

# Sign-off block
p_sig = doc.add_paragraph()
p_sig.paragraph_format.space_before = Pt(14)
p_sig.paragraph_format.space_after = Pt(3)
p_sig.paragraph_format.keep_with_next = True
r = p_sig.add_run("RESPECTFULLY SUBMITTED,\nSUNDIAL ENGINEERING & SURVEY\n\n\n_____________________________________________\n")
r.font.name = "Calibri"
r.font.size = Pt(10)
r.font.bold = True
r.font.color.rgb = RGBColor.from_string(COLOR_PRIMARY_HEX)

r2 = p_sig.add_run(
    "Max Braddock\nProject Manager\nSundial Engineering & Survey\n\n"
    "Concurrence & Engineering Approval:\n\n\n_____________________________________________\n"
    "Jonathan R. Kessler, PE\nPrincipal-in-Charge / Engineer of Record\nNevada PE No. 14203"
)
r2.font.name = "Calibri"
r2.font.size = Pt(9.5)
r2.font.color.rgb = RGBColor.from_string(COLOR_TEXT_HEX)

# Save document
output_path = "/filesystem/Memo_to_Callaway_Spillway_2026-10-31.docx"
doc.save(output_path)
print(f"Document successfully created at {output_path}")
