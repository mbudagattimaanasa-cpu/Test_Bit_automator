import json
import matplotlib.pyplot as plt
import matplotlib.patches as patches

with open(r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\level_data.json', 'r') as f:
    data = json.load(f)

elements = data['elements']

min_x = min(e['x'] - e['width']/2 for e in elements)
max_x = max(e['x'] + e['width']/2 for e in elements)
min_y = min(e['y'] - e['height']/2 for e in elements)
max_y = max(e['y'] + e['height']/2 for e in elements)

print(f"Overall bounds: X [{min_x}, {max_x}], Y [{min_y}, {max_y}]")

by_type = {}
outliers = []

for e in elements:
    t = e['type']
    if t not in by_type:
        by_type[t] = {'min_x': float('inf'), 'max_x': float('-inf'), 'min_y': float('inf'), 'max_y': float('-inf'), 'count': 0}
    hw = e['width'] / 2
    hh = e['height'] / 2
    by_type[t]['min_x'] = min(by_type[t]['min_x'], e['x'] - hw)
    by_type[t]['max_x'] = max(by_type[t]['max_x'], e['x'] + hw)
    by_type[t]['min_y'] = min(by_type[t]['min_y'], e['y'] - hh)
    by_type[t]['max_y'] = max(by_type[t]['max_y'], e['y'] + hh)
    by_type[t]['count'] += 1

    if e['width'] > 8 or e['height'] > 8 or e['width'] < 0.05 or e['height'] < 0.05:
        outliers.append(e)

print("\n--- MIN/MAX BY TYPE ---")
for t, stats in by_type.items():
    print(f"Type '{t}' (count {stats['count']}): X [{stats['min_x']:.2f}, {stats['max_x']:.2f}], Y [{stats['min_y']:.2f}, {stats['max_y']:.2f}]")

print("\n--- OUTLIERS (>8 or <0.05) ---")
for o in outliers:
    print(f"Name: {o['name']}, type: {o['type']}, x: {o['x']}, y: {o['y']}, w: {o['width']}, h: {o['height']}")

# Plotting
fig, ax = plt.subplots(figsize=(12, 8))
ax.set_facecolor('#314d79')
fig.patch.set_facecolor('#202020')

for e in elements:
    x = e['x'] - e['width']/2
    y = e['y'] - e['height']/2
    w = e['width']
    h = e['height']
    rect = patches.Rectangle((x, y), w, h, linewidth=1, edgecolor='white', facecolor='none')
    ax.add_patch(rect)
    ax.text(e['x'], e['y'], e['name'], color='yellow', fontsize=6, ha='center', va='center')

ax.set_xlim(min_x - 1, max_x + 1)
ax.set_ylim(min_y - 1, max_y + 1)
# Note: Unity is Y-up, and matplotlib ax.plot with standard limits is also Y-up (increasing y goes upwards on screen).
ax.set_aspect('equal')
plt.title("debug_raw_plot.png - Raw Level Data Outlines", color='white')
plt.savefig(r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\debug_raw_plot.png', dpi=150, bbox_inches='tight')
print("\nSaved plot to evidence/debug_raw_plot.png")
