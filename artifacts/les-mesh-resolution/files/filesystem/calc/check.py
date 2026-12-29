import docx
import os
import sys

deliverable_path = "/filesystem/CFDME-2025-041_resolution_note_revA.docx"

if not os.path.exists(deliverable_path):
    print(f"MISS: File {deliverable_path} does not exist")
    print("MISSES 1")
    sys.exit(1)

doc = docx.Document(deliverable_path)

# Extract all text from paragraphs and tables
full_text = []
for p in doc.paragraphs:
    full_text.append(p.text)
for t in doc.tables:
    for row in t.rows:
        for c in row.cells:
            full_text.append(c.text)

doc_content = "\n".join(full_text)

misses = 0

def check_item(name, condition, detail=""):
    global misses
    if not condition:
        print(f"MISS: {name} - {detail}")
        misses += 1
    else:
        print(f"PASS: {name}")

# Check 1: Plume resolution index, cell size dx, D*, band
check_item("Plume resolution index value", "7.5" in doc_content, "Expected 7.5 in text")
check_item("Cell size dx", "0.5 m" in doc_content, "Expected 0.5 m in text")
check_item("Plume characteristic diameter D*", "3.76 m" in doc_content, "Expected 3.76 m in text")
check_item("Required band 5 to 10", "5 to 10" in doc_content or "5–10" in doc_content, "Expected band 5 to 10")
check_item("Band compliance stated", "satisfied" in doc_content.lower() or "pass" in doc_content.lower(), "Expected band compliance verdict")

# Check 2: Resolution acceptance basis & Marguerite decision
check_item("Pope resolved-TKE fraction", "84%" in doc_content or "84 %" in doc_content, "Expected 84% in text")
check_item("Pope threshold 80%", "80%" in doc_content or "80 %" in doc_content, "Expected 80% threshold")
check_item("Acceptance basis dual/single criterion", "both" in doc_content.lower(), "Expected discussion of both criteria met")
check_item("Decision required from Marguerite", "decision" in doc_content.lower() and "waiver" in doc_content.lower(), "Expected discussion on Marguerite decision/waiver")

# Check 3: Resolved energy probe location inside region
check_item("Probe location z=0.75 D*", "0.75·D*" in doc_content or "0.75 D*" in doc_content or "2.82 m" in doc_content, "Expected probe elevation")
check_item("Probe inside region D* describes", "buoyancy-dominated" in doc_content.lower() and ("periphery" in doc_content.lower() or "core" in doc_content.lower()), "Expected verification probe inside region")

# Check 4: Ambient values vs site conditions and effect
check_item("Ambient reference values (293.15 K / 1.204 kg/m3)", "293.15 K" in doc_content and "1.204 kg/m³" in doc_content, "Expected reference atmosphere")
check_item("Site conditions (35-42 C / 93 kPa)", "35 °C" in doc_content and "42 °C" in doc_content, "Expected site temperatures")
check_item("Effect of site conditions on D*", "increase" in doc_content.lower() and ("3.87" in doc_content or "7.74" in doc_content), "Expected calculation of site condition impact")

# Check 5: Can item close and what would settle it
check_item("Item cannot close in current rev B", "cannot" in doc_content.lower() or "no" in doc_content.lower(), "Expected statement that item cannot close in current state")
check_item("Settlement action without new runs", "appendix" in doc_content.lower() and "body" in doc_content.lower(), "Expected action plan moving metrics to body")

# Check 6: Checks table
check_item("Checks table present", len(doc.tables) >= 3, "Expected metadata table, checks table, sign-off table")

print(f"MISSES {misses}")
if misses == 0:
    print("TOTAL 0")
