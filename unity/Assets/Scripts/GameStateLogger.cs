using System;
using System.IO;
using UnityEngine;

/// <summary>Append-only JSONL telemetry. Independent of gameplay systems.</summary>
public class GameStateLogger : MonoBehaviour
{
    public static GameStateLogger Instance { get; private set; }

    public float sampleSeconds = 0.1f;
    public long Seq { get; private set; }
    string _lastAnomalyId = "";
    float _nextSample;

    void Awake()
    {
        Instance = this;
    }

    void Start()
    {
        try
        {
            var path = BridgePaths.StateLogFile;
            Directory.CreateDirectory(Path.GetDirectoryName(path) ?? BridgePaths.BridgeDirectory);
            File.WriteAllText(path, "");
            Debug.Log("GameStateLogger writing " + path);
        }
        catch (IOException ex)
        {
            Debug.LogWarning("GameStateLogger could not reset log: " + ex.Message);
        }
    }

    void Update()
    {
        if (Time.unscaledTime < _nextSample)
            return;
        _nextSample = Time.unscaledTime + sampleSeconds;
        Append();
    }

    public void NoteAnomaly(string anomalyId)
    {
        _lastAnomalyId = anomalyId ?? "";
    }

    public string BuildStateJson()
    {
        Seq++;
        var player = PlayerMovement.Instance;
        var game = GameManager.Instance;
        var bugs = BugManager.Instance;
        var run = TestRunContext.Instance;
        var pos = player != null ? (Vector2)player.transform.position : Vector2.zero;
        var vel = player != null ? player.Velocity : Vector2.zero;
        var command = player != null ? player.CurrentCommand : "STOP";
        var testRun = run != null ? run.TestRunId : "unknown";

        var json = "{"
                   + "\"timestamp\":" + SimpleJson.Str(SimpleJson.IsoUtc(DateTime.UtcNow)) + ","
                   + "\"gameTime\":" + SimpleJson.Num(Time.time) + ","
                   + "\"testRunId\":" + SimpleJson.Str(testRun) + ","
                   + "\"seq\":" + SimpleJson.Num(Seq) + ","
                   + "\"playerX\":" + SimpleJson.Num(pos.x) + ","
                   + "\"playerY\":" + SimpleJson.Num(pos.y) + ","
                   + "\"velX\":" + SimpleJson.Num(vel.x) + ","
                   + "\"velY\":" + SimpleJson.Num(vel.y) + ","
                   + "\"command\":" + SimpleJson.Str(command) + ","
                   + "\"hasKey\":" + SimpleJson.Bool(game != null && game.HasKey) + ","
                   + "\"button1Pressed\":" + SimpleJson.Bool(game != null && game.Button1Pressed) + ","
                   + "\"exitUnlocked\":" + SimpleJson.Bool(game != null && game.ExitUnlocked) + ","
                   + "\"keyPresent\":" + SimpleJson.Bool(game == null || game.KeyPresent) + ","
                   + "\"playerReachedExit\":" + SimpleJson.Bool(game != null && game.PlayerReachedExit) + ","
                   + "\"keyX\":" + SimpleJson.Num(game != null ? game.KeyPosition.x : 0f) + ","
                   + "\"keyY\":" + SimpleJson.Num(game != null ? game.KeyPosition.y : 0f) + ","
                   + "\"button1X\":" + SimpleJson.Num(game != null ? game.Button1Position.x : 0f) + ","
                   + "\"button1Y\":" + SimpleJson.Num(game != null ? game.Button1Position.y : 0f) + ","
                   + "\"exitX\":" + SimpleJson.Num(game != null ? game.ExitPosition.x : 0f) + ","
                   + "\"exitY\":" + SimpleJson.Num(game != null ? game.ExitPosition.y : 0f) + ","
                   + "\"seededBugs\":" + (bugs != null ? bugs.ToJson() : "{}") + ","
                   + "\"lastAnomalyId\":" + SimpleJson.Str(_lastAnomalyId)
                   + "}";
        EvidenceBuffer.Instance?.RecordState(json);
        EvidenceBuffer.Instance?.RecordAction(command, pos, Seq);
        return json;
    }

    void Append()
    {
        try
        {
            File.AppendAllText(BridgePaths.StateLogFile, BuildStateJson() + "\n");
        }
        catch (IOException)
        {
            // Python may be replacing sibling files; skip this sample.
        }
    }
}
