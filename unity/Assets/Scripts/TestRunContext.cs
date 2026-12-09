using System;
using UnityEngine;

public class TestRunContext : MonoBehaviour
{
    public static TestRunContext Instance { get; private set; }

    public string TestRunId { get; private set; }
    public DateTime StartedUtc { get; private set; }

    void Awake()
    {
        if (Instance != null && Instance != this)
        {
            Destroy(gameObject);
            return;
        }
        Instance = this;
        TestRunId = Guid.NewGuid().ToString("N").Substring(0, 12);
        StartedUtc = DateTime.UtcNow;
    }
}
