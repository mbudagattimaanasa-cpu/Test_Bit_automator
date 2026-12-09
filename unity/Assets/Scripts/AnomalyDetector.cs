using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

/// <summary>
/// Observational watchdog oracles. Never mutates gameplay state.
/// Confirmed invariant breaks are separated from timeout suspicions.
/// </summary>
public class AnomalyDetector : MonoBehaviour
{
    public float movementStuckSeconds = 1.2f;
    public float movementEpsilon = 0.12f;
    public float keyTransitionSeconds = 0.4f;
    public float buttonTransitionSeconds = 0.8f;
    public float duplicateSuppressSeconds = 12f;
    public float wallCheckDistance = 0.7f;

    readonly Dictionary<string, float> _lastEmit = new Dictionary<string, float>();
    Vector2 _moveAnchor;
    string _moveCommand = "STOP";
    float _moveAnchorTime;
    bool _waitingKey;
    float _keyWaitStart;
    bool _waitingButton;
    float _buttonWaitStart;
    string _hudLine = "Watchdog idle";
    int _serial;

    void OnEnable()
    {
        BindGameEvents();
    }

    void Start()
    {
        BindGameEvents();
    }

    void BindGameEvents()
    {
        var game = GameManager.Instance;
        if (game == null)
            return;
        game.KeyContacted -= OnKeyContacted;
        game.ButtonContacted -= OnButtonContacted;
        game.ExitUnlockChanged -= OnExitUnlockChanged;
        game.KeyContacted += OnKeyContacted;
        game.ButtonContacted += OnButtonContacted;
        game.ExitUnlockChanged += OnExitUnlockChanged;
    }

    void OnDisable()
    {
        var game = GameManager.Instance;
        if (game == null)
            return;
        game.KeyContacted -= OnKeyContacted;
        game.ButtonContacted -= OnButtonContacted;
        game.ExitUnlockChanged -= OnExitUnlockChanged;
    }

    void Update()
    {
        CheckMovementInvariant();
        CheckKeyTimeout();
        CheckButtonTimeout();
        CheckStateConsistency();
    }

    void OnKeyContacted()
    {
        _waitingKey = true;
        _keyWaitStart = Time.time;
    }

    void OnButtonContacted()
    {
        _waitingButton = true;
        _buttonWaitStart = Time.time;
    }

    void OnExitUnlockChanged()
    {
        var game = GameManager.Instance;
        if (game == null || !game.ExitUnlocked)
            return;
        if (game.HasKey && game.Button1Pressed)
            return;
        Emit(
            "EXIT_UNLOCK_INVARIANT",
            "Exit unlocked before required conditions",
            "confirmed",
            "high",
            "{\"hasKey\":true,\"button1Pressed\":true,\"exitUnlocked\":false}",
            ObservedGameJson(),
            "Exit became unlocked without both hasKey and button1Pressed.");
    }

    void CheckMovementInvariant()
    {
        var player = PlayerMovement.Instance;
        if (player == null)
            return;
        var command = player.CurrentCommand;
        if (command != _moveCommand)
        {
            _moveCommand = command;
            _moveAnchor = player.transform.position;
            _moveAnchorTime = Time.time;
        }

        if (!command.StartsWith("MOVE", StringComparison.Ordinal))
            return;
        if (Time.time - _moveAnchorTime < movementStuckSeconds)
            return;
        var now = (Vector2)player.transform.position;
        if ((now - _moveAnchor).magnitude >= movementEpsilon)
        {
            _moveAnchor = now;
            _moveAnchorTime = Time.time;
            return;
        }

        var dir = CommandDirection(command);
        if (dir.sqrMagnitude > 0f)
        {
            var hit = Physics2D.Raycast(now, dir, wallCheckDistance);
            if (hit.collider != null && hit.collider.GetComponent<PlayerMovement>() == null)
            {
                _moveAnchor = now;
                _moveAnchorTime = Time.time;
                return;
            }
        }

        Emit(
            "MOVEMENT_STUCK",
            "Movement command produced no progress",
            "suspected_timeout",
            "medium",
            "{\"minDisplacement\":" + SimpleJson.Num(movementEpsilon) + "}",
            "{\"command\":" + SimpleJson.Str(command)
            + ",\"anchorX\":" + SimpleJson.Num(_moveAnchor.x)
            + ",\"anchorY\":" + SimpleJson.Num(_moveAnchor.y)
            + ",\"playerX\":" + SimpleJson.Num(now.x)
            + ",\"playerY\":" + SimpleJson.Num(now.y) + "}",
            "A MOVE command was active longer than the timeout without wall blocking.");
        _moveAnchor = now;
        _moveAnchorTime = Time.time;
    }

    void CheckKeyTimeout()
    {
        if (!_waitingKey)
            return;
        var game = GameManager.Instance;
        if (game != null && game.HasKey)
        {
            _waitingKey = false;
            return;
        }
        if (Time.time - _keyWaitStart < keyTransitionSeconds)
            return;
        _waitingKey = false;
        Emit(
            "KEY_TRANSITION",
            "Key contact did not set hasKey",
            "confirmed",
            "high",
            "{\"hasKey\":true}",
            ObservedGameJson(),
            "A key overlap was registered but hasKey remained false.");
    }

    void CheckButtonTimeout()
    {
        if (!_waitingButton)
            return;
        var game = GameManager.Instance;
        if (game != null && game.Button1Pressed)
        {
            _waitingButton = false;
            return;
        }
        if (Time.time - _buttonWaitStart < buttonTransitionSeconds)
            return;
        _waitingButton = false;
        Emit(
            "BUTTON_TRANSITION",
            "Button hold did not set button1Pressed",
            "confirmed",
            "high",
            "{\"button1Pressed\":true}",
            ObservedGameJson(),
            "A button interaction was registered but button1Pressed remained false.");
    }

    void CheckStateConsistency()
    {
        var game = GameManager.Instance;
        if (game == null)
            return;
        if (game.PlayerReachedExit && !game.ExitUnlocked)
        {
            Emit(
                "STATE_CONSISTENCY",
                "Exit entered while locked",
                "confirmed",
                "medium",
                "{\"playerReachedExit\":false}",
                ObservedGameJson(),
                "PlayerReachedExit is true while exitUnlocked is false.");
        }
    }

    static Vector2 CommandDirection(string command)
    {
        switch (command)
        {
            case "MOVE_UP": return Vector2.up;
            case "MOVE_DOWN": return Vector2.down;
            case "MOVE_LEFT": return Vector2.left;
            case "MOVE_RIGHT": return Vector2.right;
            default: return Vector2.zero;
        }
    }

    string ObservedGameJson()
    {
        var game = GameManager.Instance;
        return "{"
               + "\"hasKey\":" + SimpleJson.Bool(game != null && game.HasKey) + ","
               + "\"button1Pressed\":" + SimpleJson.Bool(game != null && game.Button1Pressed) + ","
               + "\"exitUnlocked\":" + SimpleJson.Bool(game != null && game.ExitUnlocked) + ","
               + "\"playerReachedExit\":" + SimpleJson.Bool(game != null && game.PlayerReachedExit)
               + "}";
    }

    void Emit(
        string ruleId,
        string ruleName,
        string detectionStatus,
        string severity,
        string expectedJson,
        string observedJson,
        string summary)
    {
        if (_lastEmit.TryGetValue(ruleId, out var last) && Time.time - last < duplicateSuppressSeconds)
            return;
        _lastEmit[ruleId] = Time.time;
        _serial++;
        var run = TestRunContext.Instance;
        var testRun = run != null ? run.TestRunId : "unknown";
        var anomalyId = "ANOM-" + testRun + "-" + _serial + "-" + ruleId;
        var bugs = BugManager.Instance != null ? BugManager.Instance.ToJson() : "{}";
        var actions = EvidenceBuffer.Instance != null ? EvidenceBuffer.Instance.ActionsJsonArray() : "[]";
        var snapshots = EvidenceBuffer.Instance != null ? EvidenceBuffer.Instance.StatesJsonArray() : "[]";
        var frozen = "{"
                     + "\"anomalyId\":" + SimpleJson.Str(anomalyId) + ","
                     + "\"ruleId\":" + SimpleJson.Str(ruleId) + ","
                     + "\"ruleName\":" + SimpleJson.Str(ruleName) + ","
                     + "\"timestamp\":" + SimpleJson.Str(SimpleJson.IsoUtc(DateTime.UtcNow)) + ","
                     + "\"testRunId\":" + SimpleJson.Str(testRun) + ","
                     + "\"gameTime\":" + SimpleJson.Num(Time.time) + ","
                     + "\"severity\":" + SimpleJson.Str(severity) + ","
                     + "\"detectionStatus\":" + SimpleJson.Str(detectionStatus) + ","
                     + "\"summary\":" + SimpleJson.Str(summary) + ","
                     + "\"expected\":" + expectedJson + ","
                     + "\"observed\":" + observedJson + ","
                     + "\"recentActions\":" + actions + ","
                     + "\"stateSnapshots\":" + snapshots + ","
                     + "\"seededBugs\":" + bugs + ","
                     + "\"limitations\":" + SimpleJson.Str(
                         "Frozen at detection time. Later telemetry does not mutate this payload. Deterministic replay is not guaranteed.")
                     + "}";
        WriteFrozen(anomalyId, frozen);
        GameStateLogger.Instance?.NoteAnomaly(anomalyId);
        _hudLine = ruleId + " " + detectionStatus + " " + anomalyId;
        Debug.LogWarning("Watchdog " + _hudLine);
    }

    static void WriteFrozen(string anomalyId, string frozen)
    {
        try
        {
            File.AppendAllText(BridgePaths.AnomalyLogFile, frozen + "\n");
            var file = Path.Combine(BridgePaths.EvidenceDirectory, anomalyId + ".json");
            File.WriteAllText(file, frozen);
        }
        catch (IOException ex)
        {
            Debug.LogWarning("AnomalyDetector failed to write evidence: " + ex.Message);
        }
    }

    void OnGUI()
    {
        GUI.Label(new Rect(10f, 165f, 900f, 24f), _hudLine);
    }
}
