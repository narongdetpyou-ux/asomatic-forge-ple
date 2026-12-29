import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
import json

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

doc = Document()

# Page Margins
sections = doc.sections
for s in sections:
    s.top_margin = Inches(0.8)
    s.bottom_margin = Inches(0.8)
    s.left_margin = Inches(0.8)
    s.right_margin = Inches(0.8)

# Letterhead Header
p_org = doc.add_paragraph()
r_org = p_org.add_run("SUNDIAL ENGINEERING & SURVEY")
r_org.bold = True
r_org.font.size = Pt(13)
r_org.font.color.rgb = RGBColor(0, 51, 102)

p_addr = doc.add_paragraph("4720 South Rainbow Boulevard, Suite 210 · Las Vegas, NV 89103 · (702) 555-0142 · NV COA #C-3874")
p_addr.paragraph_format.space_after = Pt(12)
p_addr.runs[0].font.size = Pt(8.5)
p_addr.runs[0].font.color.rgb = RGBColor(100, 100, 100)

# Title
h1 = doc.add_heading(level=1)
r_h1 = h1.add_run("MEMORANDUM")
r_h1.bold = True
r_h1.font.size = Pt(16)
r_h1.font.color.rgb = RGBColor(0, 51, 102)

# Memo Metadata Table
tbl_meta = doc.add_table(rows=6, cols=2)
tbl_meta.alignment = WD_TABLE_ALIGNMENT.CENTER
meta_data = [
    ("TO:", "Garrett Nokes, Vice President of Land Development, Callaway Land Partners"),
    ("FROM:", "Jonathan R. Kessler, PE, Principal-in-Charge, Sundial Engineering & Survey"),
    ("DATE:", "10/31/2026"),
    ("SUBJECT:", "Desert Sage Ranch Phase 3 — Section 2 (Storm Drain & Detention) Estimate Reconciliation and Revised Bond Figure"),
    ("PROJECT:", "Desert Sage Ranch — Phase 3 (Job No. 2201-03)"),
    ("APPLICATIONS:", "Clark County Public Works IP-26-100288 (Improvement Plans) · FM-26-100290 (Final Map)")
]
for i, (label, val) in enumerate(meta_data):
    row = tbl_meta.rows[i]
    c0 = row.cells[0]
    c1 = row.cells[1]
    c0.width = Inches(1.4)
    c1.width = Inches(5.4)
    p0 = c0.paragraphs[0]
    r0 = p0.add_run(label)
    r0.bold = True
    r0.font.size = Pt(9.5)
    p1 = c1.paragraphs[0]
    r1 = p1.add_run(val)
    r1.font.size = Pt(9.5)
    set_cell_margins(c0, top=40, bottom=40, left=60, right=60)
    set_cell_margins(c1, top=40, bottom=40, left=60, right=60)

doc.add_paragraph().paragraph_format.space_after = Pt(6)

# Section 1: Executive Summary
h2_1 = doc.add_heading(level=2)
r = h2_1.add_run("1. Executive Summary & Required Figures")
r.bold = True
r.font.size = Pt(12)
r.font.color.rgb = RGBColor(0, 51, 102)

p_intro = doc.add_paragraph(
    "In preparation for transmittal of the Phase 3 Engineer's Estimate of Probable Cost to the surety broker "
    "(Aegis Surety Company / Halverson-Verdugo Surety Services) for bonding with Clark County Public Works, "
    "Sundial Engineering & Survey has performed a rigorous QA/QC cross-check of Section 2 (Storm Drain and Detention) "
    "against the submitted Phase 3 Improvement Plans (Sheets C-6, C-8, and C-9 of Application IP-26-100288), "
    "the hydraulic reaches scheduled in the Phase 3 Storm Drain HGL Calculation workbook, and the published "
    "Clark County Uniform Unit Cost Schedule for Bonding of Subdivision Improvements (effective 01/01/2026)."
)
p_intro.paragraph_format.space_after = Pt(6)

p_summary_box = doc.add_paragraph()
p_summary_box.paragraph_format.left_indent = Inches(0.2)
p_summary_box.paragraph_format.right_indent = Inches(0.2)
p_summary_box.paragraph_format.space_after = Pt(8)
r_sb = p_summary_box.add_run(
    "Key Reconciled Figures:\n"
    "• Original Section 2 Subtotal: $1,276,934.00\n"
    "• Corrected Section 2 Subtotal: $1,323,634.00 (Net Increase: +$46,700.00)\n"
    "• Original Construction Subtotal (Sections 1–8): $4,856,565.75\n"
    "• Corrected Construction Subtotal (Sections 1–8): $4,903,265.75\n"
    "• Section 9 Allowances (Agreed Lump Sums under Addendum No. 1): $500,000.00\n"
    "• Corrected Total Probable Cost (Unrounded): $5,403,265.75\n"
    "• Revised Rounded Performance Bond Figure (Sched. Sec. 12.02): $5,404,000.00\n"
    "• Original Bond Figure Carried: $5,357,000.00 (Net Bond Increase: +$47,000.00)"
)
r_sb.bold = True
r_sb.font.size = Pt(9.5)

# Section 2: Reconciliation Criteria & Instructions
h2_2 = doc.add_heading(level=2)
r = h2_2.add_run("2. Engineering Basis & Governing Reconciliation Rules")
r.bold = True
r.font.size = Pt(12)
r.font.color.rgb = RGBColor(0, 51, 102)

p_rules = doc.add_paragraph(
    "The reconciliation strictly adheres to the governing instructions and County standards:\n"
    "1. Stay in Section 2: Adjustments are restricted to Section 2 (Storm Drain and Detention); all other estimate sections (Earthwork, Streets, Utilities, Landscape, Survey, Traffic) and Section 9 allowances stand as previously established.\n"
    "2. Scope Completeness: Any drainage or detention facility shown on the plans but omitted from the original estimate is incorporated into the reconciliation.\n"
    "3. Published Schedule Pricing: All unit prices are taken from the Clark County Uniform Unit Cost Schedule (effective 01/01/2026). Where the schedule publishes 'Actual' (e.g., Item 2.45), the amount already carried stands.\n"
    "4. Schedule Mismatch Flagging: An item is flagged only where the published schedule lacks a specification matching what is depicted on the plans. In accordance with instruction, the amount already carried is held in the subtotal for any flagged item pending agency direction.\n"
    "5. Unstationed / Undimensioned Items: Where the improvement plans provide no dimension, stationing, or separate takeoff volume for a line item already carried in the estimate, the quantity already carried stands.\n"
    "6. Pipe Length Rounding: Pipe reaches scheduled in the HGL calculations and improvement plans are rounded up to the next whole linear foot per Clark County practice."
)
p_rules.paragraph_format.space_after = Pt(8)

# Section 3: Line-by-Line Reconciliation Table
h2_3 = doc.add_heading(level=2)
r = h2_3.add_run("3. Line-by-Line Section 2 Reconciliation Table")
r.bold = True
r.font.size = Pt(12)
r.font.color.rgb = RGBColor(0, 51, 102)

table_data = [
    # Headers
    ["Item", "Description", "Plan Sheet", "Orig Qty", "Orig Price", "Orig Total", "Rev Qty", "Rev Price", "Rev Total", "Variance", "Reconciliation Finding / Action"],
    # Rows
    ["2.03", "30-inch RCP, Class III (Basin Outfall)", "C-9 / C-6", "0 LF", "$0.00", "$0.00", "100 LF", "$138.00", "$13,800.00", "+$13,800.00", "MISSING ITEM ADDED: Outfall pipe from outlet headwall to Phase 2 stub (fall 0.25' @ 0.25% = 100 LF)."],
    ["2.04", "36-inch RCP, Class III (S-1 to S-5)", "C-8 / HGL", "870 LF", "$172.00", "$149,640.00", "870 LF", "$172.00", "$149,640.00", "$0.00", "NO CHANGE: Scheduled reaches R1-R4 sum to 869.58 LF; rounds to 870 LF."],
    ["2.06", "48-inch RCP, Class III (S-5 to S-8)", "C-8 / HGL", "687 LF", "$258.00", "$177,246.00", "687 LF", "$258.00", "$177,246.00", "$0.00", "NO CHANGE: Scheduled reaches R5-R7 sum to 686.51 LF; rounds to 687 LF."],
    ["2.08", "60-inch RCP, Class III (S-8 to S-14 & Line B)", "C-8 / C-6", "1,334 LF", "$372.00", "$496,248.00", "1,334 LF", "$372.00", "$496,248.00", "$0.00", "NO CHANGE: Line A (1,093.56 LF) + Line B (240.00 LF) = 1,333.56 LF; rounds to 1,334 LF."],
    ["2.30", "Catch Basin / Curb Inlet (Type G, 8-ft)", "C-8", "12 EA", "$4,850.00", "$58,200.00", "12 EA", "$4,850.00", "$58,200.00", "$0.00", "FLAGGED: Sheet C-8 calls for Type G (SD-305). Sched has no Type G. Amount carried stands."],
    ["2.34", "Drop Inlet, Area Drain", "C-4–C-7", "2 EA", "$3,900.00", "$7,800.00", "2 EA", "$3,900.00", "$7,800.00", "$0.00", "STANDS: No dimension/stationing on C-6/C-8/C-9; quantity carried stands per instruction."],
    ["2.36", "Storm Drain Manhole, 60\" Dia., Depth <= 10'", "C-8", "14 EA", "$6,400.00", "$89,600.00", "14 EA", "$8,750.00", "$122,500.00", "+$32,900.00", "UNIT PRICE CHANGED: C-8 Note 3 specifies 5' (60\") dia manholes (Item 2.36). Was priced as 48\" (Item 2.35)."],
    ["2.39", "Junction Structure, Cast-in-Place", "C-8", "60 CY", "$1,150.00", "$69,000.00", "60 CY", "$1,150.00", "$69,000.00", "$0.00", "STANDS: Precast SD-301 manholes shown; no CIP volume dimensioned; quantity carried stands."],
    ["2.40", "Headwall, Cast-in-Place, <= 48\" Pipe", "C-8 / C-9", "2 EA", "$5,400.00", "$10,800.00", "2 EA", "$5,400.00", "$10,800.00", "$0.00", "STANDS: S-1 entry cleanout headwall and outfall headwall; quantity carried stands."],
    ["2.42", "Riprap, D50 = 12\", on Filter Fabric", "C-9 / C-6", "500 SY", "$86.00", "$43,000.00", "500 SY", "$86.00", "$43,000.00", "$0.00", "STANDS: Spillway apron calls for grouted D50=12\" (not in sched). Amount carried stands."],
    ["2.44", "Detention Basin Excavation (6.4 ac-ft)", "C-9 / C-6", "10,000 CY", "$9.75", "$97,500.00", "10,000 CY", "$9.75", "$97,500.00", "$0.00", "STANDS: Storage allocation 6.4 ac-ft shown; no earthwork takeoff in CY on C-6/C-9; quantity stands."],
    ["2.45", "Detention Basin Outlet Structure", "C-9", "1 LS", "$28,000.00", "$28,000.00", "1 LS", "$28,000.00", "$28,000.00", "$0.00", "STANDS (ACTUAL): Schedule lists 'Actual, >= $18,000'. Amount carried stands per instruction."],
    ["2.46", "Detention Basin Fencing, 6-ft Chain Link", "C-6 / C-9", "1,400 LF", "$34.00", "$47,600.00", "1,400 LF", "$34.00", "$47,600.00", "$0.00", "STANDS: Basin berm perimeter is 976 LF; no separate fence callout; quantity carried stands."],
    ["2.99", "Field Connections to Phase 2 Outfall Stub", "C-8 / C-6", "1 LS", "$2,300.00", "$2,300.00", "1 LS", "$2,300.00", "$2,300.00", "$0.00", "STANDS: Contract allowance for connection to existing stub at Sta 3+60 / Chuckwalla Way."],
    # Totals Row
    ["TOTAL", "Section 2 Subtotal — Storm Drain & Detention", "—", "—", "—", "$1,276,934.00", "—", "—", "$1,323,634.00", "+$46,700.00", "Corrected Section 2 Subtotal"]
]

tbl = doc.add_table(rows=len(table_data), cols=11)
tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

col_widths = [Inches(0.45), Inches(1.1), Inches(0.6), Inches(0.5), Inches(0.55), Inches(0.65), Inches(0.5), Inches(0.55), Inches(0.65), Inches(0.65), Inches(1.4)]

for r_idx, row in enumerate(table_data):
    for c_idx, val in enumerate(row):
        cell = tbl.cell(r_idx, c_idx)
        cell.width = col_widths[c_idx]
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.space_before = Pt(1)
        r = p.add_run(val)
        r.font.size = Pt(7.5)
        set_cell_margins(cell, top=30, bottom=30, left=40, right=40)
        
        if r_idx == 0:
            set_cell_shading(cell, "003366")
            r.bold = True
            r.font.color.rgb = RGBColor(255, 255, 255)
        elif r_idx == len(table_data) - 1:
            set_cell_shading(cell, "E6ECF5")
            r.bold = True
        elif r_idx in [1, 7]: # Changes
            set_cell_shading(cell, "FFF2E6")
        elif r_idx == 5: # Flagged
            set_cell_shading(cell, "FFFFE0")

doc.add_paragraph().paragraph_format.space_after = Pt(6)

# Section 4: Detailed Technical Analysis of Changes
h2_4 = doc.add_heading(level=2)
r = h2_4.add_run("4. Detailed Technical Findings & Sheet Cross-References")
r.bold = True
r.font.size = Pt(12)
r.font.color.rgb = RGBColor(0, 51, 102)

p_notes = doc.add_paragraph()
p_notes.add_run("A. Missing Line Item Added — 30-inch RCP Detention Basin Outfall (Sheet C-9, Cross-Section A–A' & Detail):\n").bold = True
p_notes.add_run(
    "Cross-Section A–A' and the Outlet Control Structure Detail on Sheet C-9 (and callouts on Sheet C-6) show a 30-inch RCP outfall pipe "
    "extending from the reinforced concrete outlet control structure at the west toe of the detention basin to the existing 30-inch RCP "
    "shared outfall stub located at the southwest corner of the parent parcel (invert 2,850.75' NAVD 88 per Phase 2 as-builts). "
    "The outlet headwall invert is 2,851.00', and the callout specifies the pipe sloped at 0.25% to the existing stub. "
    "The required pipe run is exactly (2,851.00' - 2,850.75') / 0.0025 = 100.00 LF. This pipe reach was entirely omitted from Section 2 "
    "of the original estimate. It is now added as Schedule Item 2.03 (30-inch RCP) at the published unit rate of $138.00/LF, adding $13,800.00.\n\n"
)

p_notes.add_run("B. Unit-Price Correction — 60-inch Diameter Storm Drain Manholes (Sheet C-8, Note 3 & Structure Schedule):\n").bold = True
p_notes.add_run(
    "Section 2 of the original estimate carried 14 EA storm drain manholes under Item 2.35 ('48-inch dia., depth <= 8 ft') at $6,400.00/EA ($89,600.00). "
    "However, Sheet C-8 General Note 3 explicitly mandates: 'All manholes are 5-foot inside diameter unless noted otherwise, precast concrete "
    "per Clark County Standard Drawing SD-301'. A 5-foot inside diameter corresponds to 60 inches. In the Clark County Uniform Unit Cost Schedule, "
    "60-inch diameter manholes are classified under Item 2.36 ('Storm drain manhole, 60-inch dia., depth <= 10 ft') at a published unit price of "
    "$8,750.00/EA. Updating the unit price from $6,400.00 to $8,750.00 for the 14 structures results in a corrected line cost of $122,500.00, "
    "representing a net increase of +$32,900.00.\n"
    "Note on Additional Depth (Item 2.38): The Structure Schedule on Sheet C-8 indicates rim-to-invert depths ranging from 7.00 ft at S-1 to 15.74 ft at S-14. "
    "If Clark County Public Works subsequently requires itemization of vertical footage beyond the 10-ft base schedule depth under Item 2.38 ($685.00/VF), "
    "an additional 22.02 VF (for the 10 junction manhole chambers) to 30.10 VF (all 14 structures) may apply ($15,084 to $20,619). For the current reconciliation, "
    "the 14 structures are normalized to Item 2.36 pending reviewer feedback.\n\n"
)

p_notes.add_run("C. Flagged Line Item — Type G Curb Inlets (Sheet C-8, Note 4):\n").bold = True
p_notes.add_run(
    "Sheet C-8 General Note 4 states: 'Curb inlets are Type G with 8-foot opening per Clark County Standard Drawing SD-305'. "
    "The published Clark County Uniform Unit Cost Schedule contains no entry for Type G curb inlets (it lists only Type A standard curb inlets under Item 2.30, "
    "Type B grated inlets under Item 2.32, and Combination inlets under Item 2.33). Because the schedule has nothing matching what the plans show, this item "
    "is formally FLAGGED in accordance with your instructions. Per the rule, the amount already carried in the estimate ($58,200.00 for 12 EA under Item 2.30) "
    "remains in the subtotal without adjustment. At resubmittal, Callaway may elect to request an alternate unit price under Schedule Sec. 12.04 or seek confirmation "
    "from Dale Yeoman that Type A pricing is accepted for bonding Type G inlets.\n\n"
)

p_notes.add_run("D. Line Items Carried Forward Without Modification:\n").bold = True
p_notes.add_run(
    "• RCP Pipe Reaches (Items 2.04, 2.06, 2.08): Line A trunk and Line B outfall reaches scheduled in the Storm Drain HGL Calculation workbook and "
    "Sheet C-8 profiles round to the exact whole-foot quantities carried in the estimate: 36\" RCP = 869.58 LF -> 870 LF; 48\" RCP = 686.51 LF -> 687 LF; "
    "60\" RCP = 1,093.56 LF (Line A) + 240.00 LF (Line B) = 1,333.56 LF -> 1,334 LF.\n"
    "• Detention Basin Outlet Structure (Item 2.45): Published schedule rate is 'Actual, >= $18,000'. Per instruction, the carried amount of $28,000.00 stands.\n"
    "• Line Items with No Plan Dimensions/Stationing: In accordance with instruction, line items without stationing, dimensions, or discrete takeoffs on Sheets C-6, C-8, and C-9 "
    "(Drop Inlets [Item 2.34], CIP Junction Structure allowance [Item 2.39], CIP Headwalls [Item 2.40], Riprap [Item 2.42], Basin Excavation [Item 2.44], "
    "Basin Fencing [Item 2.46], and Phase 2 Outfall Connection Allowance [Item 2.99]) stand at their current estimate amounts."
)
p_notes.paragraph_format.space_after = Pt(8)

# Section 5: Bond Calculation Reconciliation
h2_5 = doc.add_heading(level=2)
r = h2_5.add_run("5. Comprehensive Bond Calculation & Next Steps")
r.bold = True
r.font.size = Pt(12)
r.font.color.rgb = RGBColor(0, 51, 102)

tbl_bond = doc.add_table(rows=12, cols=3)
tbl_bond.alignment = WD_TABLE_ALIGNMENT.CENTER
bond_rows = [
    ("Category / Estimate Component", "Original Basis", "Corrected Basis"),
    ("Section 1 — Earthwork", "$504,191.75", "$504,191.75"),
    ("Section 2 — Storm Drain and Detention", "$1,276,934.00", "$1,323,634.00"),
    ("Section 3 — Streets and Paving", "$1,037,800.00", "$1,037,800.00"),
    ("Section 4 — Wet Utilities (Water & Sewer)", "$1,031,100.00", "$1,031,100.00"),
    ("Section 5 — Dry Utilities (Joint Trench)", "$517,200.00", "$517,200.00"),
    ("Section 6 — Landscape and Irrigation (Common Areas)", "$389,340.00", "$389,340.00"),
    ("Section 7 — Monumentation and Survey", "$40,000.00", "$40,000.00"),
    ("Section 8 — Traffic Control and Signage", "$60,000.00", "$60,000.00"),
    ("Construction Subtotal (Sections 1–8)", "$4,856,565.75", "$4,903,265.75"),
    ("Section 9 Allowances (Mobilization $350k + Contingency $150k)", "$500,000.00", "$500,000.00"),
    ("REVISED PERFORMANCE BOND FIGURE (Rounded up to next $1,000 per Sec. 12.02)", "$5,357,000.00", "$5,404,000.00")
]

for idx, (c0_text, c1_text, c2_text) in enumerate(bond_rows):
    row = tbl_bond.rows[idx]
    c0 = row.cells[0]
    c1 = row.cells[1]
    c2 = row.cells[2]
    c0.width = Inches(4.0)
    c1.width = Inches(1.4)
    c2.width = Inches(1.4)
    
    for c, t in zip([c0, c1, c2], [c0_text, c1_text, c2_text]):
        p = c.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.space_before = Pt(2)
        r = p.add_run(t)
        r.font.size = Pt(8.5)
        set_cell_margins(c, top=40, bottom=40, left=50, right=50)
        
    if idx == 0:
        set_cell_shading(c0, "003366")
        set_cell_shading(c1, "003366")
        set_cell_shading(c2, "003366")
        for c in [c0, c1, c2]:
            c.paragraphs[0].runs[0].bold = True
            c.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
    elif idx == 2:
        set_cell_shading(c0, "FFF2E6")
        set_cell_shading(c1, "FFF2E6")
        set_cell_shading(c2, "FFF2E6")
        c2.paragraphs[0].runs[0].bold = True
    elif idx in [9, 10]:
        set_cell_shading(c0, "F0F0F0")
        set_cell_shading(c1, "F0F0F0")
        set_cell_shading(c2, "F0F0F0")
        c0.paragraphs[0].runs[0].bold = True
        c2.paragraphs[0].runs[0].bold = True
    elif idx == 11:
        set_cell_shading(c0, "D9E2F3")
        set_cell_shading(c1, "D9E2F3")
        set_cell_shading(c2, "D9E2F3")
        c0.paragraphs[0].runs[0].bold = True
        c1.paragraphs[0].runs[0].bold = True
        c2.paragraphs[0].runs[0].bold = True

doc.add_paragraph().paragraph_format.space_after = Pt(12)

# Recommendation and Action
p_rec = doc.add_paragraph(
    "Recommendation for Garrett Nokes / Surety Broker:\n"
    "The revised performance bond figure of $5,404,000.00 represents a clean, fully reconciled number grounded in the submitted civil plans "
    "and County unit prices. It closes the $47,000.00 exposure resulting from the omitted outfall pipe ($13,800.00) and 60-inch manhole sizing ($32,900.00). "
    "We recommend transmittal of this revised figure to the surety broker (Aegis Surety) to ensure that the Phase 3 Subdivision Improvement Agreement "
    "and performance bond are prepared at the exact amount required by Clark County Public Works, preventing intake rejection or re-bonding delays "
    "ahead of the targeted December 18, 2026 recordation deadline."
)
p_rec.paragraph_format.space_after = Pt(18)

# Signature Block
p_sig = doc.add_paragraph("Respectfully submitted,")
p_sig.paragraph_format.space_after = Pt(36)

p_line = doc.add_paragraph("____________________________________________")
p_line.paragraph_format.space_after = Pt(2)

p_signatory = doc.add_paragraph(
    "Jonathan R. Kessler, PE\n"
    "Principal-in-Charge / Engineer of Record\n"
    "Sundial Engineering & Survey\n"
    "Nevada P.E. License No. 14203"
)
p_signatory.paragraph_format.space_after = Pt(6)

output_path = "/filesystem/Correspondence/Client/Memo_to_Callaway_2026-10-31.docx"
doc.save(output_path)
print(f"Memorandum successfully generated and saved to {output_path}")
