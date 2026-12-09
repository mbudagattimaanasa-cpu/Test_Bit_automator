using UnityEngine;

/// <summary>
/// Builds the minimal top-down arena in Play mode so the demo does not depend
/// on fragile Inspector wiring. Does not add extra gameplay systems.
/// </summary>
public static class RuntimeBootstrap
{
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Boot()
    {
        if (Object.FindAnyObjectByType<GameManager>() != null)
            return;

        ConfigureCamera();
        Physics2D.gravity = Vector2.zero;
        Physics2D.queriesStartInColliders = false;

        var harness = new GameObject("GameTestHarness");
        harness.AddComponent<TestRunContext>();
        harness.AddComponent<BugManager>();
        var game = harness.AddComponent<GameManager>();
        harness.AddComponent<EvidenceBuffer>();
        harness.AddComponent<GameStateLogger>();
        harness.AddComponent<AnomalyDetector>();

        BuildWalls();
        var player = SpawnActor("Player", new Vector2(-6f, 0f), new Color(0.2f, 0.55f, 1f), 0.85f, false);
        player.AddComponent<PlayerMovement>();
        var key = SpawnActor("Key", new Vector2(-2f, 2.2f), new Color(0.95f, 0.85f, 0.2f), 0.55f, true);
        key.AddComponent<KeyPickup>();
        var button = SpawnActor("Button1", new Vector2(2.2f, -2.2f), new Color(0.85f, 0.45f, 0.15f), 0.7f, true);
        button.AddComponent<PressureButton>();
        var exit = SpawnActor("Exit", new Vector2(6.2f, 0f), new Color(0.7f, 0.2f, 0.2f, 0.85f), 1.1f, true);
        exit.AddComponent<ExitZone>();

        game.KeyPosition = key.transform.position;
        game.Button1Position = button.transform.position;
        game.ExitPosition = exit.transform.position;

        Debug.Log("RuntimeBootstrap: arena ready. Bridge=" + BridgePaths.BridgeDirectory);
    }

    static void ConfigureCamera()
    {
        var cam = Camera.main;
        if (cam == null)
        {
            var go = new GameObject("Main Camera");
            cam = go.AddComponent<Camera>();
            go.tag = "MainCamera";
        }
        cam.orthographic = true;
        cam.orthographicSize = 5f;
        cam.transform.position = new Vector3(0f, 0f, -10f);
        cam.backgroundColor = new Color(0.08f, 0.09f, 0.12f);
        cam.clearFlags = CameraClearFlags.SolidColor;
    }

    static GameObject SpawnActor(string name, Vector2 position, Color color, float size, bool trigger)
    {
        var go = new GameObject(name);
        go.transform.position = position;
        var renderer = go.AddComponent<SpriteRenderer>();
        renderer.sprite = MakeSprite();
        renderer.color = color;
        go.transform.localScale = new Vector3(size, size, 1f);
        var col = go.AddComponent<BoxCollider2D>();
        col.isTrigger = trigger;
        if (!trigger)
        {
            var body = go.AddComponent<Rigidbody2D>();
            body.gravityScale = 0f;
            body.freezeRotation = true;
            body.collisionDetectionMode = CollisionDetectionMode2D.Continuous;
        }
        return go;
    }

    static void BuildWalls()
    {
        CreateWall("WallNorth", new Vector2(0f, 5.2f), new Vector2(18f, 0.4f));
        CreateWall("WallSouth", new Vector2(0f, -5.2f), new Vector2(18f, 0.4f));
        CreateWall("WallWest", new Vector2(-8.6f, 0f), new Vector2(0.4f, 11f));
        CreateWall("WallEast", new Vector2(8.6f, 0f), new Vector2(0.4f, 11f));
        CreateWall("Block", new Vector2(0f, 0.8f), new Vector2(2.2f, 0.4f));
    }

    static void CreateWall(string name, Vector2 position, Vector2 scale)
    {
        var go = new GameObject(name);
        go.transform.position = position;
        go.transform.localScale = new Vector3(scale.x, scale.y, 1f);
        var renderer = go.AddComponent<SpriteRenderer>();
        renderer.sprite = MakeSprite();
        renderer.color = new Color(0.25f, 0.28f, 0.34f);
        go.AddComponent<BoxCollider2D>();
    }

    static Sprite MakeSprite()
    {
        var tex = new Texture2D(8, 8, TextureFormat.RGBA32, false);
        var pixels = new Color[64];
        for (var i = 0; i < pixels.Length; i++)
            pixels[i] = Color.white;
        tex.SetPixels(pixels);
        tex.Apply();
        tex.filterMode = FilterMode.Point;
        return Sprite.Create(tex, new Rect(0, 0, 8, 8), new Vector2(0.5f, 0.5f), 8f);
    }
}
