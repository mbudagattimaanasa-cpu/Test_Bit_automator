import re
import json
import math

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
    rot_m = re.search(r'm_LocalRotation: \{x: (.*?), y: (.*?), z: (.*?), w: (.*?)\}', body)
    scale_m = re.search(r'm_LocalScale: \{x: (.*?), y: (.*?), z: (.*?)\}', body)
    father_m = re.search(r'm_Father: \{fileID: (\d+)\}', body)
    
    if go_m and pos_m:
        goid = go_m.group(1)
        go_to_tf[goid] = tfid
        
        qx = float(rot_m.group(1)) if rot_m else 0.0
        qy = float(rot_m.group(2)) if rot_m else 0.0
        qz = float(rot_m.group(3)) if rot_m else 0.0
        qw = float(rot_m.group(4)) if rot_m else 1.0
        
        # 2D Z rotation angle
        angle_rad = 2.0 * math.atan2(qz, qw)
        
        transforms[tfid] = {
            'goid': goid,
            'pos': (float(pos_m.group(1)), float(pos_m.group(2))),
            'rot_rad': angle_rad,
            'scale': (float(scale_m.group(1)), float(scale_m.group(2))) if scale_m else (1.0, 1.0),
            'father': father_m.group(1) if father_m and father_m.group(1) != '0' else None
        }

# Matrix multiplication for 3x3 2D affine matrix
def mat_mult(A, B):
    # A, B are 3x3 matrices as lists of lists
    res = [[0.0]*3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            res[i][j] = sum(A[i][k] * B[k][j] for k in range(3))
    return res

def make_trs_matrix(px, py, angle_rad, sx, sy):
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    return [
        [sx * c, -sy * s, px],
        [sx * s,  sy * c, py],
        [0.0,     0.0,    1.0]
    ]

def get_world_trs(tfid):
    # Traverse from root to leaf
    chain = []
    curr = tfid
    while curr and curr in transforms:
        chain.append(curr)
        curr = transforms[curr]['father']
    chain.reverse()
    
    M = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    total_rot = 0.0
    for cid in chain:
        tf = transforms[cid]
        px, py = tf['pos']
        rot = tf['rot_rad']
        sx, sy = tf['scale']
        total_rot += rot
        local_M = make_trs_matrix(px, py, rot, sx, sy)
        M = mat_mult(M, local_M)
        
    return M, total_rot

def transform_point(M, x, y):
    wx = M[0][0] * x + M[0][1] * y + M[0][2]
    wy = M[1][0] * x + M[1][1] * y + M[1][2]
    return wx, wy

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
            M, total_rot = get_world_trs(tfid)
            off_x = float(offset_m.group(1)) if offset_m else 0.0
            off_y = float(offset_m.group(2)) if offset_m else 0.0
            sz_x = float(size_m.group(1))
            sz_y = float(size_m.group(2))
            
            # Center in world coordinates
            cx, cy = transform_point(M, off_x, off_y)
            
            # Rotation in degrees (normalized 0 to 360)
            deg = round(math.degrees(total_rot) % 360.0, 1)
            if abs(deg - 360.0) < 0.1: deg = 0.0
            
            # Effective world scale magnitude along axes
            # Matrix column vectors give rotated/scaled axis vectors
            scale_x = math.sqrt(M[0][0]**2 + M[1][0]**2)
            scale_y = math.sqrt(M[0][1]**2 + M[1][1]**2)
            
            w = abs(sz_x * scale_x)
            h = abs(sz_y * scale_y)
            
            # If rotated by ~90 or ~270 degrees, swap width and height for AABB
            if abs(deg - 90.0) < 5.0 or abs(deg - 270.0) < 5.0:
                w, h = h, w
            
            is_trig = trig_m.group(1) == '1' if trig_m else False
            name = gos[goid]['name']
            u_name = name.upper()
            
            if is_trig:
                t = "trigger"
            elif any(k in u_name for k in ["FLOOR", "ROOM", "GROUND", "HUB", "CORR"]):
                t = "floor"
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

# 4. Check for SpriteRenderers without colliders (like PLAYER_01)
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
                M, total_rot = get_world_trs(tfid)
                cx, cy = transform_point(M, 0.0, 0.0)
                scale_x = math.sqrt(M[0][0]**2 + M[1][0]**2)
                scale_y = math.sqrt(M[0][1]**2 + M[1][1]**2)
                
                deg = round(math.degrees(total_rot) % 360.0, 1)
                w = abs(scale_x)
                h = abs(scale_y)
                if abs(deg - 90.0) < 5.0 or abs(deg - 270.0) < 5.0:
                    w, h = h, w
                    
                colliders.append({
                    'name': name,
                    'type': "trigger" if "EXIT" in name.upper() else "wall",
                    'x': round(cx, 4),
                    'y': round(cy, 4),
                    'width': round(w, 4),
                    'height': round(h, 4)
                })
                exported_goids.add(goid)

# Compare with existing level_data.json
old_data = json.load(open(r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\level_data.json'))['elements']
old_dict = {e['name']: e for e in old_data}

print("=== DIFF: ELEMENTS THAT MOVED (OLD VS NEW WITH TRS ROTATION) ===")
moved = 0
for c in colliders:
    o = old_dict.get(c['name'])
    if o:
        dx = c['x'] - o['x']
        dy = c['y'] - o['y']
        dw = c['width'] - o['width']
        dh = c['height'] - o['height']
        if abs(dx) > 0.01 or abs(dy) > 0.01 or abs(dw) > 0.01 or abs(dh) > 0.01:
            print(f"{c['name']:25} | old=({o['x']:6.2f}, {o['y']:6.2f}) -> new=({c['x']:6.2f}, {c['y']:6.2f}) | dx={dx:+6.2f}, dy={dy:+6.2f}")
            moved += 1

print(f"\nTotal elements moved: {moved}")

# Save updated level_data.json
out_path = r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\level_data.json'
with open(out_path, 'w', encoding='utf-8') as f:
    json.dump({'elements': colliders}, f, indent=2)
print(f"Saved {len(colliders)} elements to {out_path}")
