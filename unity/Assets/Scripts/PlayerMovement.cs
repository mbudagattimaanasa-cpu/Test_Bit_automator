using System;
using System.IO;
using UnityEngine;

/// <summary>
/// Keyboard movement plus the five-token file bridge. Parsing is isolated from physics.
/// Unity holds the last valid command until STOP, a new token, or a stale-file timeout.
/// The file is read only when its write time changes, not every frame.
/// </summary>
[RequireComponent(typeof(Rigidbody2D))]
public class PlayerMovement : MonoBehaviour
{
    public static PlayerMovement Instance { get; private set; }

    public float moveSpeed = 4f;
    public float commandPollSeconds = 0.1f;
    public float staleCommandSeconds = 8f;

    Rigidbody2D _body;
    Vector2 _desired;
    string _command = "STOP";
    string _lastFileToken = "";
    DateTime _lastWriteUtc;
    float _nextPoll;
    bool _warnedMissingFile;

    public string CurrentCommand => _command;
    public Vector2 Velocity { get; private set; }

    void Awake()
    {
        Instance = this;
        _body = GetComponent<Rigidbody2D>();
        _body.gravityScale = 0f;
        _body.freezeRotation = true;
        _body.interpolation = RigidbodyInterpolation2D.Interpolate;
        _body.collisionDetectionMode = CollisionDetectionMode2D.Continuous;
    }

    void Update()
    {
        var manual = ReadManual();
        if (manual.sqrMagnitude > 0.01f)
        {
            _desired = manual.normalized;
            _command = "MANUAL";
            return;
        }

        if (Time.unscaledTime >= _nextPoll)
        {
            _nextPoll = Time.unscaledTime + commandPollSeconds;
            PollCommandFile();
        }

        _desired = TokenToVector(_command);
    }

    void FixedUpdate()
    {
        float speed = moveSpeed;
        var bugs = BugManager.Instance;
        if (bugs != null && bugs.movementCommandsIneffective && _command.StartsWith("MOVE", StringComparison.Ordinal))
            speed = 0f;

        var delta = _desired * speed * Time.fixedDeltaTime;
        Velocity = delta / Mathf.Max(Time.fixedDeltaTime, 0.0001f);
        _body.MovePosition(_body.position + delta);
    }

    void PollCommandFile()
    {
        var path = BridgePaths.CommandFile;
        if (!File.Exists(path))
        {
            if (!_warnedMissingFile)
            {
                Debug.Log("PlayerMovement: waiting for " + path);
                _warnedMissingFile = true;
            }
            return;
        }

        DateTime writeUtc;
        try
        {
            writeUtc = File.GetLastWriteTimeUtc(path);
        }
        catch (IOException)
        {
            return;
        }

        if (staleCommandSeconds > 0f && (DateTime.UtcNow - writeUtc).TotalSeconds > staleCommandSeconds)
        {
            _command = "STOP";
            _desired = Vector2.zero;
            return;
        }

        if (writeUtc == _lastWriteUtc && !string.IsNullOrEmpty(_lastFileToken))
            return;

        string raw;
        try
        {
            using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var reader = new StreamReader(stream))
                raw = reader.ReadToEnd();
        }
        catch (IOException)
        {
            return;
        }

        var token = ParseCommand(raw);
        _lastWriteUtc = writeUtc;
        if (token == null)
        {
            if (!string.IsNullOrWhiteSpace(raw))
                Debug.LogWarning("PlayerMovement: ignored invalid command " + raw.Trim());
            return;
        }

        _lastFileToken = token;
        _command = token;
    }

    public static string ParseCommand(string raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
            return null;
        var token = raw.Trim().Split((char[])null, StringSplitOptions.RemoveEmptyEntries)[0].ToUpperInvariant();
        switch (token)
        {
            case "MOVE_UP":
            case "MOVE_DOWN":
            case "MOVE_LEFT":
            case "MOVE_RIGHT":
            case "STOP":
                return token;
            default:
                return null;
        }
    }

    static Vector2 TokenToVector(string token)
    {
        switch (token)
        {
            case "MOVE_UP": return Vector2.up;
            case "MOVE_DOWN": return Vector2.down;
            case "MOVE_LEFT": return Vector2.left;
            case "MOVE_RIGHT": return Vector2.right;
            default: return Vector2.zero;
        }
    }

    static Vector2 ReadManual()
    {
        float x = 0f;
        float y = 0f;
        if (Input.GetKey(KeyCode.A) || Input.GetKey(KeyCode.LeftArrow)) x -= 1f;
        if (Input.GetKey(KeyCode.D) || Input.GetKey(KeyCode.RightArrow)) x += 1f;
        if (Input.GetKey(KeyCode.S) || Input.GetKey(KeyCode.DownArrow)) y -= 1f;
        if (Input.GetKey(KeyCode.W) || Input.GetKey(KeyCode.UpArrow)) y += 1f;
        if (Mathf.Abs(x) < 0.01f && Mathf.Abs(y) < 0.01f)
            return Vector2.zero;
        return new Vector2(x, y);
    }

    public string PositionJson()
    {
        var p = _body != null ? _body.position : (Vector2)transform.position;
        return "\"playerX\":" + SimpleJson.Num(p.x)
               + ",\"playerY\":" + SimpleJson.Num(p.y)
               + ",\"velX\":" + SimpleJson.Num(Velocity.x)
               + ",\"velY\":" + SimpleJson.Num(Velocity.y);
    }
}
