import json
import math

# Load level_data.json
with open('Gaming-Agent/evidence/level_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Fix types in level_data.json
for e in data['elements']:
    name = e['name'].upper()
    if 'WALL' in name or 'CORRIDOR_' in name or 'EXIT_DOOR' in name:
        if e['type'] != 'trigger':
            e['type'] = 'wall'
    if 'PLAYER' in name:
        e['type'] = 'player'

# Save updated level_data.json
with open('Gaming-Agent/evidence/level_data.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, indent=2)

# Copy to root evidence if directory exists
import os
if os.path.isdir('evidence'):
    import shutil
    shutil.copy('Gaming-Agent/evidence/level_data.json', 'evidence/level_data.json')

walls = [e for e in data['elements'] if e['type'] == 'wall']
print(f"Total walls identified: {len(walls)}")
for w in sorted(walls, key=lambda x: x['name']):
    print(f"  {w['name']:30} pos=({w['x']:6.2f}, {w['y']:6.2f}) size=({w['width']:5.2f}, {w['height']:5.2f})")

# Define playable interior floor rectangles: [xmin, xmax, ymin, ymax]
playable_regions = [
    # Start Room: [-3.5, 3.5] x [-2.0, 2.0]
    (-3.5, 3.5, -2.0, 2.0),
    # Corridor A: [3.5, 11.5] x [-1.0, 1.0]
    (3.5, 11.5, -1.0, 1.0),
    # Hub: [11.5, 17.5] x [-3.0, 3.0]
    (11.5, 17.5, -3.0, 3.0),
    # Corridor B: [13.0, 16.0] x [3.0, 7.0]
    (13.0, 16.0, 3.0, 7.0),
    # Key Room: [11.5, 17.5] x [7.0, 13.0]
    (11.5, 17.5, 7.0, 13.0),
    # Corridor C: [13.0, 16.0] x [-7.0, -3.0]
    (13.0, 16.0, -7.0, -3.0),
    # Button Room: [11.5, 17.5] x [-13.0, -7.0]
    (11.5, 17.5, -13.0, -7.0),
    # Corridor D: [17.5, 25.0] x [-1.0, 1.0]
    (17.5, 25.0, -1.0, 1.0),
    # Exit Room: [25.0, 33.0] x [-4.0, 4.0]
    (25.0, 33.0, -4.0, 4.0),
]

def in_any_region(x, y):
    for xmin, xmax, ymin, ymax in playable_regions:
        if xmin <= x <= xmax and ymin <= y <= ymax:
            return True
    return False

def in_any_wall(x, y):
    for w in walls:
        # Don't treat EXIT_DOOR as solid for full walkable calculation or treat it as solid before unlock
        # Standard walkable space of level includes the rooms and corridors
        if w['name'] == 'EXIT_DOOR':
            continue
        wx = float(w['x'])
        wy = float(w['y'])
        ww = float(w['width']) / 2.0
        wh = float(w['height']) / 2.0
        # Check if point falls inside wall rectangle
        if (wx - ww) <= x <= (wx + ww) and (wy - wh) <= y <= (wy + wh):
            return True
    return False

cell_size = 0.5
walkable_cells = set()

# Quantized grid coordinates
for r in playable_regions:
    xmin, xmax, ymin, ymax = r
    # sample cells
    i_min = int(math.floor(xmin / cell_size))
    i_max = int(math.ceil(xmax / cell_size))
    j_min = int(math.floor(ymin / cell_size))
    j_max = int(math.ceil(ymax / cell_size))
    for i in range(i_min, i_max + 1):
        for j in range(j_min, j_max + 1):
            cx = (i + 0.5) * cell_size
            cy = (j + 0.5) * cell_size
            if in_any_region(cx, cy) and not in_any_wall(cx, cy):
                walkable_cells.add((i, j))

print(f"\n==========================================")
print(f"NEW WALKABLE CELLS COUNT: {len(walkable_cells)}")
print(f"==========================================")
