import re
import math

with open(r'c:\Users\mbuda\unity-game\My project\My project\Assets\Scenes\Level_01.unity', 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

gos = {}
for m in re.finditer(r'--- !u!1 &(\d+)\nGameObject:(.*?)(?=---|\Z)', text, re.DOTALL):
    gos[m.group(1)] = m.group(2)
    name_m = re.search(r'm_Name: (.*?)\n', m.group(2))
    gos[m.group(1)] = name_m.group(1) if name_m else f"GO_{m.group(1)}"

transforms = {}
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
        name = gos.get(goid, f"GO_{goid}")
        qx = float(rot_m.group(1)) if rot_m else 0.0
        qy = float(rot_m.group(2)) if rot_m else 0.0
        qz = float(rot_m.group(3)) if rot_m else 0.0
        qw = float(rot_m.group(4)) if rot_m else 1.0
        
        angle_rad = 2.0 * math.atan2(qz, qw)
        angle_deg = (math.degrees(angle_rad)) % 360.0
        if abs(angle_deg - 360.0) < 0.001:
            angle_deg = 0.0
        
        transforms[tfid] = {
            'goid': goid,
            'name': name,
            'pos': (float(pos_m.group(1)), float(pos_m.group(2)), float(pos_m.group(3))),
            'rot': (qx, qy, qz, qw),
            'rot_deg': round(angle_deg, 2),
            'scale': (float(scale_m.group(1)), float(scale_m.group(2)), float(scale_m.group(3))) if scale_m else (1.0, 1.0, 1.0),
            'father': father_m.group(1) if father_m and father_m.group(1) != '0' else None
        }

target_rooms = ['BUTTON_ROOM', 'KEY_ROOM', 'START_ROOM', 'HUB', 'EXIT_ROOM', 'CORRIDOR_A', 'CORRIDOR_B', 'CORRIDOR_C', 'CORRIDOR_D']
print("=== TARGET ROOM PARENTS IN LEVEL_01.UNITY ===")
for tfid, tf in transforms.items():
    if tf['name'] in target_rooms:
        print(f"{tf['name']:15} | pos={tf['pos']} | rot={tf['rot']} (Z={tf['rot_deg']} deg) | scale={tf['scale']}")

print("\n=== ALL OBJECTS WITH NON-IDENTITY ROTATION OR NON-1 SCALE ===")
for tfid, tf in transforms.items():
    has_rot = abs(tf['rot_deg']) > 0.01 and abs(tf['rot_deg'] - 360.0) > 0.01
    has_scale = any(abs(s - 1.0) > 0.001 for s in tf['scale'])
    if has_rot or has_scale:
        print(f"{tf['name']:25} | parent_id={tf['father']} | rot_deg={tf['rot_deg']} | scale={tf['scale']}")
