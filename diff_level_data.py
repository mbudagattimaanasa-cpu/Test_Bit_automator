import json

old = json.load(open(r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\level_data_python.json'))['elements']
new = json.load(open(r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\level_data.json'))['elements']

old_dict = {e['name']: e for e in old}
new_dict = {e['name']: e for e in new}

print(f"Total elements in old: {len(old)}, in new: {len(new)}")

diffs = []
for name, n in new_dict.items():
    if name not in old_dict:
        diffs.append(f"ADDED: {name}")
    else:
        o = old_dict[name]
        d_x = n['x'] - o['x']
        d_y = n['y'] - o['y']
        d_w = n['width'] - o['width']
        d_h = n['height'] - o['height']
        if abs(d_x) > 0.001 or abs(d_y) > 0.001 or abs(d_w) > 0.001 or abs(d_h) > 0.001:
            diffs.append(f"{name:25} | old pos: ({o['x']:6.2f}, {o['y']:6.2f}) -> new pos: ({n['x']:6.2f}, {n['y']:6.2f}) | dx={d_x:+6.2f}, dy={d_y:+6.2f}")

print(f"\nTotal differences in coordinates/dimensions: {len(diffs)}")
for d in diffs:
    print(d)
