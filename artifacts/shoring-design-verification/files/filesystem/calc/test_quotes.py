import csv

# Check quotes in files
files = {
    'KGI-2024-0417 Rev.2': '/tmp/.forge/text/Birchwood/PackageA/01_Geotech/Geotechnical_Investigation_Report_PkgA_Rev2.pdf.txt',
    'CB-DBM-001 Rev.2': '/tmp/.forge/text/Birchwood/PackageA/02_Structural/Design_Basis_Memorandum_Rev2.pdf.txt',
    'KE-L-2026-0713': '/tmp/.forge/text/Kesterline_31-SH-B_Rev2_Supplement_KE-L-2026-0713.pdf.txt',
    'Submittal 31-SH-B Rev.1': '/tmp/.forge/text/Birchwood/PackageA/06_Submittals_RFI/Submittal_31-SH-B_Shoring_Calculations_Rev1.pdf.txt',
    'Thelbridge_Verification_Register_PkgA.xlsx': '/tmp/.forge/text/Birchwood/PackageA/00_Program/Thelbridge_Verification_Register_PkgA.xlsx.txt',
    'Progress_Meeting_Minutes_026_20260709.docx': '/tmp/.forge/text/Birchwood/PackageA/00_Program/Progress_Meeting_Minutes_026_20260709.docx.txt',
    '20260706_Marlbeck_Verification_Directive.eml': '/filesystem/Birchwood/PackageA/07_Correspondence/20260706_Marlbeck_Verification_Directive.eml'
}

quotes = [
    ('KGI-2024-0417 Rev.2', 'design water table in the upper sand is set at El. 742.0 ft'),
    ('KGI-2024-0417 Rev.2', 'confined piezometric head of El. 738.0 ft has been measured'),
    ('KGI-2024-0417 Rev.2', 'Every activity that penetrates the clay across the plant-room footprint — including piles, pressure-relief wells, or shoring elements — must be sealed at the aquitard elevation so as not to short-circuit the aquitard'),
    ('CB-DBM-001 Rev.2', 'minimum 1.5 for sliding and base heave'),
    ('CB-DBM-001 Rev.2', 'taken at 0.9D'),
    ('KE-L-2026-0713', 'hold the confined piezometric head at or below El. 726.5'),
    ('KE-L-2026-0713', '738.0 − 726.5 = 11.5 ft'),
    ('KE-L-2026-0713', 'sheet-pile toe extends 0.5 ft into the SW-GW stratum below El. 720.0'),
    ('Progress_Meeting_Minutes_026_20260709.docx', 'Contractor cautioned that mobilization for excavation may not commence in advance of Thelbridge written verification of the shoring package'),
    ('20260706_Marlbeck_Verification_Directive.eml', 'no permanent work on Package A proceeds until Thelbridge has issued a written verification')
]

for doc_name, q in quotes:
    p = files[doc_name]
    with open(p, 'r', errors='ignore') as f:
        txt = f.read()
    if q in txt:
        print(f'FOUND: {doc_name} -> {q[:40]}...')
    else:
        print(f'NOT FOUND: {doc_name} -> {q[:40]}...')

