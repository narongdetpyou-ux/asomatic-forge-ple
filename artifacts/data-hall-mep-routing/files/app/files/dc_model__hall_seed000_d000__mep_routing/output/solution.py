import sys
import os
import ifcopenshell
import ifcopenshell.api
import numpy as np

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"

def create_model():
    model = ifcopenshell.api.run("project.create_file", version="IFC4")
    project = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject", name="Meridian Data Hall 1")
    ifcopenshell.api.run("unit.assign_unit", model, length={"is_metric": True, "raw": "MILLIMETERS"})

    ctx = ifcopenshell.api.run("context.add_context", model, context_type="Model")
    body = ifcopenshell.api.run(
        "context.add_context",
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=ctx,
    )

    site = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcSite", name="Site")
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=project, products=[site])

    bldg = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuilding", name="Building")
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=site, products=[bldg])

    storey = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuildingStorey", name="Ground Floor")
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=bldg, products=[storey])

    def add_box_element(name, ifc_class, ptype, otype, xmin, xmax, ymin, ymax, zmin, zmax, pset_name=None, props=None):
        dx = float(xmax - xmin)
        dy = float(ymax - ymin)
        dz = float(zmax - zmin)
        cx = float(xmin + xmax) / 2.0
        cy = float(ymin + ymax) / 2.0
        cz = float(zmin)

        elem = ifcopenshell.api.run("root.create_entity", model, ifc_class=ifc_class, predefined_type=ptype, name=name)
        if otype:
            elem.ObjectType = otype
        ifcopenshell.api.run("spatial.assign_container", model, relating_structure=storey, products=[elem])

        profile = model.createIfcRectangleProfileDef(ProfileType="AREA", XDim=dx, YDim=dy)
        pos = model.createIfcAxis2Placement3D(Location=model.createIfcCartesianPoint((0.0, 0.0, 0.0)))
        solid = model.createIfcExtrudedAreaSolid(
            SweptArea=profile,
            Position=pos,
            ExtrudedDirection=model.createIfcDirection((0.0, 0.0, 1.0)),
            Depth=dz,
        )
        rep = model.createIfcShapeRepresentation(
            ContextOfItems=body,
            RepresentationIdentifier="Body",
            RepresentationType="SweptSolid",
            Items=[solid],
        )
        elem.Representation = model.createIfcProductDefinitionShape(Representations=[rep])

        matrix = np.eye(4)
        matrix[0, 3] = cx / 1000.0
        matrix[1, 3] = cy / 1000.0
        matrix[2, 3] = cz / 1000.0
        ifcopenshell.api.run("geometry.edit_object_placement", model, product=elem, matrix=matrix, is_si=True)

        if pset_name and props:
            ps = ifcopenshell.api.run("pset.add_pset", model, product=elem, name=pset_name)
            ifcopenshell.api.run("pset.edit_pset", model, pset=ps, properties=props)
        return elem

    # 1. Access Floor Slab (Z: -35 to 0)
    add_box_element(
        "AccessFloor", "IfcSlab", "FLOOR", "AccessFloor",
        0.0, 27000.0, 0.0, 21000.0, -35.0, 0.0,
        "Pset_DCM_AccessFloor", {"Thickness": 35.0}
    )

    # 2. Structural Columns (6 columns, 600x600, full clear height 0 to 3600 mm)
    cols = [
        (8400.0, 8400.0, "COL-A1"), (16800.0, 8400.0, "COL-B1"), (25200.0, 8400.0, "COL-C1"),
        (8400.0, 16800.0, "COL-A2"), (16800.0, 16800.0, "COL-B2"), (25200.0, 16800.0, "COL-C2")
    ]
    for cx, cy, ctag in cols:
        add_box_element(
            ctag, "IfcColumn", "COLUMN", "Column",
            cx - 300.0, cx + 300.0, cy - 300.0, cy + 300.0, 0.0, 3600.0,
            "Pset_DCM_Column", {"Tag": ctag, "ClearHeight": 3600.0}
        )

    # 3. Perimeter CRAHs (4 units along South wall)
    perim_crahs = [
        ("CRAH-01", 600.0, 1800.0, 0.0, 900.0),
        ("CRAH-02", 9000.0, 10200.0, 0.0, 900.0),
        ("CRAH-03", 16800.0, 18000.0, 0.0, 900.0),
        ("CRAH-04", 25200.0, 26400.0, 0.0, 900.0)
    ]
    for tag, xmin, xmax, ymin, ymax in perim_crahs:
        add_box_element(
            tag, "IfcUnitaryEquipment", "USERDEFINED", "CRAH",
            xmin, xmax, ymin, ymax, 0.0, 2000.0,
            "Pset_DCM_CRAH", {"Tag": tag, "Placement": "PERIMETER", "Capacity_kW": 100.0}
        )

    # 4. PDUs (6 units)
    pdus = [
        ("PDU-01", "A", 21000.0, 21000.0 + 762.0, 2400.0, 2400.0 + 813.0, "SOUTH"),
        ("PDU-02", "B", 21600.0, 21600.0 + 762.0, 6600.0 - 813.0, 6600.0, "NORTH"),
        ("PDU-03", "C", 21000.0, 21000.0 + 762.0, 7800.0, 7800.0 + 813.0, "SOUTH"),
        ("PDU-04", "D", 21600.0, 21600.0 + 762.0, 12000.0 - 813.0, 12000.0, "NORTH"),
        ("PDU-05", "E", 21000.0, 21000.0 + 762.0, 13200.0, 13200.0 + 813.0, "SOUTH"),
        ("PDU-06", "F", 21600.0, 21600.0 + 762.0, 17400.0 - 813.0, 17400.0, "NORTH")
    ]
    for tag, row_id, xmin, xmax, ymin, ymax, facing in pdus:
        add_box_element(
            tag, "IfcElectricDistributionBoard", "USERDEFINED", "PDU",
            xmin, xmax, ymin, ymax, 0.0, 1959.0,
            "Pset_DCM_PDU", {"Tag": tag, "ServesRow": row_id, "Rating_kVA": 225.0, "Facing": facing}
        )

    # 5. Cabinet Rows & In-Row CRAHs
    row_configs = [
        ("A", 2400.0, "SOUTH", "4C1 · CU · 3C1 · N1 · 3C1 · CU · CA · 6C1 · SP · CU · 5C1", 11400.0),
        ("B", 5400.0, "NORTH", "4C1 · CU · 5C1 · 2N1 · CU · CA · 7C1 · SP · CU · 5C1", 11400.0),
        ("C", 7800.0, "SOUTH", "3C1 · CU · 6C1 · 2-600 · CU · CA · N1 · 4C1 · CU · SP · C1 · 2-600 · 3C1", 11200.0),
        ("D", 10800.0, "NORTH", "4C1 · CU · 3C1 · 2N1 · 2C1 · CU · CA · 7C1 · SP · CU · 5C1", 11400.0),
        ("E", 13200.0, "SOUTH", "4C1 · CU · 5C1 · N1 · C1 · CU · CA · 6C1 · SP · CU · 5C1", 11400.0),
        ("F", 16200.0, "NORTH", "4C1 · CU · 5C1 · 2-600 · CU · CA · 2N1 · 5C1 · SP · -600 · CU · 4C1", 11400.0),
    ]

    def parse_token(tok):
        tok = tok.strip()
        if tok == "CA":
            return ("CA", 1, 0.0)
        cnt = 1
        for i in range(len(tok)):
            if tok[:i+1].isdigit():
                cnt = int(tok[:i+1])
            else:
                k = tok[i:]
                break
        w = 600.0
        if k in ("N1", "-800"):
            w = 800.0
        return (k, cnt, w)

    for r_name, y_south, facing, seq, ca_east in row_configs:
        y_north = y_south + 1200.0
        cur_x = 1800.0
        cab_num = 1
        cu_num = 1

        tokens = [t.strip() for t in seq.split("·")]
        for tok in tokens:
            kind, cnt, w = parse_token(tok)
            if kind == "CA":
                cur_x = ca_east
                continue
            for _ in range(cnt):
                bx_min = cur_x
                bx_max = cur_x + w
                cur_x += w
                if kind in ("C1", "N1"):
                    ctag = f"RACK-{r_name}{cab_num:02d}"
                    cab_num += 1
                    add_box_element(
                        ctag, "IfcFurniture", "USERDEFINED", "Rack",
                        bx_min, bx_max, y_south, y_north, 0.0, 2000.0,
                        "Pset_DCM_Rack", {"Tag": ctag, "Row": r_name, "RU": 42, "Facing": facing}
                    )
                elif kind == "CU":
                    cutag = f"CRAH-{r_name}{cu_num:02d}"
                    cu_num += 1
                    add_box_element(
                        cutag, "IfcUnitaryEquipment", "USERDEFINED", "CRAH",
                        bx_min, bx_max, y_south, y_north, 0.0, 2000.0,
                        "Pset_DCM_CRAH", {"Tag": cutag, "Placement": f"ROW_{r_name}", "Capacity_kW": 50.0}
                    )

    # 6. Containment Roofs & Doors (height 0 to 2000 mm for doors so they do not overlap roof 2000 to 2055.5)
    containment_aisles = [
        ("CAC-BC", 6600.0, 7800.0),
        ("CAC-DE", 12000.0, 13200.0)
    ]
    for ctag, y_s, y_n in containment_aisles:
        # West section: 1800 to 9600
        add_box_element(
            f"{ctag}-Roof-W", "IfcCovering", "CEILING", "ContainmentRoof",
            1800.0, 9600.0, y_s - 100.0, y_n + 100.0, 2000.0, 2055.5,
            "Pset_DCM_Containment", {"Tag": ctag, "Section": "West"}
        )
        # East section: 11400 to 19200
        add_box_element(
            f"{ctag}-Roof-E", "IfcCovering", "CEILING", "ContainmentRoof",
            11400.0, 19200.0, y_s - 100.0, y_n + 100.0, 2000.0, 2055.5,
            "Pset_DCM_Containment", {"Tag": ctag, "Section": "East"}
        )
        # Doors: 4 doors per aisle, under roof (Z: 0 to 2000 mm)
        door_xs = [1800.0, 9600.0, 11400.0, 19200.0]
        for di, dx_pos in enumerate(door_xs):
            add_box_element(
                f"{ctag}-Door-{di+1}", "IfcDoor", "DOOR", "ContainmentDoor",
                dx_pos - 30.0, dx_pos + 30.0, y_s, y_n, 0.0, 2000.0,
                "Pset_DCM_Containment", {"Tag": f"{ctag}-Door-{di+1}"}
            )

    # 7. Sprinklers
    for xi in range(9):
        sp_x = 1500.0 + xi * 3000.0
        for yi in range(7):
            sp_y = 1500.0 + yi * 3000.0
            # Check structure relocation
            if abs(sp_x - 16500.0) < 1.0 and abs(sp_y - 16500.0) < 1.0:
                sp_x_act, sp_y_act = 15900.0, 16500.0
            elif abs(sp_x - 25500.0) < 1.0 and abs(sp_y - 16500.0) < 1.0:
                sp_x_act, sp_y_act = 25500.0, 16000.0
            else:
                sp_x_act, sp_y_act = sp_x, sp_y
            add_box_element(
                f"SPR-C-{xi}-{yi}", "IfcFireSuppressionTerminal", "SPRINKLER", "Sprinkler",
                sp_x_act - 25.0, sp_x_act + 25.0, sp_y_act - 25.0, sp_y_act + 25.0, 3550.0, 3575.0,
                "Pset_DCM_Sprinkler", {"Type": "Ceiling", "DeflectorZ": 3575.0}
            )

    # In-aisle sprinklers (16 heads total, 8 per aisle)
    for ctag, c_y in [("CAC-BC", 7200.0), ("CAC-DE", 12600.0)]:
        in_xs = [2500.0, 4500.0, 6500.0, 8500.0, 12500.0, 14500.0, 16500.0, 18500.0]
        for idx, ix in enumerate(in_xs):
            add_box_element(
                f"SPR-{ctag}-{idx+1}", "IfcFireSuppressionTerminal", "SPRINKLER", "Sprinkler",
                ix - 25.0, ix + 25.0, c_y - 25.0, c_y + 25.0, 1865.0, 1890.0,
                "Pset_DCM_Sprinkler", {"Type": "InAisle", "DeflectorZ": 1890.0}
            )

    # 8. MEP Routing — Clash-free, abutting connections
    # We assign 3 tiers to avoid any cross-clash at the West corridor:
    # Tier 1 (Low): CHW Trunk & Entries: Z in [2640, 2760] (or separate tiers)
    # Tier 2 (Mid): Cable Tray: Z in [2800, 2927]
    # Tier 3 (High): Busway: Z in [2970, 3117]
    #
    # In each row, headers can run at:
    # CHW Header: Z in [2640, 2808.3] (at Y_chw)
    # CT Header: Z in [2800, 2927] (at Y_tray)
    # BW Header: Z in [2970, 3117] (at Y_bus)
    # Since in each row, Y_tray, Y_chw, Y_bus are separated in Y, they NEVER clash!
    # And at the West corridor (X in [0, 1800]):
    # CHW is at Z in [2640, 2808.3]
    # CT is at Z in [2810, 2937]
    # BW is at Z in [2970, 3117]
    # None of them overlap in Z at the West corridor! Zero clash between services!

    # --- A. Chilled Water ---
    # Z: [2640, 2808.3] (OD 168.3 mm)
    z_chw_min = 2640.0
    z_chw_max = 2808.3
    x_chw_t = 1200.0
    hw_chw = 84.15

    # Entry from X=0 to X=x_chw_t
    add_box_element("CHW-Entry", "IfcPipeSegment", "PIPE", "ChilledWaterPipe",
                    0.0, x_chw_t - hw_chw, 9900.0 - hw_chw, 9900.0 + hw_chw, z_chw_min, z_chw_max,
                    "Pset_DCM_ChilledWater", {"Tag": "CHW-Entry"})
    # Trunk along Y from 600 to 16100
    add_box_element("CHW-Trunk", "IfcPipeSegment", "PIPE", "ChilledWaterPipe",
                    x_chw_t - hw_chw, x_chw_t + hw_chw, 600.0 - hw_chw, 16100.0 + hw_chw, z_chw_min, z_chw_max,
                    "Pset_DCM_ChilledWater", {"Tag": "CHW-Trunk"})

    row_y_chw = {
        "A": 3000.0, "B": 6000.0, "C": 7700.0, "D": 11400.0, "E": 13800.0, "F": 16100.0
    }
    for r_id, y_c in row_y_chw.items():
        # Headers abut trunk at x_chw_t + hw_chw
        add_box_element(f"CHW-Header-{r_id}", "IfcPipeSegment", "PIPE", "ChilledWaterPipe",
                        x_chw_t + hw_chw, 19500.0, y_c - hw_chw, y_c + hw_chw, z_chw_min, z_chw_max,
                        "Pset_DCM_ChilledWater", {"Tag": f"CHW-Header-{r_id}"})

    # Perimeter CHW Header along South Wall for CRAH-01..04
    # Abuts trunk at (x_chw_t - hw_chw, 600) to the west, and (x_chw_t + hw_chw, 600) to the east
    add_box_element("CHW-Header-Perim-W", "IfcPipeSegment", "PIPE", "ChilledWaterPipe",
                    600.0, x_chw_t - hw_chw, 600.0 - hw_chw, 600.0 + hw_chw, z_chw_min, z_chw_max,
                    "Pset_DCM_ChilledWater", {"Tag": "CHW-Header-Perim-W"})
    add_box_element("CHW-Header-Perim-E", "IfcPipeSegment", "PIPE", "ChilledWaterPipe",
                    x_chw_t + hw_chw, 25800.0, 600.0 - hw_chw, 600.0 + hw_chw, z_chw_min, z_chw_max,
                    "Pset_DCM_ChilledWater", {"Tag": "CHW-Header-Perim-E"})

    # --- B. Cable Tray ---
    # Z: [2820, 2947] (Height 127 mm, width 683 mm)
    z_ct_min = 2820.0
    z_ct_max = 2947.0
    x_ct_t = 600.0
    hw_ct = 341.5
    hh_ct = 63.5

    # Entry from X=0 to X=x_ct_t - hw_ct
    add_box_element("CT-Entry", "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray",
                    0.0, x_ct_t - hw_ct, 9900.0 - hw_ct, 9900.0 + hw_ct, z_ct_min, z_ct_max,
                    "Pset_DCM_CableTray", {"Tag": "CT-Entry"})
    # Trunk along Y from 2500 to 15550
    add_box_element("CT-Trunk", "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray",
                    x_ct_t - hw_ct, x_ct_t + hw_ct, 2500.0 - hw_ct, 15550.0 + hw_ct, z_ct_min, z_ct_max,
                    "Pset_DCM_CableTray", {"Tag": "CT-Trunk"})

    row_y_tray = {
        "A": 2500.0, "B": 5500.0, "C": 7150.0, "D": 10900.0, "E": 13300.0, "F": 15550.0
    }
    for r_id, y_t in row_y_tray.items():
        add_box_element(f"CT-Header-{r_id}", "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray",
                        x_ct_t + hw_ct, 19500.0, y_t - hw_ct, y_t + hw_ct, z_ct_min, z_ct_max,
                        "Pset_DCM_CableTray", {"Tag": f"CT-Header-{r_id}"})

    # --- C. Busway ---
    # Z: [2960, 3107] (Height 147 mm, width 128 mm)
    z_bw_min = 2960.0
    z_bw_max = 3107.0
    x_bw_t = 1600.0
    hw_bw = 64.0

    # Entry from X=0 to X=x_bw_t - hw_bw
    add_box_element("BW-Entry", "IfcCableSegment", "BUSBARSEGMENT", "Busway",
                    0.0, x_bw_t - hw_bw, 9900.0 - hw_bw, 9900.0 + hw_bw, z_bw_min, z_bw_max,
                    "Pset_DCM_Busway", {"Tag": "BW-Entry"})
    # Trunk along Y from 3500 to 16350
    add_box_element("BW-Trunk", "IfcCableSegment", "BUSBARSEGMENT", "Busway",
                    x_bw_t - hw_bw, x_bw_t + hw_bw, 3500.0 - hw_bw, 16350.0 + hw_bw, z_bw_min, z_bw_max,
                    "Pset_DCM_Busway", {"Tag": "BW-Trunk"})

    row_y_bus = {
        "A": 3500.0, "B": 6500.0, "C": 7950.0, "D": 11900.0, "E": 14300.0, "F": 16350.0
    }
    for r_id, y_b in row_y_bus.items():
        add_box_element(f"BW-Header-{r_id}", "IfcCableSegment", "BUSBARSEGMENT", "Busway",
                        x_bw_t + hw_bw, 19500.0, y_b - hw_bw, y_b + hw_bw, z_bw_min, z_bw_max,
                        "Pset_DCM_Busway", {"Tag": f"BW-Header-{r_id}"})

    out_dir = os.path.dirname(OUT_PATH)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    model.write(OUT_PATH)
    print(f"Model written successfully to {OUT_PATH}")

if __name__ == "__main__":
    create_model()
