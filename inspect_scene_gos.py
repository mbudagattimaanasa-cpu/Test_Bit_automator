import re
import json

scene_path = r'c:\Users\mbuda\unity-game\My project\My project\Assets\Scenes\Level_01.unity'
with open(scene_path, 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

gos = {}
for m in re.finditer(r'--- !u!1 &(\d+)\nGameObject:(.*?)(?=---|\Z)', text, re.DOTALL):
    goid = m.group(1)
    body = m.group(2)
    name_m = re.search(r'm_Name: (.*?)\n', body)
    act_m = re.search(r'm_IsActive: (\d+)', body)
    comp_ids = re.findall(r'component: \{fileID: (\d+)\}', body)
    gos[goid] = {
        'name': name_m.group(1) if name_m else f'GO_{goid}',
        'active': act_m.group(1) == '1' if act_m else True,
        'components': comp_ids
    }

for goid, g in sorted(gos.items(), key=lambda x: x[1]['name']):
    print(f"{g['name']} (active={g['active']}, comps={len(g['components'])})")
