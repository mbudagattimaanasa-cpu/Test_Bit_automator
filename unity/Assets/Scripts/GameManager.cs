using System;
using UnityEngine;

/// <summary>
/// Game state only. Watchdogs observe this class; they never write it.
/// </summary>
public class GameManager : MonoBehaviour
{
    public static GameManager Instance { get; private set; }

    public bool HasKey { get; private set; }
    public bool Button1Pressed { get; private set; }
    public bool ExitUnlocked { get; private set; }
    public bool KeyPresent { get; private set; } = true;
    public bool PlayerReachedExit { get; private set; }

    public Vector2 KeyPosition { get; set; }
    public Vector2 Button1Position { get; set; }
    public Vector2 ExitPosition { get; set; }

    public event Action KeyContacted;
    public event Action ButtonContacted;
    public event Action ExitUnlockChanged;

    bool _previousExitUnlocked;

    void Awake()
    {
        if (Instance != null && Instance != this)
        {
            Destroy(this);
            return;
        }
        Instance = this;
    }

    void Update()
    {
        RecalculateExit();
    }

    public void NotifyKeyContact()
    {
        KeyContacted?.Invoke();
        var bugs = BugManager.Instance;
        if (bugs != null && bugs.keyPickupFails)
            return;
        HasKey = true;
        KeyPresent = false;
    }

    public void NotifyButtonHeld()
    {
        ButtonContacted?.Invoke();
        var bugs = BugManager.Instance;
        if (bugs != null && bugs.buttonActivationFails)
            return;
        Button1Pressed = true;
    }

    public void NotifyPlayerEnteredExit()
    {
        if (ExitUnlocked)
            PlayerReachedExit = true;
    }

    public void RecalculateExit()
    {
        var bugs = BugManager.Instance;
        bool next;
        if (bugs != null && bugs.prematureExitUnlock)
            next = true;
        else
            next = HasKey && Button1Pressed;

        if (next != _previousExitUnlocked)
        {
            ExitUnlocked = next;
            _previousExitUnlocked = next;
            ExitUnlockChanged?.Invoke();
        }
        else
        {
            ExitUnlocked = next;
        }
    }
}
