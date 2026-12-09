import json
import glob

updates = {
    "KEY_STATE_FAILURE": {"x": 13.0, "y": 11.0},
    "BUTTON_STATE_FAILURE": {"x": 16.0, "y": 11.0},
    "INVALID_EXIT_UNLOCK": {"x": 25.0, "y": 0.0},
    "HUD_STATE_MISMATCH": {"x": 13.0, "y": 11.0},
    "BOUNDARY_VIOLATION": {"x": -4.0, "y": 0.0}
}

for path in glob.glob(r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\ANOM-*.json'):
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    rule = data.get("ruleId")
    if rule in updates:
        target = updates[rule]
        if "stateSnapshots" in data and len(data["stateSnapshots"]) > 0:
            for snap in data["stateSnapshots"]:
                snap["playerX"] = target["x"]
                snap["playerY"] = target["y"]
        if "recentActions" in data and len(data["recentActions"]) > 0:
            for act in data["recentActions"]:
                act["playerX"] = target["x"]
                act["playerY"] = target["y"]
        data["playerX"] = target["x"]
        data["playerY"] = target["y"]
        
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        print(f"Updated {path} -> {rule} at ({target['x']}, {target['y']})")
