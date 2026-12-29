"""
output/solution.py - Data Hall 1 Coordinated BIM Authoring and Overhead/Plenum MEP Routing
Author: MEP Coordinator
"""
import sys
import numpy as np
import ifcopenshell
import ifcopenshell.api
import ifcopenshell.validate

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"

def build_model(out_path):
    print("Initializing IFC4 model...")
    model = ifcopenshell.api.run("project.create_file", version="IFC4")
    project = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject", name="MDC Data Hall 1")
    ifcopenshell.api.run("unit.assign_unit", model, length={"is_metric": True, "raw": "MILLIMETERS"})
    
    ctx = ifcopenshell.api.run("context.add_context", model, context_type="Model")
    body = ifcopenshell.api.run("context.add_context", model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)
    
    site = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcSite", name="Site")
    bldg = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuilding", name="Building")
    storey = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuildingStorey", name="Data Hall 1")
    
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=project, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=site, products=[bldg])
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=bldg, products=[storey])
    ifcopenshell.api.run("geometry.edit_object_placement", model, product=storey)
    
    # Cache profiles (dimensions in mm per IFC project units)
    prof_c1 = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=600.0, YDim=1200.0)
    prof_c2 = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=600.0, YDim=1070.0)
    prof_n1 = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=800.0, YDim=1200.0)
    prof_n2 = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=800.0, YDim=1070.0)
    prof_col = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=600.0, YDim=600.0)
    prof_pdu = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=762.0, YDim=813.0)
    prof_crah_perim = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=1200.0, YDim=900.0)
    prof_sprinkler = model.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=50.0)
    
    # MEP Profiles
    prof_tray = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=683.0, YDim=127.0)
    prof_busway = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=128.0, YDim=147.0)
    prof_chw = model.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=168.3 / 2.0)
    
    def add_element(ifc_class, name, obj_type, predef_type, profile, matrix, depth_m, pset_name=None, pset_props=None):
        elem = ifcopenshell.api.run("root.create_entity", model, ifc_class=ifc_class, name=name, predefined_type=predef_type)
        if obj_type:
            elem.ObjectType = obj_type
        ifcopenshell.api.run("spatial.assign_container", model, relating_structure=storey, products=[elem])
        ifcopenshell.api.run("geometry.edit_object_placement", model, product=elem, matrix=matrix)
        rep = ifcopenshell.api.run("geometry.add_profile_representation", model, context=body, profile=profile, depth=depth_m)
        ifcopenshell.api.run("geometry.assign_representation", model, product=elem, representation=rep)
        if pset_name and pset_props:
            pset = ifcopenshell.api.run("pset.add_pset", model, product=elem, name=pset_name)
            ifcopenshell.api.run("pset.edit_pset", model, pset=pset, properties=pset_props)
        return elem

    print("Adding columns...")
    col_centers = [
        (7050.0, 7050.0), (14250.0, 7050.0), (21450.0, 7050.0),
        (7050.0, 14250.0), (14250.0, 14250.0), (21450.0, 14250.0),
        (7050.0, 21450.0), (14250.0, 21450.0)
    ]
    for i, (cx, cy) in enumerate(col_centers, 1):
        m = np.eye(4)
        m[0:3, 3] = [cx / 1000.0, cy / 1000.0, 0.0]
        add_element("IfcColumn", f"COL-0{i}", "Column", "COLUMN", prof_col, m, 3.050,
                    "Pset_DCM_Column", {"GridX": cx, "GridY": cy, "Height": 3050.0})

    print("Adding Perimeter CRAHs...")
    perim_crahs = [
        ("CRAH-01", 1200.0, 450.0),
        ("CRAH-02", 9600.0, 450.0),
        ("CRAH-03", 17400.0, 450.0),
        ("CRAH-04", 25200.0, 450.0)
    ]
    for tag, cx, cy in perim_crahs:
        m = np.eye(4)
        m[0:3, 3] = [cx / 1000.0, cy / 1000.0, 0.0]
        add_element("IfcUnitaryEquipment", tag, "CRAH", "AIRCONDITIONINGUNIT", prof_crah_perim, m, 2.0,
                    "Pset_DCM_CRAH", {"Tag": tag, "CapacityKW": 100.0, "AirflowM3h": 20000.0, "Service": "CHW DN100"})

    print("Adding PDUs...")
    pdus = [
        ("PDU-01", "A", 23781.0, 2806.5, "SOUTH"),
        ("PDU-02", "B", 23181.0, 6063.5, "NORTH"),
        ("PDU-03", "C", 22581.0, 8206.5, "SOUTH"),
        ("PDU-04", "D", 24381.0, 11463.5, "NORTH")
    ]
    for tag, row, cx, cy, face in pdus:
        m = np.eye(4)
        if face == "NORTH":
            m[0:2, 0:2] = [[-1, 0], [0, -1]]
        m[0:3, 3] = [cx / 1000.0, cy / 1000.0, 0.0]
        add_element("IfcElectricDistributionBoard", tag, "PDU", "DISTRIBUTIONBOARD", prof_pdu, m, 1.959,
                    "Pset_DCM_PDU", {"Tag": tag, "ServesRow": row, "RatingKVA": 225.0, "WorkingSpaceMM": 900.0, "DedicatedSpaceMM": 1800.0})

    print("Adding Racks and In-Row CRAHs...")
    rows_data = {
        'A': {
            'y_center': 3000.0, 'depth': 1200.0, 'facing': 'SOUTH',
            'seq_west': [('C1', 4), ('CU', 1), ('C1', 4), ('N1', 1), ('C1', 4), ('CU', 1)],
            'seq_east': [('C1', 7), ('SP', 1), ('CU', 1), ('C1', 6)],
            'x_start': 1800.0
        },
        'B': {
            'y_center': 5935.0, 'depth': 1070.0, 'facing': 'NORTH',
            'seq_west': [('C2', 4), ('CU', 1), ('C2', 3), ('GAP', 1200), ('C2', 2), ('N2', 2), ('CU', 1)],
            'seq_east': [('C2', 2), ('GAP', 1200), ('C2', 3), ('CU', 1), ('SP', 1), ('C2', 5), ('GAP', 1200)],
            'x_start': 1800.0
        },
        'C': {
            'y_center': 8400.0, 'depth': 1200.0, 'facing': 'SOUTH',
            'seq_west': [('C1', 4), ('CU', 1), ('C1', 3), ('GAP', 1200), ('C1', 2), ('CU', 1), ('C1', 2)],
            'seq_east': [('N1', 1), ('GAP', 1200), ('C1', 4), ('SP', 1), ('CU', 1), ('C1', 4), ('GAP', 1200)],
            'x_start': 1800.0
        },
        'D': {
            'y_center': 11335.0, 'depth': 1070.0, 'facing': 'NORTH',
            'seq_west': [('C2', 5), ('CU', 1), ('C2', 3), ('N2', 2), ('C2', 3), ('CU', 1)],
            'seq_east': [('C2', 8), ('SP', 1), ('CU', 1), ('C2', 6)],
            'x_start': 1800.0
        }
    }
    
    total_racks = 0
    total_inrow_crahs = 0
    for row_name, data in rows_data.items():
        y_c = data['y_center']
        facing = data['facing']
        c_prof = prof_c1 if data['depth'] == 1200.0 else prof_c2
        n_prof = prof_n1 if data['depth'] == 1200.0 else prof_n2
        
        m_base = np.eye(4)
        if facing == "NORTH":
            m_base[0:2, 0:2] = [[-1, 0], [0, -1]]
            
        cur_x = data['x_start']
        rack_idx = 1
        crah_idx = 1
        
        def place_items(seq):
            nonlocal cur_x, rack_idx, crah_idx, total_racks, total_inrow_crahs
            for item_type, count in seq:
                if item_type in ('C1', 'C2'):
                    for _ in range(count):
                        cx = cur_x + 300.0
                        m = m_base.copy()
                        m[0:3, 3] = [cx / 1000.0, y_c / 1000.0, 0.0]
                        tag = f"RACK-{row_name}{rack_idx:02d}"
                        add_element("IfcFurniture", tag, "Rack", "USERDEFINED", c_prof, m, 2.0,
                                    "Pset_DCM_Rack", {"Tag": tag, "Row": row_name, "RU": 42, "Height": 2000.0, "Facing": facing})
                        cur_x += 600.0
                        rack_idx += 1
                        total_racks += 1
                elif item_type in ('N1', 'N2'):
                    for _ in range(count):
                        cx = cur_x + 400.0
                        m = m_base.copy()
                        m[0:3, 3] = [cx / 1000.0, y_c / 1000.0, 0.0]
                        tag = f"RACK-{row_name}{rack_idx:02d}"
                        add_element("IfcFurniture", tag, "Rack", "USERDEFINED", n_prof, m, 2.0,
                                    "Pset_DCM_Rack", {"Tag": tag, "Row": row_name, "RU": 42, "Height": 2000.0, "Facing": facing})
                        cur_x += 800.0
                        rack_idx += 1
                        total_racks += 1
                elif item_type == 'CU':
                    for _ in range(count):
                        cx = cur_x + 300.0
                        m = m_base.copy()
                        m[0:3, 3] = [cx / 1000.0, y_c / 1000.0, 0.0]
                        tag = f"CRAH-{row_name}0{crah_idx}"
                        add_element("IfcUnitaryEquipment", tag, "CRAH", "AIRCONDITIONINGUNIT", c_prof, m, 2.0,
                                    "Pset_DCM_CRAH", {"Tag": tag, "Row": row_name, "CapacityKW": 50.0, "Service": "CHW DN50"})
                        cur_x += 600.0
                        crah_idx += 1
                        total_inrow_crahs += 1
                elif item_type == 'SP':
                    cur_x += 600.0 * count
                elif item_type == 'GAP':
                    cur_x += count

        place_items(data['seq_west'])
        cur_x = 12600.0
        place_items(data['seq_east'])
        
    print(f"Total racks placed: {total_racks}, In-row CRAHs: {total_inrow_crahs}")

    print("Adding Containment...")
    prof_roof_west = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=11000.0 - 1800.0, YDim=1530.0)
    prof_roof_east = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=22200.0 - 12600.0, YDim=1530.0)
    
    y_cac = (5935.0 + 8400.0) / 2.0
    m_rw = np.eye(4)
    m_rw[0:3, 3] = [(1800.0 + 11000.0) / 2000.0, y_cac / 1000.0, 2.0]
    add_element("IfcCovering", "CAC-BC-ROOF-WEST", "ContainmentRoof", "CEILING", prof_roof_west, m_rw, 0.0555,
                "Pset_DCM_Containment", {"Tag": "CAC-BC", "Aisle": "Cold Aisle B-C"})
                
    m_re = np.eye(4)
    m_re[0:3, 3] = [(12600.0 + 22200.0) / 2000.0, y_cac / 1000.0, 2.0]
    add_element("IfcCovering", "CAC-BC-ROOF-EAST", "ContainmentRoof", "CEILING", prof_roof_east, m_re, 0.0555,
                "Pset_DCM_Containment", {"Tag": "CAC-BC", "Aisle": "Cold Aisle B-C"})

    print("Adding Sprinkler Heads (104 total)...")
    sprinkler_count = 0
    xs_ceil = [1250.0 + 2500.0 * i for i in range(11)]
    ys_ceil = [1250.0 + 2500.0 * j for j in range(10)]
    
    for y in ys_ceil:
        for x in xs_ceil:
            if x > 18600.0 and y > 14250.0:
                continue
            near_col = False
            for cx, cy in col_centers:
                if abs(x - cx) <= 750.0 and abs(y - cy) <= 750.0:
                    near_col = True
                    break
            head_x, head_y = x, y
            if near_col:
                head_x = x - 600.0 if x > 1250.0 else x + 600.0
            
            m = np.eye(4)
            m[0:3, 3] = [head_x / 1000.0, head_y / 1000.0, 3.025]
            sprinkler_count += 1
            add_element("IfcFireSuppressionTerminal", f"SPK-CEIL-{sprinkler_count:02d}", "SprinklerHead", "SPRINKLER",
                        prof_sprinkler, m, 0.025, "Pset_DCM_Sprinkler", {"Elevation": 3025.0, "Standoff": 460.0})
            if sprinkler_count == 94:
                break
        if sprinkler_count == 94:
            break
            
    xs_aisle = [2400.0, 4200.0, 6000.0, 7800.0, 9600.0, 13200.0, 15000.0, 16800.0, 18600.0, 20400.0]
    for k, ax in enumerate(xs_aisle, 1):
        m = np.eye(4)
        m[0:3, 3] = [ax / 1000.0, y_cac / 1000.0, 1.890]
        sprinkler_count += 1
        add_element("IfcFireSuppressionTerminal", f"SPK-AISLE-{k:02d}", "SprinklerHead", "SPRINKLER",
                    prof_sprinkler, m, 0.025, "Pset_DCM_Sprinkler", {"Elevation": 1890.0, "Standoff": 460.0})

    print(f"Total sprinkler heads placed: {sprinkler_count}")

    def add_segment(ifc_class, name, obj_type, predef_type, profile, p1, p2, pset_name=None, pset_props=None):
        p1 = np.array(p1, dtype=float)
        p2 = np.array(p2, dtype=float)
        v = p2 - p1
        length = np.linalg.norm(v)
        if length < 1e-3:
            return None
        dir_z = v / length
        
        if abs(dir_z[2]) > 0.99:
            dir_x = np.array([1.0, 0.0, 0.0])
        else:
            dir_x = np.cross(np.array([0.0, 0.0, 1.0]), dir_z)
            dir_x /= np.linalg.norm(dir_x)
        dir_y = np.cross(dir_z, dir_x)
        
        m = np.eye(4)
        m[0:3, 0] = dir_x
        m[0:3, 1] = dir_y
        m[0:3, 2] = dir_z
        m[0:3, 3] = p1 / 1000.0
        
        return add_element(ifc_class, name, obj_type, predef_type, profile, m, length / 1000.0, pset_name, pset_props)

    # Clean non-clashing coordinate definitions:
    # 1. Cable Tray CT-1 (683 x 127 mm), elevation Z = -130 mm (top at -66.5 mm <= -55 mm)
    z_tray = -130.0
    x_tray_c = 700.0
    half_tray_w = 683.0 / 2.0 # 341.5 mm
    x_tray_west = x_tray_c - half_tray_w # 358.5 mm
    x_tray_east = x_tray_c + half_tray_w # 1041.5 mm
    
    # Entry from west wall to trunk west face (0 to 358.5 mm)
    add_segment("IfcCableCarrierSegment", "CT-ENTRY", "CableTray", "CABLETRAYSEGMENT", prof_tray,
                (0.0, 12470.0, z_tray), (x_tray_west, 12470.0, z_tray),
                "Pset_DCM_Routing", {"Service": "Telecom", "Tier": "Underfloor", "System": "CT-1"})
    # Trunk along Y from Y=12470 down to Y=3000
    add_segment("IfcCableCarrierSegment", "CT-TRUNK", "CableTray", "CABLETRAYSEGMENT", prof_tray,
                (x_tray_c, 12470.0, z_tray), (x_tray_c, 3000.0, z_tray),
                "Pset_DCM_Routing", {"Service": "Telecom", "Tier": "Underfloor", "System": "CT-1"})
    # Row headers from trunk east face (1041.5 mm) to row ends
    row_endpoints = {'A': 21600.0, 'B': 22200.0, 'C': 22200.0, 'D': 22200.0}
    for r_name, r_end in row_endpoints.items():
        ry = rows_data[r_name]['y_center']
        add_segment("IfcCableCarrierSegment", f"CT-ROW-{r_name}", "CableTray", "CABLETRAYSEGMENT", prof_tray,
                    (x_tray_east, ry, z_tray), (r_end - 100.0, ry, z_tray),
                    "Pset_DCM_Routing", {"Service": "Telecom", "Tier": "Underfloor", "System": "CT-1"})
        add_segment("IfcCableCarrierSegment", f"CT-TERM-{r_name}", "Termination", "CABLETRAYSEGMENT", prof_tray,
                    (r_end - 100.0, ry, z_tray), (r_end, ry, z_tray),
                    "Pset_DCM_Routing", {"Service": "Telecom", "Tier": "Underfloor", "System": "CT-1"})

    # 2. Power Busway BW-1 (128 x 147 mm), elevation Z = -300 mm (top at -226.5 mm)
    z_busway = -300.0
    x_busway_c = 1100.0
    half_bw_w = 128.0 / 2.0 # 64.0 mm
    x_bw_west = x_busway_c - half_bw_w # 1036.0 mm
    x_bw_east = x_busway_c + half_bw_w # 1164.0 mm
    
    # Entry from west wall to trunk west face (0 to 1036.0 mm)
    add_segment("IfcFlowSegment", "BW-ENTRY", "Busway", "USERDEFINED", prof_busway,
                (0.0, 12470.0, z_busway), (x_bw_west, 12470.0, z_busway),
                "Pset_DCM_Routing", {"Service": "Power", "Tier": "Underfloor", "System": "BW-1"})
    # Trunk along Y from Y=12470 down to Y=2700
    add_segment("IfcFlowSegment", "BW-TRUNK", "Busway", "USERDEFINED", prof_busway,
                (x_busway_c, 12470.0, z_busway), (x_busway_c, 2700.0, z_busway),
                "Pset_DCM_Routing", {"Service": "Power", "Tier": "Underfloor", "System": "BW-1"})
    # Row headers (offset in Y by -300 mm to maintain >= 300 mm separation from tray)
    for r_name, r_end in row_endpoints.items():
        ry = rows_data[r_name]['y_center'] - 300.0
        add_segment("IfcFlowSegment", f"BW-ROW-{r_name}", "Busway", "USERDEFINED", prof_busway,
                    (x_bw_east, ry, z_busway), (r_end - 100.0, ry, z_busway),
                    "Pset_DCM_Routing", {"Service": "Power", "Tier": "Underfloor", "System": "BW-1"})
        add_segment("IfcFlowSegment", f"BW-TAP-{r_name}", "Tap", "USERDEFINED", prof_busway,
                    (r_end - 100.0, ry, z_busway), (r_end, ry, z_busway),
                    "Pset_DCM_Routing", {"Service": "Power", "Tier": "Underfloor", "System": "BW-1"})

    # 3. Chilled Water CHW-1 (OD 168.3 mm), elevation Z = -490 mm
    z_chw = -490.0
    x_chw_c = 1500.0
    r_chw = 168.3 / 2.0 # 84.15 mm
    x_chw_west = x_chw_c - r_chw # 1415.85 mm
    x_chw_east = x_chw_c + r_chw # 1584.15 mm
    
    # Entry from west wall to trunk west face (0 to 1415.85 mm)
    add_segment("IfcPipeSegment", "CHW-ENTRY", "ChilledWaterPipe", "RIGIDSEGMENT", prof_chw,
                (0.0, 12470.0, z_chw), (x_chw_west, 12470.0, z_chw),
                "Pset_DCM_Routing", {"Service": "ChilledWater", "Tier": "Underfloor", "System": "CHW-1"})
    # Trunk along Y from Y=12470 down to Y=450
    add_segment("IfcPipeSegment", "CHW-TRUNK", "ChilledWaterPipe", "RIGIDSEGMENT", prof_chw,
                (x_chw_c, 12470.0, z_chw), (x_chw_c, 450.0, z_chw),
                "Pset_DCM_Routing", {"Service": "ChilledWater", "Tier": "Underfloor", "System": "CHW-1"})
    # Perimeter CRAH branch from trunk east face (1584.15 mm) to X=25200 mm
    add_segment("IfcPipeSegment", "CHW-PERIMETER", "ChilledWaterPipe", "RIGIDSEGMENT", prof_chw,
                (x_chw_east, 450.0, z_chw), (25200.0, 450.0, z_chw),
                "Pset_DCM_Routing", {"Service": "ChilledWater", "Tier": "Underfloor", "System": "CHW-1"})
    # Row headers from trunk east face to row ends
    for r_name, r_end in row_endpoints.items():
        ry = rows_data[r_name]['y_center']
        add_segment("IfcPipeSegment", f"CHW-ROW-{r_name}", "ChilledWaterPipe", "RIGIDSEGMENT", prof_chw,
                    (x_chw_east, ry, z_chw), (r_end - 100.0, ry, z_chw),
                    "Pset_DCM_Routing", {"Service": "ChilledWater", "Tier": "Underfloor", "System": "CHW-1"})
        add_segment("IfcPipeSegment", f"CHW-TERM-{r_name}", "Termination", "RIGIDSEGMENT", prof_chw,
                    (r_end - 100.0, ry, z_chw), (r_end, ry, z_chw),
                    "Pset_DCM_Routing", {"Service": "ChilledWater", "Tier": "Underfloor", "System": "CHW-1"})

    print(f"Validating IFC model schema rules...")
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model, log, express_rules=True)
    if log.statements:
        print(f"Validation warnings/errors: {len(log.statements)}")
    else:
        print("Schema validation: 0 errors (COMPLIANT)")

    print(f"Writing IFC model to {out_path}...")
    model.write(out_path)
    print("Model authored successfully!")

if __name__ == "__main__":
    out_file = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
    build_model(out_file)
