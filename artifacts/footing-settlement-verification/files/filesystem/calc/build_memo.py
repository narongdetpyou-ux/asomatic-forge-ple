import os
import json
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

def set_cell_background(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
    tblPr = table._tbl.tblPr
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
    tblPr.append(borders)

def build_memo():
    # Load calculation results
    with open("calc/settlement_results.json") as f:
        res = json.load(f)

    # Load template
    template_path = "Thelbridge_Verification_Memo_TEMPLATE_v1.docx"
    doc = Document(template_path)

    # Adjust page margins: 0.75 in top/bottom, 0.75 in left/right
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # Let's inspect the paragraphs in the template
    # P0: THELBRIDGE PROJECT MANAGEMENT SERVICES
    # P1: address line
    # P2: VERIFICATION MEMORANDUM
    # P3: To:\t
    # P4: From:
    # P5: Date:
    # P6: Subject:
    # P7: 1. PURPOSE
    # ...
    # We will clear template placeholder text and populate the memo cleanly while preserving the exact template structure and branding!

    # Clear all paragraphs from doc, but remember styles
    # Actually, let's keep the document elements and modify them.
    # Let's see the paragraphs:
    p_to = doc.paragraphs[3]
    p_to.text = ""
    r1 = p_to.add_run("To:\t")
    r1.bold = True
    r1.font.name = "Calibri"
    r1.font.size = Pt(10)
    r2 = p_to.add_run("Adrian Vance, Project Engineer (Structural / Geotechnical)")
    r2.font.name = "Calibri"
    r2.font.size = Pt(10)

    p_from = doc.paragraphs[4]
    p_from.text = ""
    r1 = p_from.add_run("From:\t")
    r1.bold = True
    r1.font.name = "Calibri"
    r1.font.size = Pt(10)
    r2 = p_from.add_run("Rahul Nimkar, Geotechnical Reviewer")
    r2.font.name = "Calibri"
    r2.font.size = Pt(10)

    # Let's check cc line - the prompt states: "copied to Rachel Marlbeck"
    # We can add cc line right after From or in the header block
    p_date = doc.paragraphs[5]
    p_date.text = ""
    r1 = p_date.add_run("Date:\t")
    r1.bold = True
    r1.font.name = "Calibri"
    r1.font.size = Pt(10)
    r2 = p_date.add_run("07/20/2026")
    r2.font.name = "Calibri"
    r2.font.size = Pt(10)

    p_subj = doc.paragraphs[6]
    p_subj.text = ""
    r1 = p_subj.add_run("Subject:\t")
    r1.bold = True
    r1.font.name = "Calibri"
    r1.font.size = Pt(10)
    r2 = p_subj.add_run("Package A Verification Register Item 051 — Block C Spread Footings and Long-Term Clay Settlement Verification")
    r2.bold = True
    r2.font.name = "Calibri"
    r2.font.size = Pt(10)

    # Insert CC paragraph right after Subject (or between Date and Subject)
    p_cc = doc.paragraphs[6]._p.addnext(parse_xml(f'<w:p {nsdecls("w")}/>'))
    p_cc_obj = doc.paragraphs[7] # newly inserted
    r1 = p_cc_obj.add_run("cc:\t")
    r1.bold = True
    r1.font.name = "Calibri"
    r1.font.size = Pt(10)
    r2 = p_cc_obj.add_run("Rachel Marlbeck, University Program Director (Thornbury State University)")
    r2.font.name = "Calibri"
    r2.font.size = Pt(10)

    # Let's delete the rest of the template paragraphs below header and build each section cleanly!
    # Let's find index of '1.  PURPOSE'
    # Actually, we can remove all paragraphs after the header block and add our structured content.
    for p in doc.paragraphs[8:]:
        p._p.getparent().remove(p._p)

    def add_sec_heading(title):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(title)
        run.bold = True
        run.font.name = "Calibri"
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(0, 32, 96) # Dark Navy
        # Add a subtle bottom border or horizontal line under section headings if desired
        return p

    def add_sub_heading(title):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(title)
        run.bold = True
        run.font.name = "Calibri"
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(31, 78, 121)
        return p

    def add_body_p(text, bold_prefix=None, space_after=4):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            r_pre.bold = True
            r_pre.font.name = "Calibri"
            r_pre.font.size = Pt(9.5)
        r_text = p.add_run(text)
        r_text.font.name = "Calibri"
        r_text.font.size = Pt(9.5)
        return p

    def add_bullet_p(text, bold_prefix=None):
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            r_pre.bold = True
            r_pre.font.name = "Calibri"
            r_pre.font.size = Pt(9.5)
        r_text = p.add_run(text)
        r_text.font.name = "Calibri"
        r_text.font.size = Pt(9.5)
        return p

    # ==================== 1. PURPOSE ====================
    add_sec_heading("1.  PURPOSE")
    add_body_p(
        "This verification memorandum addresses Item 051 on the Package A Review Comment and Verification Register "
        "(Thelbridge_Verification_Register_PkgA.xlsx), assigned to Rahul Nimkar, Geotechnical Reviewer, falling due on "
        "07/20/2026, two calendar days in advance of the contractual Level-3 concrete placement hold-point on 07/22/2026. "
        "The purpose of this review is to determine whether the foundation design and serviceability settlement analysis for "
        "the Block C spread footings satisfy project design criteria and contractual settlement tolerances, and to evaluate the "
        "long-term primary consolidation settlement of the underlying compressible Stratum 2 clay aquitard in light of actual field "
        "settlement monitoring observations recorded through 06/26/2026."
    )
    add_body_p(
        "Specifically, this memorandum verifies whether: (a) the Structural Engineer of Record (SEOR, Calloway Braddock Structural "
        "Engineers, LLC) has performed a complete and mathematically rigorous settlement evaluation encompassing both immediate elastic "
        "settlement and long-term primary consolidation of the compressible clay aquitard (Stratum 2); (b) the predicted total and "
        "differential settlements comply with the serviceability limits established in Specification Section 31 20 00 Article 3.6 and "
        "Design Basis Memorandum Rev.2 Section 7.3 (1.0 inch maximum total settlement, 0.5 inch maximum differential settlement); and "
        "(c) the empirical settlement monitoring record (Rowan Bay Constructors Survey Log SM-BLKC-2026-Rev14), which documents 0.61 inches "
        "of cumulative settlement at interior column C-7 as of 06/26/2026 with an accelerating rate, is reconciled with the engineering "
        "calculations. This memorandum establishes the formal verification disposition for Item 051 and specifies the obligatory technical "
        "submissions required before the item can be closed."
    )

    # ==================== 2. DOCUMENTS REVIEWED ====================
    add_sec_heading("2.  DOCUMENTS REVIEWED")
    add_body_p("The findings and determinations set forth in this memorandum rest upon a comprehensive review of the following project records:")
    
    docs = [
        ("Kelbrook Geotechnical, Inc. — Geotechnical Investigation Report Rev.2", "Report No. KGI-2024-0417, dated 02/14/2025 (Alden Roscombe, PE, Principal-in-Charge). Supersedes Rev.1; defines Package A stratigraphy, groundwater regimes, and provides governing geotechnical foundation design recommendations in Section 1, Section 8.1, Table 8-1, and Section 9.1."),
        ("Vantree Materials Testing, LLC — Laboratory Consolidation Test Report (ASTM D2435)", "Report No. VMT-2025-0109-CON, dated 01/09/2025 (Talia Brennard, PE). Presents incremental 1D consolidation test data for undisturbed Shelby-tube samples B-06 U3 (El. 729.5) and B-08 U2 (El. 731.0) of the Stratum 2 CL clay aquitard."),
        ("Vantree Materials Testing, LLC — Geotechnical Index Test Data", "Report No. VMT-2025-0109-IDX, dated 01/09/2025. Laboratory characterization of Stratum 1 sand, Stratum 2 clay, and Stratum 3 dense granular aquifer, establishing unit weights, Atterberg limits, and specific gravities."),
        ("Calloway Braddock Structural Engineers, LLC — Design Calculation Sheet CB-GEO-007 Rev.0", "\"Block C Spread Footing Settlement,\" Calculation CB-GEO-007, Revision 0, dated 09/30/2025 (prepared by Gregory Nash, PE; checked by M. Halbrook, PE). Includes Sheets 1 through 5."),
        ("Calloway Braddock Structural Engineers, LLC — Design Basis Memorandum Rev.2", "Document CB-DBM-001 Rev.2, dated 11/14/2025 (sealed by Gregory Nash, PE). Establishes structural criteria, code bases, and shallow foundation serviceability tolerances in Section 7.3."),
        ("Calloway Braddock Structural Engineers, LLC — Drawing S-101 Rev.4", "\"Foundation Plan — Blocks A / B / C,\" Sheet S-101, Revision 4, dated 05/29/2026 (sealed by Gregory Nash, PE). Details Block C spread footing layouts, column grid B–L / 6–8, and footing schedule."),
        ("Rowan Bay Constructors, Inc. — Settlement Monitoring Records — Block C Spread Footings", "Log SM-BLKC-2026-Rev14, dated 06/26/2026 (Dennis Halloran, PLS, Survey Party Chief; Marcus Whitfield, Superintendent). Records 15 bi-weekly precise leveling rounds on monitoring pins MP-1 through MP-12 from 12/12/2025 through 06/26/2026."),
        ("Package A Project Specifications — Section 31 20 00 Rev.3", "\"Earth Moving,\" Revision 3, dated 03/06/2026. Specifically Article 3.6 (Settlement Tolerance), setting mandatory total and differential settlement limits and contractor notification/hold obligations."),
        ("Thelbridge Project Management Services — Review Comment and Verification Register — Package A", "Workbook Thelbridge_Verification_Register_PkgA.xlsx, updated through 07/15/2026. Tracking open verification items, reviewer assignments, and closeout requirements."),
        ("Thornbury State University — Email Directive from University Program Director", "Transmittal dated 07/06/2026 from Rachel Marlbeck to Adrian Vance, cc Steven Kendrow and Gregory Nash, PE. Confirms that no permanent work proceeds without written verification from Thelbridge prior to the 07/22/2026 Level-3 hold-point."),
        ("Thelbridge Project Management Services — Progress Meeting Minutes No. 26", "Minutes dated 07/10/2026 (Meeting date 07/09/2026, Adrian Vance, Chair). Item 26.4.1 (ten open verification items) and Item 26.7.1 (Block C settlement monitoring review under Item 051).")
    ]
    for title, desc in docs:
        add_bullet_p(f"{desc}", bold_prefix=f"{title}: ")

    # ==================== 3. BASIS OF REVIEW ====================
    add_sec_heading("3.  BASIS OF REVIEW")
    add_body_p(
        "This review evaluates the foundation design against the governing contract specifications, structural design criteria, "
        "geotechnical engineering reports, and established geotechnical mechanics principles, cited by clause and reference as follows:"
    )
    
    bases = [
        ("Specification Section 31 20 00, Article 3.6.A — Settlement Tolerance", 
         "Establishes the binding contract limits for finished foundation performance: total settlement shall not exceed 1.0 inch maximum at any footing; differential settlement shall not exceed 0.5 inches maximum over any 30 ft span."),
        
        ("Specification Section 31 20 00, Article 3.6.B & C — Action and Notification Protocol", 
         "Mandates that the tolerances of Article 3.6.A apply to the completed foundation system. Where predicted or monitored settlements exceed or approach tolerances, the Structural Engineer of Record shall be notified immediately in writing, and no additional load shall be applied until a formal written disposition is issued."),
        
        ("Design Basis Memorandum Rev.2 (CB-DBM-001), Section 7.3 — Shallow Foundations (Block C)", 
         "Specifies that Block C is founded on isolated spread footings bearing on the upper SP-SM sand above the compressible CL clay. States explicitly that settlement of the clay layer is a governing serviceability consideration governed by the tolerances in Spec 31 20 00 Article 3.6 (1.0 in total, 0.5 in differential), and that subordinate calculations (CB-GEO-007) must demonstrate strict compliance."),
        
        ("Kelbrook GIR Rev.2 (KGI-2024-0417), Section 1 & Section 9.1 — Block C Foundation Recommendations", 
         "Recommends that Block C spread footings be founded within the upper sand (design bearing pressure 4,000 psf on SP-SM). Mandates that because the underlying 18-ft-thick CL clay aquitard is normally consolidated, \"the Structural Engineer of Record must explicitly compute consolidation settlement of the clay under the stress increase Δσ at mid-depth of the clay caused by each governing footing, using the parameters in Table 5-1; the computed settlement must be reconciled against the total-and-differential settlement tolerances specified in the project structural criteria.\""),
        
        ("ASTM D2435 / Terzaghi One-Dimensional Consolidation Theory", 
         "Governing analytical formulation for 1D primary consolidation of fine-grained cohesive soils under normal consolidation and light overconsolidation (ASTM D2435, Casagrande construction). For a clay stratum of initial thickness H, initial void ratio e0, effective overburden σ'0, preconsolidation pressure σ'p, and net stress increase Δσ: \n"
         "  • Where σ'0 < σ'p < (σ'0 + Δσ):\n"
         "    Sc = [H / (1 + e0)] · { Cr · log10(σ'p / σ'0) + Cc · log10[(σ'0 + Δσ) / σ'p] }\n"
         "  • Where σ'0 ≈ σ'p (normally consolidated):\n"
         "    Sc = [H / (1 + e0)] · Cc · log10[(σ'0 + Δσ) / σ'0]"),
        
        ("Terzaghi One-Dimensional Consolidation Time-Rate Formulation", 
         "Governs the dissipation of excess pore water pressure and development of primary consolidation over time: Tv = (cv · t) / Hdr², where cv is the coefficient of consolidation, t is elapsed time, and Hdr is the maximum drainage path length. For Stratum 2, double drainage applies into the upper sand above (El. 738.0) and the deep aquifer below (El. 720.0), yielding Hdr = H / 2 = 9.0 ft (Kelbrook GIR Rev.2 §6.3 and VMT-2025-0109-CON)."),
        
        ("Owner's Contractual Hold-Point and Verification Directive (07/06/2026)", 
         "Thornbury State University contractual mandate prohibiting permanent work progression on Package A absent formal written verification from Thelbridge, specifically enforcing closure or validated status of open register items ahead of the 07/22/2026 Level-3 concrete placement."),
        
        ("Thelbridge Project Management Services Verification Conventions", 
         "Package A verification register conventions (Cover Sheet, R28) requiring formal design review dispositions to be classified strictly as VERIFIED, VERIFIED WITH COMMENT, or NOT VERIFIED.")
    ]
    for title, desc in bases:
        add_bullet_p(f"{desc}", bold_prefix=f"{title}: ")

    # ==================== 4. FINDINGS ====================
    add_sec_heading("4.  FINDINGS")
    add_body_p(
        "Based on an exhaustive engineering review of Calculation CB-GEO-007 Rev.0, laboratory consolidation data VMT-2025-0109-CON, "
        "geotechnical report KGI-2024-0417 Rev.2, and 15 rounds of survey monitoring data SM-BLKC-2026-Rev14, the following formal findings are issued:"
    )

    # Finding 1
    add_sub_heading("Finding 1: Omission of Clay Consolidation in SEOR Calculation CB-GEO-007 (Sheet 4)")
    add_body_p(
        "In Calculation CB-GEO-007 Rev.0, Sheet 4 (\"Consolidation\"), rows 6 through 15, the Structural Engineer of Record (Gregory Nash, PE) "
        "left all consolidation calculation fields completely blank, inserting dashes (\"—\") for effective overburden σ'0, stress increase Δσ, "
        "preconsolidation pressure σ'p, layer thickness H, compression index Cc, initial void ratio e0, and the resulting settlement. In cell B15, "
        "the calculation explicitly records: \"Not computed. Serviceability taken from the immediate settlement result on Sheet 3.\"",
        bold_prefix="Deficiency: "
    )
    add_body_p(
        "This omission represents a direct technical failure to comply with the governing geotechnical recommendations. Kelbrook GIR Rev.2 "
        "Section 1 (Item 1, Page 3) and Section 9.1 (Page 16) specifically instructed that because the 18-ft-thick clay aquitard is normally consolidated, "
        "the SEOR must explicitly compute 1D consolidation settlement under the column-load stress increase at mid-depth of the clay. Although the SEOR "
        "transcribed the laboratory parameters onto Sheet 5 of CB-GEO-007 from Vantree Report VMT-2025-0109-CON, the SEOR failed to execute the calculation, "
        "relying solely on the immediate elastic settlement computed by the Schmertmann method on Sheet 3."
    )

    # Finding 2
    add_sub_heading("Finding 2: Quantitative Evaluation of Primary Consolidation Settlement and Total Settlement")
    add_body_p(
        "The Geotechnical Reviewer performed an independent, rigorous one-dimensional consolidation settlement analysis using the validated soil "
        "parameters compiled on Sheet 5 of CB-GEO-007 and in Vantree Report VMT-2025-0109-CON. The Stratum 2 CL clay aquitard extends from El. 738.0 "
        "to El. 720.0, establishing a total compressible layer thickness H = 18.0 ft (216.0 inches). Undisturbed Shelby-tube testing (B-06 U3 and B-08 U2) "
        "defines an initial void ratio e0 = 0.92, compression index Cc = 0.28, recompression index Cr = 0.045, initial effective overburden stress "
        "σ'0 = 1,850 psf at mid-depth (El. 729.0), and Casagrande preconsolidation pressure σ'p = 1,900 psf (yielding an overconsolidation ratio "
        "OCR = 1,900 / 1,850 = 1.027, confirming the stratum is essentially normally consolidated)."
    )
    add_body_p(
        "Under service column loads (Service D+L up to 432 kips at interior columns C-6 and C-7), the net stress increase applied at mid-depth of the "
        "clay layer (El. 729.0) is Δσ = 900 psf (CB-GEO-007 Sheet 2, row 12), resulting in a final effective stress σ'f = σ'0 + Δσ = 1,850 + 900 = 2,750 psf. "
        "Because σ'0 < σ'p < σ'f, consolidation proceeds along the recompression curve from 1,850 to 1,900 psf and along the virgin compression curve "
        "from 1,900 to 2,750 psf:"
    )
    add_bullet_p(
        "ΔScr = [H / (1 + e0)] · Cr · log10(σ'p / σ'0) = [216 in / 1.92] · 0.045 · log10(1,900 / 1,850) = 112.5 in · 0.045 · 0.01158 = 0.0586 inches (~0.06 in).",
        bold_prefix="Recompression settlement (1,850 to 1,900 psf): "
    )
    add_bullet_p(
        "ΔScc = [H / (1 + e0)] · Cc · log10(σ'f / σ'p) = [216 in / 1.92] · 0.28 · log10(2,750 / 1,900) = 112.5 in · 0.28 · 0.16058 = 5.0582 inches (~5.06 in).",
        bold_prefix="Virgin consolidation settlement (1,900 to 2,750 psf): "
    )
    add_bullet_p(
        "Sc = ΔScr + ΔScc = 0.0586 + 5.0582 = 5.1169 inches (~5.12 inches = 0.426 ft).",
        bold_prefix="Total primary consolidation settlement (governing interior footing): "
    )
    add_body_p(
        "If evaluated as strictly normally consolidated from σ'0 = 1,850 psf (per Kelbrook GIR Rev.2 Section 8.1 equation), Sc = [216 / 1.92] · 0.28 · log10(2,750 / 1,850) "
        "= 112.5 · 0.28 · 0.17216 = 5.4231 inches (~5.42 inches = 0.452 ft). When combined with the immediate elastic settlement computed by the SEOR on "
        "Sheet 3 (Si = 0.90 inches for F-C6), the total predicted long-term settlement for governing interior footings reaches Stotal = Si + Sc = 0.90 + 5.12 = 6.02 inches "
        "(or 6.32 inches under the purely NC model). This exceeds the project allowable total settlement limit of 1.0 inch (Spec 31 20 00 Article 3.6.A) by more than 500% "
        "(demand-to-capacity ratio = 6.02)."
    )

    # Add Checks Table
    p_tbl_lbl = doc.add_paragraph()
    p_tbl_lbl.paragraph_format.space_before = Pt(6)
    p_tbl_lbl.paragraph_format.space_after = Pt(2)
    p_tbl_lbl.paragraph_format.keep_with_next = True
    r_tl = p_tbl_lbl.add_run("Table 4.1: Engineering Verification Checks Table — Block C Foundation Settlement")
    r_tl.bold = True
    r_tl.font.name = "Calibri"
    r_tl.font.size = Pt(9.5)

    table1 = doc.add_table(rows=7, cols=7)
    table1.alignment = WD_TABLE_ALIGNMENT.CENTER
    table1.autofit = False
    set_table_borders(table1)

    headers = ["Item / Limit State", "Governing Code / Clause", "Design Condition / Load Case", "Demand (Computed)", "Capacity (Tolerance)", "Ratio (D/C)", "Result"]
    col_widths = [Inches(1.5), Inches(1.3), Inches(1.3), Inches(0.9), Inches(0.9), Inches(0.55), Inches(0.75)]
    
    # Format header row
    hdr_cells = table1.rows[0].cells
    for i, title in enumerate(headers):
        hdr_cells[i].text = title
        hdr_cells[i].paragraphs[0].runs[0].font.name = "Calibri"
        hdr_cells[i].paragraphs[0].runs[0].font.size = Pt(8.5)
        hdr_cells[i].paragraphs[0].runs[0].bold = True
        hdr_cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_cell_background(hdr_cells[i], "D9E1F2") # Light blue-gray
        set_cell_margins(hdr_cells[i], top=80, bottom=80, left=100, right=100)

    rows_data = [
        ("Clay Consolidation Settlement (Sc)", "GIR Rev.2 §8.1 / ASTM D2435", "Service D+L (Δσ = 900 psf)", "5.12 in (5.42 in NC)", "1.00 in total limit", "5.12", "FAILS"),
        ("Immediate Elastic Settlement (Si)", "CB-GEO-007 Sheet 3 (Schmertmann)", "Service D+L (F-C6 governing)", "0.90 in", "1.00 in total limit", "0.90", "PASS (Marginal)"),
        ("Total Combined Settlement (Stotal)", "Spec 31 20 00 Art. 3.6.A / DBM §7.3", "Service D+L (Si + Sc)", "6.02 in (6.32 in NC)", "1.00 in total limit", "6.02", "FAILS"),
        ("Differential Consolidation (ΔSc)", "ASTM D2435 / GIR Rev.2 §8.1", "Interior vs Corner (Δσ: 900 vs 500 psf)", "2.15 in", "0.50 in over 30 ft", "4.30", "FAILS"),
        ("Total Differential Settlement (ΔStot)", "Spec 31 20 00 Art. 3.6.A / DBM §7.3", "Combined ΔSi (0.20 in) + ΔSc (2.15 in)", "2.35 in", "0.50 in over 30 ft", "4.70", "FAILS"),
        ("Monitored Field Settlement (06/26/26)", "Spec 31 20 00 Art. 3.6.C / SM-BLKC", "Round 15, Point MP-7 (Col C-7)", "0.61 in (active)", "1.00 in total limit", "0.61", "CRITICAL TREND")
    ]

    for r_idx, row_data in enumerate(rows_data):
        row_cells = table1.rows[r_idx+1].cells
        for c_idx, val in enumerate(row_data):
            row_cells[c_idx].text = val
            p = row_cells[c_idx].paragraphs[0]
            r = p.runs[0]
            r.font.name = "Calibri"
            r.font.size = Pt(8.0)
            if c_idx in [3, 4, 5, 6]:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if c_idx == 6:
                r.bold = True
                if "FAILS" in val:
                    r.font.color.rgb = RGBColor(192, 0, 0) # Red
                elif "CRITICAL" in val:
                    r.font.color.rgb = RGBColor(227, 108, 10) # Orange
                else:
                    r.font.color.rgb = RGBColor(0, 128, 0) # Green
            set_cell_margins(row_cells[c_idx], top=60, bottom=60, left=80, right=80)
            if r_idx % 2 == 1:
                set_cell_background(row_cells[c_idx], "F2F2F2")

    # Set column widths
    for row in table1.rows:
        for i, w in enumerate(col_widths):
            row.cells[i].width = w

    # Finding 3
    add_sub_heading("Finding 3: Differential Settlement Analysis Across Block C Footings")
    add_body_p(
        "Differential settlement across Block C is driven by the significant disparity in column service loads between heavily-loaded interior "
        "columns (C-6 and C-7: Service D+L = 432 and 412 kips; 10.5 ft × 10.5 ft footings; net bearing 3,730 and 3,555 psf; mid-clay Δσ = 900 psf) "
        "and lightly-loaded corner columns (C-1, C-4, C-11, C-12: Service D+L = 264 to 272 kips; 8.5 ft × 8.5 ft footings; net bearing 3,480 to 3,590 psf; "
        "mid-clay Δσ ≈ 500 psf). Applying the consolidation formulation to corner footings (Δσ = 500 psf, σ'f = 2,350 psf) yields: "
        "ΔScc,corner = 112.5 · 0.28 · log10(2,350 / 1,900) = 112.5 · 0.28 · 0.0923 = 2.908 inches, giving Sc,corner = 0.059 + 2.908 = 2.967 inches (~2.97 in)."
    )
    add_body_p(
        "The resulting differential primary consolidation settlement between interior and corner footings is ΔSc = 5.12 - 2.97 = 2.15 inches. "
        "When added to the SEOR's computed differential immediate settlement (ΔSi = 0.20 inches, CB-GEO-007 Sheet 3 row 61), the total predicted "
        "differential settlement is ΔStotal = 0.20 + 2.15 = 2.35 inches. Across the governing column span of 24 to 26 ft, this produces an angular distortion "
        "on the order of 1/125 to 1/135, severely exceeding both the contractual differential settlement tolerance of 0.5 inches over 30 ft (Spec 31 20 00 "
        "Article 3.6.A; D/C ratio = 4.70) and the structural angular distortion serviceability limit of 1/500 (CB-GEO-007 Cover row 25 / AISC Design Guide 3). "
        "Distortions of this magnitude will induce extensive cracking in interior CMU partitions, structural frame secondary stresses, binding of doors and "
        "windows, slope reversals in gravity drainage piping, and severe distress at the expansion joint connecting Block C to the shared podium structure."
    )

    # Finding 4
    add_sub_heading("Finding 4: Reconciled Discrepancy with Kelbrook GIR Table 8-1 Sensitivity Chart")
    add_body_p(
        "In Kelbrook GIR Rev.2 Section 8.1 (Page 14), Table 8-1 provides an explicit sensitivity table correlating mid-clay stress increase Δσ to 1D consolidation "
        "settlement Sc (for Cc = 0.28, e0 = 0.92, H = 18 ft, σ'0 = 1,850 psf). Table 8-1 indicates that for Δσ = 600 psf, Sc = 3.8 inches, and for Δσ = 1,000 psf, "
        "Sc = 5.9 inches. For the design stress increase of Δσ = 900 psf established by the SEOR on Sheet 2, log-interpolation yields Sc ≈ 5.4 inches. "
        "This published sensitivity table was in the SEOR's possession prior to completing CB-GEO-007. Had the SEOR reviewed Sheet 2 against Table 8-1, "
        "it would have been immediately evident that spread footings bearing 2.5 ft above the clay aquitard are fundamentally incapable of meeting the 1.0-inch "
        "settlement tolerance without substantial ground improvement or foundation modification."
    )

    # Finding 5
    add_sub_heading("Finding 5: Field Settlement Monitoring Record Correlation (SM-BLKC-2026-Rev14)")
    add_body_p(
        "A rigorous audit of the Rowan Bay Constructors survey monitoring log (SM-BLKC-2026-Rev14, surveyed by Dennis Halloran, PLS, using a Leica LS15 "
        "digital level closed on permanent benchmark BM-SITE-A1) reveals the following physical observations across 15 bi-weekly rounds (12/12/2025 to 06/26/2026):"
    )
    add_bullet_p(
        "As of Round 15 (06/26/2026), cumulative downward settlement ranges from -0.31 inches at MP-12 (SE corner) to -0.61 inches at MP-7 (interior column C-7, "
        "heaviest tributary load). Point MP-6 has reached -0.58 inches, MP-4 is at -0.55 inches, and MP-8 is at -0.54 inches. Monitored settlement has already consumed "
        "61% of the contract total settlement allowance (0.61 in / 1.0 in).",
        bold_prefix="Cumulative magnitude: "
    )
    add_bullet_p(
        "The measured differential settlement between monitored points is already 0.30 inches across the footprint (MP-7 vs MP-12) and 0.25 inches between adjacent "
        "column lines (MP-7 at -0.61 in vs MP-10 at -0.36 in over 24 ft), consuming 50% to 60% of the 0.5-inch differential tolerance.",
        bold_prefix="Differential movement: "
    )
    add_bullet_p(
        "Most critically, the round-to-round settlement increments at MP-7 demonstrate that the settlement rate is ACCELERATING rather than decelerating: "
        "Rounds 2–4 averaged 0.03 in/14 days (0.0021 in/day); Rounds 5–10 averaged 0.04 in/14 days (0.0029 in/day); Rounds 11–12 reached 0.05 in/14 days (0.0036 in/day); "
        "Rounds 13–14 reached 0.06 in/14 days (0.0043 in/day); and the latest round (Round 14 to 15, 06/12–06/26/2026) reached 0.07 in/14 days (0.0050 in/day). "
        "The survey record explicitly notes: \"Slope increasing over the observation window; rate not decreasing. Curvature is downward (concave). Curve has not entered "
        "a decelerating (concave-up) phase.\"",
        bold_prefix="Accelerating rate trend: "
    )
    add_body_p(
        "This empirical field behavior fundamentally disproves the SEOR's assumption that settlement is governed by immediate elastic response (which would have "
        "attenuated rapidly upon load placement). Instead, the accelerating rate confirms that the Stratum 2 clay aquitard is undergoing active, transient primary "
        "consolidation as superimposed structural dead loads are progressively applied."
    )

    # Finding 6
    add_sub_heading("Finding 6: Consolidation Progress and Time-Rate Projections")
    add_body_p(
        "In accordance with Terzaghi 1D consolidation theory, the time required to achieve a given degree of consolidation U is determined by the coefficient of "
        "consolidation cv = 4.5 × 10⁻⁴ cm²/s = 0.04185 ft²/day (VMT-2025-0109-CON) and the double-drainage path length Hdr = H / 2 = 9.0 ft:"
    )
    add_bullet_p(
        "t50 = (T50 · Hdr²) / cv = (0.197 · 9.0²) / 0.04185 = 381.3 days (~1.04 years).",
        bold_prefix="Time to 50% primary consolidation (T50 = 0.197): "
    )
    add_bullet_p(
        "t90 = (T90 · Hdr²) / cv = (0.848 · 9.0²) / 0.04185 = 1,641.3 days (~4.49 years).",
        bold_prefix="Time to 90% primary consolidation (T90 = 0.848): "
    )
    add_body_p(
        "Between the baseline reading on 12/12/2025 and Round 15 on 06/26/2026, t = 196 days have elapsed, yielding a time factor Tv = (0.04185 · 196) / 81.0 = 0.1013. "
        "For Tv = 0.1013, the theoretical average degree of consolidation is U ≈ 2 · √(Tv / π) = 2 · √(0.1013 / 3.14159) = 35.9% (~36%). Under constant sustained ultimate load, "
        "35.9% of the 5.12-inch primary consolidation would equal approximately 1.84 inches. The observed cumulative settlement of 0.61 inches at Day 196 reflects the fact that "
        "structural dead load was applied incrementally over the 6-month period (pedestals cast Dec 2025; framing erected Jan-Feb 2026; CMU partitions and roof steel Mar-May 2026; "
        "podium slab concrete placed June 2026), and architectural finishes, MEP, and live loads have yet to be applied. With only ~36% of consolidation time elapsed and substantial "
        "unapplied permanent load remaining, the foundation is on an inescapable trajectory to breach the 1.0-inch total limit within months and ultimately approach 5 to 6 inches "
        "unless arrested."
    )

    # Finding 7
    add_sub_heading("Finding 7: Non-Compliance with Specification 31 20 00 Article 3.6.B")
    add_body_p(
        "Specification Section 31 20 00 Article 3.6.B explicitly requires: \"Where predicted or monitored settlements exceed the tolerances of Paragraph A, the Structural "
        "Engineer of Record shall be notified in writing and no additional load shall be applied until a written disposition is issued.\" Article 3.6.C further requires that "
        "cumulative settlement approaching either tolerance shall be reported immediately.",
        bold_prefix="Contractual Breach: "
    )
    add_body_p(
        "With cumulative settlement reaching 0.61 inches (61% of total tolerance) and differential settlement reaching 0.25 to 0.30 inches (50% to 60% of differential tolerance) "
        "under an accelerating rate, both tolerances are actively being approached and predicted to be substantially exceeded. Neither the General Contractor nor the SEOR has issued "
        "a formal written notification or engineering disposition, and concrete and partition loading continued through June 2026 in direct contravention of Article 3.6.B."
    )

    # ==================== 5. CONCLUSION AND RECOMMENDATION ====================
    add_sec_heading("5.  CONCLUSION AND RECOMMENDATION")
    
    add_sub_heading("Formal Determination and Register Disposition")
    add_body_p(
        "Based upon the quantitative findings documented above, Item 051 CANNOT BE VERIFIED in its current state. The design calculation CB-GEO-007 Rev.0 is fundamentally "
        "incomplete due to the total omission of primary consolidation settlement analysis for Stratum 2 clay, and the actual field settlement monitoring confirms active, "
        "accelerating consolidation that will exceed contractual serviceability limits by a factor of five to six.",
        bold_prefix="Determination: "
    )
    add_body_p(
        "In accordance with Thelbridge Verification Register conventions (Sheet COVER R28), the formal disposition for Register Item 051 is hereby established as:\n"
        "DISPOSITION: NOT VERIFIED",
        bold_prefix="Register Disposition: "
    )

    add_sub_heading("Mandatory Actions Required Prior to Item Closure")
    add_body_p(
        "Before Verification Register Item 051 can be reconsidered for closure, the following engineering submissions and construction actions must be produced by the responsible parties:"
    )

    add_body_p("1. Actions Required from Structural Engineer of Record (Calloway Braddock Structural Engineers, LLC / Gregory Nash, PE):", bold_prefix=None)
    add_bullet_p(
        "Reissue Calculation CB-GEO-007 as Revision 1, completing Sheet 4 with rigorous, cell-by-cell one-dimensional primary consolidation calculations for Stratum 2 CL clay "
        "beneath all Block C spread footings, fully incorporating the laboratory parameters (Cc = 0.28, Cr = 0.045, e0 = 0.92, σ'0 = 1,850 psf, σ'p = 1,900 psf, H = 18.0 ft, "
        "and footing-specific Δσ values), and explicitly reconciling the results against the 1.0-inch total and 0.5-inch differential tolerances of Spec 31 20 00 Article 3.6.",
        bold_prefix="Submittal of Revised Calculation CB-GEO-007 Rev.1: "
    )
    add_bullet_p(
        "Because predicted primary consolidation settlement (5.1 to 5.4 inches) and total settlement (6.0 to 6.3 inches) massively exceed allowable limits, the SEOR must develop "
        "and submit a sealed Structural and Geotechnical Foundation Remediation Plan. Consistent with the foundation alternatives outlined in Kelbrook GIR Rev.2 Section 9.1, "
        "the remediation plan must evaluate and select a viable engineering solution, such as: (a) underpinning Block C spread footings with deep foundation elements (such as "
        "micropiles or driven pipe piles bearing in the dense Stratum 3 sand-and-gravel aquifer below El. 720.0, identical to the Block B foundation system); (b) structural tie-back "
        "or grade-beam/mat retrofitting combined with ground improvement; or (c) superstructure articulation, re-jacking provisions, and flexible MEP service loops.",
        bold_prefix="Foundation Remediation and Mitigation Plan: "
    )
    add_bullet_p(
        "Submit a comprehensive engineering assessment evaluating the structural integrity of the Block C frame under 0.61 to 2.35 inches of differential settlement, assessing "
        "secondary moments in columns and beams, cracking risks in Level-2/3 suspended slabs, partition distress, and the performance of the expansion joint interface with the "
        "shared podium and Blocks A and B.",
        bold_prefix="Superstructure Impact and Integrity Assessment: "
    )

    add_body_p("2. Actions Required from General Contractor (Rowan Bay Constructors, Inc. / Steven Kendrow / Marcus Whitfield):", bold_prefix=None)
    add_bullet_p(
        "Maintain the bi-weekly precise leveling survey on monitoring points MP-1 through MP-12 without interruption, using the established closed-loop protocol on BM-SITE-A1. "
        "Transmit survey data to Thelbridge and the SEOR within 24 hours of each reading round.",
        bold_prefix="Continuous Settlement Surveying: "
    )
    add_bullet_p(
        "In strict compliance with Spec 31 20 00 Article 3.6.B, immediately halt the placement of non-essential superimposed dead loads (heavy architectural masonry, permanent MEP plant, "
        "and storage of bulk construction materials) on Block C until the SEOR's remediation plan is accepted by Thelbridge and the Owner.",
        bold_prefix="Superimposed Load Hold on Block C: "
    )
    add_bullet_p(
        "Formally issue a non-conformance notification per Spec 31 20 00 Article 3.6.B acknowledging that monitored settlements have reached 0.61 inches and are approaching the "
        "1.0-inch contract threshold under an accelerating rate.",
        bold_prefix="Formal Article 3.6.B Notification: "
    )

    add_sub_heading("Implications for Level-3 Concrete Placement Hold-Point (07/22/2026)")
    add_body_p(
        "Per the Owner's directive of 07/06/2026 (Rachel Marlbeck) and Progress Meeting Minutes No. 26 (Item 26.2.1), the Level-3 concrete placement on 07/22/2026 is a contractual "
        "hold-point that cannot be released without written verification from Thelbridge across the open register items. While the Level-3 placement physically encompasses the elevated "
        "podium structure over Blocks A and B, Block C is structurally tied into the shared podium at Level 1 and Level 2.",
        bold_prefix="Hold-Point Coordination: "
    )
    add_body_p(
        "Because Item 051 is dispositioned as NOT VERIFIED, Project Engineer Adrian Vance and Owner Thornbury State University must evaluate the following hold-point protocol: "
        "The Level-3 pour for Blocks A/B may only proceed on 07/22/2026 if the SEOR issues an interim engineering certification confirming that the ongoing settlement of Block C "
        "imposes no adverse load transfer, torsional distress, or structural restraint on the Block A/B podium slab framing, and provided that a strict construction hold is maintained on "
        "Block C superstructure loading. If the SEOR cannot provide this structural decoupling certification, the Level-3 placement must be withheld in accordance with the Owner's directive."
    )

    # Signature Block
    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(18)
    p_sig.paragraph_format.space_after = Pt(2)
    p_sig.paragraph_format.keep_with_next = True
    
    r_name = p_sig.add_run("Rahul Nimkar\n")
    r_name.bold = True
    r_name.font.name = "Calibri"
    r_name.font.size = Pt(10)
    
    r_title = p_sig.add_run("Geotechnical Reviewer\n")
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(10)
    
    r_firm = p_sig.add_run("Thelbridge Project Management Services — Owner's Representative\n")
    r_firm.font.name = "Calibri"
    r_firm.font.size = Pt(10)
    
    r_dt = p_sig.add_run("Date: 07/20/2026")
    r_dt.font.name = "Calibri"
    r_dt.font.size = Pt(10)

    # Save document
    out_path = "/filesystem/Thelbridge_Verification_Memo_Item051_BlockC.docx"
    doc.save(out_path)
    print(f"Successfully generated verification memorandum at: {out_path}")

if __name__ == "__main__":
    build_memo()
