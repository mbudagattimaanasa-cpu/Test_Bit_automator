import re

scene_path = r'c:\Users\mbuda\unity-game\My project\My project\Assets\Scenes\Level_01.unity'
with open(scene_path, 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

# Let's see CORRIDOR_A_TOP GameObject
m = re.search(r'm_Name: CORRIDOR_A_TOP(.*?)(?=--- !u!1 |\Z)', text, re.DOTALL)
if m:
    print('CORRIDOR_A_TOP block:')
    print(m.group(0)[:1000])
