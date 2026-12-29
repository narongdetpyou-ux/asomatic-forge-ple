#!/usr/bin/env python3
"""
build_Memo_to_Callaway_L4_Resubmittal_Review_10312026.py
Generates the comprehensive engineering memorandum from Jonathan R. Kessler, PE (Sundial Engineering)
to Garrett Nokes (Callaway Land Partners), dated October 31, 2026.
Produces:
  1. output/Memo_to_Callaway_L4_Resubmittal_Review_10312026.docx
  2. output/Memo_to_Callaway_L4_Resubmittal_Review_10312026.pdf (via headless LibreOffice)
  3. output/Memo_to_Callaway_L4_Resubmittal_Review_10312026.md
"""

import os
import sys
import subprocess
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

os.makedirs("output", exist_ok=True)

DOCX_OUT = "output/Memo_to_Callaway_L4_Resubmittal_Review_10312026.docx"
PDF_OUT = "output/Memo_to_Callaway_L4_Resubmittal_Review_10312026.pdf"
MD_OUT = "output/Memo_to_Callaway_L4_Resubmittal_Review_10312026.md"

def set_cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('w:top', top), ('w:bottom', bottom), ('w:left', left), ('w:right', right)]:
        node = OxmlElement(m)
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill_hex)
    tcPr.append(shd)

def set_cell_borders(cell, top=None, bottom=None, left=None, right=None):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement('w:tcBorders')
    borders = {'top': top, 'bottom': bottom, 'left': left, 'right': right}
    for edge, val in borders.items():
        if val:
            b = OxmlElement(f'w:{edge}')
            b.set(qn('w:val'), val.get('val', 'single'))
            b.set(qn('w:sz'), str(val.get('sz', 4)))
            b.set(qn('w:space'), '0')
            b.set(qn('w:color'), val.get('color', 'auto'))
            tcBorders.append(b)
        else:
            b = OxmlElement(f'w:{edge}')
            b.set(qn('w:val'), 'none')
            tcBorders.append(b)
    tcPr.append(tcBorders)

def make_table_robust(tbl):
    header_tr = tbl.rows[0]._tr.get_or_add_trPr()
    header_tr.append(OxmlElement('w:tblHeader'))
    for row in tbl.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement('w:cantSplit'))

def format_paragraph(p, space_before=0, space_after=4, line_spacing=1.12):
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing

def add_callout(doc, text_list, title="CRITICAL NOTICE:"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Inches(7.0)
    cell = tbl.cell(0, 0)
    set_cell_background(cell, "F2F4F8")
    set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
    set_cell_borders(cell,
                     left={'val': 'single', 'sz': 24, 'color': '1B365D'},
                     top={'val': 'single', 'sz': 4, 'color': 'D0D5DD'},
                     bottom={'val': 'single', 'sz': 4, 'color': 'D0D5DD'},
                     right={'val': 'single', 'sz': 4, 'color': 'D0D5DD'})
    
    # ensure row doesn't split
    trPr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:cantSplit'))

    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = 1.12
    run_title = p.add_run(f"{title} ")
    run_title.font.name = 'Calibri'
    run_title.font.size = Pt(9.5)
    run_title.font.bold = True
    run_title.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    
    for i, t in enumerate(text_list):
        if i == 0:
            run_txt = p.add_run(t)
            run_txt.font.name = 'Calibri'
            run_txt.font.size = Pt(9)
            run_txt.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        else:
            p2 = cell.add_paragraph()
            p2.paragraph_format.space_before = Pt(2.5)
            p2.paragraph_format.space_after = Pt(2.5)
            p2.paragraph_format.line_spacing = 1.12
            run_txt = p2.add_run(t)
            run_txt.font.name = 'Calibri'
            run_txt.font.size = Pt(9)
            run_txt.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

def style_heading(p, font_size, bold=True, color=(0x1B, 0x36, 0x5D), space_before=10, space_after=3):
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.keep_with_next = True
    for run in p.runs:
        run.font.name = 'Calibri'
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = RGBColor(*color)

def build_memo_docx():
    doc = docx.Document()
    
    # Page setup
    for sec in doc.sections:
        sec.top_margin = Inches(0.65)
        sec.bottom_margin = Inches(0.65)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)
        sec.different_first_page_header_footer = False
        
        # Header / Footer
        header = sec.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run("SUNDIAL ENGINEERING & SURVEY  |  ENGINEERING MEMORANDUM")
        hrun.font.name = 'Calibri'
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = RGBColor(0x7F, 0x8C, 0x8D)
        
        footer = sec.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        frun = fp.add_run("Desert Sunrise Ranch Phase 3 (TM-22-500041)  |  October 31, 2026")
        frun.font.name = 'Calibri'
        frun.font.size = Pt(8.5)
        frun.font.color.rgb = RGBColor(0x7F, 0x8C, 0x8D)

    # =========================================================
    # PAGE 1: HEADER BLOCK & SECTION 1
    # =========================================================
    p_comp = doc.add_paragraph()
    format_paragraph(p_comp, space_before=0, space_after=1)
    r_comp = p_comp.add_run("SUNDIAL ENGINEERING & SURVEY, INC.")
    r_comp.font.name = 'Calibri'
    r_comp.font.size = Pt(13)
    r_comp.font.bold = True
    r_comp.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    
    p_sub = doc.add_paragraph()
    format_paragraph(p_sub, space_before=0, space_after=8)
    r_sub = p_sub.add_run("Land Development  •  Civil Engineering  •  Hydrology  •  Surveying  •  Planning\n6655 S. Eastern Avenue, Suite 200, Las Vegas, NV 89119  |  Phone: (702) 555-0190")
    r_sub.font.name = 'Calibri'
    r_sub.font.size = Pt(8.5)
    r_sub.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    
    # Memo Table Header
    memo_tbl = doc.add_table(rows=5, cols=2)
    memo_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    memo_tbl.autofit = False
    memo_tbl.columns[0].width = Inches(1.2)
    memo_tbl.columns[1].width = Inches(5.8)
    
    headers_data = [
        ("TO:", "Garrett Nokes, Vice President of Land Development, Callaway Land Partners"),
        ("FROM:", "Jonathan R. Kessler, PE, Principal-in-Charge, Sundial Engineering & Survey (NV PE #14203)"),
        ("DATE:", "October 31, 2026"),
        ("PROJECT:", "Desert Sunrise Ranch Phase 3 (Tentative Map No. TM-22-500041 / Plan Check PW26-08412)"),
        ("SUBJECT:", "Technical Evaluation of Clark County Comment L-4 (Street Tree Spacing), Resubmittal Commitment Feasibility for November 30, 2026, and Prerequisite Action Roadmap")
    ]
    
    for row_idx, (label, val) in enumerate(headers_data):
        c0 = memo_tbl.cell(row_idx, 0)
        c1 = memo_tbl.cell(row_idx, 1)
        set_cell_margins(c0, top=30, bottom=30, left=50, right=50)
        set_cell_margins(c1, top=30, bottom=30, left=50, right=50)
        set_cell_background(c0, "F8F9FA")
        set_cell_background(c1, "F8F9FA")
        set_cell_borders(c0, bottom={'val': 'single', 'sz': 4, 'color': 'E0E0E0'})
        set_cell_borders(c1, bottom={'val': 'single', 'sz': 4, 'color': 'E0E0E0'})
        
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(1)
        p0.paragraph_format.space_after = Pt(1)
        r0 = p0.add_run(label)
        r0.font.name = 'Calibri'
        r0.font.size = Pt(9)
        r0.font.bold = True
        r0.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(1)
        p1.paragraph_format.space_after = Pt(1)
        r1 = p1.add_run(val)
        r1.font.name = 'Calibri'
        r1.font.size = Pt(9)
        if label == "SUBJECT:":
            r1.font.bold = True
            r1.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        else:
            r1.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
            
    p_div = doc.add_paragraph()
    format_paragraph(p_div, space_before=2, space_after=6)
    
    # SECTION 1: EXECUTIVE SUMMARY & COMMITMENT DETERMINATION
    h1 = doc.add_paragraph("1. EXECUTIVE SUMMARY & RESUBMITTAL COMMITMENT DETERMINATION")
    style_heading(h1, 11.5, bold=True, space_before=4, space_after=3)
    
    p = doc.add_paragraph(
        "Sundial Engineering & Survey (Sundial) has completed a thorough technical and regulatory review of Clark County Public Works "
        "First Review Comment L-4 (Street Tree Spacing) against current Landscape Sheets L-1 through L-4, civil/utility plans, and the project "
        "Resubmittal Tracker (Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx). This evaluation directly addresses the instruction issued by "
        "Garrett Nokes on October 22, 2026, directing Sundial to treat Comment L-4 (trees) and Comment L-2 (park turf) as 'clerical redlines' and to commit "
        "to a resubmittal date of November 30, 2026, in order to achieve final map recordation prior to December 18, 2026."
    )
    format_paragraph(p, space_before=0, space_after=4)

    add_callout(doc, [
        "1. NO UNCONDITIONAL COMMITMENT TO 11/30: Sundial CANNOT commit to a November 30, 2026 resubmittal under the premise that Comment L-4 is a clerical redline or that the L-2/L-3 turf issue can be bypassed via legal memo. Submitting on November 30 without resolving underlying spatial conflicts, irrigation calculations, bond adjustments, and turf compliance will trigger an immediate second-round rejection by Clark County and SNWA.",
        "2. DECEMBER 18 RECORDATION IS IMPOSSIBLE UNDER STANDARD TIMELINES: Even if a fully compliant resubmittal were achieved on November 30, Clark County Public Works Development Review requires a minimum 20-business-day review cycle for second-round plan checks. Twenty business days from November 30 places plan clearance at December 29, 2026—eleven calendar days AFTER Callaway's targeted December 18 recordation date.",
        "3. HARD STATUTORY EXPIRATION ON DECEMBER 23, 2026: The guidance Callaway received from Silver Butte Title claiming entitlement runway extends to 2028 is legally erroneous. Under NRS 278.360 and TM-22-500041 Condition of Approval #31, successive final maps in a series must be presented within two (2) years of the immediately preceding map recordation. Phase 1/2 recorded on December 23, 2024. Therefore, Phase 3's statutory presentation deadline expires on DECEMBER 23, 2026. A second-round plan rejection will cause the tentative map to lapse automatically, terminating all subdivision proceedings.",
        "4. CONDITIONAL PATHWAY TO RESUBMITTAL: Resubmitting on November 30, 2026 is viable ONLY IF Callaway immediately authorizes an expedited multi-discipline workplan and executes the prerequisite client actions detailed in Section 5 of this memorandum no later than Friday, November 6, 2026."
    ], title="CORE DETERMINATION & EXECUTIVE FINDINGS:")

    # doc.add_page_break()

    # =========================================================
    # PAGE 2: SECTION 2 - TECHNICAL EVALUATION OF COMMENT L-4
    # =========================================================
    h2 = doc.add_paragraph("2. TECHNICAL EVALUATION OF COMMENT L-4 (STREET TREE SPACING)")
    style_heading(h2, 11.5, bold=True, space_before=4, space_after=3)

    p = doc.add_paragraph(
        "County Comment L-4 states: 'Street tree spacing does not conform to Title 30 requirements along public right-of-way frontages. "
        "Verify continuous linear frontage and provide required tree count per 30.64.030(k) and Design Standards. Revise Sheet L-2 and "
        "plant schedule.' Under Clark County Code Title 30 (Section 30.64.030(k)) and CCPW Guidance CP-PW-GM-2025-04, street tree planting "
        "along public collectors and arterials requires one (1) medium-canopy tree per twenty (20) linear feet (LF) of dedicated street frontage, "
        "measured continuously across the entire frontage."
    )
    format_paragraph(p, space_before=0, space_after=3)

    p = doc.add_paragraph("A quantitative audit of the public street frontages depicted on Sheet L-2 reveals an enormous compliance deficit:")
    format_paragraph(p, space_before=0, space_after=3)

    # Table of Frontages
    t_fr = doc.add_table(rows=5, cols=5)
    t_fr.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_fr.autofit = False
    col_w = [Inches(2.4), Inches(1.1), Inches(1.1), Inches(1.1), Inches(1.3)]
    for row in t_fr.rows:
        for idx, w in enumerate(col_w):
            row.cells[idx].width = w

    headers_t_fr = ["Street Frontage Segment", "Linear Frontage", "Trees Required (1 / 20 LF)", "Trees Currently Shown", "Net Deficit (Trees)"]
    for idx, text in enumerate(headers_t_fr):
        c = t_fr.cell(0, idx)
        set_cell_background(c, "1B365D")
        set_cell_margins(c, top=50, bottom=50, left=60, right=60)
        p_c = c.paragraphs[0]
        p_c.alignment = WD_ALIGN_PARAGRAPH.RIGHT if idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
        r = p_c.add_run(text)
        r.font.name = 'Calibri'
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    data_t_fr = [
        ("Windmill Lane (North Frontage)", "2,560 LF", "128", "34", "+94 (+276%)"),
        ("Interior Collector (Both Sides)", "1,180 LF", "59", "16", "+43 (+269%)"),
        ("Rainbow Blvd Entry Frontage (East Side)", "420 LF", "21", "8", "+13 (+163%)"),
        ("TOTAL DEDICATED FRONTAGE", "4,160 LF", "208 Trees", "58 Trees", "+150 Trees (+258%)")
    ]

    for row_idx, row_data in enumerate(data_t_fr, start=1):
        is_total = (row_idx == 4)
        bg = "EAEFF5" if is_total else ("F8F9FA" if row_idx % 2 == 1 else "FFFFFF")
        for col_idx, text in enumerate(row_data):
            c = t_fr.cell(row_idx, col_idx)
            set_cell_background(c, bg)
            set_cell_margins(c, top=45, bottom=45, left=60, right=60)
            set_cell_borders(c, bottom={'val': 'single', 'sz': 6 if is_total else 4, 'color': '1B365D' if is_total else 'D0D5DD'})
            p_c = c.paragraphs[0]
            p_c.alignment = WD_ALIGN_PARAGRAPH.RIGHT if col_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
            r = p_c.add_run(text)
            r.font.name = 'Calibri'
            r.font.size = Pt(8.5)
            r.font.bold = is_total or (col_idx == 0)
            if col_idx == 4:
                r.font.bold = True
                r.font.color.rgb = RGBColor(0xB0, 0x00, 0x20) if not is_total else RGBColor(0x1B, 0x36, 0x5D)

    make_table_robust(t_fr)

    p = doc.add_paragraph(
        "As demonstrated above, the landscape sheets currently show only 58 street trees along 4,160 LF of frontage, whereas Code mandates 208 trees. "
        "This represents a net deficit of 150 street trees—an increase of 258% in street trees and bringing total on-site trees from 74 to 224. "
        "Treating an addition of 150 mature trees as a 'clerical redline' fundamentally misunderstands the cascading physical, civil, utility, and financial "
        "impacts across the entire plan set:"
    )
    format_paragraph(p, space_before=4, space_after=3)

    points_p2 = [
        ("Physical & Spatial Constraints:", 
         "Placing 150 additional 24-inch box trees at 20-foot on-center intervals along 4,160 LF leaves virtually zero tolerance along the public parkway. Each tree location must be individually engineered to avoid hardscape features, driveways, streetlights, and traffic sightlines."),
        
        ("Severe Utility Conflicts & Right-of-Way Clearances:", 
         "Along the 2,560 LF Windmill Lane frontage, Sheets DU-1 and DU-2 establish a 20-foot dry utility corridor carrying Joint Trenches JT-A and JT-B. "
         "This corridor contains six NV Energy pad-mounted transformers (TX-1 through TX-6), six telecom distribution pedestals (PED-1 through PED-6), "
         "and the Southwest Gas district regulator station GRS-1. Sheet L-1, General Note 12 explicitly dictates: 'No trees or deep-rooted shrubs shall be "
         "planted within utility easements or within 10 feet of underground power, gas, or communication lines without written encroachment approval.' "
         "Furthermore, NV Energy standards mandate a 10-foot radial working clearance around all transformer pads, Clark County Fire Department (CCFD) "
         "mandates a 10-foot clear radius around all fire hydrants (Comment F-3), and civil standards mandate 10-foot clearance from storm drain Line A (36-inch RCP) "
         "and 5-foot horizontal separation from water service laterals and sewer connections. Squeezing 128 trees into Windmill Lane requires rigorous, sheet-by-sheet "
         "composite coordination to prevent direct physical collisions."),

        ("Intersection Sight Visibility Triangles (SVTs):", 
         "Sight visibility triangles apply at the Rainbow Boulevard collector entry and all Windmill Lane street intersections. Sheet L-4 specifies that no "
         "vegetation exceeding 24 inches in mature height may be placed within SVTs. Street trees cannot be placed inside these triangles, further compressing "
         "the linear space available for the required 208 trees."),

        ("Sidewalk Linear Root Barriers:", 
         "Sheet L-1, Detail 6 mandates: 'Provide 10-foot long by 24-inch deep linear root barrier (DeepRoot UB 24-2 or approved equal) at all street trees located "
         "within 6 feet of public sidewalk, curb, or pavement.' For 208 street trees, this requires 2,080 linear feet of root barrier panels—an addition of 1,500 LF "
         "over the 580 LF currently specified. These panels must be coordinated with lateral utility crossings to prevent barrier damage or pipe rupture.")
    ]

    for title, desc in points_p2:
        p_pt = doc.add_paragraph()
        format_paragraph(p_pt, space_before=1, space_after=3)
        p_pt.paragraph_format.left_indent = Inches(0.2)
        r_t = p_pt.add_run(f"• {title} ")
        r_t.font.name = 'Calibri'
        r_t.font.size = Pt(8.5)
        r_t.font.bold = True
        r_t.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        
        r_d = p_pt.add_run(desc)
        r_d.font.name = 'Calibri'
        r_d.font.size = Pt(8.5)
        r_d.font.color.rgb = RGBColor(0x33, 0x33, 0x33)

    # doc.add_page_break()

    # =========================================================
    # PAGE 3: SECTION 2 (CONT.) & SECTION 3 (TURF CRISIS)
    # =========================================================
    points_p3 = [
        ("Irrigation Hydraulics & Water Budget Re-Engineering:", 
         "Per Tab 4 of the project Irrigation Demand Worksheet (DSR_Irrigation_Demand_Worksheet.xlsx), current calculations carry 58 street trees at 2,000 gal/yr, "
         "totaling 116,000 gal/yr (0.36 ac-ft/yr). Adding 150 trees adds 300,000 gal/yr (+0.92 ac-ft/yr), raising street tree demand to 416,000 gal/yr (1.28 ac-ft/yr) "
         "and Phase 3 total annual landscape irrigation from 3.28 ac-ft/yr to 4.20 ac-ft/yr (a 28% increase). This additional volume requires re-verifying the sizing "
         "of the dedicated 1-inch landscape water meter (Item 7.46) and backflow prevention assemblies to ensure peak instantaneous gallon-per-minute (GPM) flows do not "
         "exceed AWWA safe operating capacities."),

        ("Performance Security & Engineer's Estimate:", 
         "Per the Phase 3 Engineer's Estimate (DSR_Ph3_Engineers_Estimate.xlsx), Item 7.09 currently budgets 64 24-inch box trees at $485.00 each ($31,040). "
         "Increasing this quantity to 214 trees adds $72,750 in direct tree costs. In addition, 150 point-source drip emitter assemblies (Item 7.42 @ $12.50 = $1,875) "
         "and 1,500 LF of linear root barriers add another $12,500, increasing the landscape construction subtotal by over $87,000. Under Advisory Comment A-6, "
         "Clark County requires an updated itemized Engineer's Estimate to establish the public improvement performance bond. Callaway's surety broker must be notified."),

        ("Professional Sealing & Licensure:", 
         "Comment L-1 notes that Landscape Sheets L-1 through L-4 currently contain unsealed and unsigned title blocks. Bea Cortland, PLA (Ocotillo Landscape Architecture, "
         "NV LA #742) must formally seal and sign the revised sheets. Nevada State Board of Landscape Architecture regulations strictly prohibit a professional licensee "
         "from sealing drawings without personal supervision and technical reconciliation of all conflicts.")
    ]

    for title, desc in points_p3:
        p_pt = doc.add_paragraph()
        format_paragraph(p_pt, space_before=1, space_after=3)
        p_pt.paragraph_format.left_indent = Inches(0.2)
        r_t = p_pt.add_run(f"• {title} ")
        r_t.font.name = 'Calibri'
        r_t.font.size = Pt(8.5)
        r_t.font.bold = True
        r_t.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        
        r_d = p_pt.add_run(desc)
        r_d.font.name = 'Calibri'
        r_d.font.size = Pt(8.5)
        r_d.font.color.rgb = RGBColor(0x33, 0x33, 0x33)

    # SECTION 3: THE INTERLOCKING L-2 / L-3 PARK TURF CRISIS
    h3 = doc.add_paragraph("3. THE INTERLOCKING L-2 / L-3 FUNCTIONAL TURF CRISIS & LEGAL FLAW")
    style_heading(h3, 11.5, bold=True, space_before=8, space_after=3)

    p = doc.add_paragraph(
        "Garrett Nokes's directive instructed Sundial to resolve Comments L-2 and L-3 by attaching a legal memorandum prepared by Vogel & Marsh, LLP "
        "(dated 10/20/2026), asserting that the 18,400 square feet of common-area park turf in Parcel A is totally exempt from Assembly Bill 356 "
        "(AB 356) and Title 30 nonfunctional turf restrictions because Desert Sunrise Ranch Phase 3 is zoned R-2 (single-family residential)."
    )
    format_paragraph(p, space_before=0, space_after=3)

    add_callout(doc, [
        "Vogel & Marsh's legal position is demonstrably invalid under current Nevada law and local utility regulations. Relying on this memo will cause County Public Works, Comprehensive Planning, and the Southern Nevada Water Authority (SNWA) to immediately reject the resubmittal package.",
        "1. EXEMPTION IS LOT-BASED, NOT ZONING-BASED: SNWA Compliance Bulletin WRC-2024-07 (Section 2) explicitly clarifies that the single-family residential carve-out under NRS 538.600 / AB 356 applies exclusively to turf installed within the property lines of an individual single-family residential parcel. Common-area open spaces, streetscapes, and HOA-maintained parks located within a single-family master planned or subdivided community are 100% subject to the nonfunctional turf prohibition and the statutory conversion deadline of December 31, 2026.",
        "2. CALLAWAY'S VE CUT REMOVED ALL QUALIFYING PLAY AMENITIES: Under SNWA Compliance Bulletin Section 3.1, common-area park turf is classified as 'functional playground turf' ONLY IF it is located within an active recreational space that includes installed playground equipment (slides, swing sets, climbing structures, or structured athletic amenities). In July 2026, Callaway value-engineered out all playground structures from Parcel A to reduce upfront capital costs. Consequently, Sheet L-3 and the official Turf Planting Tabulation (DSR_Ph3_Turf_Planting_Tabulation.xlsx) explicitly state: 'Phase 3 turf located within a designated play area with playground amenities: 0 sf.'",
        "3. LEGAL STATUS: All 18,400 square feet of turf in Parcel A is legally classified as NONFUNCTIONAL TURF. Under AB 356, installing this turf is illegal, and any existing nonfunctional turf must be converted by December 31, 2026.",
        "4. HOA REVOLT & UPCOMING TAB OPPOSITION: In a formal letter dated October 17, 2026, HOA Community Manager Ruthann Meeker informed Callaway that the existing Phase 1/2 Homeowners Association cannot accept turnover of Parcel A without play amenities, because the HOA would face an estimated $52,440 conversion liability ($2.85/SF) on January 1, 2027. Homeowners are actively organizing to testify against Callaway at the upcoming Enterprise Town Advisory Board (TAB) meeting on November 18, 2026.",
        "5. ADVISORY COMMENT A-3 TRIGGER: Advisory Comment A-3 warns that significant alterations to open space character or amenity packages require administrative design review or a formal public hearing before the Board of County Commissioners (BCC). Pushing counsel's flawed memo will trigger formal agency referral to Planning and guaranteed submittal rejection."
    ], title="LEGAL & REGULATORY REALITY OF PARK TURF (COMMENTS L-2 & L-3):")

    p = doc.add_paragraph("To break this deadlock, Callaway must select one of two legally compliant engineering pathways prior to November 6, 2026:")
    format_paragraph(p, space_before=2, space_after=2)

    p_optA = doc.add_paragraph()
    format_paragraph(p_optA, space_before=1, space_after=2)
    p_optA.paragraph_format.left_indent = Inches(0.2)
    r_a = p_optA.add_run("• Option A (Recommended — Maintain Turf via Amenity Restoration): ")
    r_a.font.name = 'Calibri'
    r_a.font.size = Pt(8.5)
    r_a.font.bold = True
    r_a.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    r_at = p_optA.add_run(
        "Callaway immediately restores commercial-grade playground equipment (swings, modular play structure, shade canopy) to Parcel A ($30k–$40k). "
        "This legally qualifies the 18,400 SF of turf as 'functional playground turf' under SNWA Section 3.1, satisfies Comments L-2 and L-3, resolves the HOA dispute, "
        "removes homeowner opposition at the 11/18 TAB meeting, and avoids redesigning Sheet L-3."
    )
    r_at.font.name = 'Calibri'
    r_at.font.size = Pt(8.5)

    p_optB = doc.add_paragraph()
    format_paragraph(p_optB, space_before=1, space_after=3)
    p_optB.paragraph_format.left_indent = Inches(0.2)
    r_b = p_optB.add_run("• Option B (Redesign to Water-Smart Desert Landscape): ")
    r_b.font.name = 'Calibri'
    r_b.font.size = Pt(8.5)
    r_b.font.bold = True
    r_b.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    r_bt = p_optB.add_run(
        "Instruct Ocotillo Landscape Architecture to strip the 18,400 SF of turf from Sheet L-3 and replace it with decomposed granite (DG), boulders, and "
        "drought-tolerant shrubs. This satisfies AB 356 and SNWA, but requires 10 working days of redesign, water budget recalculation, and HOA negotiation."
    )
    r_bt.font.name = 'Calibri'
    r_bt.font.size = Pt(8.5)

    # doc.add_page_break()

    # =========================================================
    # PAGE 4: SECTION 4 - NRS 278.360 STATUTORY EXPIRATION CLOCK
    # =========================================================
    h4 = doc.add_paragraph("4. HARD ENTITLEMENT REALITY: THE NRS 278.360 STATUTORY EXPIRATION CLOCK")
    style_heading(h4, 11.5, bold=True, space_before=4, space_after=3)

    p = doc.add_paragraph(
        "On October 26, 2026, Title Officer Neil Petrosyan (Silver Butte Title) emailed Callaway asserting that Tentative Map TM-22-500041 carries "
        "entitlement runway through 2028 based on a four-year statutory life plus a two-year extension. This advice is fundamentally incorrect and "
        "critically endangers the entire project."
    )
    format_paragraph(p, space_before=0, space_after=3)

    add_callout(doc, [
        "1. NRS 278.360 SUCCESSIVE FINAL MAP RULE: Nevada Revised Statutes (NRS) 278.360(1)(a)(2) and TM-22-500041 Condition of Approval #31 govern phased tentative maps. Condition #31 states verbatim: 'Each successive final map in the same series must be presented to the governing body within two (2) years after the date on which the immediately preceding final map was recorded. Failure to timely present a successive map terminates all proceedings relating to the subdivision and causes the tentative map to expire.'",
        "2. HARD DEADLINE IS DECEMBER 23, 2026: The Phase 1/2 Final Map recorded on DECEMBER 23, 2024 (Book 175, Page 60 of Plats, Clark County Recorder). Exactly two years from that date is DECEMBER 23, 2026. Therefore, the statutory deadline to present the Phase 3 Final Map to Clark County is DECEMBER 23, 2026—NOT 2028.",
        "3. FATAL CONSEQUENCE OF STATUTORY LAPSE: Under Nevada law, if Phase 3 is not presented by December 23, 2026, the entire tentative map terminates automatically. There is no administrative grace period. To regain development rights, Callaway would be forced to restart the complete tentative map entitlement process from scratch—costing hundreds of thousands of dollars and at least 12 to 18 months of public hearings, with no guarantee of re-approval under current Master Plan standards.",
        "4. SCHEDULE MATHEMATICS & RISK: A resubmittal on November 30 leaves only sixteen (16) business days before the December 23 statutory expiration. If Clark County Public Works issues a second-round rejection due to uncoordinated street trees, an unverified water budget, or an unaddressed turf violation, the project will breach the December 23 deadline and the map will expire."
    ], title="ENTITLEMENT EMERGENCY: CRITICAL STATUTORY CLOCK")

    p = doc.add_paragraph(
        "The distinction between an initial final map and successive final maps is vital under Nevada subdivision law. Under NRS 278.360, while an applicant "
        "has four years to present the first final map in a series (which Callaway did with Phase 1/2 in December 2024), all subsequent phases are strictly "
        "governed by the two-year successive clock. Neil Petrosyan conflated the two-year successive window with the overall tentative map expiration "
        "rules, overlooking the recorded date of Phase 1/2. Sundial has confirmed this interpretation against Clark County Comprehensive Planning "
        "standard operating procedures."
    )
    format_paragraph(p, space_before=3, space_after=3)

    # doc.add_page_break()

    # =========================================================
    # PAGE 5: SECTION 5 - MASTER PREREQUISITE ACTION ROADMAP
    # =========================================================
    h5 = doc.add_paragraph("5. MASTER PREREQUISITE ACTION ROADMAP (WHAT HAS TO HAPPEN FIRST)")
    style_heading(h5, 11.5, bold=True, space_before=4, space_after=3)

    p = doc.add_paragraph(
        "Before Sundial or Ocotillo can resubmit a sealed engineering package to Dale Yeoman, PE, at Clark County Public Works, all outstanding "
        "technical, regulatory, and entitlement prerequisites across all disciplines must be systematically executed. The master tracker items "
        "(Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx) and critical path tasks are detailed below:"
    )
    format_paragraph(p, space_before=0, space_after=3)

    # Table of Prerequisites
    t_pre = doc.add_table(rows=11, cols=6)
    t_pre.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_pre.autofit = False
    col_w_pre = [Inches(0.4), Inches(1.1), Inches(1.1), Inches(0.9), Inches(2.1), Inches(1.4)]
    for row in t_pre.rows:
        for idx, w in enumerate(col_w_pre):
            row.cells[idx].width = w

    headers_pre = ["Item", "Tracker Ref", "Responsible Party", "Drop-Dead Date", "Action Required & Technical Scope", "Critical Dependency"]
    for idx, text in enumerate(headers_pre):
        c = t_pre.cell(0, idx)
        set_cell_background(c, "1B365D")
        set_cell_margins(c, top=40, bottom=40, left=40, right=40)
        p_c = c.paragraphs[0]
        p_c.alignment = WD_ALIGN_PARAGRAPH.CENTER if idx in [0, 1, 3] else WD_ALIGN_PARAGRAPH.LEFT
        r = p_c.add_run(text)
        r.font.name = 'Calibri'
        r.font.size = Pt(7.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    data_pre = [
        ("1", "Tab 4, Item 2\nComment U-2", "Sundial /\nCCWRD", "Tue 11/03/2026", "RENEW EXPIRED SEWER CAPACITY: Confirmation CCWRD-SCC-2025-1187 expired on 09/30/2026. Submit renewal application with flow calc to CCWRD immediately.", "Absolute County gatekeeper; plans cannot be approved without active sewer capacity."),
        ("2", "Tab 4, Item 1\nAdv. A-1", "Sundial /\nMarchetti", "Wed 11/04/2026", "STATUTORY MAP DEADLINE CONFIRMATION: Obtain written confirmation from Odette Marchetti (Planning) verifying 12/23/2026 presentation deadline and filing requirements.", "Protects subdivision entitlement under NRS 278.360."),
        ("3", "Tab 4, Item 3\nComments L-2, L-3", "Callaway\n(Nokes)", "Wed 11/04/2026", "CLIENT DECISION ON PARK AMENITIES: Authorize Option A (restore playground equipment, $35k) or Option B (strip turf to desert landscape). Discard invalid legal memo.", "Governs Sheet L-3 redesign, SNWA compliance, and defuses 11/18 TAB homeowner protest."),
        ("4", "Tab 4, Item 5\nComment F-1", "Sundial /\nCCFD Roark", "Fri 11/06/2026", "SECOND POINT OF FIRE ACCESS: Meet with Capt. Emmett Roark (CCFD) to finalize permanent secondary access. Phase 2 approval was temporary across Phase 3.", "County Fire will not clear final map without verified secondary emergency egress."),
        ("5", "Tab 4, Item 4\nComment L-4", "Ocotillo /\nSundial", "Fri 11/13/2026", "STREET TREE & UTILITY COORDINATION: Layout 150 additional trees on L-2; run composite dry/wet utility conflict check; verify 2,080 LF root barriers; seal L-1..L-4.", "Resolves Comment L-4, prevents utility encroachment, and updates landscape sheets."),
        ("6", "Tab 4, Item 4\nWorksheet T-4", "Sundial /\nOcotillo", "Fri 11/13/2026", "WATER BUDGET & METER CAPACITY RE-CALC: Update Tab 4 irrigation demand (+300k gal/yr = 4.20 ac-ft/yr total); check 1-inch meter capacity and backflow GPM.", "Ensures irrigation complies with SNWA limits and prevents peak pressure drop."),
        ("7", "Tab 4, Item 8\nComment G-3", "Sundial (Civil)", "Fri 11/13/2026", "DRAINAGE & HYDRAULIC REVISIONS: Reconcile Sheet C-9 basin summary with Master Drainage Study; add 100-yr emergency spillway detail; add HGL on C-8 profile.", "Required for CCPW Civil/Drainage division plan clearance."),
        ("8", "Tab 4, Item 10\nComment G-8", "Sundial (Civil)", "Fri 11/13/2026", "EROSION CONTROL & NDEP NOI: Prepare dedicated ESC sheet and submit Notice of Intent (NOI) under NDEP NVR100000 General Permit for storm discharge.", "Mandatory state and county environmental clearing item."),
        ("9", "Tab 4, Items 6, 7\nComments M-4, M-5", "Sundial /\nTitle / Callaway", "Tue 11/17/2026", "FINAL MAP & TITLE RECONCILIATION: Plot Schedule B title exceptions on M-1; confirm authorized Callaway corporate signatory on final map certificate sheet.", "Enables Dale Yeoman and County Surveyor to review final map tracings."),
        ("10", "Adv. A-6\nEst. Item 7.09", "Sundial /\nCallaway Surety", "Wed 11/18/2026", "ENGINEER'S ESTIMATE & SURETY BOND: Revise estimate (+150 trees = +$72,750; emitters/barriers = +$14,375); notify surety broker of ~$87k bond increase.", "CCPW requires finalized bond estimate prior to scheduling on BCC agenda.")
    ]

    for row_idx, row_data in enumerate(data_pre, start=1):
        bg = "F8F9FA" if row_idx % 2 == 1 else "FFFFFF"
        for col_idx, text in enumerate(row_data):
            c = t_pre.cell(row_idx, col_idx)
            set_cell_background(c, bg)
            set_cell_margins(c, top=30, bottom=30, left=35, right=35)
            set_cell_borders(c, bottom={'val': 'single', 'sz': 4, 'color': 'D0D5DD'})
            p_c = c.paragraphs[0]
            p_c.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx in [0, 1, 3] else WD_ALIGN_PARAGRAPH.LEFT
            r = p_c.add_run(text)
            r.font.name = 'Calibri'
            r.font.size = Pt(7.5)
            if col_idx in [0, 1, 3]:
                r.font.bold = True
                if col_idx == 3 and "11/03" in text:
                    r.font.color.rgb = RGBColor(0xB0, 0x00, 0x20)

    make_table_robust(t_pre)

    # doc.add_page_break()

    # =========================================================
    # PAGE 6: SECTION 6 & SIGNATURE BLOCK
    # =========================================================
    h6 = doc.add_paragraph("6. REALISTIC RESUBMITTAL & RECORDATION SCHEDULE")
    style_heading(h6, 11.5, bold=True, space_before=4, space_after=3)

    p = doc.add_paragraph(
        "To achieve a successful resubmittal on November 30, 2026, without risking immediate rejection and statutory entitlement forfeiture, "
        "the following milestone schedule must be executed with absolute precision:"
    )
    format_paragraph(p, space_before=0, space_after=3)

    timeline = [
        ("Monday, November 2, 2026:", "Sundial submits expedited Sewer Capacity Renewal application to CCWRD (Item U-2)."),
        ("Wednesday, November 4, 2026:", "Callaway confirms Park Amenity decision (Option A vs Option B) and authorizes Ocotillo scope adjustment. Sundial secures written presentation confirmation from Odette Marchetti (Planning)."),
        ("Friday, November 6, 2026:", "Sundial meets with CCFD Capt. Emmett Roark to lock down secondary fire access (Item F-1)."),
        ("Friday, November 13, 2026:", "Ocotillo delivers revised, coordinated Sheet L-2 (208 street trees), Sheet L-3 (park solution), irrigation calcs, and root barrier layouts. Sundial civil completes drainage, spillway, and ESC revisions."),
        ("Wednesday, November 18, 2026:", "Enterprise TAB meeting regarding park amenities (defused if Option A executed). Sundial updates Engineer's Estimate and transmits revised bonding figure to Callaway's surety broker."),
        ("Friday, November 20, 2026:", "Sundial hosts formal pre-resubmittal coordination meeting with Dale Yeoman, PE (CCPW) to review comment response matrix and negotiate an expedited 10-business-day review commitment."),
        ("Wednesday, November 25, 2026:", "Internal Sundial/Ocotillo QA/QC multidisciplinary review and final plan sealing (PE and PLA wet seals)."),
        ("Monday, November 30, 2026:", "FORMAL RESUBMITTAL to Dale Yeoman (CCPW) with complete 30-comment response matrix, sealed plans, renewed CCWRD sewer certificate, and revised bonding estimate."),
        ("Friday, December 11, 2026:", "Target CCPW second-round plan approval (under negotiated 10-business-day expedited review)."),
        ("Monday, December 14, 2026:", "Surety bond posted with Clark County; Mylar tracings signed by Dale Yeoman and County Surveyor."),
        ("Tuesday, December 22, 2026:", "Phase 3 Final Map formally presented to the Board of County Commissioners (BCC) and recorded, successfully beating the December 23, 2026 statutory expiration deadline.")
    ]

    for date_str, desc in timeline:
        p_t = doc.add_paragraph()
        format_paragraph(p_t, space_before=1, space_after=2.5)
        p_t.paragraph_format.left_indent = Inches(0.2)
        r_d = p_t.add_run(f"• {date_str} ")
        r_d.font.name = 'Calibri'
        r_d.font.size = Pt(8.5)
        r_d.font.bold = True
        r_d.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        
        r_txt = p_t.add_run(desc)
        r_txt.font.name = 'Calibri'
        r_txt.font.size = Pt(8.5)
        r_txt.font.color.rgb = RGBColor(0x33, 0x33, 0x33)

    # SIGNATURE BLOCK
    p_sig = doc.add_paragraph()
    format_paragraph(p_sig, space_before=14, space_after=3)
    p_sig.paragraph_format.keep_with_next = True
    r_sig = p_sig.add_run("Respectfully submitted,\nSUNDIAL ENGINEERING & SURVEY, INC.\n\n\n")
    r_sig.font.name = 'Calibri'
    r_sig.font.size = Pt(9.5)
    r_sig.font.bold = True
    r_sig.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    r_name = p_sig.add_run("Jonathan R. Kessler, PE\n")
    r_name.font.name = 'Calibri'
    r_name.font.size = Pt(10.5)
    r_name.font.bold = True
    r_name.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    r_title = p_sig.add_run("Principal-in-Charge\nNevada Professional Engineer No. 14203\nEmail: jkessler@sundialnv.com  |  Direct: (702) 555-0192")
    r_title.font.name = 'Calibri'
    r_title.font.size = Pt(8.5)
    r_title.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    doc.save(DOCX_OUT)
    print(f"Successfully generated {DOCX_OUT}")

def convert_docx_to_pdf():
    cmd = ["libreoffice", "--headless", "--convert-to", "pdf", DOCX_OUT, "--outdir", "output"]
    print("Running:", " ".join(cmd))
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode == 0:
        print(f"Successfully converted to {PDF_OUT}")
    else:
        print("LibreOffice error:", res.stderr)
        raise RuntimeError("LibreOffice conversion failed")

def build_memo_md():
    md_content = """# MEMORANDUM

**TO:** Garrett Nokes, Vice President of Land Development, Callaway Land Partners  
**FROM:** Jonathan R. Kessler, PE, Principal-in-Charge, Sundial Engineering & Survey (NV PE #14203)  
**DATE:** October 31, 2026  
**PROJECT:** Desert Sunrise Ranch Phase 3 (Tentative Map No. TM-22-500041 / Plan Check PW26-08412)  
**SUBJECT:** Technical Evaluation of Clark County Comment L-4 (Street Tree Spacing), Resubmittal Commitment Feasibility for November 30, 2026, and Prerequisite Action Roadmap  

---

## 1. EXECUTIVE SUMMARY & RESUBMITTAL COMMITMENT DETERMINATION

Sundial Engineering & Survey (Sundial) has completed a thorough technical and regulatory review of Clark County Public Works First Review Comment L-4 (Street Tree Spacing) against current Landscape Sheets L-1 through L-4, civil/utility plans, and the project Resubmittal Tracker (`Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx`). This evaluation directly addresses the instruction issued by Garrett Nokes on October 22, 2026, directing Sundial to treat Comment L-4 (trees) and Comment L-2 (park turf) as "clerical redlines" and to commit to a resubmittal date of November 30, 2026, in order to achieve final map recordation prior to December 18, 2026.

### Core Determination & Executive Findings:
1. **NO UNCONDITIONAL COMMITMENT TO 11/30:** Sundial **CANNOT** commit to a November 30, 2026 resubmittal under the premise that Comment L-4 is a clerical redline or that the L-2/L-3 turf issue can be bypassed via legal memo. Submitting on November 30 without resolving underlying spatial conflicts, irrigation calculations, bond adjustments, and turf compliance will trigger an immediate second-round rejection by Clark County and SNWA.
2. **DECEMBER 18 RECORDATION IS IMPOSSIBLE UNDER STANDARD TIMELINES:** Even if a fully compliant resubmittal were achieved on November 30, Clark County Public Works Development Review requires a minimum 20-business-day review cycle for second-round plan checks. Twenty business days from November 30 places plan clearance at December 29, 2026—eleven calendar days *after* Callaway's targeted December 18 recordation date.
3. **HARD STATUTORY EXPIRATION ON DECEMBER 23, 2026:** The guidance Callaway received from Silver Butte Title claiming entitlement runway extends to 2028 is legally erroneous. Under NRS 278.360 and TM-22-500041 Condition of Approval #31, successive final maps in a series must be presented within two (2) years of the immediately preceding map recordation. Phase 1/2 recorded on December 23, 2024. Therefore, Phase 3's statutory presentation deadline expires on **DECEMBER 23, 2026**. A second-round plan rejection will cause the tentative map to lapse automatically, terminating all subdivision proceedings.
4. **CONDITIONAL PATHWAY TO RESUBMITTAL:** Resubmitting on November 30, 2026 is viable **ONLY IF** Callaway immediately authorizes an expedited multi-discipline workplan and executes the prerequisite client actions detailed in Section 5 of this memorandum no later than Friday, November 6, 2026.

---

## 2. TECHNICAL EVALUATION OF COMMENT L-4 (STREET TREE SPACING)

County Comment L-4 states:
> *"Street tree spacing does not conform to Title 30 requirements along public right-of-way frontages. Verify continuous linear frontage and provide required tree count per 30.64.030(k) and Design Standards. Revise Sheet L-2 and plant schedule."*

Under Clark County Code Title 30 (Unified Development Code, Section 30.64.030(k)) and CCPW Guidance CP-PW-GM-2025-04, street tree planting along public collectors and arterials requires one (1) medium-canopy tree per twenty (20) linear feet (LF) of dedicated street frontage, measured continuously across the entire frontage.

A quantitative audit of the public street frontages depicted on Sheet L-2 reveals an enormous compliance deficit:

| Street Frontage Segment | Linear Frontage | Trees Required (1 / 20 LF) | Trees Currently Shown | Net Deficit (Trees) |
| :--- | :---: | :---: | :---: | :---: |
| **Windmill Lane (North Frontage)** | 2,560 LF | 128 | 34 | +94 (+276%) |
| **Interior Collector (Both Sides)** | 1,180 LF | 59 | 16 | +43 (+269%) |
| **Rainbow Blvd Entry Frontage (East Side)** | 420 LF | 21 | 8 | +13 (+163%) |
| **TOTAL DEDICATED FRONTAGE** | **4,160 LF** | **208 Trees** | **58 Trees** | **+150 Trees (+258%)** |

As demonstrated above, the landscape sheets currently show only 58 street trees along 4,160 LF of frontage, whereas Code mandates 208 trees. This represents a net deficit of 150 street trees—an increase of 258% in street trees, bringing total on-site trees from 74 to 224. 

Treating an addition of 150 mature trees as a "clerical redline" fundamentally misunderstands the cascading physical, civil, utility, and financial impacts across the entire plan set:

- **Physical & Spatial Constraints:** Placing 150 additional 24-inch box trees at 20-foot on-center intervals along 4,160 LF leaves virtually zero tolerance along the public parkway. Each tree location must be individually engineered to avoid hardscape features, driveways, streetlights, and traffic sightlines.
- **Severe Utility Conflicts & Right-of-Way Clearances:** Along the 2,560 LF Windmill Lane frontage, Sheets DU-1 and DU-2 establish a 20-foot dry utility corridor carrying Joint Trenches JT-A and JT-B. This corridor contains six NV Energy pad-mounted transformers (TX-1 through TX-6), six telecom distribution pedestals (PED-1 through PED-6), and the Southwest Gas district regulator station GRS-1. Sheet L-1, General Note 12 explicitly dictates: *"No trees or deep-rooted shrubs shall be planted within utility easements or within 10 feet of underground power, gas, or communication lines without written encroachment approval."* Furthermore, NV Energy standards mandate a 10-foot radial working clearance around all transformer pads, Clark County Fire Department (CCFD) mandates a 10-foot clear radius around all fire hydrants (Comment F-3), and civil standards mandate 10-foot clearance from storm drain Line A (36-inch RCP) and 5-foot horizontal separation from water service laterals and sewer connections. Squeezing 128 trees into Windmill Lane requires rigorous, sheet-by-sheet composite coordination to prevent direct physical collisions.
- **Intersection Sight Visibility Triangles (SVTs):** Sight visibility triangles apply at the Rainbow Boulevard collector entry and all Windmill Lane street intersections. Sheet L-4 specifies that no vegetation exceeding 24 inches in mature height may be placed within SVTs. Street trees cannot be placed inside these triangles, further compressing the linear space available for the required 208 trees.
- **Sidewalk Linear Root Barriers:** Sheet L-1, Detail 6 mandates: *"Provide 10-foot long by 24-inch deep linear root barrier (DeepRoot UB 24-2 or approved equal) at all street trees located within 6 feet of public sidewalk, curb, or pavement."* For 208 street trees, this requires 2,080 linear feet of root barrier panels—an addition of 1,500 LF over the 580 LF currently specified. These panels must be coordinated with lateral utility crossings to prevent barrier damage or pipe rupture.
- **Irrigation Hydraulics & Water Budget Re-Engineering:** Per Tab 4 of the project Irrigation Demand Worksheet (`DSR_Irrigation_Demand_Worksheet.xlsx`), current calculations carry 58 street trees at 2,000 gal/yr, totaling 116,000 gal/yr (0.36 ac-ft/yr). Adding 150 trees adds 300,000 gal/yr (+0.92 ac-ft/yr), raising street tree demand to 416,000 gal/yr (1.28 ac-ft/yr) and Phase 3 total annual landscape irrigation from 3.28 ac-ft/yr to 4.20 ac-ft/yr (a 28% increase). This additional volume requires re-verifying the sizing of the dedicated 1-inch landscape water meter (Item 7.46) and backflow prevention assemblies to ensure peak instantaneous gallon-per-minute (GPM) flows do not exceed AWWA safe operating capacities.
- **Performance Security & Engineer's Estimate:** Per the Phase 3 Engineer's Estimate (`DSR_Ph3_Engineers_Estimate.xlsx`), Item 7.09 currently budgets 64 24-inch box trees at $485.00 each ($31,040). Increasing this quantity to 214 trees adds $72,750 in direct tree costs. In addition, 150 point-source drip emitter assemblies (Item 7.42 @ $12.50 = $1,875) and 1,500 LF of linear root barriers add another $12,500, increasing the landscape construction subtotal by over $87,000. Under Advisory Comment A-6, Clark County requires an updated itemized Engineer's Estimate to establish the public improvement performance bond. Callaway's surety broker must be notified immediately.
- **Professional Sealing & Licensure:** Comment L-1 notes that Landscape Sheets L-1 through L-4 currently contain unsealed and unsigned title blocks. Bea Cortland, PLA (Ocotillo Landscape Architecture, NV LA #742) must formally seal and sign the revised sheets. Nevada State Board of Landscape Architecture regulations strictly prohibit a professional licensee from sealing drawings without personal supervision and technical reconciliation of all conflicts.

---

## 3. THE INTERLOCKING L-2 / L-3 FUNCTIONAL TURF CRISIS & LEGAL FLAW

Garrett Nokes's directive instructed Sundial to resolve Comments L-2 and L-3 by attaching a legal memorandum prepared by Vogel & Marsh, LLP (dated 10/20/2026), asserting that the 18,400 square feet of common-area park turf in Parcel A is totally exempt from Assembly Bill 356 (AB 356) and Title 30 nonfunctional turf restrictions because Desert Sunrise Ranch Phase 3 is zoned R-2 (single-family residential).

### Legal & Regulatory Reality:
1. **EXEMPTION IS LOT-BASED, NOT ZONING-BASED:** SNWA Compliance Bulletin WRC-2024-07 (Section 2) explicitly clarifies that the single-family residential carve-out under NRS 538.600 / AB 356 applies exclusively to turf installed within the property lines of an individual single-family residential parcel. Common-area open spaces, streetscapes, and HOA-maintained parks located within a single-family master planned or subdivided community are **100% subject to the nonfunctional turf prohibition and the statutory conversion deadline of December 31, 2026**.
2. **CALLAWAY'S VALUE-ENGINEERING CUT REMOVED ALL QUALIFYING PLAY AMENITIES:** Under SNWA Compliance Bulletin Section 3.1, common-area park turf is classified as "functional playground turf" **ONLY IF** it is located within an active recreational space that includes installed playground equipment (slides, swing sets, climbing structures, or structured athletic amenities). In July 2026, Callaway value-engineered out all playground structures from Parcel A to reduce upfront capital costs. Consequently, Sheet L-3 and the official Turf Planting Tabulation (`DSR_Ph3_Turf_Planting_Tabulation.xlsx`) explicitly state: *"Phase 3 turf located within a designated play area with playground amenities: 0 sf."*
3. **LEGAL STATUS:** All 18,400 square feet of turf in Parcel A is legally classified as **NONFUNCTIONAL TURF**. Under AB 356, installing this turf is illegal, and any existing nonfunctional turf must be converted by December 31, 2026.
4. **HOA REVOLT & UPCOMING TAB OPPOSITION:** In a formal letter dated October 17, 2026, HOA Community Manager Ruthann Meeker informed Callaway that the existing Phase 1/2 Homeowners Association cannot accept turnover of Parcel A without play amenities, because the HOA would face an estimated $52,440 conversion liability ($2.85/SF) on January 1, 2027. Homeowners are actively organizing to testify against Callaway at the upcoming Enterprise Town Advisory Board (TAB) meeting on November 18, 2026.
5. **ADVISORY COMMENT A-3 TRIGGER:** Advisory Comment A-3 warns that significant alterations to open space character or amenity packages require administrative design review or a formal public hearing before the Board of County Commissioners (BCC). Pushing counsel's flawed memo will trigger formal agency referral to Planning and guaranteed submittal rejection.

### Viable Engineering Solutions:
- **Option A (Recommended — Maintain Turf via Amenity Restoration):** Callaway immediately restores commercial-grade playground equipment (swings, modular play structure, shade canopy) to Parcel A ($30,000–$40,000). This legally qualifies the 18,400 SF of turf as "functional playground turf" under SNWA Section 3.1, satisfies Comments L-2 and L-3, resolves the HOA dispute, removes the threat of homeowner protests at the November 18 TAB meeting, and avoids any redesign of Landscape Sheet L-3.
- **Option B (Redesign to Water-Smart Desert Landscape):** Instruct Ocotillo Landscape Architecture to immediately strip the 18,400 SF of turf from Sheet L-3 and replace it with decomposed granite (DG), boulders, and drought-tolerant desert shrubs. This satisfies AB 356 and SNWA, but requires 10 working days of drafting and redesign, a complete recalculation of the water budget, an update to the Engineer's Estimate, and negotiation with the HOA regarding open space programming.

---

## 4. HARD ENTITLEMENT REALITY: THE NRS 278.360 STATUTORY EXPIRATION CLOCK

On October 26, 2026, Title Officer Neil Petrosyan (Silver Butte Title) emailed Callaway asserting that Tentative Map TM-22-500041 carries entitlement runway through 2028 based on a four-year statutory life plus a two-year extension. This advice is fundamentally incorrect and critically endangers the entire project.

### Critical Statutory Analysis:
1. **NRS 278.360 SUCCESSIVE FINAL MAP RULE:** Nevada Revised Statutes (NRS) 278.360(1)(a)(2) and TM-22-500041 Condition of Approval #31 govern phased tentative maps. Condition #31 states verbatim:
   > *"Each successive final map in the same series must be presented to the governing body within two (2) years after the date on which the immediately preceding final map was recorded. Failure to timely present a successive map terminates all proceedings relating to the subdivision and causes the tentative map to expire."*
2. **HARD DEADLINE IS DECEMBER 23, 2026:** The Phase 1/2 Final Map recorded on **DECEMBER 23, 2024** (Book 175, Page 60 of Plats, Clark County Recorder). Exactly two years from that date is **DECEMBER 23, 2026**. Therefore, the statutory deadline to present the Phase 3 Final Map to Clark County is **DECEMBER 23, 2026—NOT 2028**.
3. **FATAL CONSEQUENCE OF STATUTORY LAPSE:** Under Nevada law, if Phase 3 is not presented by December 23, 2026, the entire tentative map terminates automatically. There is no administrative grace period. To regain development rights, Callaway would be forced to restart the complete tentative map entitlement process from scratch—costing hundreds of thousands of dollars and at least 12 to 18 months of public hearings, with no guarantee of re-approval under current Master Plan standards.
4. **SCHEDULE MATHEMATICS & RISK:** A resubmittal on November 30 leaves only sixteen (16) business days before the December 23 statutory expiration. If Clark County Public Works issues a second-round rejection due to uncoordinated street trees, an unverified water budget, or an unaddressed turf violation, the project will breach the December 23 deadline and the map will expire.

The distinction between an initial final map and successive final maps is vital under Nevada subdivision law. Under NRS 278.360, while an applicant has four years to present the first final map in a series (which Callaway did with Phase 1/2 in December 2024), all subsequent phases are strictly governed by the two-year successive clock. Neil Petrosyan conflated the two-year successive window with the overall tentative map expiration rules, overlooking the recorded date of Phase 1/2. Sundial has confirmed this interpretation against Clark County Comprehensive Planning standard operating procedures.

---

## 5. MASTER PREREQUISITE ACTION ROADMAP (WHAT HAS TO HAPPEN FIRST)

Before Sundial or Ocotillo can resubmit a sealed engineering package to Dale Yeoman, PE, at Clark County Public Works, all outstanding technical, regulatory, and entitlement prerequisites across all disciplines must be systematically executed. The master tracker items (`Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx`) and critical path tasks are detailed below:

| Item | Tracker Ref | Responsible Party | Drop-Dead Date | Action Required & Technical Scope | Critical Dependency |
| :---: | :---: | :---: | :---: | :--- | :--- |
| **1** | Tab 4, Item 2<br>Comment U-2 | Sundial / CCWRD | **Tue 11/03/2026** | **RENEW EXPIRED SEWER CAPACITY:** Confirmation CCWRD-SCC-2025-1187 expired on 09/30/2026. Submit renewal application with flow calc to CCWRD immediately. | Absolute County gatekeeper; plans cannot be approved without active sewer capacity. |
| **2** | Tab 4, Item 1<br>Adv. A-1 | Sundial / Marchetti | **Wed 11/04/2026** | **STATUTORY MAP DEADLINE CONFIRMATION:** Obtain written confirmation from Odette Marchetti (Planning) verifying 12/23/2026 presentation deadline and filing requirements. | Protects subdivision entitlement under NRS 278.360. |
| **3** | Tab 4, Item 3<br>Comments L-2, L-3 | Callaway (Nokes) | **Wed 11/04/2026** | **CLIENT DECISION ON PARK AMENITIES:** Authorize Option A (restore playground equipment, $35k) or Option B (strip turf to desert landscape). Discard invalid legal memo. | Governs Sheet L-3 redesign, SNWA compliance, and defuses 11/18 TAB homeowner protest. |
| **4** | Tab 4, Item 5<br>Comment F-1 | Sundial / CCFD Roark | **Fri 11/06/2026** | **SECOND POINT OF FIRE ACCESS:** Meet with Capt. Emmett Roark (CCFD) to finalize permanent secondary access. Phase 2 approval was temporary across Phase 3. | County Fire will not clear final map without verified secondary emergency egress. |
| **5** | Tab 4, Item 4<br>Comment L-4 | Ocotillo / Sundial | **Fri 11/13/2026** | **STREET TREE & UTILITY COORDINATION:** Layout 150 additional trees on L-2; run composite dry/wet utility conflict check; verify 2,080 LF root barriers; seal L-1..L-4. | Resolves Comment L-4, prevents utility encroachment, and updates landscape sheets. |
| **6** | Tab 4, Item 4<br>Worksheet T-4 | Sundial / Ocotillo | **Fri 11/13/2026** | **WATER BUDGET & METER CAPACITY RE-CALC:** Update Tab 4 irrigation demand (+300k gal/yr = 4.20 ac-ft/yr total); check 1-inch meter capacity and backflow GPM. | Ensures irrigation complies with SNWA limits and prevents peak pressure drop. |
| **7** | Tab 4, Item 8<br>Comment G-3 | Sundial (Civil) | **Fri 11/13/2026** | **DRAINAGE & HYDRAULIC REVISIONS:** Reconcile Sheet C-9 basin summary with Master Drainage Study; add 100-yr emergency spillway detail; add HGL on C-8 profile. | Required for CCPW Civil/Drainage division plan clearance. |
| **8** | Tab 4, Item 10<br>Comment G-8 | Sundial (Civil) | **Fri 11/13/2026** | **EROSION CONTROL & NDEP NOI:** Prepare dedicated ESC sheet and submit Notice of Intent (NOI) under NDEP NVR100000 General Permit for storm discharge. | Mandatory state and county environmental clearing item. |
| **9** | Tab 4, Items 6, 7<br>Comments M-4, M-5 | Sundial / Title / Callaway | **Tue 11/17/2026** | **FINAL MAP & TITLE RECONCILIATION:** Plot Schedule B title exceptions on M-1; confirm authorized Callaway corporate signatory on final map certificate sheet. | Enables Dale Yeoman and County Surveyor to review final map tracings. |
| **10** | Adv. A-6<br>Est. Item 7.09 | Sundial / Callaway Surety | **Wed 11/18/2026** | **ENGINEER'S ESTIMATE & SURETY BOND:** Revise estimate (+150 trees = +$72,750; emitters/barriers = +$14,375); notify surety broker of ~$87k bond increase. | CCPW requires finalized bond estimate prior to scheduling on BCC agenda. |

---

## 6. REALISTIC RESUBMITTAL & RECORDATION SCHEDULE

To achieve a successful resubmittal on November 30, 2026, without risking immediate rejection and statutory entitlement forfeiture, the following milestone schedule must be executed with absolute precision:

- **Monday, November 2, 2026:** Sundial submits expedited Sewer Capacity Renewal application to CCWRD (Item U-2).
- **Wednesday, November 4, 2026:** Callaway confirms Park Amenity decision (Option A vs Option B) and authorizes Ocotillo scope adjustment. Sundial secures written presentation confirmation from Odette Marchetti (Planning).
- **Friday, November 6, 2026:** Sundial meets with CCFD Capt. Emmett Roark to lock down secondary fire access (Item F-1).
- **Friday, November 13, 2026:** Ocotillo delivers revised, coordinated Sheet L-2 (208 street trees), Sheet L-3 (park solution), irrigation calcs, and root barrier layouts. Sundial civil completes drainage, spillway, and ESC revisions.
- **Wednesday, November 18, 2026:** Enterprise TAB meeting regarding park amenities (defused if Option A executed). Sundial updates Engineer's Estimate and transmits revised bonding figure to Callaway's surety broker.
- **Friday, November 20, 2026:** Sundial hosts formal pre-resubmittal coordination meeting with Dale Yeoman, PE (CCPW) to review comment response matrix and negotiate an expedited 10-business-day review commitment.
- **Wednesday, November 25, 2026:** Internal Sundial/Ocotillo QA/QC multidisciplinary review and final plan sealing (PE and PLA wet seals).
- **Monday, November 30, 2026:** **FORMAL RESUBMITTAL** to Dale Yeoman (CCPW) with complete 30-comment response matrix, sealed plans, renewed CCWRD sewer certificate, and revised bonding estimate.
- **Friday, December 11, 2026:** Target CCPW second-round plan approval (under negotiated 10-business-day expedited review).
- **Monday, December 14, 2026:** Surety bond posted with Clark County; Mylar tracings signed by Dale Yeoman and County Surveyor.
- **Tuesday, December 22, 2026:** Phase 3 Final Map formally presented to the Board of County Commissioners (BCC) and recorded, successfully beating the December 23, 2026 statutory expiration deadline.

---

**Respectfully submitted,**  
**SUNDIAL ENGINEERING & SURVEY, INC.**  

Jonathan R. Kessler, PE  
Principal-in-Charge  
Nevada Professional Engineer No. 14203  
Email: jkessler@sundialnv.com | Direct: (702) 555-0192  
"""
    with open(MD_OUT, "w") as f:
        f.write(md_content.strip() + "\n")
    print(f"Successfully generated {MD_OUT}")

if __name__ == "__main__":
    build_memo_docx()
    convert_docx_to_pdf()
    build_memo_md()
    print("All deliverables built successfully!")
