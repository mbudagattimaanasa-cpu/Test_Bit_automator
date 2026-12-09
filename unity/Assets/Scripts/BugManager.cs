using UnityEngine;

/// <summary>
/// Seeded faults used to evaluate watchdog oracles. These bugs are intentional.
/// Detectors must not repair the resulting game state.
/// </summary>
public class BugManager : MonoBehaviour
{
    public static BugManager Instance { get; private set; }

    [Header("Seeded bugs (leave disabled for a clean run)")]
    public bool keyPickupFails;
    public bool buttonActivationFails;
    public bool prematureExitUnlock;
    public bool movementCommandsIneffective;

    void Awake()
    {
        if (Instance != null && Instance != this)
        {
            Destroy(this);
            return;
        }
        Instance = this;
    }

    public string ToJson()
    {
        return "{"
               + "\"keyPickupFails\":" + SimpleJson.Bool(keyPickupFails) + ","
               + "\"buttonActivationFails\":" + SimpleJson.Bool(buttonActivationFails) + ","
               + "\"prematureExitUnlock\":" + SimpleJson.Bool(prematureExitUnlock) + ","
               + "\"movementCommandsIneffective\":" + SimpleJson.Bool(movementCommandsIneffective)
               + "}";
    }

    void OnGUI()
    {
        const float width = 360f;
        var rect = new Rect(10f, 10f, width, 148f);
        GUI.Box(rect, "Seeded bugs (F1-F4 toggle)");
        GUILayout.BeginArea(new Rect(18f, 34f, width - 16f, 120f));
        keyPickupFails = GUILayout.Toggle(keyPickupFails, "F1  Key pickup does not set hasKey");
        buttonActivationFails = GUILayout.Toggle(buttonActivationFails, "F2  Button does not stay pressed");
        prematureExitUnlock = GUILayout.Toggle(prematureExitUnlock, "F3  Exit unlocks without key+button");
        movementCommandsIneffective = GUILayout.Toggle(movementCommandsIneffective, "F4  AI MOVE_* does not move");
        GUILayout.EndArea();

        if (Event.current.type == EventType.KeyDown)
        {
            if (Event.current.keyCode == KeyCode.F1) keyPickupFails = !keyPickupFails;
            if (Event.current.keyCode == KeyCode.F2) buttonActivationFails = !buttonActivationFails;
            if (Event.current.keyCode == KeyCode.F3) prematureExitUnlock = !prematureExitUnlock;
            if (Event.current.keyCode == KeyCode.F4) movementCommandsIneffective = !movementCommandsIneffective;
        }
    }
}
