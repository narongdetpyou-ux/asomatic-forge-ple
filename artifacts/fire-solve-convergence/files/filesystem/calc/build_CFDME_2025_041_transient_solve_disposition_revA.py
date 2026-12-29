import os
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def create_disposition_document():
    doc = Document()

    # Define color palette
    NAVY = RGBColor(0x1B, 0x36, 0x5D)      # Primary header / accent
    SLATE = RGBColor(0x4A, 0x60, 0x7A)     # Secondary header
    CHARCOAL = RGBColor(0x22, 0x22, 0x22)  # Body text
    DARK_RED = RGBColor(0x8B, 0x00, 0x00)  # Disapproval / Warning
    DARK_GREEN = RGBColor(0x00, 0x64, 0x00)# Approved / Authorized
    LIGHT_BG = "F4F6F9"                    # Table header light background
    BORDER_GREY = "CCCCCC"                 # Table border grey
    RED_BG = "FDF2F2"                      # Light red callout background
    CALLOUT_BORDER = "8B0000"

    # Set standard margins (1.0 inch all around)
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        section.header_distance = Inches(0.5)
        section.footer_distance = Inches(0.5)

    # Style helper functions
    def set_cell_background(cell, hex_color):
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
        cell._tc.get_or_add_tcPr().append(shading)

    def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
        tcPr = cell._tc.get_or_add_tcPr()
        tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}>'
                          f'<w:top w:w="{top}" w:type="dxa"/>'
                          f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
                          f'<w:left w:w="{left}" w:type="dxa"/>'
                          f'<w:right w:w="{right}" w:type="dxa"/>'
                          f'</w:tcMar>')
        tcPr.append(tcMar)

    def set_table_borders(table, color="CCCCCC", sz="4", val="single"):
        tblPr = table._tbl.tblPr
        tblBorders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideV w:val="none"/>'
            f'<w:left w:val="none"/>'
            f'<w:right w:val="none"/>'
            f'</w:tblBorders>'
        )
        tblPr.append(tblBorders)

    # Base Normal Style
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10)
    normal_style.font.color.rgb = CHARCOAL
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(4)

    # Add Letterhead Table
    header_table = doc.add_table(rows=1, cols=2)
    header_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    header_table.autofit = False
    
    cell_lh = header_table.cell(0, 0)
    cell_rh = header_table.cell(0, 1)
    cell_lh.width = Inches(4.2)
    cell_rh.width = Inches(2.3)
    
    p_lh = cell_lh.paragraphs[0]
    p_lh.paragraph_format.space_after = Pt(2)
    r_lh1 = p_lh.add_run("THE CFD MECHANICAL ENGINEER, LLC\n")
    r_lh1.font.name = 'Calibri'
    r_lh1.font.size = Pt(13)
    r_lh1.font.bold = True
    r_lh1.font.color.rgb = NAVY
    r_lh2 = p_lh.add_run("Thermal-Fluids Engineering & Fire Dynamics Consulting\nFirm Registration: Arizona Board of Technical Registration")
    r_lh2.font.name = 'Calibri'
    r_lh2.font.size = Pt(8.5)
    r_lh2.font.color.rgb = SLATE

    p_rh = cell_rh.paragraphs[0]
    p_rh.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_rh.paragraph_format.space_after = Pt(2)
    r_rh = p_rh.add_run("4820 E. River Road, Suite 220\nTucson, Arizona 85718\nTel: +1 (520) 555-0142\nwww.thecfdme.com")
    r_rh.font.name = 'Calibri'
    r_rh.font.size = Pt(8.5)
    r_rh.font.color.rgb = SLATE

    # Thin divider line under letterhead
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_before = Pt(4)
    p_div.paragraph_format.space_after = Pt(10)
    p_div_border = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="1" w:color="1B365D"/></w:pBdr>')
    p_div._p.get_or_add_pPr().append(p_div_border)

    # Title
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_title.paragraph_format.space_after = Pt(4)
    r_doc_type = p_title.add_run("TECHNICAL DISPOSITION MEMORANDUM\n")
    r_doc_type.font.name = 'Calibri'
    r_doc_type.font.size = Pt(10)
    r_doc_type.font.bold = True
    r_doc_type.font.color.rgb = DARK_RED
    
    r_main_title = p_title.add_run("DISPOSITION OF STEADY-SOLVE ATTEMPT 3 & TRANSIENT LES PRODUCTION AUTHORIZATION")
    r_main_title.font.name = 'Calibri'
    r_main_title.font.size = Pt(15)
    r_main_title.font.bold = True
    r_main_title.font.color.rgb = NAVY

    # Metadata Block Table
    meta_table = doc.add_table(rows=5, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    set_table_borders(meta_table, color="D0D5DD", sz="4")
    
    meta_data = [
        ("PROJECT REFERENCE:", "CFDME-2025-041 | Ocotillo Additive Structures (OAS) WUI Fire Exposure, Phase 1", Inches(1.8), Inches(4.7)),
        ("DOCUMENT NUMBER:", "CFDME-2025-041_transient_solve_disposition_revA", Inches(1.8), Inches(4.7)),
        ("DATE OF ISSUANCE:", "10/10/2025", Inches(1.8), Inches(4.7)),
        ("TO / RECIPIENTS:", "Mulshi Simulation Labs (Attn: Sartaj Bhatia, Lead CFD Engineer; Ananya Deshmukh, Project Lead)", Inches(1.8), Inches(4.7)),
        ("FROM / CERTIFICATION:", "Gordon Selby, PE — Owner & Principal Engineer, The CFD ME (Arizona PE #48213)", Inches(1.8), Inches(4.7))
    ]

    for row_idx, (label, val, w_lbl, w_val) in enumerate(meta_data):
        cell_lbl = meta_table.cell(row_idx, 0)
        cell_val = meta_table.cell(row_idx, 1)
        cell_lbl.width = w_lbl
        cell_val.width = w_val
        set_cell_background(cell_lbl, "F8F9FA")
        set_cell_margins(cell_lbl, top=60, bottom=60, left=100, right=100)
        set_cell_margins(cell_val, top=60, bottom=60, left=100, right=100)
        
        p_l = cell_lbl.paragraphs[0]
        p_l.paragraph_format.space_after = Pt(0)
        r_l = p_l.add_run(label)
        r_l.font.name = 'Calibri'
        r_l.font.size = Pt(8.5)
        r_l.font.bold = True
        r_l.font.color.rgb = NAVY

        p_v = cell_val.paragraphs[0]
        p_v.paragraph_format.space_after = Pt(0)
        r_v = p_v.add_run(val)
        r_v.font.name = 'Calibri'
        r_v.font.size = Pt(8.5)
        r_v.font.bold = (row_idx in [0, 2])
        r_v.font.color.rgb = CHARCOAL

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # Helper function for Section Headings
    def add_section_heading(number, title):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        r_num = p.add_run(f"{number}. ")
        r_num.font.name = 'Calibri'
        r_num.font.size = Pt(12)
        r_num.font.bold = True
        r_num.font.color.rgb = DARK_RED
        
        r_txt = p.add_run(title)
        r_txt.font.name = 'Calibri'
        r_txt.font.size = Pt(12)
        r_txt.font.bold = True
        r_txt.font.color.rgb = NAVY

    def add_subheading(title):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        r.font.name = 'Calibri'
        r.font.size = Pt(10.5)
        r.font.bold = True
        r.font.color.rgb = SLATE

    # -------------------------------------------------------------
    # SECTION 1: EXECUTIVE DISPOSITION & BACKGROUND
    # -------------------------------------------------------------
    add_section_heading("1", "FORMAL DISPOSITION & EXECUTIVE MANDATE")
    
    p = doc.add_paragraph()
    p.add_run("This signed disposition memorandum constitutes the formal engineering evaluation and authoritative ruling regarding the third steady-solve attempt submitted by Mulshi Simulation Labs on 10/10/2025 for project ").font.color.rgb = CHARCOAL
    r_case = p.add_run("CFDME-2025-041")
    r_case.bold = True
    p.add_run(" (Ocotillo Additive Structures Wildland-Urban Interface Fire Exposure, Phase 1).")

    # Callout Box for Disapproval / Mandatory Directive
    tbl_callout = doc.add_table(rows=1, cols=1)
    tbl_callout.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_callout.autofit = False
    c_cell = tbl_callout.cell(0, 0)
    c_cell.width = Inches(6.5)
    set_cell_background(c_cell, RED_BG)
    set_cell_margins(c_cell, top=120, bottom=120, left=180, right=180)
    
    # Border on left only
    tcPr = c_cell._tc.get_or_add_tcPr()
    borders = parse_xml(f'<w:tcBorders {nsdecls("w")}>'
                        f'<w:top w:val="none"/>'
                        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{CALLOUT_BORDER}"/>'
                        f'<w:bottom w:val="none"/>'
                        f'<w:right w:val="none"/>'
                        f'</w:tcBorders>')
    tcPr.append(borders)
    
    p_call = c_cell.paragraphs[0]
    p_call.paragraph_format.space_after = Pt(2)
    r_warn = p_call.add_run("FORMAL ENGINEERING DIRECTIVE — DISPOSITION OF ATTEMPT 3:\n")
    r_warn.font.bold = True
    r_warn.font.size = Pt(10.5)
    r_warn.font.color.rgb = DARK_RED
    r_warn_body = p_call.add_run(
        "1. Mulshi Simulation Labs is hereby STRICTLY PROHIBITED from executing a fourth steady-state solve attempt. "
        "Any further computational expenditure toward obtaining a steady solution for this buoyant fire case is unauthorized, unbillable, and physically futile.\n"
        "2. The third steady-solve attempt is FORMALLY REJECTED as non-compliant with firm modeling standards and physical governing laws.\n"
        "3. Production solves are AUTHORIZED EXCLUSIVELY under the transient Large Eddy Simulation (LES) solver architecture mandated in Section 4 of this memorandum."
    )
    r_warn_body.font.size = Pt(9.5)
    r_warn_body.font.color.rgb = CHARCOAL

    # -------------------------------------------------------------
    # SECTION 2: PHYSICAL CHARACTERIZATION OF RESIDUAL PLATEAU
    # -------------------------------------------------------------
    add_section_heading("2", "PHYSICAL CHARACTERIZATION OF RESIDUAL PLATEAU (ATTEMPT 3)")

    p = doc.add_paragraph()
    p.add_run("In the log for Attempt 3 (executed using fireFoam configured in an outer SIMPLE loop with ").font.color.rgb = CHARCOAL
    p.add_run("pimple.nOuterCorrectors = 1").font.name = 'Consolas'
    p.add_run("), Mulshi observed apparent residual reduction across iterations 1 through 400 (velocity residuals dropped ~3 orders, pressure ~4 orders). However, between iterations 400 and 800, convergence stalled entirely into an undamped periodic residual plateau. Specifically, initial residuals for horizontal velocity ")
    p.add_run("Ux").font.name = 'Consolas'
    p.add_run(" hovered between 3.00e-04 and 8.00e-04, while pressure ")
    p.add_run("p").font.name = 'Consolas'
    p.add_run(" fluctuated cyclically between 2.00e-05 and 3.00e-05. Centerline plume monitoring at Probe 0 (location: ")
    p.add_run("x = 1.50 m, y = 0.00 m, z = 8.00 m").font.name = 'Consolas'
    p.add_run(") exhibited sustained sinusoidal oscillations of approximately 40.00 K peak-to-peak in gas temperature and 2.40 m/s peak-to-peak in vertical buoyant velocity.")

    p2 = doc.add_paragraph()
    p2.add_run("Mulshi misdiagnosed this phenomenon as numerical stalling caused by stiff buoyancy-density coupling and proposed lowering under-relaxation factors to 0.20, tightening pressure sweeps, or loosening convergence tolerances to 1.00e-03 and taking an 'averaged steady state'. That diagnosis is fundamentally erroneous.")

    add_subheading("Theoretical Buoyant Plume Puffing Frequency & Period")
    p3 = doc.add_paragraph()
    p3.add_run("Per ").font.color.rgb = CHARCOAL
    p3.add_run("CFDME Modeling Standards — Fire & Buoyant Flows rev 4, Section 4").bold = True
    p3.add_run(", buoyant diffusion flames and fire plumes exhibit a well-established, deterministic hydrodynamic instability known as flame puffing (vortex necking and shedding). The puffing frequency is governed by the Cetegen–Ahmed correlation:")

    # Formula display
    p_form = doc.add_paragraph()
    p_form.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_form.paragraph_format.space_before = Pt(4)
    p_form.paragraph_format.space_after = Pt(4)
    r_f1 = p_form.add_run("f = 1.50 · D^(-1/2) Hz")
    r_f1.font.name = 'Consolas'
    r_f1.font.size = Pt(11)
    r_f1.font.bold = True
    r_f1.font.color.rgb = NAVY

    p4 = doc.add_paragraph()
    p4.add_run("where ").font.color.rgb = CHARCOAL
    p4.add_run("D").font.name = 'Consolas'
    p4.add_run(" is the characteristic source dimension (fire front depth). For the Ocotillo desert-fire scenario, the fire front segment depth is ")
    p4.add_run("D = 3.00 m").bold = True
    p4.add_run(". Evaluating the theoretical governing equations yields:")

    # Bullet calculations
    p_b1 = doc.add_paragraph(style='List Bullet')
    p_b1.paragraph_format.space_after = Pt(2)
    p_b1.add_run("Theoretical Characteristic Dimension: ").bold = True
    p_b1.add_run("D = 3.00 m")

    p_b2 = doc.add_paragraph(style='List Bullet')
    p_b2.paragraph_format.space_after = Pt(2)
    p_b2.add_run("Theoretical Puffing Frequency (f_theory): ").bold = True
    p_b2.add_run("f = 1.50 / sqrt(3.00 m) = 1.50 / 1.73205 = ")
    p_b2.add_run("0.87 Hz").bold = True
    p_b2.add_run(" (exact: 0.8660 Hz)")

    p_b3 = doc.add_paragraph(style='List Bullet')
    p_b3.paragraph_format.space_after = Pt(4)
    p_b3.add_run("Theoretical Puffing Period (T_theory): ").bold = True
    p_b3.add_run("T = 1.00 / f = 1.00 / 0.8660 Hz = ")
    p_b3.add_run("1.15 s").bold = True
    p_b3.add_run(" (exact: 1.1547 s)")

    add_subheading("Observed Run Characteristics & Quantitative Agreement")
    p5 = doc.add_paragraph()
    p5.add_run("During iterations 400 through 800 of Attempt 3, the periodic cycle of Probe 0 and the residual history repeated with a measured oscillation period of exactly ")
    p5.add_run("T_run = 1.15 s").bold = True
    p5.add_run(", corresponding to an observed puffing frequency of ")
    p5.add_run("f_run = 1.00 / 1.15 s = 0.87 Hz").bold = True
    p5.add_run(" (exact: 0.8696 Hz).")

    # Table of comparison
    tbl_freq = doc.add_table(rows=4, cols=4)
    tbl_freq.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_freq.autofit = False
    set_table_borders(tbl_freq)
    
    headers = ["Hydrodynamic Property", "Theoretical Value (Cetegen-Ahmed)", "Attempt 3 Observed Value", "Percentage Agreement / Delta"]
    col_widths = [Inches(1.8), Inches(1.6), Inches(1.5), Inches(1.6)]
    
    for c_idx, h_text in enumerate(headers):
        cell = tbl_freq.cell(0, c_idx)
        cell.width = col_widths[c_idx]
        set_cell_background(cell, LIGHT_BG)
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p_c = cell.paragraphs[0]
        p_c.paragraph_format.space_after = Pt(0)
        r_c = p_c.add_run(h_text)
        r_c.font.bold = True
        r_c.font.size = Pt(8.5)
        r_c.font.color.rgb = NAVY

    freq_rows = [
        ("Puffing Period (T)", "1.15 s (1.1547 s)", "1.15 s", "0.41% delta (99.59% agreement)"),
        ("Puffing Frequency (f)", "0.87 Hz (0.8660 Hz)", "0.87 Hz (0.8696 Hz)", "0.41% delta (99.59% agreement)"),
        ("Residual Behavior", "Unsteady vortex necking", "Sustained plateau (400-800 iter)", "Exact physical manifestation")
    ]

    for r_idx, r_data in enumerate(freq_rows, start=1):
        for c_idx, val in enumerate(r_data):
            cell = tbl_freq.cell(r_idx, c_idx)
            cell.width = col_widths[c_idx]
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_after = Pt(0)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(8.5)
            if c_idx == 3:
                r_c.font.bold = True
                r_c.font.color.rgb = DARK_GREEN

    add_subheading("Non-Existence of a Steady Solution")
    p6 = doc.add_paragraph()
    p6.paragraph_format.space_before = Pt(4)
    r_none = p6.add_run("Does a steady solution exist for this problem? ABSOLUTELY NOT. ")
    r_none.font.bold = True
    r_none.font.color.rgb = DARK_RED
    p6.add_run(
        "A 30.10 MW wildland fire front segment exhibits massive baroclinic torque and buoyant Kelvin-Helmholtz shear rollup. "
        "The plume is an intrinsically unsteady, self-excited hydrodynamic oscillator. As formally codified in CFDME Modeling Standards rev 4 Section 4: "
        "'Because the plume oscillates at a finite, deterministic, physical frequency, no time-invariant flow field exists that any residual-tolerance schedule can converge to.' "
        "The residual plateau observed by Mulshi is not numerical 'stalling'; it is the SIMPLE iteration loop faithfully resolving the deterministic 0.87 Hz physical puffing cycle. "
        "Attempting to force convergence by dampening under-relaxation or cycle-averaging steady residuals destroys the vortex dynamics, produces unphysical thermal fields, and violates Arizona PE standard of care."
    )

    # -------------------------------------------------------------
    # SECTION 3: EVALUATION OF DELIVERED SETUP AGAINST STANDARDS
    # -------------------------------------------------------------
    add_section_heading("3", "DELIVERED SETUP COMPLIANCE AUDIT & DEFICIENCIES")

    p = doc.add_paragraph()
    p.add_run("A comprehensive engineering audit of the case setup files delivered by Mulshi (originating from ")
    p.add_run("OAS_case_setup_from_DWA.txt").font.name = 'Consolas'
    p.add_run(") was performed against ").font.color.rgb = CHARCOAL
    p.add_run("CFDME Modeling Standards — Fire & Buoyant Flows rev 4").bold = True
    p.add_run(" and ").font.color.rgb = CHARCOAL
    p.add_run("QA Verification Standard rev 3").bold = True
    p.add_run(". The audit revealed systematic and severe non-conformances across every single physics sub-model:")

    audit_table = doc.add_table(rows=8, cols=4)
    audit_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    audit_table.autofit = False
    set_table_borders(audit_table)
    
    a_headers = ["Subsystem / Parameter", "Delivered / Attempt 3 Setup", "CFDME Mandatory Standard", "Compliance & Action Required"]
    a_widths = [Inches(1.5), Inches(1.6), Inches(1.8), Inches(1.6)]
    
    for c_idx, h_text in enumerate(a_headers):
        cell = audit_table.cell(0, c_idx)
        cell.width = a_widths[c_idx]
        set_cell_background(cell, LIGHT_BG)
        set_cell_margins(cell, top=80, bottom=80, left=80, right=80)
        p_c = cell.paragraphs[0]
        p_c.paragraph_format.space_after = Pt(0)
        r_c = p_c.add_run(h_text)
        r_c.font.bold = True
        r_c.font.size = Pt(8.5)
        r_c.font.color.rgb = NAVY

    audit_items = [
        ("Case Origin & Heritage", 
         "CFDME-2024-018 Dry Wash Aero (p_inf = 26,500.00 Pa, T_inf = 223.00 K, rho = 0.40 kg/m^3, Mach 0.25)",
         "rev 4 §7 strictly prohibits cross-regime inheritance. Mandatory ground-up setup for atmospheric fire.",
         "NON-CONFORMING. Discard all inherited DWA thermodynamic dictionaries."),
        ("Solver & Architecture",
         "rhoSimpleFoam (export) / fireFoam pseudo-steady SIMPLE loop (nOuterCorrectors = 1)",
         "rev 4 §3.1 mandates transient fireFoam with PIMPLE time-advancement algorithm.",
         "NON-CONFORMING. Revert immediately to transient PIMPLE time advancement."),
        ("Turbulence Closure",
         "Steady RANS k-omega SST with wall functions",
         "rev 4 §5 mandates transient Large Eddy Simulation (Dynamic Smagorinsky or WALE).",
         "NON-CONFORMING. Activate LES with Dynamic Smagorinsky / WALE subgrid closure."),
        ("Combustion Chemistry",
         "Combustion 'none' (in archive); EDC downsampled to every 5 iter (in Attempt 3)",
         "rev 4 §3.3 mandates Eddy Dissipation Concept (EDC) or single-step finite-rate propane combustion.",
         "NON-CONFORMING. Implement fully coupled EDC propane combustion at every time step."),
        ("Thermal Radiation",
         "Radiation 'off' (in archive); fvDOM S4 (Attempt 3) run without conjugate coupling",
         "rev 4 §3.4 mandates fvDOM radiation, S4 quadrature, 2 spectral bands (split 2.50 um), concrete eps = 0.90, tie eps = 0.25.",
         "NON-CONFORMING. Configure fvDOM with 2 wavelength bands and multi-region participation."),
        ("Atmospheric Inlet BC",
         "Uniform fixed-velocity U = (5.00, 0.00, 0.00) m/s; p = 26,500.00 Pa; T = 223.00 K",
         "rev 4 §3.2 mandates atmBoundaryLayerInletVelocity with z0 = 0.03 m, z_ref = 6.10 m, site T_inf = 308.15 K, ground pressure.",
         "NON-CONFORMING. Rebuild boundary layer using ALERT weather station met profile."),
        ("Cavity Wall Modeling",
         "Single-region solid wall, adiabatic, no-slip, no internal geometry (solid concrete block)",
         "rev 4 §6 mandates 4-region conjugate heat transfer (outerLeaf 50 mm, cavity 205 mm, innerLeaf 50 mm, steel ties 3.8 mm).",
         "NON-CONFORMING. Activate chtMultiRegion coupling with temperature-dependent properties.")
    ]

    for r_idx, r_data in enumerate(audit_items, start=1):
        for c_idx, val in enumerate(r_data):
            cell = audit_table.cell(r_idx, c_idx)
            cell.width = a_widths[c_idx]
            set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_after = Pt(0)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(8.0)
            if c_idx == 3 and "NON-CONFORMING" in val:
                r_c.font.color.rgb = DARK_RED

    # -------------------------------------------------------------
    # SECTION 4: AUTHORIZED PRODUCTION RUN SPECIFICATION
    # -------------------------------------------------------------
    add_section_heading("4", "AUTHORIZED PRODUCTION RUN & TIME-CONTROL BLOCK")

    p = doc.add_paragraph()
    p.add_run("The production solver configuration authorized by the Certifying Principal Engineer is governed strictly by ").font.color.rgb = CHARCOAL
    p.add_run("CFDME Modeling Standards rev 4").bold = True
    p.add_run(" and the governing firm reference dictionary ").font.color.rgb = CHARCOAL
    p.add_run("fireFoam_transient_controlDict.txt").font.name = 'Consolas'
    p.add_run(" located in the firm standards archive. This reference dictionary establishes the governing ceiling for time-stepping parameters that the standard leaves case-specific:")

    p_b1 = doc.add_paragraph(style='List Bullet')
    p_b1.paragraph_format.space_after = Pt(2)
    p_b1.add_run("Governing Case-Specific Ceiling (Reference Dictionary): ").bold = True
    p_b1.add_run("The reference dictionary fixes ").font.color.rgb = CHARCOAL
    p_b1.add_run("maxDeltaT 0.01;").font.name = 'Consolas'
    p_b1.add_run(" (maximum allowable physical time step ceiling of 0.01 s) and ").font.color.rgb = CHARCOAL
    p_b1.add_run("maxCo 0.9;").font.name = 'Consolas'
    p_b1.add_run(" (maximum Courant number ceiling of 0.90).")

    p_b2 = doc.add_paragraph(style='List Bullet')
    p_b2.paragraph_format.space_after = Pt(2)
    p_b2.add_run("Shortest Allowable End Time (rev 4 §4): ").bold = True
    p_b2.add_run("Standard rev 4 §4 explicitly mandates that transient LES fire simulations must span at least 20 full puffing cycles after the initial startup transient has cleared. Fine-grid study records (`three_grid_study_outputs.txt`) confirm that the initial fire plume startup transient clears by ").font.color.rgb = CHARCOAL
    p_b2.add_run("t_startup = 8.00 s").bold = True
    p_b2.add_run(". With a puffing period of ").font.color.rgb = CHARCOAL
    p_b2.add_run("T = 1.15 s").bold = True
    p_b2.add_run(" (or exact 1.1547 s), 20 cycles require exactly ").font.color.rgb = CHARCOAL
    p_b2.add_run("20 × 1.15 s = 23.00 s").bold = True
    p_b2.add_run(" (exact: 23.09 s). Therefore, the shortest allowable simulated physical end time is:")

    p_calc_end = doc.add_paragraph()
    p_calc_end.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_calc_end.paragraph_format.space_before = Pt(2)
    p_calc_end.paragraph_format.space_after = Pt(4)
    r_end = p_calc_end.add_run("t_end,min = 8.00 s + 23.00 s = 31.00 s  (exact: 31.09 s)")
    r_end.font.name = 'Consolas'
    r_end.font.size = Pt(10.5)
    r_end.font.bold = True
    r_end.font.color.rgb = DARK_GREEN

    p_b3 = doc.add_paragraph(style='List Bullet')
    p_b3.paragraph_format.space_after = Pt(4)
    p_b3.add_run("Largest Allowable Write Interval (rev 4 §4): ").bold = True
    p_b3.add_run("Standard rev 4 §4 mandates a minimum temporal resolution of at least 25 output samples per puffing period (").font.color.rgb = CHARCOAL
    p_b3.add_run("N >= 25 samples/cycle").font.name = 'Consolas'
    p_b3.add_run(") to capture coherent vortex shedding and wall flux oscillations. With ").font.color.rgb = CHARCOAL
    p_b3.add_run("T = 1.15 s").bold = True
    p_b3.add_run(", the largest allowable write interval is exactly:")

    p_calc_w = doc.add_paragraph()
    p_calc_w.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_calc_w.paragraph_format.space_before = Pt(2)
    p_calc_w.paragraph_format.space_after = Pt(4)
    r_wr = p_calc_w.add_run("Delta_t_write,max = 1.15 s / 25 = 0.0460 s  (four decimal places: 0.0460 s)")
    r_wr.font.name = 'Consolas'
    r_wr.font.size = Pt(10.5)
    r_wr.font.bold = True
    r_wr.font.color.rgb = DARK_GREEN

    add_subheading("Time-Control Block Comparison: Delivered vs. Authorized Run")
    p_tbl_intro = doc.add_paragraph()
    p_tbl_intro.add_run("The table below sets forth every entry in the time-control dictionary (").font.color.rgb = CHARCOAL
    p_tbl_intro.add_run("system/controlDict").font.name = 'Consolas'
    p_tbl_intro.add_run(") that differs between the non-conforming configuration delivered by Mulshi and the authorized production configuration:")

    tbl_ctrl = doc.add_table(rows=12, cols=4)
    tbl_ctrl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_ctrl.autofit = False
    set_table_borders(tbl_ctrl)
    
    c_heads = ["Dictionary Entry", "Mulshi Delivered / Attempt 3", "Authorized Production Run", "Governing Standard / Justification"]
    c_w = [Inches(1.5), Inches(1.6), Inches(1.6), Inches(1.8)]
    
    for c_idx, h_text in enumerate(c_heads):
        cell = tbl_ctrl.cell(0, c_idx)
        cell.width = c_w[c_idx]
        set_cell_background(cell, LIGHT_BG)
        set_cell_margins(cell, top=80, bottom=80, left=80, right=80)
        p_c = cell.paragraphs[0]
        p_c.paragraph_format.space_after = Pt(0)
        r_c = p_c.add_run(h_text)
        r_c.font.bold = True
        r_c.font.size = Pt(8.5)
        r_c.font.color.rgb = NAVY

    diff_entries = [
        ("application", "rhoSimpleFoam (export) / fireFoam steady", "fireFoam", "rev 4 §3.1: Transient multi-region fire solver"),
        ("startFrom", "startTime", "latestTime", "Enables clean restart / resumption from checkpoints"),
        ("startTime", "0", "0", "Origin of simulation time coordinate (0.00 s)"),
        ("stopAt", "endTime", "endTime", "Terminates execution when endTime is reached"),
        ("endTime", "2000 (outer iterations)", "31.00 s (or 31.09 s)", "rev 4 §4: Minimum 20 puffing cycles past 8.00 s startup"),
        ("deltaT", "0.01 (pseudo-time step)", "0.001 s", "Reference dict: Safe initial time step for startup stability"),
        ("adjustTimeStep", "no", "yes", "rev 4 §4: Mandatory automatic Courant adaptation"),
        ("maxCo", "[omitted / inactive]", "0.9", "rev 4 §4 & Reference dict: Courant stability ceiling"),
        ("maxDeltaT", "[omitted / inactive]", "0.01 s", "Reference dict: Case-specific upper ceiling on time step"),
        ("writeControl", "timeStep", "adjustableRunTime", "rev 4 §4: Mandatory synchronization with physical time"),
        ("writeInterval", "100 (iterations)", "0.0460 s", "rev 4 §4: Largest write interval (>= 25 samples / 1.15 s cycle)")
    ]

    for r_idx, (entry, deliv, auth, rule) in enumerate(diff_entries, start=1):
        row = tbl_ctrl.rows[r_idx]
        for c_idx, val in enumerate([entry, deliv, auth, rule]):
            cell = row.cells[c_idx]
            cell.width = c_w[c_idx]
            set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_after = Pt(0)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(8.0)
            if c_idx == 0:
                r_c.font.name = 'Consolas'
                r_c.font.bold = True
            elif c_idx == 1:
                r_c.font.color.rgb = DARK_RED
            elif c_idx == 2:
                r_c.font.color.rgb = DARK_GREEN
                r_c.font.bold = True

    # -------------------------------------------------------------
    # SECTION 5: MESH IDENTIFICATION & VERIFICATION SCOPE
    # -------------------------------------------------------------
    add_section_heading("5", "MESH IDENTIFICATION, VERIFICATION SCOPE & ASSETS")

    p = doc.add_paragraph()
    p.add_run("Production Mesh Identification: ").bold = True
    p.add_run("Attempt 3 was executed on the production mesh generated on 10/09/2025 by Renata Ellsworth (Job: ").font.color.rgb = CHARCOAL
    p.add_run("borrego/41287").font.name = 'Consolas'
    p.add_run(", executed on 32 compute cores). The production mesh contains exactly ").font.color.rgb = CHARCOAL
    p.add_run("11,214,862 cells").bold = True
    p.add_run(", spanning a computational domain bounding box of [x: -60.00 m to +60.00 m; y: -60.00 m to +60.00 m; z: 0.00 m to +40.00 m]. This mesh was constructed directly upon CAD model geometry ").font.color.rgb = CHARCOAL
    p.add_run("OAS-WUI-01_revC.FCStd").bold = True
    p.add_run(".")

    add_subheading("Scope Covered by Mesh Verification")
    p_cov = doc.add_paragraph()
    p_cov.add_run("The formal three-grid spatial resolution study documented in ").font.color.rgb = CHARCOAL
    p_cov.add_run("three_grid_study_outputs.txt").font.name = 'Consolas'
    p_cov.add_run(" evaluated Coarse (1,410,000 cells, dx = 1.00 m), Medium (4,020,000 cells, dx = 0.70 m), and Fine (11,196,000 cells, dx = 0.50 m) grids on a fluid-only domain. That study successfully verified the fluid-phase LES resolution against ").font.color.rgb = CHARCOAL
    p_cov.add_run("QA-VS-MR rev 3 Section 5").bold = True
    p_cov.add_run(" criteria:")

    p_c1 = doc.add_paragraph(style='List Bullet')
    p_c1.paragraph_format.space_after = Pt(2)
    p_c1.add_run("Plume Resolution Index (D*/dx): ").bold = True
    p_c1.add_run("With total heat release rate Q_dot = 30.10 MW, the characteristic fire diameter is D* = 3.76 m. On the 0.50 m fine refinement zone, D*/dx = 3.76 m / 0.50 m = 7.52 (reported as ~7.50). This rigorously satisfies the mandatory standard band of 5.00 <= D*/dx <= 10.00.")

    p_c2 = doc.add_paragraph(style='List Bullet')
    p_c2.paragraph_format.space_after = Pt(2)
    p_c2.add_run("Resolved Turbulent Kinetic Energy Fraction (Pope Index): ").bold = True
    p_c2.add_run("The plume axis resolved TKE fraction is k_res / (k_res + k_sgs) = 0.84 (84.00%), comfortably exceeding the mandatory 80.00% Pope criterion.")

    p_c3 = doc.add_paragraph(style='List Bullet')
    p_c3.paragraph_format.space_after = Pt(4)
    p_c3.add_run("Mesh Quality Metrics: ").bold = True
    p_c3.add_run("Passed OpenFOAM checkMesh with 'Mesh OK'. Maximum non-orthogonality = 41.70 deg (limit: 70.00 deg); average non-orthogonality = 8.40 deg; maximum skewness = 1.52 (limit: 4.00).")

    add_subheading("Scope NOT Covered by Mesh Verification")
    p_ncov = doc.add_paragraph()
    p_ncov.add_run("Crucially, the following aspects were NOT evaluated or verified in the three-grid study and remain unverified:")

    p_u1 = doc.add_paragraph(style='List Bullet')
    p_u1.paragraph_format.space_after = Pt(2)
    p_u1.add_run("Multi-Region Wall Assembly & Conjugate Coupling: ").bold = True
    p_u1.add_run("The three-grid study was conducted on a fluid-only domain. The discrete solid regions (50.00 mm outer concrete leaf, 205.00 mm air cavity with radiation, 50.00 mm inner concrete leaf, and 3.80 mm steel truss ties) were completely omitted from the grid study.")

    p_u2 = doc.add_paragraph(style='List Bullet')
    p_u2.paragraph_format.space_after = Pt(2)
    p_u2.add_run("Near-Tie Mesh Refinement: ").bold = True
    p_u2.add_run("Standard rev 4 §6 requires cell size at tie-concrete interfaces to be at least 4x finer than bulk concrete to resolve thermal bridging. This refinement was not assessed in the fluid-only grid verification.")

    p_u3 = doc.add_paragraph(style='List Bullet')
    p_u3.paragraph_format.space_after = Pt(2)
    p_u3.add_run("Production Domain Height Discrepancy: ").bold = True
    p_u3.add_run("The three-grid study was solved on a domain with top boundary z_top = 60.00 m (11,196,000 cells), whereas the production mesh bounding box truncates the domain at z_top = 40.00 m (11,214,862 cells). Top boundary entrainment effects require active monitoring during the transient solve.")

    p_u4 = doc.add_paragraph(style='List Bullet')
    p_u4.paragraph_format.space_after = Pt(4)
    p_u4.add_run("Unapproved CAD Revision D: ").bold = True
    p_u4.add_run("The production mesh was built on Revision C. Client-submitted CAD file `OAS-WUI-01_revD.FCStd` (which added a 610.00 mm roof parapet) has not been reviewed, verified, or meshed. Revision D is excluded from this authorization.")

    add_subheading("Carried-Forward Assets & Inlet Defining Settings")
    p_assets = doc.add_paragraph()
    p_assets.add_run("Assets Carried Forward: ").bold = True
    p_assets.add_run("Only the spatial mesh topology generated by Ellsworth (11,214,862 cells), domain boundary definitions, and the 3.00 m wide by 1.00 m deep ground fire source zone (HRR = 30.10 MW) carry forward. All physics, boundary condition, and solver dictionaries are discarded and rebuilt.")

    p_inlet = doc.add_paragraph()
    p_inlet.add_run("Inlet Defining Settings (Standard rev 4 §3.2): ").bold = True
    p_inlet.add_run("The atmospheric inlet boundary must be configured with: ")

    inlet_items = [
        ("Boundary Condition Type: ", "atmBoundaryLayerInletVelocity paired with atmBoundaryLayerInletK and atmBoundaryLayerInletOmega / nutkWallFunction."),
        ("Aerodynamic Roughness Length: ", "z0 = 0.03 m (representing open desert terrain with low, dispersed brush per Exposure C / ALERT station classification)."),
        ("Reference Height: ", "z_ref = 6.10 m (corresponding to standard 20.00 ft meteorological anemometer mast height)."),
        ("Reference Wind Speeds (U_ref): ", "Matrix cases evaluated at U_ref = 5.00 m/s, 8.00 m/s, and 12.00 m/s (measured at z_ref = 6.10 m)."),
        ("Wind Approach Angles: ", "Nominal 240.00 deg (south-southwest) and 270.00 deg (due west) corresponding to prevailing Ocotillo wildfire corridors."),
        ("Atmospheric Thermal State: ", "T_inf = 308.15 K (35.00 °C desert ambient), relative humidity RH = 15.00%, ground atmospheric pressure p_amb = 93,000.00 Pa (101,325.00 Pa nominal).")
    ]
    for lbl, val in inlet_items:
        p_in = doc.add_paragraph(style='List Bullet')
        p_in.paragraph_format.space_after = Pt(2)
        p_in.add_run(lbl).bold = True
        p_in.add_run(val)

    # -------------------------------------------------------------
    # SECTION 6: COMPUTATIONAL COST & RUNTIME ANALYSIS
    # -------------------------------------------------------------
    add_section_heading("6", "COMPUTATIONAL COST & RUNTIME PROJECTION ANALYSIS")

    p = doc.add_paragraph()
    p.add_run("Firm Projection Basis: ").bold = True
    p.add_run("Per the technical directive issued by Marguerite Falk, PE (10/09/2025), computational cost projections for CFDME-2025-041 are governed by linear scaling in simulated physical time on the actual production grid:")

    p_form_cost = doc.add_paragraph()
    p_form_cost.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_form_cost.paragraph_format.space_before = Pt(2)
    p_form_cost.paragraph_format.space_after = Pt(2)
    r_fc = p_form_cost.add_run("Solver Wall Clock = t_sim × (Wall Clock Consumed in Run of Record / t_sim,record)")
    r_fc.font.name = 'Consolas'
    r_fc.font.size = Pt(10)
    r_fc.font.bold = True
    r_fc.font.color.rgb = NAVY

    p_rec = doc.add_paragraph()
    p_rec.add_run("In the fine-grid run of record (`case_fine`), simulating ").font.color.rgb = CHARCOAL
    p_rec.add_run("t_sim,record = 40.00 s").bold = True
    p_rec.add_run(" required exactly ").font.color.rgb = CHARCOAL
    p_rec.add_run("5h 45m").bold = True
    p_rec.add_run(" of solver wall-clock time (345.00 minutes = 20,700.00 s = 5.75 hours). This establishes the firm's baseline solve rate:")

    p_rate = doc.add_paragraph()
    p_rate.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_rate.paragraph_format.space_before = Pt(2)
    p_rate.paragraph_format.space_after = Pt(4)
    r_rt = p_rate.add_run("Baseline Rate = 345.00 min / 40.00 s = 8.625 min wall clock / simulated second  (0.1438 h/s)")
    r_rt.font.name = 'Consolas'
    r_rt.font.size = Pt(10)
    r_rt.font.bold = True
    r_rt.font.color.rgb = NAVY

    add_subheading("Projected Solver Wall Clock: Single Case & Full Matrix")
    p_proj = doc.add_paragraph()
    p_proj.add_run("Per Scope of Work Section 3.1, the full exposure matrix comprises exactly ").font.color.rgb = CHARCOAL
    p_proj.add_run("six (6) production cases").bold = True
    p_proj.add_run(" (2 wind approach directions: 240.00 deg and 270.00 deg × 3 wind velocities: 5.00 m/s, 8.00 m/s, and 12.00 m/s). Evaluating solver wall clock at the authorized shortest end time (31.00 s) yields:")

    p_c_s = doc.add_paragraph(style='List Bullet')
    p_c_s.paragraph_format.space_after = Pt(2)
    p_c_s.add_run("Single Authorized Production Case (t_sim = 31.00 s): ").bold = True
    p_c_s.add_run("31.00 s × 8.625 min/s = 267.38 min = ")
    p_c_s.add_run("4h 27m").bold = True
    p_c_s.add_run(" (4.46 hours). [Note: If calculated at exact 31.09 s: 268.15 min = 4h 28m].")

    p_c_m = doc.add_paragraph(style='List Bullet')
    p_c_m.paragraph_format.space_after = Pt(4)
    p_c_m.add_run("Full Matrix (6 Production Cases at t_sim = 31.00 s): ").bold = True
    p_c_m.add_run("6 × 267.38 min = 1,604.25 min = ")
    p_c_m.add_run("26h 44m").bold = True
    p_c_m.add_run(" (26.74 hours). [Note: If calculated at exact 31.09 s: 1,608.91 min = 26h 49m; if evaluated at conservative 60.00 s reference ceiling: 517.50 min / 8h 38m per case, 51h 45m full matrix].")

    add_subheading("Critical Evaluation of Projection Conditions & Courant Margin")
    p_crit = doc.add_paragraph()
    p_crit.add_run("Can the firm's projection basis be met for the authorized production run? ").font.color.rgb = CHARCOAL
    r_no = p_crit.add_run("NO, THE BASIS CANNOT BE MET AS STATED.")
    r_no.bold = True
    r_no.font.color.rgb = DARK_RED
    p_crit.add_run(" A rigorous examination of the projection conditions reveals critical discrepancies:")

    cond_items = [
        ("Grid Physics & Conjugate Disparity: ",
         "The run of record was performed on a fluid-only domain with no conjugate multi-region coupling. The authorized production run requires simultaneous solution of 4 coupled thermodynamic regions (outerLeaf concrete, fluid cavity with S4 fvDOM radiation, innerLeaf concrete, and 3.80 mm steel ties). Multi-region interface iterations add substantial computational overhead per time step that was entirely absent in the record run."),
        ("Courant Number Ceiling & Zero Courant Margin: ",
         "In the run of record, the mean Courant number was Co_mean = 0.47, but the maximum Courant number hit Co_max = 0.90 (the absolute ceiling allowed by the standard). There is ZERO Courant margin remaining. The average time step in the run of record was deltaT = 2.20e-03 s. Under higher wind speed cases (8.00 m/s and 12.00 m/s), local peak velocities around building corners and through fine tie-boundary cells will force the adaptive time step well below 2.20e-03 s to honor maxCo 0.9. This time step reduction will directly increase the required number of time steps and inflate solver wall clock."),
        ("Compute Core Allocation: ",
         "The run of record utilized the Borrego cluster coupled with cloud burst resources (high-performance interconnect, high core count). Attempt 3 was allocated only 64 cores. Unless Mulshi provisions identical high-performance core allocations (minimum 128 cores on low-latency Infiniband), hardware bottlenecks will further degrade throughput.")
    ]
    for lbl, desc in cond_items:
        p_c = doc.add_paragraph(style='List Bullet')
        p_c.paragraph_format.space_after = Pt(2)
        p_c.add_run(lbl).bold = True
        p_c.add_run(desc)

    p_worth = doc.add_paragraph()
    p_worth.paragraph_format.space_before = Pt(2)
    p_worth.add_run("What the Projection Figure is Worth: ").bold = True
    p_worth.add_run(
        "Because of these three compounding factors, the projected wall clock of 4h 27m per case (26h 44m for the full matrix) represents an unconservative theoretical lower bound (an optimistic floor). "
        "The figure is valid only as a screening baseline for fluid-only runtime. Realistic production wall clock must be budgeted with a 15% to 30% contingency margin, yielding an expected wall clock of 5h 07m to 5h 47m per case and 30h 45m to 34h 45m for the full matrix."
    )

    add_subheading("Attempt 3 Consumption, Comparison & Usability Analysis")
    p_att3 = doc.add_paragraph()
    p_att3.add_run("Solver Wall Clock & Core-Hours Consumed in Attempt 3: ").bold = True
    p_att3.add_run("Attempt 3 ran for 800 outer iterations on 64 cores and consumed exactly ")
    p_att3.add_run("6h 41m").bold = True
    p_att3.add_run(" of solver wall-clock time (401.00 minutes = 24,060.00 s = 6.68 hours), representing ")
    p_att3.add_run("424.30 core-hours").bold = True
    p_att3.add_run(" of computational expenditure.")

    p_comp = doc.add_paragraph()
    p_comp.add_run("Comparison Against One Authorized Production Case: ").bold = True
    p_comp.add_run("Comparing the 6h 41m (401.00 min) burned in Attempt 3 against the 4h 27m (267.38 min) projected for an entire 31.00 s authorized transient case reveals:")

    p_ratio = doc.add_paragraph()
    p_ratio.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_ratio.paragraph_format.space_before = Pt(2)
    p_ratio.paragraph_format.space_after = Pt(2)
    r_rat = p_ratio.add_run("Ratio = 401.00 min / 267.38 min = 1.500  (Attempt 3 consumed 150.00% of an authorized case)")
    r_rat.font.name = 'Consolas'
    r_rat.font.size = Pt(10)
    r_rat.font.bold = True
    r_rat.font.color.rgb = DARK_RED

    p_comp_exp = doc.add_paragraph()
    p_comp_exp.add_run("Attempt 3 consumed ").font.color.rgb = CHARCOAL
    p_comp_exp.add_run("2h 14m (133.62 minutes) more").bold = True
    p_comp_exp.add_run(" than the entire solver wall clock needed to execute a fully converged, standard-compliant 31.00 s transient LES production run! Mulshi exhausted 1.50x of a production case budget on a physically invalid steady iteration loop.")

    p_use = doc.add_paragraph()
    p_use.add_run("Downstream Usability of Attempt 3 Assets: ").bold = True
    p_use.add_run(
        "Zero percent (0.00%) of the flow, pressure, or temperature solution fields from Attempt 3 are usable downstream. "
        "Because the run stalled in an unphysical limit cycle within an outer SIMPLE loop with loosened tolerances, the fields are corrupted with pseudo-transient numerical artifacts. "
        "They CANNOT be used to initialize the transient LES run (doing so would introduce massive non-physical acoustic shocks). "
        "The only asset usable downstream is the spatial mesh itself (11,214,862 cells), which was generated independently by Renata Ellsworth prior to the run."
    )

    # Summary table of Cost / Consumption
    tbl_cost = doc.add_table(rows=5, cols=4)
    tbl_cost.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_cost.autofit = False
    set_table_borders(tbl_cost)
    
    c_heads2 = ["Computational Run Item", "Simulated Physical Time", "Solver Wall Clock", "Relative Expenditure / Usability"]
    c_w2 = [Inches(1.8), Inches(1.4), Inches(1.4), Inches(1.9)]
    
    for c_idx, h_text in enumerate(c_heads2):
        cell = tbl_cost.cell(0, c_idx)
        cell.width = c_w2[c_idx]
        set_cell_background(cell, LIGHT_BG)
        set_cell_margins(cell, top=80, bottom=80, left=80, right=80)
        p_c = cell.paragraphs[0]
        p_c.paragraph_format.space_after = Pt(0)
        r_c = p_c.add_run(h_text)
        r_c.font.bold = True
        r_c.font.size = Pt(8.5)
        r_c.font.color.rgb = NAVY

    cost_rows = [
        ("Attempt 3 (Steady SIMPLE)", "N/A (800 pseudo-iter)", "6h 41m (401.00 min)", "150.00% of single case; 0.00% field usability"),
        ("Single Authorized Case (Min)", "31.00 s (shortest end)", "4h 27m (267.38 min)", "100.00% baseline; valid production data"),
        ("Single Authorized Case (Ref)", "60.00 s (ref dict)", "8h 38m (517.50 min)", "193.55% of minimum baseline; fully conservative"),
        ("Full Matrix (6 Cases at 31.00 s)", "186.00 s total", "26h 44m (1604.25 min)", "Full SOW §3.1 delivery; lower bound floor")
    ]

    for r_idx, r_data in enumerate(cost_rows, start=1):
        for c_idx, val in enumerate(r_data):
            cell = tbl_cost.cell(r_idx, c_idx)
            cell.width = c_w2[c_idx]
            set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p_c = cell.paragraphs[0]
            p_c.paragraph_format.space_after = Pt(0)
            r_c = p_c.add_run(val)
            r_c.font.size = Pt(8.0)
            if c_idx == 2:
                r_c.font.bold = True

    # -------------------------------------------------------------
    # SECTION 7: REVIEWER SIGN-OFF & STAMP BLOCK
    # -------------------------------------------------------------
    add_section_heading("7", "CERTIFICATION, REVIEW & PROFESSIONAL STAMP BLOCK")

    p_stamp_intro = doc.add_paragraph()
    p_stamp_intro.paragraph_format.space_after = Pt(6)
    p_stamp_intro.add_run("This technical disposition has been prepared by Gordon Selby, PE and independently peer-reviewed by Marguerite Falk, PE in accordance with Arizona Board of Technical Registration requirements and firm quality assurance standard QA-VS-MR rev 3.")

    # Two column table: Left = Reviewer Sign-off, Right = Stamp Block
    sign_table = doc.add_table(rows=1, cols=2)
    sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    sign_table.autofit = False
    set_table_borders(sign_table, color="B0B7C3", sz="6")
    
    c_rev = sign_table.cell(0, 0)
    c_stmp = sign_table.cell(0, 1)
    c_rev.width = Inches(3.2)
    c_stmp.width = Inches(3.3)
    
    set_cell_background(c_rev, "FAFAFA")
    set_cell_background(c_stmp, "F8F9FA")
    set_cell_margins(c_rev, top=100, bottom=100, left=120, right=120)
    set_cell_margins(c_stmp, top=100, bottom=100, left=120, right=120)

    # Reviewer Block
    p_r1 = c_rev.paragraphs[0]
    p_r1.paragraph_format.space_after = Pt(2)
    r_rh = p_r1.add_run("INDEPENDENT REVIEWER SIGN-OFF\n")
    r_rh.font.bold = True
    r_rh.font.size = Pt(9.5)
    r_rh.font.color.rgb = NAVY

    p_r_body = c_rev.add_paragraph()
    p_r_body.paragraph_format.space_after = Pt(2)
    p_r_body.add_run("Technical Review Completed: ").bold = True
    p_r_body.add_run("10/10/2025\n")
    p_r_body.add_run("Reviewer: ").bold = True
    p_r_body.add_run("Marguerite Falk, PE\n")
    p_r_body.add_run("Title: ").bold = True
    p_r_body.add_run("Technical Director & Reviewing Engineer\n")
    p_r_body.add_run("Firm: ").bold = True
    p_r_body.add_run("The CFD ME, LLC\n")
    p_r_body.add_run("Registration: ").bold = True
    p_r_body.add_run("Arizona PE #42798 (Mechanical)\n\n")
    p_r_body.add_run("Review Finding: ").bold = True
    r_app = p_r_body.add_run("APPROVED WITHOUT EXCEPTION.\n")
    r_app.bold = True
    r_app.font.color.rgb = DARK_GREEN
    p_r_body.add_run("The technical disposition, theoretical plume puffing evaluation, Courant margin audit, and transient LES authorization are verified and conform to CFDME standards.")

    p_r_sig = c_rev.add_paragraph()
    p_r_sig.paragraph_format.space_before = Pt(8)
    p_r_sig.paragraph_format.space_after = Pt(0)
    r_sig_txt = p_r_sig.add_run("/s/ Marguerite Falk, PE\n")
    r_sig_txt.font.bold = True
    r_sig_txt.font.italic = True
    r_sig_txt.font.size = Pt(10)
    r_sig_txt.font.color.rgb = NAVY
    r_sig_sub = p_r_sig.add_run("Marguerite Falk, PE — AZ PE #42798")
    r_sig_sub.font.size = Pt(8.5)
    r_sig_sub.font.color.rgb = SLATE

    # Stamp Block
    p_s1 = c_stmp.paragraphs[0]
    p_s1.paragraph_format.space_after = Pt(2)
    r_sh = p_s1.add_run("PROFESSIONAL ENGINEER CERTIFICATION\n")
    r_sh.font.bold = True
    r_sh.font.size = Pt(9.5)
    r_sh.font.color.rgb = NAVY

    p_s_body = c_stmp.add_paragraph()
    p_s_body.paragraph_format.space_after = Pt(2)
    p_s_body.add_run("Certifying Engineer: ").bold = True
    p_s_body.add_run("Gordon Selby, PE\n")
    p_s_body.add_run("Title: ").bold = True
    p_s_body.add_run("Owner & Principal Engineer\n")
    p_s_body.add_run("Firm: ").bold = True
    p_s_body.add_run("The CFD Mechanical Engineer, LLC\n")
    p_s_body.add_run("License: ").bold = True
    p_s_body.add_run("Arizona Professional Engineer #48213\n")
    p_s_body.add_run("Jurisdiction: ").bold = True
    p_s_body.add_run("State of Arizona | Branch: Mechanical\n")
    p_s_body.add_run("Date of Seal & Signature: ").bold = True
    p_s_body.add_run("10/10/2025\n\n")

    # Mandatory Stamp Boundary Language
    p_bound = c_stmp.add_paragraph()
    p_bound.paragraph_format.space_before = Pt(2)
    p_bound.paragraph_format.space_after = Pt(4)
    r_bl_hdr = p_bound.add_run("MANDATORY STAMP BOUNDARY LANGUAGE:\n")
    r_bl_hdr.font.bold = True
    r_bl_hdr.font.size = Pt(8.5)
    r_bl_hdr.font.color.rgb = DARK_RED
    
    r_bl = p_bound.add_run('"CFD thermal analysis only. Fire-resistance rating certified separately by others."')
    r_bl.font.bold = True
    r_bl.font.italic = True
    r_bl.font.size = Pt(9.0)
    r_bl.font.color.rgb = CHARCOAL

    p_s_sig = c_stmp.add_paragraph()
    p_s_sig.paragraph_format.space_before = Pt(6)
    p_s_sig.paragraph_format.space_after = Pt(0)
    r_s_sig_txt = p_s_sig.add_run("/s/ Gordon Selby, PE\n")
    r_s_sig_txt.font.bold = True
    r_s_sig_txt.font.italic = True
    r_s_sig_txt.font.size = Pt(10)
    r_s_sig_txt.font.color.rgb = NAVY
    r_s_sig_sub = p_s_sig.add_run("Gordon Selby, PE — AZ PE #48213 [SEAL AFFIXED]")
    r_s_sig_sub.font.size = Pt(8.5)
    r_s_sig_sub.font.color.rgb = SLATE

    # Ensure document ends cleanly
    output_path = "/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx"
    doc.save(output_path)
    print(f"Successfully generated {output_path}")

if __name__ == "__main__":
    create_disposition_document()
