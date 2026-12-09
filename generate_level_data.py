import re
import json
import os

with open(r'c:\Users\mbuda\unity-game\My project\My project\Assets\Scenes\Level_01.unity', 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

# 1. Parse GameObjects
gos = {}
for m in re.finditer(r'--- !u!1 &(\d+)\nGameObject:(.*?)(?=---|\Z)', text, re.DOTALL):
    goid = m.group(1)
    body = m.group(2)
    name_m = re.search(r'm_Name: (.*?)\n', body)
    act_m = re.search(r'm_IsActive: (\d+)', body)
    gos[goid] = {
        'name': name_m.group(1) if name_m else f'GO_{goid}',
        'active': act_m.group(1) == '1' if act_m else True
    }

# 2. Parse Transforms
transforms = {}
go_to_tf = {}
for m in re.finditer(r'--- !u!4 &(\d+)\nTransform:(.*?)(?=---|\Z)', text, re.DOTALL):
    tfid = m.group(1)
    body = m.group(2)
    go_m = re.search(r'm_GameObject: \{fileID: (\d+)\}', body)
    pos_m = re.search(r'm_LocalPosition: \{x: (.*?), y: (.*?), z: (.*?)\}', body)
    scale_m = re.search(r'm_LocalScale: \{x: (.*?), y: (.*?), z: (.*?)\}', body)
    father_m = re.search(r'm_Father: \{fileID: (\d+)\}', body)
    
    if go_m and pos_m:
        goid = go_m.group(1)
        go_to_tf[goid] = tfid
        transforms[tfid] = {
            'goid': goid,
            'pos': (float(pos_m.group(1)), float(pos_m.group(2)), float(pos_m.group(3))),
            'scale': (float(scale_m.group(1)), float(scale_m.group(2)), float(scale_m.group(3))) if scale_m else (1.0, 1.0, 1.0),
            'father': father_m.group(1) if father_m and father_m.group(1) != '0' else None
        }

def get_world_transform(tfid):
    tf = transforms[tfid]
    px, py, pz = tf['pos']
    sx, sy, sz = tf['scale']
    curr_father = tf['father']
    while curr_father and curr_father in transforms:
        f_tf = transforms[curr_father]
        f_px, f_py, f_pz = f_tf['pos']
        f_sx, f_sy, f_sz = f_tf['scale']
        px = f_px + px * f_sx
        py = f_py + py * f_sy
        pz = f_pz + pz * f_sz
        sx = sx * f_sx
        sy = sy * f_sy
        sz = sz * f_sz
        curr_father = f_tf['father']
    return (px, py, pz), (sx, sy, sz)

colliders = []
exported_goids = set()

# 3. Parse BoxCollider2D
for m in re.finditer(r'--- !u!61 &(\d+)\nBoxCollider2D:(.*?)(?=---|\Z)', text, re.DOTALL):
    colid = m.group(1)
    body = m.group(2)
    go_m = re.search(r'm_GameObject: \{fileID: (\d+)\}', body)
    trig_m = re.search(r'm_IsTrigger: (\d+)', body)
    size_m = re.search(r'm_Size: \{x: (.*?), y: (.*?)\}', body)
    offset_m = re.search(r'm_Offset: \{x: (.*?), y: (.*?)\}', body)
    enabled_m = re.search(r'm_Enabled: (\d+)', body)
    
    if go_m and size_m:
        goid = go_m.group(1)
        if not gos[goid]['active'] or (enabled_m and enabled_m.group(1) == '0'):
            continue
            
        tfid = go_to_tf.get(goid)
        if tfid and tfid in transforms:
            (w_px, w_py, _), (w_sx, w_sy, _) = get_world_transform(tfid)
            off_x = float(offset_m.group(1)) if offset_m else 0.0
            off_y = float(offset_m.group(2)) if offset_m else 0.0
            sz_x = float(size_m.group(1))
            sz_y = float(size_m.group(2))
            
            cx = w_px + off_x * w_sx
            cy = w_py + off_y * w_sy
            w = abs(sz_x * w_sx)
            h = abs(sz_y * w_sy)
            
            is_trig = trig_m.group(1) == '1' if trig_m else False
            name = gos[goid]['name']
            u_name = name.upper()
            
            if is_trig:
                t = "trigger"
            else:
                t = "wall"
                
            colliders.append({
                'name': name,
                'type': t,
                'x': round(cx, 4),
                'y': round(cy, 4),
                'width': round(w, 4),
                'height': round(h, 4)
            })
            exported_goids.add(goid)

# 4. Check for SpriteRenderers without colliders (like PLAYER_01, KEY_01, etc.)
special_names = ["KEY_01", "B1", "B2", "EXIT_01", "EXIT_DOOR", "PLAYER_01", "PLAYER"]

for m in re.finditer(r'--- !u!212 &(\d+)\nSpriteRenderer:(.*?)(?=---|\Z)', text, re.DOTALL):
    srid = m.group(1)
    body = m.group(2)
    go_m = re.search(r'm_GameObject: \{fileID: (\d+)\}', body)
    enabled_m = re.search(r'm_Enabled: (\d+)', body)
    
    if go_m:
        goid = go_m.group(1)
        if not gos[goid]['active'] or (enabled_m and enabled_m.group(1) == '0'):
            continue
        if goid in exported_goids:
            continue
            
        name = gos[goid]['name']
        if any(sn in name.upper() for sn in special_names):
            tfid = go_to_tf.get(goid)
            if tfid:
                (w_px, w_py, _), (w_sx, w_sy, _) = get_world_transform(tfid)
                u = name.upper()
                elem_t = "wall"
                if "PLAYER" in u:
                    elem_t = "player"
                elif "EXIT" in u or "KEY" in u or "B1" in u or "B2" in u:
                    elem_t = "trigger"
                colliders.append({
                    'name': name,
                    'type': elem_t,
                    'x': round(w_px, 4),
                    'y': round(w_py, 4),
                    'width': round(abs(w_sx), 4),
                    'height': round(abs(w_sy), 4)
                })
                exported_goids.add(goid)

out_path = r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\level_data.json'
with open(out_path, 'w', encoding='utf-8') as f:
    json.dump({'elements': colliders}, f, indent=2)

print(f"Successfully generated {len(colliders)} world elements into {out_path}")
min_x = min(e['x'] - e['width']/2 for e in colliders)
max_x = max(e['x'] + e['width']/2 for e in colliders)
min_y = min(e['y'] - e['height']/2 for e in colliders)
max_y = max(e['y'] + e['height']/2 for e in colliders)
print(f"New bounds: X [{min_x}, {max_x}], Y [{min_y}, {max_y}] -> width={max_x-min_x}, height={max_y-min_y}, ratio={(max_x-min_x)/(max_y-min_y):.3f}")
