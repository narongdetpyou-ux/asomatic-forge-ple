import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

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
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)

def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)

def build_memo():
    doc = docx.Document('Thelbridge_Verification_Memo_TEMPLATE_v2.docx')
    body = doc._body._element
    sectPr = body.xpath('w:sectPr')
    for child in list(body):
        if child not in sectPr:
            body.remove(child)

    def add_p(text="", bold=False, font_size=10, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=4, color=None):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.15
        if text:
            r = p.add_run(text)
            r.bold = bold
            r.font.name = 'Calibri'
            r.font.size = Pt(font_size)
            if color:
                r.font.color.rgb = color
        return p

    def add_header_block():
        p0 = add_p("THELBRIDGE PROJECT MANAGEMENT SERVICES", bold=True, font_size=12, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=1, color=RGBColor(0x00, 0x33, 0x66))
        p1 = add_p("500 South High Street, Suite 720, Columbus, OH 43215  |  (614) 555-0125  |  thelbridgepm.com", bold=False, font_size=8, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=8, color=RGBColor(0x55, 0x55, 0x55))
        p2 = add_p("VERIFICATION MEMORANDUM", bold=True, font_size=11, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=4, space_after=8, color=RGBColor(0x00, 0x33, 0x66))

        meta = [
            ("To:", "Rachel Marlbeck, University Program Director, Thornbury State University"),
            ("From:", "Adrian Vance, Project Engineer (Structural/Geotechnical), Thelbridge Project Management Services"),
            ("Date:", "07/20/2026"),
            ("Subject:", "Package A — Support of Excavation Verification: Block B Plant-Room (Item 048, Submittal 31-SH-B Rev.1 & Rev.2 Supplement KE-L-2026-0713)"),
            ("Distribution:", "Rachel Marlbeck (Owner); Gregory Nash, PE (EOR); Steven Kendrow (GC); Marcus Whitfield (GC); Rahul Nimkar (Thelbridge); Elena Prokopiou (Thelbridge); Byron A. Halvard, PE (Kesterline); Project Directory List A/B")
        ]

        tbl = doc.add_table(rows=len(meta), cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        tbl.columns[0].width = Inches(1.2)
        tbl.columns[1].width = Inches(5.3)

        for i, (label, val) in enumerate(meta):
            row = tbl.rows[i]
            c0, c1 = row.cells[0], row.cells[1]
            c0.width = Inches(1.2)
            c1.width = Inches(5.3)
            set_cell_margins(c0, top=30, bottom=30, left=50, right=50)
            set_cell_margins(c1, top=30, bottom=30, left=50, right=50)

            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_before = Pt(1)
            p0.paragraph_format.space_after = Pt(1)
            p0.paragraph_format.line_spacing = 1.15
            r0 = p0.add_run(label)
            r0.bold = True
            r0.font.name = 'Calibri'
            r0.font.size = Pt(9.5)
            r0.font.color.rgb = RGBColor(0x00, 0x33, 0x66)

            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_before = Pt(1)
            p1.paragraph_format.space_after = Pt(1)
            p1.paragraph_format.line_spacing = 1.15
            r1 = p1.add_run(val)
            r1.bold = (label == "Subject:" or label == "Date:")
            r1.font.name = 'Calibri'
            r1.font.size = Pt(9.5)

        set_table_borders(tbl, color="CCCCCC", sz="4", val="single")
        add_p("", space_before=4, space_after=6)

    def add_section_heading(num_and_title):
        p = add_p(num_and_title, bold=True, font_size=10.5, space_before=10, space_after=4, color=RGBColor(0x00, 0x33, 0x66))
        pPr = p._p.get_or_add_pPr()
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="003366"/></w:pBdr>')
        pPr.append(pBdr)
        return p

    def add_body_p(text, bold_prefix=None, space_after=4):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            r_pre.bold = True
            r_pre.font.name = 'Calibri'
            r_pre.font.size = Pt(9.5)
            r_pre.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        r = p.add_run(text)
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        return p

    def add_bullet_p(bold_prefix, text, space_after=3):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.15
        r_bullet = p.add_run("•  ")
        r_bullet.bold = True
        r_bullet.font.name = 'Calibri'
        r_bullet.font.size = Pt(9.5)
        r_bullet.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            r_pre.bold = True
            r_pre.font.name = 'Calibri'
            r_pre.font.size = Pt(9.5)
            r_pre.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        r = p.add_run(text)
        r.font.name = 'Calibri'
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        return p

    # Assemble Document
    add_header_block()

    # SECTION 1: PURPOSE
    add_section_heading("1.  PURPOSE")
    add_body_p(
        "This verification memorandum addresses Item 048 on the Package A Review Comment and Verification Register for the Birchwood Village Expansion Program. Item 048 governs the technical verification of the delegated temporary support of excavation (SOE) design for the deep plant-room excavation planned beneath the Block B podium structure. The delegated design was prepared by Kesterline Engineering, PC on behalf of the General Contractor, Rowan Bay Constructors, Inc., under Submittal 31-SH-B Rev.1 (sealed 06/11/2026 by Byron A. Halvard, PE, Ohio P.E. #E-58730) and was subsequently supplemented by Kesterline's Revision 2 Engineering Supplement, transmitted under letter KE-L-2026-0713 dated 07/13/2026."
    )
    add_body_p(
        "The purpose of this review is to evaluate Kesterline's supplemented design (Rev.1 as modified by Rev.2) against the project record, specifically the logged geotechnical and groundwater conditions, the governing Design Basis Memorandum (CB-DBM-001 Rev.2), contract specifications, and the status of permanent works already installed at Block B. This memorandum determines: (a) whether the shoring design satisfies contractual, geotechnical, and structural criteria for verification; (b) which design elements and stability checks can be carried forward as submitted and which cannot; (c) the structural and geotechnical impacts that the excavation and proposed groundwater depressurization would have on the permanent works already built at Block B; (d) the required deliverables and responsibilities that must be satisfied before any excavation can be authorized; (e) the resulting contractual status and register entry to be recorded under the name of A. Vance, dated 07/20/2026; and (f) the specific consequences for the Contractor's planned excavation start date of 08/10/2026."
    )

    # SECTION 2: DOCUMENTS REVIEWED
    add_section_heading("2.  DOCUMENTS REVIEWED")
    add_body_p("The following project record documents, submittals, field logs, drawings, and calculations were reviewed in detail:")

    docs_reviewed = [
        ("Kesterline Engineering, PC — Submittal 31-SH-B Rev.1", "Support of Excavation Design Calculations: Block B Plant-Room Excavation, prepared by R. T. Karcher, EIT, checked by S. M. Ovrud, PE, sealed by Byron A. Halvard, PE (Ohio P.E. #E-58730), dated 06/11/2026."),
        ("Kesterline Engineering, PC — Revision 2 Engineering Supplement (Letter Reference KE-L-2026-0713)", "Submittal 31-SH-B Rev.1 — Revision 2 Engineering Supplement, Block B Plant-Room Support of Excavation, prepared by R. T. Karcher, EIT, checked by S. M. Ovrud, PE, signed and sealed by Byron A. Halvard, PE, dated 07/13/2026."),
        ("Kelbrook Geotechnical, Inc. — Geotechnical Investigation Report Rev.2 (Report No. KGI-2024-0417)", "Geotechnical Investigation Report: Birchwood Village Expansion Program — Package A, Student Housing Blocks A, B and C over Shared Podium, sealed by Alden Roscombe, PE (Ohio P.E. #E-54118), dated 02/14/2025."),
        ("Kelbrook Geotechnical, Inc. — Field Observation Report (Report No. KGI-FO-2026-0528)", "Excavation and Groundwater — Block A Basement and Block B Fill Placement, prepared by Thomas Kilbray, dated 05/28/2026."),
        ("Kelbrook Geotechnical, Inc. — Boring Logs and Groundwater Monitoring Log", "Soil borings B-01 through B-09, standpipe piezometers (B-01, B-03, B-09) and deep piezometers (B-04, B-08), covering baseline (11/2024–02/2025) and extended construction-phase monitoring through Round 19 (06/28/2026)."),
        ("Calloway Braddock Structural Engineers, LLC — Design Basis Memorandum Rev.2 (CB-DBM-001 Rev.2)", "Design Basis Memorandum: Birchwood Village Expansion, Package A, sealed by Gregory Nash, PE (Ohio P.E. #E-63421), dated 11/14/2025."),
        ("Calloway Braddock Structural Engineers, LLC — Drawing S-101 Rev.4", "Foundation Plan — Blocks A / B / C, showing Block B pile layout (48 piles), basement mat outline, and plant-room excavation boundary, dated 05/29/2026."),
        ("Calloway Braddock Structural Engineers, LLC — Drawing S-201 Rev.4", "Foundation Sections and Details, showing pile cap details, plant-room boundary section, and waterproofing waterstop interfaces, dated 05/29/2026."),
        ("Calloway Braddock Structural Engineers, LLC — Calculation CB-GEO-004 Rev.0", "Block B Driven Pile Design — Capacity, sealed by Gregory Nash, PE, dated 08/22/2025."),
        ("Calloway Braddock Structural Engineers, LLC — Calculation CB-STR-011 Rev.0", "Basement Mat — Global and Local Design, sealed by Gregory Nash, PE, dated 12/05/2025."),
        ("Rowan Bay Constructors, Inc. — Submittal 31-DW-A Rev.1", "Dewatering and Groundwater Control Plan, Package A, sealed by Byron A. Halvard, PE, dated 06/04/2025 (reviewed by EOR 06/12/2025)."),
        ("Rowan Bay Constructors, Inc. — Fill Placement and Grading Records — Block B (RB-FPR-BB-2025)", "Lifts 1 through 14 of engineered structural fill placement over stripped clay surface (El. 738.0 to El. 750.0), dated 10/06/2025 – 11/02/2025."),
        ("Rowan Bay Constructors, Inc. — Pile Installation Records — Block B (RBC-BB-PIR-2025)", "Production driving logs and PDA test reports for 48 closed-end 16-inch steel pipe piles driven from El. 750.0 to tip elevations El. 686–690, dated 11/06/2025 – 11/21/2025."),
        ("Thelbridge Project Management Services — Package A Verification Register", "Thelbridge Review Comment and Verification Register — Package A (Thelbridge_Verification_Register_PkgA.xlsx), updated through 07/15/2026."),
        ("Thelbridge Project Management Services — Progress Meeting Minutes No. 26", "Bi-weekly progress meeting minutes, recording hold-point policy, foundation schedule, and seepage discussion, dated 07/10/2026."),
        ("Thornbury State University — Capital Programs Directive", "Written verification directive email from Rachel Marlbeck (University Program Director) to A. Vance, S. Kendrow, and G. Nash, dated 07/06/2026."),
        ("Project Specifications", "Specification Section 31 20 00 Rev.3 (Earth Moving), Section 31 50 00 Rev.2 (Excavation Support and Protection), and Section 31 23 19 (Dewatering).")
    ]
    for title, desc in docs_reviewed:
        add_bullet_p(f"{title}: ", desc)

    # SECTION 3: BASIS OF REVIEW
    add_section_heading("3.  BASIS OF REVIEW")
    add_body_p(
        "The review was conducted in accordance with professional engineering standards governing deep excavations, temporary support systems, and groundwater control under the Ohio Building Code (2024 OBC / IBC 2021). The evaluation was carried out against the following specific contractual and technical criteria:"
    )

    bases = [
        ("Specification Section 31 50 00 Articles 3.1.B & 3.2 (Delegated Design Responsibilities): ",
         "The Contractor and its delegated engineer are responsible for the comprehensive design, stability, structural adequacy, groundwater compatibility, and utility/foundation clearance of all temporary support of excavation systems. The design must be sealed by an Ohio-licensed Professional Engineer and must be fully coordinated with surrounding permanent works."),
        ("Geotechnical Investigation Report KGI-2024-0417 Rev.2 (§6.1–§6.4, §7.1–§7.3, §8.2, §8.3, §9.4, §9.6): ",
         "Establishes site stratigraphy and hydraulic controls: Stratum 1 upper sand (SP-SM, El. 750.0 to 738.0, gamma = 118 pcf, phi' = 30°); Stratum 2 compressible clay aquitard (CL, normally-consolidated, El. 738.0 to 720.0, 18 ft thick, gamma = 120 pcf, su = 1,400 psf, phi' = 26°, c' = 100 psf, k ~ 10^-8 cm/s); Stratum 3 dense sand and gravel aquifer (SW-GW, below El. 720.0, gamma = 130 pcf, phi' = 38°). Design water table in upper sand is El. 742.0 ft. Confined piezometric head in the deep aquifer is El. 738.0 ft (18.0 ft artesian head above aquifer top). Section 9.4 mandates that base heave of the 6.0 ft clay plug (subgrade El. 726.0) be rigorously analyzed. Section 9.6 mandates that every element penetrating the clay across the plant-room footprint must be sealed at the aquitard elevation so as not to short-circuit the aquitard."),
        ("Design Basis Memorandum CB-DBM-001 Rev.2 (§3.1, §6.2): ",
         "Establishes project datum elevations and safety factors. Section 6.2 enforces ASCE 7-16 §2.3.1 counteracting load combinations (6) and (7), requiring that resisting dead load counteracting uplift, flotation, sliding, and base heave be taken at 0.90D, with an explicit factor of safety minimum FS >= 1.50 for base heave and sliding."),
        ("ASCE 7-16 §2.3.1 and AISC 360-16: ",
         "Governs surcharge loading (minimum uniform construction surcharge q = 250 psf) and structural steel design of hot-rolled sheet piling (allowable flexural stress Fb = 0.60Fy = 30.0 ksi for Grade 50 steel under allowable stress design / ASD)."),
        ("USACE EM 1110-2-2504 & U.S. Steel Sheet Piling Design Manual: ",
         "Governs anchored sheet-pile bulkhead design using the free-earth support method, requirement for moment equilibrium about the anchor to determine required toe penetration, net passive resistance in cohesive strata, and rotational stability factor of safety FS >= 1.50."),
        ("FHWA-IF-99-015 (Geotechnical Engineering Circular No. 4 — Ground Anchors): ",
         "Governs tieback anchor design, free and bond lengths, anchor load derivation from wall equilibrium, allowable tendon working stresses (0.60 GUTS per PTI DC35.1), and empirical ultimate bond stress values (Table 4 for pressure-grouted cohesionless soils vs Table 5 for cohesive soils)."),
        ("Project Verification Hold-Point Policy (Directive 07/06/2026 & Meeting 26 §26.5.2): ",
         "Per Thornbury State University directive and progress meeting protocols, no permanent construction dependent on an open register item and no site excavation may proceed in advance of written verification issued by Thelbridge Project Management Services. Status conventions restrict dispositions to VERIFIED, VERIFIED WITH COMMENT, or NOT VERIFIED, with items closed only upon verified status.")
    ]
    for title, desc in bases:
        add_bullet_p(title, desc)

    # SECTION 4: FINDINGS
    add_section_heading("4.  FINDINGS")
    add_body_p(
        "A rigorous engineering evaluation of Submittal 31-SH-B Rev.1 and the Revision 2 Engineering Supplement (letter KE-L-2026-0713) against the project record reveals critical technical deficiencies, invalid geometric assumptions, and unmitigated risks to existing permanent construction. The findings are numbered and detailed below:"
    )

    findings = [
        ("Finding 1: Confined Aquifer Depressurization Strategy and Lack of Redundancy / Failsafe (KE-L-2026-0713 §R2.1; KGI-2024-0417 Rev.2 §7.2, §8.2, §9.4, §9.6)",
         "In Section R2.1, Kesterline formally withdraws the Rev.1 'dry-excavation' assumption and introduces an active aquifer depressurization scheme comprising four 8-inch relief wells (RW-B1 through RW-B4) installed outside the sheeted pit, screened from El. 718.0 to 705.0 in the SW-GW aquifer, to draw down the confined piezometric head from El. 738.0 to El. 726.5 (a planned drawdown of 11.5 ft). While depressurization is one of the options identified in GIR §9.4, Kesterline's proposal contains fatal omissions:\n"
         "  a. Single Point of Failure and Catastrophic Heave Risk: Kesterline relies entirely on active pumping to maintain base stability. If pumping is interrupted (due to mechanical pump failure, power loss, pipe clogging, or maintenance shut-off), the confined piezometric head will rapidly rebound toward its natural head of El. 738.0 ft. Under unpumped conditions, upward artesian water pressure acting at the aquifer top (El. 720.0) is u = (738.0 - 720.0) ft * 62.4 pcf = 1,123.2 psf. The resisting weight of the 6.0 ft clay plug (gamma = 120 pcf) is W = 6.0 * 120 = 720 psf (factored 0.9W = 648 psf per DBM §6.2). The resulting factor of safety against base blowout is FS = 648 / 1,123.2 = 0.58 (or unfactored W/u = 0.64). This represents an immediate, catastrophic base heave failure, pit flooding, loss of subgrade bearing, and collapse of surrounding ground.\n"
         "  b. Absence of Redundancy and Backup Power: The submittal specifies no standby pumps (100% redundancy required for deep dewatering), no automatic switch-over system, and no on-site emergency backup generator.\n"
         "  c. Missing Environmental Permitting: GIR §9.6 explicitly notes that dewatering discharge is subject to Ohio EPA NPDES permitting, TSS/turbidity controls, and discharge flow rate monitoring. No discharge permit, treatment system, or discharge route has been submitted by the Contractor or Delegated Designer."
        ),
        ("Finding 2: Excavation Base Heave Stability Under Active vs Loss-of-Drawdown States (KE-L-2026-0713 §R2.2; CB-DBM-001 Rev.2 §6.2; KGI-2024-0417 Rev.2 §8.2)",
         "In Section R2.2, Kesterline calculates the factor of safety against base heave at the controlled head of El. 726.5 as:\n"
         "  W = 6.0 ft * 120 pcf = 720 psf; 0.9W = 648 psf (resisting weight per DBM §6.2)\n"
         "  u = (726.5 - 720.0) ft * 62.4 pcf = 6.5 ft * 62.4 pcf = 405.6 psf (upward uplift pressure)\n"
         "  FSheave = 0.9W / u = 648 / 405.6 = 1.60 >= 1.50 required per DBM §6.2 (OK).\n"
         "While this mathematical calculation holds when the head is exactly El. 726.5, the margin of safety is precarious:\n"
         "  a. Piezometer Action Limit Discrepancy: In Section R2.7, Kesterline establishes a stop-work instrumentation trigger of El. 727.0 for piezometers VW-B1 through VW-B3. However, if the piezometric head rises to El. 727.0, upward pressure becomes u = (727.0 - 720.0) * 62.4 = 7.0 * 62.4 = 436.8 psf. The factored heave safety factor then drops to FS = 648 / 436.8 = 1.48, which is BELOW the mandatory DBM §6.2 contractual minimum of FS = 1.50! The trigger level is therefore non-compliant with the design basis.\n"
         "  b. Subgrade Over-Excavation Sensitivity: If subgrade is over-excavated by merely 6 inches (e.g., to El. 725.5 for a mud mat or sump), the clay plug thickness reduces to 5.5 ft, giving 0.9W = 594 psf. At head El. 726.5, FS drops to 594 / 405.6 = 1.46 (failing DBM §6.2).\n"
         "  c. Base heave stability cannot rely exclusively on unverified active mechanical pumping without an engineered physical cutoff or contingency ballasting plan."
        ),
        ("Finding 3: Breach of the Clay Aquitard by Sheet-Pile Toe Embedment (KE-L-2026-0713 §R2.4; KGI-2024-0417 Rev.2 §6.3, §6.4, §9.4, §9.6; S-101 Rev.4 Note 5)",
         "In Section R2.4, Kesterline modifies the sheet-pile toe embedment from El. 722.0 (Rev.1) to El. 719.5 (embedment depth D = 6.5 ft below subgrade El. 726.0, total sheet length 30.5 ft). Kesterline notes: 'At tip elevation El. 719.5, the sheet-pile toe extends 0.5 ft into the SW-GW stratum below El. 720.0... The penetration is nominal and the sheet-pile wall is not credited as a cutoff against confined aquifer flow...'\n"
         "This detail is a severe violation of geotechnical recommendations and site integrity:\n"
         "  a. Puncturing the Aquitard: The CL clay stratum from El. 738.0 to El. 720.0 is the sole confining barrier separating the upper phreatic groundwater from the confined artesian aquifer (initial head El. 738.0). GIR §9.6 explicitly commands: 'Every activity that penetrates the clay across the plant-room footprint — including piles, pressure-relief wells, or shoring elements — must be sealed at the aquitard elevation so as not to short-circuit the aquitard.'\n"
         "  b. Driving hot-rolled PZ-35 sheet piles with vibratory/impact hammers through the bottom of the clay aquitard into the dense sand and gravel creates 224 lineal feet of disturbed, breached perimeter. Driven sheet-pile interlocks are NOT watertight against artesian head. Penetrating 0.5 ft into the artesian aquifer breaches the impermeable barrier, creating immediate conduits for upward hydraulic piping and artesian water migration along the interlocks and driven web faces directly into the excavation base, causing rapid basal loosening, boiling, and loss of ground.\n"
         "  c. Contradiction of Project Register Item 006: Register Item 006 (07/10/2025) explicitly established: 'Acknowledged; Block B enclosed by cutoff wall toed at El. 722.0 (within clay aquitard) with no active drawdown planned.' Lowering the toe to El. 719.5 violates this recorded project constraint."
        ),
        ("Finding 4: Fundamental Omission of Differential Hydrostatic Pressure in Sheet-Pile Passive Toe Resistance Analysis (KE-L-2026-0713 §R2.4; USACE EM 1110-2-2504)",
         "Kesterline computes the net passive resistance below subgrade using the total-stress undrained formulation from the U.S. Steel Sheet Piling Design Manual:\n"
         "  pn = 4su - sigma_v0 = 4(1,400 psf) - 3,106 psf = 5,600 - 3,106 = 2,494.0 psf\n"
         "  Over D = 6.5 ft: Pp = 2,494.0 * 6.5 = 16,211 lb/ft, acting at El. 722.75 (arm zp = 745.5 - 722.75 = 22.75 ft)\n"
         "  Resisting moment MR = 16,211 * 22.75 = 368,800 ft-lb/ft\n"
         "  Driving moment MD = 237,293 ft-lb/ft; FStoe = 368,800 / 237,293 = 1.55 >= 1.50 (claimed OK).\n"
         "This calculation contains three critical technical errors:\n"
         "  a. Omission of Differential Water Pressure Below Subgrade: Behind the wall, the phreatic water table is at El. 742.0. In front of the wall, the excavation is drained to subgrade El. 726.0. Below subgrade (from El. 726.0 down to toe El. 719.5), there is a constant differential hydrostatic head of delta_h = 742.0 - 726.0 = 16.0 ft across the sheet piles, producing a constant net driving water pressure of delta_u = 16.0 ft * 62.4 pcf = 998.4 psf! Kesterline completely omitted this differential water pressure below subgrade. When delta_u is properly deducted from the net passive resistance:\n"
         "     pn,corrected = 4su - sigma_v0 - delta_u = 5,600 - 3,106 - 998.4 = 1,495.6 psf.\n"
         "     Pp,corrected = 1,495.6 psf * 6.5 ft = 9,721 lb/ft.\n"
         "     MR,corrected = 9,721 lb/ft * 22.75 ft = 221,162 ft-lb/ft.\n"
         "     Corrected Rotational Factor of Safety: FStoe = MR,corrected / MD = 221,162 / 237,293 = 0.93 < 1.0! The wall toe is unstable in rotation and will kick out!\n"
         "  b. Inappropriate Soil Stratum at Tip: The bottom 0.5 ft of the embedment (El. 720.0 to El. 719.5) penetrates into the dense SW-GW sand and gravel aquifer, where the undrained shear strength su = 1,400 psf DOES NOT EXIST. Applying clay undrained shear strength across granular aquifer material is technically invalid.\n"
         "  c. Artesian Seepage Gradient Degradation: Upward hydraulic gradient from the underlying artesian aquifer further reduces effective stresses in the clay plug and passive wedge, eroding passive resistance."
        ),
        ("Finding 5: Geometric and Geotechnical Fallacies in Tieback Ground Anchor Design (KE-L-2026-0713 §R2.5; FHWA-IF-99-015; Submittal 31-SH-B Rev.1 §10)",
         "Section R2.5 presents an anchor design utilizing 49 ft long tiebacks (25 ft free length, 24 ft bond length) drilled at El. 745.5 at an inclination of 20° below horizontal, spaced at 6 ft on center, claiming an allowable anchor working load of 56.2 kips and an ultimate bond capacity of 108.6 kips (FS = 1.93):\n"
         "  a. Severe Geometric Fallacy — Bond Zone is Entirely in Compressible Clay: Kesterline carries forward the Rev.1 assertion that the anchor bond zone is 'seated in the deep sand and gravel stratum below El. 720.0 (through-clay penetration)'. A simple trigonometric verification disproves this claim:\n"
         "     - Anchor anchor-head elevation: El. 745.5 ft; inclination angle theta = 20°; sin(20°) = 0.34202.\n"
         "     - End of free length (25 ft): Vertical drop = 25.0 * sin(20°) = 8.55 ft. Elevation = 745.5 - 8.55 = El. 736.95 ft.\n"
         "     - End of bond length (49 ft total): Vertical drop = 49.0 * sin(20°) = 16.76 ft. Elevation = 745.5 - 16.76 = El. 728.74 ft.\n"
         "     - The top of the dense sand and gravel aquifer is at El. 720.0 ft. The lowest point of the anchor is at El. 728.74 ft — nearly 8.75 ft ABOVE the sand and gravel aquifer!\n"
         "     - Therefore, 100% of the 24 ft bond length lies between El. 736.95 and El. 728.74, entirely within Stratum 2: the normally-consolidated, compressible CL clay aquitard! To reach El. 720.0 at 20°, an anchor length of (745.5 - 720.0)/sin(20°) = 25.5 / 0.34202 = 74.6 ft is required before the bond zone can even begin!\n"
         "  b. Gross Over-Estimation of Anchor Bond Capacity: Kesterline adopted an ultimate grout-to-ground bond stress of tau_bond = 20 psi (2,880 psf), citing FHWA-IF-99-015 Table 4 for pressure-grouted anchors in dense sand and gravel. In normally-consolidated cohesive clay (su = 1,400 psf = 9.72 psi), FHWA-IF-99-015 Table 5 indicates typical ultimate bond stresses of only 4.0 to 8.0 psi (or tau_ult = alpha * su where alpha ~ 0.35–0.45, giving 3.5 to 4.5 psi). At a realistic clay bond stress of 5.0 psi, the 24 ft bond length develops only Qult = pi * 0.5 ft * 24 ft * 5.0 psi * 144 = 27,143 lb = 27.1 kips! Against Kesterline's design load of 56.2 kips, the anchor factor of safety is FS = 27.1 / 56.2 = 0.48 < 1.0! The anchors will pull out of the clay during proof testing or under sustained load.\n"
         "  c. Flawed Derivation of Anchor Design Load: Kesterline derives the anchor load by simply taking Th = (Total Driving Load 19,610 lb/ft) - (Pp / 1.50) = 19,610 - 10,807 = 8,803 lb/ft, yielding Tdesign = 8,803 * 6.0 / cos(20°) = 56.2 kips. In free-earth support, anchor reaction must be determined by moment equilibrium about the passive toe resultant. Taking moments about El. 722.75, driving moments are 208,833 ft-lb/ft, requiring Th = 208,833 / 22.75 = 9,179 lb/ft (Tdesign = 58.6 kips). Furthermore, because Kesterline's passive toe resistance is invalid (Finding 4), the required anchor reaction to prevent wall rotation is significantly higher. In Rev.1 (dry wall), Kesterline computed an anchor load of 100.0 kips; claiming that anchor load drops to 56.2 kips under 8,000 lb/ft of added water pressure is a glaring engineering contradiction."
        ),
        ("Finding 6: Physical Interference and Clash with Existing Block B Foundation Piles (Drawing S-101 Rev.4; S-201 Rev.4; RBC-BB-PIR-2025; CB-GEO-004)",
         "A critical geometric conflict exists between Kesterline's proposed ground anchors and the permanent foundation works already installed at Block B:\n"
         "  a. Foundation Piles Already Driven: Between 11/06/2025 and 11/21/2025, Rowan Bay Constructors drove 48 closed-end 16-inch diameter steel pipe piles across the Block B footprint from working grade El. 750.0 down to tip elevations El. 686–690 (Record RBC-BB-PIR-2025). The piles are detailed on Drawing S-101 Rev.4 on a dense grid supporting the Block B substructure and basement mat.\n"
         "  b. Geometric Clash: The proposed tieback anchors are installed at waler El. 745.5, inclined at 20° below horizontal, with a total length of 49.0 ft. The horizontal reach of each tieback behind the sheet-pile wall is L_horiz = 49.0 * cos(20°) = 46.0 ft! The tiebacks project directly through the zone occupied by the 48 permanent steel pipe piles. Drilling 6-inch diameter holes 46 ft into the pile field presents an unacceptable risk of striking and damaging the 16-inch steel pile casings or drilling through the pile-soil interface, compromising pile axial integrity.\n"
         "  c. Neither Rev.1 nor the Rev.2 supplement contains a pile clearance layout, 3D clash coordination, or tieback splay details demonstrating that ground anchors can be installed without striking existing piles."
        ),
        ("Finding 7: Unanalyzed Damaging Impacts on Permanent Works Built at Block B (KGI-2024-0417 Rev.2 §8.3, §9.3, §9.5; CB-GEO-004; CB-STR-011 Rev.0; S-101 Rev.4)",
         "The excavation and groundwater depressurization scheme proposed by Kesterline will cause severe, unmitigated damage to the permanent works already completed at Block B, specifically:\n"
         "  a. Aquifer Depressurization Induces Massive Clay Consolidation: Relief wells RW-B1 through RW-B4 are designed to draw down the confined head in the SW-GW aquifer by 11.5 ft (from El. 738.0 to El. 726.5) and maintain that drawdown for months until the plant-room slab is completed. Lowering the confined head beneath the 18 ft clay aquitard drops the pore water pressure at the clay base by delta_u = 11.5 ft * 62.4 pcf = 717.6 psf. Because the CL clay is normally consolidated (GIR §1 and §5 confirm preconsolidation margin sigma'p - sigma'0 is only ~50 psf), this 718 psf increase in effective stress will induce virgin one-dimensional consolidation settlement across the entire Block B area!\n"
         "  b. Overloading Block B Driven Piles via Severe Downdrag (Negative Skin Friction): The 48 Block B foundation piles pass directly through the 12 ft engineered fill and 18 ft clay aquitard to bear in the dense sand and gravel. As the clay consolidates under the fill surcharge and aquifer depressurization, the settling clay moves downward relative to the rigid end-bearing piles, reversing skin friction from positive support to downward drag (GIR §8.3). In Calculation CB-GEO-004 Rev.0, EOR Gregory Nash incorrectly credited 85.0 kips of positive shaft resistance in the fill and clay (Item 049 on the register). Under depressurization-induced consolidation, this 85 kips of positive resistance is not only eliminated but reverses into an estimated 60 to 90+ kips of downward drag load, increasing axial demand on each pile by 140 to 175 kips! The piles, designed for 180 kips service load, will be heavily overloaded, risking structural yielding of the pipe piles and excessive settlement of Block B.\n"
         "  c. Settlement Distress to Existing Block A/B Basement Mat: The continuous reinforced concrete basement mat across Blocks A and B was placed on 01/12/2026 (Calculation CB-STR-011 Rev.0). Mass excavation of 24 ft of soil immediately adjacent to the mat, combined with 1.3 to 1.4+ inches of lateral sheet-pile deflection (Section R2.7) and behind-wall settlement (estimated at >= 0.5 to 1.0 inch), will induce substantial differential settlement beneath the mat edge. This will cause high secondary flexural stresses in the mat, cracking, and rupture of the continuous waterproofing membrane and waterstop joints (such as the B-2 / F-2 / K-5 joints and the C-4 area currently experiencing leakage)."
        ),
        ("Finding 8: Invalidation of Unrevised Stability Checks and Structural Components (Submittal 31-SH-B Rev.1 §8, §11.3, §11.4; KE-L-2026-0713 Table 1)",
         "In Table 1 of the Rev.2 supplement, Kesterline asserts that Rev.1 Section 8 (Global Overturning & Sliding Stability) and Sections 11.3/11.4 (Waler, Bearing Plate & Anchor Head Details) 'Remain in Force without modification'. This is technically untenable:\n"
         "  a. Rev.1 Section 8 was calculated assuming a dry excavation with a total active driving force of only 13,400 lb/ft. In Rev.2, the total driving load is 19,610 lb/ft (a 46% increase), with a driving moment of 237,293 ft-lb/ft. Global overturning, deep-seated rotational sliding (Bishop / circular slip through the soft clay), and base sliding cannot 'remain in force' on the basis of obsolete dry calculations.\n"
         "  b. Waler and bearing plate design in Sections 11.3 and 11.4 were sized for Rev.1 loads. If the anchor reaction is properly calculated for moment equilibrium under full hydrostatic loading, wale flexural stresses, web crippling, and anchor plate bearing stresses must be comprehensively re-checked."
        ),
        ("Finding 9: Comprehensive Review Matrix of Shoring Design Checks — Carried Forward vs Cannot Be Carried Forward",
         "The following table provides the formal engineering determination of which specific design checks and elements can be carried forward as submitted and which cannot:"
        )
    ]

    for title, desc in findings:
        add_body_p(desc, bold_prefix=f"{title}\n")

    # Table of Design Checks
    check_data = [
        ("Design Element / Calculation Check", "Submittal Status", "Thelbridge Determination", "Technical Justification & Required Action"),
        ("Working Geometry & Plan Layout (Rev.1 §1.3)", "Remains in Force", "CARRIED FORWARD", "Surface El. 750.0, subgrade El. 726.0 (H = 24 ft), pit 68 ft x 44 ft match drawings S-101 and S-201."),
        ("Soil Stratigraphy & Unit Weights (Rev.1 §3.1–3.3)", "Remains in Force", "CARRIED FORWARD", "Soil strata boundaries, unit weights (118/120/130 pcf), and clay su = 1,400 psf align with GIR KGI-2024-0417 Rev.2."),
        ("Surface Surcharge Loading (Rev.1 §4.1)", "Remains in Force", "CARRIED FORWARD", "Uniform construction surcharge q = 250 psf satisfies ASCE 7-16 and project criteria."),
        ("Dry Excavation Assumption (Rev.1 §3.4)", "Superseded", "WITHDRAWN", "Properly superseded by Rev.2; dry excavation is invalid per site groundwater record."),
        ("Layered Effective-Stress Loading (Rev.2 §R2.3)", "Supersedes Rev.1 §4.3", "CANNOT BE CARRIED FORWARD AS IS", "Concept of layered soil + water above subgrade is acceptable, but calculation OMITS differential water pressure below subgrade (El. 726 to 719.5, delta_u = 998 psf). Must be recomputed."),
        ("Active Aquifer Depressurization (Rev.2 §R2.1)", "Supersedes Rev.1 §3.4", "CANNOT BE CARRIED FORWARD", "11.5 ft drawdown induces severe clay consolidation and downdrag on Block B piles. No pump redundancy, no backup power, no NPDES discharge permit."),
        ("Excavation Base Heave Check (Rev.2 §R2.2)", "Supersedes Rev.1 §5", "CANNOT BE CARRIED FORWARD", "Relies entirely on active pumping (unpumped FS = 0.58). Action trigger El. 727.0 results in FS = 1.48 (< 1.50 required per DBM §6.2). No contingency cutoff/ballast."),
        ("Sheet-Pile Toe Embedment (Rev.2 §R2.4)", "Supersedes Rev.1 §6", "CANNOT BE CARRIED FORWARD", "Toe to El. 719.5 breaches clay aquitard contrary to GIR §9.6. Passive resistance omits delta_u = 998 psf below subgrade. Corrected rotational FS = 0.93 (< 1.0, FAIL)."),
        ("Tieback Ground Anchor Design (Rev.2 §R2.5)", "Supersedes Rev.1 §7", "CANNOT BE CARRIED FORWARD", "Geometric error: 49 ft anchor bonds in soft clay (El. 737 to 729), not sand/gravel. Using 20 psi bond stress is invalid (actual FS = 0.48, pull-out failure). Clashes with 48 foundation piles."),
        ("Sheet-Pile Flexure PZ-35 (Rev.2 §R2.6)", "Supersedes Rev.1 §9", "CANNOT BE CARRIED FORWARD AS IS", "PZ-35 section is structurally adequate, but bending moment Mmax = 62.4 kip-ft/ft was derived using artificially depressed anchor reaction. Must be re-analyzed with correct reactions."),
        ("Wall Deflection & Trigger (Rev.2 §R2.7)", "Supersedes Rev.1 §10", "CANNOT BE CARRIED FORWARD", "Deflection underpredicts actual movements under full hydrostatic and soft toe conditions. Action trigger El. 727.0 violates DBM §6.2 safety factor."),
        ("Global Overturning & Sliding (Rev.1 §8)", "Remains in Force", "CANNOT BE CARRIED FORWARD", "Rev.1 Section 8 was based on dry loading (13.4 kips/ft). Must be completely recalculated for 19.6+ kips/ft driving load and hydrostatic conditions."),
        ("Waler & Anchor Head Details (Rev.1 §11.3–11.4)", "Remains in Force", "CANNOT BE CARRIED FORWARD AS IS", "Must be re-checked against corrected tieback working loads and proof test loads derived from valid equilibrium."),
        ("Construction Sequence & Drawings (Rev.1 §12–13)", "Remains in Force", "CANNOT BE CARRIED FORWARD", "Conflicts with Rev.2 depressurization protocol; still references Block A dewatering plan 31-DW-A and obsolete tip El. 722.0.")
    ]

    tbl_chk = doc.add_table(rows=len(check_data), cols=4)
    tbl_chk.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_chk.autofit = False
    col_widths = [Inches(1.8), Inches(1.1), Inches(1.4), Inches(2.2)]

    for r_idx, row in enumerate(tbl_chk.rows):
        is_hdr = (r_idx == 0)
        trPr = row._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        if is_hdr:
            trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

        for c_idx, cell in enumerate(row.cells):
            cell.width = col_widths[c_idx]
            set_cell_margins(cell, top=50, bottom=50, left=60, right=60)
            if is_hdr:
                set_cell_shading(cell, "003366")
            elif "CANNOT" in check_data[r_idx][2] or "WITHDRAWN" in check_data[r_idx][2]:
                set_cell_shading(cell, "FFF0F0")
            elif "CARRIED FORWARD" in check_data[r_idx][2]:
                set_cell_shading(cell, "F0FFF0")
            else:
                set_cell_shading(cell, "F9F9F9")

            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.05
            val = check_data[r_idx][c_idx]
            r = p.add_run(val)
            r.font.name = 'Calibri'
            r.font.size = Pt(8.5 if not is_hdr else 9)
            if is_hdr:
                r.bold = True
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            elif c_idx == 2:
                r.bold = True
                if "CANNOT" in val or "WITHDRAWN" in val:
                    r.font.color.rgb = RGBColor(0x99, 0x00, 0x00)
                else:
                    r.font.color.rgb = RGBColor(0x00, 0x66, 0x00)
            else:
                r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

    set_table_borders(tbl_chk, color="B0B0B0", sz="4", val="single")
    add_p("", space_before=4, space_after=6)

    # SECTION 5: CONCLUSION AND RECOMMENDATION
    add_section_heading("5.  CONCLUSION AND RECOMMENDATION")

    add_body_p(
        "Formal Determination & Disposition: Submittal 31-SH-B Rev.1 as supplemented by the Revision 2 Engineering Supplement (letter KE-L-2026-0713) is NOT VERIFIED. The shoring design exhibits fundamental engineering errors, violates site geotechnical constraints, creates severe unmitigated risks of foundation pile overloading and basement mat distress, and lacks emergency safeguards against catastrophic base heave.",
        bold_prefix="5.1 Determination: "
    )

    add_body_p(
        "In accordance with Thelbridge Project Management Services register conventions and Owner directive, the following entry is hereby recorded in the Package A Review Comment and Verification Register:",
        bold_prefix="5.2 Verification Register Record: "
    )

    # Boxed Register Response
    tbl_reg = doc.add_table(rows=1, cols=1)
    tbl_reg.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_reg = tbl_reg.rows[0].cells[0]
    c_reg.width = Inches(6.5)
    set_cell_margins(c_reg, top=80, bottom=80, left=100, right=100)
    set_cell_shading(c_reg, "F4F6F9")
    set_table_borders(tbl_reg, color="003366", sz="8", val="single")

    p_reg = c_reg.paragraphs[0]
    p_reg.paragraph_format.space_before = Pt(2)
    p_reg.paragraph_format.space_after = Pt(2)
    p_reg.paragraph_format.line_spacing = 1.15

    reg_text = (
        "Item #: 048\n"
        "Discipline: Geotechnical / Structural  |  Category: Design  |  Verification Thread: Item 048\n"
        "Reference Documents: KGI-2024-0417 Rev.2, Submittal 31-SH-B Rev.1 & Rev.2 (KE-L-2026-0713), Submittal 31-DW-A Rev.1, CB-DBM-001 Rev.2, Sheets S-101/S-201 Rev.4, Calculation CB-GEO-004, Field Observation Report KGI-FO-2026-0528\n"
        "Response / Disposition: NOT VERIFIED. Submittal 31-SH-B Rev.1 and Rev.2 Supplement (KE-L-2026-0713) cannot be verified due to critical engineering deficiencies documented in Thelbridge Verification Memo dated 07/20/2026: "
        "(1) Active relief-well depressurization (11.5 ft drawdown) induces clay consolidation settlement and unquantified downdrag on the 48 permanent Block B piles, while providing no standby power or pump redundancy against catastrophic base blowout (unpumped FS = 0.58); "
        "(2) Sheet-pile toe embedment to El. 719.5 breaches the confining clay aquitard into the artesian aquifer contrary to GIR §9.6, and the passive toe check omits differential water pressure below subgrade (corrected rotational FS = 0.93, FAIL); "
        "(3) The 49-ft tieback anchors are bonded entirely within normally-consolidated clay (El. 737.0 to El. 728.7) rather than sand/gravel, invalidating the 20 psi bond stress (actual FS = 0.48, pull-out failure), and physically clash with the 48 existing Block B foundation piles; "
        "(4) Global stability and structural waler checks were not re-analyzed for hydrostatic loads. "
        "Status: Open. Item remains open and is NOT closed. Excavation scheduled for 08/10/2026 cannot proceed and must be held until fully revised submittals (31-SH-B Rev.3, 31-DW-B) and EOR pile evaluations (Item 049) are submitted, reviewed, and verified.\n"
        "Response by: A. Vance (Thelbridge)  |  Response Date: 07/20/2026  |  Status: Open  |  Verification Date: —"
    )
    r_reg = p_reg.add_run(reg_text)
    r_reg.font.name = 'Calibri'
    r_reg.font.size = Pt(8.5)
    r_reg.font.color.rgb = RGBColor(0x11, 0x11, 0x11)

    add_p("", space_before=4, space_after=4)

    add_body_p(
        "The plant-room excavation scheduled to commence on 08/10/2026 CANNOT PROCEED on that date and MUST BE FORMALLY POSTPONED. In accordance with Specification 31 50 00 Article 3.1.B, Progress Meeting No. 26 Minutes §26.5.2, and Owner Directive dated 07/06/2026, no excavation or site mobilization for the Block B plant-room may occur without prior written verification of the support of excavation and groundwater control systems by Thelbridge. The Contractor must re-baseline the substructure schedule to reflect the required resubmittal, review, and proving cycles.",
        bold_prefix="5.3 Impact on 08/10/2026 Excavation Start: "
    )

    add_body_p(
        "Prior to the release of the plant-room excavation hold-point, the following submittals, analyses, and field proofs must be produced by the designated responsible parties:",
        bold_prefix="5.4 Mandatory Prerequisites and Responsible Parties: "
    )

    prereqs = [
        ("General Contractor (Rowan Bay Constructors, Inc.): ",
         "Must prepare and submit a standalone Block B Dewatering and Groundwater Control Plan (Submittal 31-DW-B). This plan must include: (i) detailed design of relief wells RW-B1–B4, filter pack, and bentonite-cement seals; (ii) 100% standby pumping capacity with automatic transfer switches and dedicated on-site emergency diesel generators to prevent loss of depressurization; (iii) Ohio EPA NPDES discharge permit and sediment treatment system; (iv) 24/7 automated telemetry and audible alarm system for vibrating-wire piezometers VW-B1 through VW-B3; (v) optical settlement and vibration monitoring plan for the existing Block A/B basement mat, adjacent columns, and utilities."),
        ("Delegated Shoring Designer (Kesterline Engineering, PC): ",
         "Must prepare, seal, and submit a comprehensive, unified Submittal 31-SH-B Rev.3. This resubmittal must: (i) eliminate aquitard penetration by maintaining sheet-pile tips within the clay (above El. 720.0, e.g. El. 722.0) OR provide an engineered interlocking cutoff wall design that isolates the pit without short-circuiting artesian groundwater; (ii) incorporate full differential hydrostatic head below subgrade in the passive toe resistance check; (iii) redesign the lateral support system — either by extending tiebacks beyond 75 ft with cased seals across the clay, verified for 3D clearance against all 48 foundation piles, OR preferably replacing tiebacks with an internal bracing system (corner rakers, diagonal struts, or cross-lot struts) to eliminate pile clashing, clay bond failure, and aquitard penetration; (iv) update global slope stability and structural waler/strut checks for full hydrostatic driving loads; (v) establish conservative instrumentation action limits (piezometric head threshold not to exceed El. 726.0 to preserve FS >= 1.50)."),
        ("Structural Engineer of Record (Calloway Braddock / Gregory Nash, PE): ",
         "Must perform and issue: (i) a formal structural and geotechnical re-evaluation of the 48 Block B foundation piles under Calculation CB-GEO-004 (closing Item 049), explicitly accounting for negative skin friction (downdrag) induced by the 12 ft fill and the proposed 11.5 ft aquifer depressurization; (ii) a structural evaluation of the existing Block A/B basement mat under CB-STR-011 for differential settlements and lateral earth pressure redistributions induced by the adjacent 24 ft excavation."),
        ("Geotechnical Engineer of Record (Kelbrook Geotechnical, Inc.): ",
         "Must review and issue a technical memorandum providing formal concurrence on the revised Block B dewatering plan, regional clay consolidation estimates, and piezometer monitoring trigger criteria."),
        ("Field Verification & 72-Hour Proving Hold (Contractor / Independent Testing Agency): ",
         "Following installation of relief wells and piezometers, the Contractor must execute the mandatory 72-hour continuous pumping proving test before any excavation below El. 732.0 is authorized, verifying that the piezometric head is stably maintained at or below El. 726.0 under continuous datalogger recording.")
    ]
    for resp, desc in prereqs:
        add_bullet_p(resp, desc)

    # Sign-off block
    add_p("", space_before=8, space_after=2)
    add_p("Respectfully submitted,", bold=False, font_size=10, space_before=4, space_after=12)

    add_p("Adrian Vance, PE", bold=True, font_size=10, space_before=0, space_after=1, color=RGBColor(0x00, 0x33, 0x66))
    add_p("Project Engineer (Structural/Geotechnical)", bold=False, font_size=9.5, space_before=0, space_after=1)
    add_p("Thelbridge Project Management Services — Owner's Representative", bold=False, font_size=9.5, space_before=0, space_after=1)
    add_p("Date: 07/20/2026", bold=True, font_size=9.5, space_before=1, space_after=4)

    output_path = "/filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx"
    doc.save(output_path)
    print(f"Successfully generated: {output_path}")

if __name__ == "__main__":
    build_memo()
