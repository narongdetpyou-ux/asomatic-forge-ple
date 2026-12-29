import os
import json
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def set_cell_shading(cell, color_hex):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)

def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(f'<w:tblBorders {nsdecls("w")}><w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideV w:val="none"/><w:left w:val="none"/><w:right w:val="none"/></w:tblBorders>')
    tblPr.append(borders)

def build_record():
    with open("calc/compaction_results.json") as f:
        data = json.load(f)

    # Load template
    doc = docx.Document("Thelbridge_Materials_Acceptance_Record_TEMPLATE.docx")

    # Let's see what paragraphs are in doc
    # We want to keep P0, P1, P2
    # P3: To:
    # P4: From:
    # P5: Date:
    # P6: Subject:
    # Then section headings and body paragraphs.
    
    # Let's inspect paragraphs
    p_map = {p.text.strip(): p for p in doc.paragraphs}
    
    # Update To, From, Date, Subject
    for p in doc.paragraphs:
        txt = p.text.strip()
        if txt.startswith("To:"):
            p.text = ""
            r1 = p.add_run("To:\t\t")
            r1.bold = True
            r1.font.name = "Calibri"
            r1.font.size = Pt(10)
            r2 = p.add_run("Adrian Vance, Project Engineer (Structural/Geotechnical), Owner's Representative\n\t\tDistribution: Rachel Marlbeck (Thornbury State University); Steven Kendrow (Rowan Bay Constructors); Marcus Whitfield (Rowan Bay Constructors); Gregory Nash, PE (Calloway Braddock); Talia Brennard, PE (Vantree Materials Testing); Project File")
            r2.font.name = "Calibri"
            r2.font.size = Pt(10)
        elif txt.startswith("From:"):
            p.text = ""
            r1 = p.add_run("From:\t")
            r1.bold = True
            r1.font.name = "Calibri"
            r1.font.size = Pt(10)
            r2 = p.add_run("Karen Tarbray, Materials / QA Reviewer, Thelbridge Project Management Services")
            r2.font.name = "Calibri"
            r2.font.size = Pt(10)
        elif txt.startswith("Date:"):
            p.text = ""
            r1 = p.add_run("Date:\t")
            r1.bold = True
            r1.font.name = "Calibri"
            r1.font.size = Pt(10)
            r2 = p.add_run("July 16, 2026")
            r2.font.name = "Calibri"
            r2.font.size = Pt(10)
        elif txt.startswith("Subject:"):
            p.text = ""
            r1 = p.add_run("Subject:\t")
            r1.bold = True
            r1.font.name = "Calibri"
            r1.font.size = Pt(10)
            r2 = p.add_run("Package A — Materials Acceptance Review: Verification Register Item 054 (Block A Slab-on-Grade Structural Fill Compaction, Report SF-26-0708)")
            r2.font.name = "Calibri"
            r2.font.size = Pt(10)

    # We will build a completely new clean document body based on the template's header styling,
    # or clear template placeholder paragraphs and populate the exact sections.
    # Let's inspect all paragraphs and replace placeholder text cleanly.
    print("Base template loaded, paragraphs mapped.")

build_record()
