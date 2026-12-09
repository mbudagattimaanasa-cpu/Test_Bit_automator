using System.IO;
using UnityEngine;

/// <summary>
/// Shared folder with the Python agents. Default: &lt;repo&gt;/bridge next to the unity/ project.
/// Override by placing a single-line path in StreamingAssets/bridge_path.txt.
/// </summary>
public static class BridgePaths
{
    public const string CommandFileName = "ai_command.txt";
    public const string StateLogFileName = "game_state_log.jsonl";
    public const string AnomalyLogFileName = "anomalies.jsonl";
    public const string EvidenceFolderName = "evidence";

    static string _bridgeDir;

    public static string BridgeDirectory
    {
        get
        {
            if (!string.IsNullOrEmpty(_bridgeDir))
                return _bridgeDir;
            _bridgeDir = ResolveBridgeDirectory();
            Directory.CreateDirectory(_bridgeDir);
            return _bridgeDir;
        }
    }

    public static string CommandFile => Path.Combine(BridgeDirectory, CommandFileName);
    public static string StateLogFile => Path.Combine(BridgeDirectory, StateLogFileName);
    public static string AnomalyLogFile => Path.Combine(BridgeDirectory, AnomalyLogFileName);

    public static string EvidenceDirectory
    {
        get
        {
            var parent = Directory.GetParent(BridgeDirectory);
            var dir = parent != null
                ? Path.Combine(parent.FullName, EvidenceFolderName)
                : Path.Combine(BridgeDirectory, EvidenceFolderName);
            Directory.CreateDirectory(dir);
            return dir;
        }
    }

    static string ResolveBridgeDirectory()
    {
        var overrideFile = Path.Combine(Application.streamingAssetsPath, "bridge_path.txt");
        if (File.Exists(overrideFile))
        {
            var line = File.ReadAllText(overrideFile).Trim();
            if (!string.IsNullOrEmpty(line))
                return Path.GetFullPath(line);
        }

        // Application.dataPath is <repo>/unity/Assets
        var assets = Application.dataPath;
        var unityProject = Directory.GetParent(assets)?.FullName;
        var repo = unityProject != null ? Directory.GetParent(unityProject)?.FullName : null;
        if (!string.IsNullOrEmpty(repo))
            return Path.Combine(repo, "bridge");
        return Path.Combine(Application.persistentDataPath, "bridge");
    }
}
