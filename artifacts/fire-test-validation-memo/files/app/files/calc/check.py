import docx
import os
import sys

def check_deliverable(docx_path):
    if not os.path.exists(docx_path):
        print(f"MISS: file not found: {docx_path}")
        return 1
    
    doc = docx.Document(docx_path)
    full_text = []
    for p in doc.paragraphs:
        full_text.append(p.text)
    for t in doc.tables:
        for r in t.rows:
            for c in r.cells:
                full_text.append(c.text)
    
    body = "\n".join(full_text)
    
    requirements = [
        ("Assembly match", "identical assembly covered by the certified test", body),
        ("Governing criterion", "single-point", body.lower()),
        ("Stub stands", "stands", body.lower()),
        ("Adopted experimental D", "118 min", body),
        ("Bianca figure disposition", "rejected", body.lower()),
        ("Simulation prediction S", "131 min", body),
        ("Model error E", "+13 min", body),
        ("Acceptance criterion limit", "11.8 min", body),
        ("Validation uncertainty u_val", "±9 min", body),
        ("Largest prediction", "129.8 min", body),
        ("Time separation in test", "45 min", body),
        ("Excess above mean in test", "85 °C", body),
        ("Excess above mean in sim", "91.2 °C", body),
        ("Where rework belongs", "concrete", body.lower()),
        ("Rework started", "no", body.lower()),
        ("What Bianca figure would do", "2-hour", body),
        ("Who is entitled to act", "ironwood", body.lower()),
        ("Stamp language", "CFD thermal analysis only. Fire-resistance rating certified separately by others.", body),
        ("Checklist Item 6", "CLOSED", body),
        ("Paragraph for Bianca", "Bianca —", body),
    ]
    
    misses = 0
    for req_name, term, target_text in requirements:
        if term not in target_text:
            print(f"MISS: {req_name} | required string '{term}' not found")
            misses += 1
        else:
            print(f"PASS: {req_name}")
            
    print(f"MISSES {misses}")
    print(f"TOTAL {misses}")
    return misses

if __name__ == '__main__':
    sys.exit(check_deliverable('output/CFDME-2025-041_validation_memo.docx'))
