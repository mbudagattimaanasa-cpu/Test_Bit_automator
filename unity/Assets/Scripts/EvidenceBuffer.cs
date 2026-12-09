using System.Collections.Generic;
using System.Text;
using UnityEngine;

/// <summary>Bounded rolling history copied into frozen anomaly payloads.</summary>
public class EvidenceBuffer : MonoBehaviour
{
    public static EvidenceBuffer Instance { get; private set; }

    public int capacity = 32;
    readonly List<string> _actions = new List<string>();
    readonly List<string> _states = new List<string>();

    void Awake()
    {
        Instance = this;
    }

    public void RecordAction(string command, Vector2 position, long seq)
    {
        var json = "{"
                   + "\"seq\":" + SimpleJson.Num(seq) + ","
                   + "\"command\":" + SimpleJson.Str(command) + ","
                   + "\"playerX\":" + SimpleJson.Num(position.x) + ","
                   + "\"playerY\":" + SimpleJson.Num(position.y) + ","
                   + "\"gameTime\":" + SimpleJson.Num(Time.time)
                   + "}";
        Push(_actions, json);
    }

    public void RecordState(string stateJson)
    {
        Push(_states, stateJson);
    }

    public string ActionsJsonArray()
    {
        return ToArray(_actions);
    }

    public string StatesJsonArray()
    {
        return ToArray(_states);
    }

    void Push(List<string> list, string item)
    {
        list.Add(item);
        var extra = list.Count - capacity;
        if (extra > 0)
            list.RemoveRange(0, extra);
    }

    static string ToArray(List<string> items)
    {
        var sb = new StringBuilder();
        sb.Append('[');
        for (var i = 0; i < items.Count; i++)
        {
            if (i > 0) sb.Append(',');
            sb.Append(items[i]);
        }
        sb.Append(']');
        return sb.ToString();
    }
}
