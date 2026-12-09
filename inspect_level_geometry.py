import json

with open('Gaming-Agent/evidence/level_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print(f"Total elements: {len(data['elements'])}")
for e in sorted(data['elements'], key=lambda x: x['name']):
    print(f"{e['name']:30} {e['type']:10} pos=({e['x']:6.2f}, {e['y']:6.2f}) size=({e['width']:5.2f}, {e['height']:5.2f})")
