using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEngine;

public sealed class MBPreflightReport
{
    public MBPlatform Platform { get; set; }
    public string UnityVersion { get; set; }
    public string ProjectUnityVersion { get; set; }
    public string ToolsRoot { get; set; }
    public string WarbandPath { get; set; }
    public bool WarbandPathValid { get; set; }
    public string WarbandPathMessage { get; set; }
    public List<MBToolResolution> Tools { get; set; } = new List<MBToolResolution>();
    public List<string> KnownLimitations { get; set; } = new List<string>();
}

/// <summary>
/// Read-only Linux preflight diagnostics: reports platform, Unity version, Warband path validation
/// and the resolution status of every external tool. Does not execute any external tool.
/// </summary>
public static class MBPreflightDiagnostics
{
    public const string ProjectVersionPath = "ProjectSettings/ProjectVersion.txt";

    public static MBPreflightReport Collect(string toolsRootOverride = null, string warbandPathOverride = null,
        MBPlatform? platformOverride = null)
    {
        var report = new MBPreflightReport
        {
            Platform = platformOverride ?? MBToolResolver.CurrentPlatform,
            UnityVersion = Application.unityVersion,
            ProjectUnityVersion = ReadProjectUnityVersion(),
            ToolsRoot = string.IsNullOrEmpty(toolsRootOverride) ? MBToolResolver.ToolsRoot : toolsRootOverride
        };

        foreach (MBToolResolution resolution in MBToolResolver.ResolveAll(report.Platform, report.ToolsRoot))
            report.Tools.Add(resolution);

        string warbandPath = warbandPathOverride;
        if (warbandPath == null)
        {
            MBEditorSettings settings = AssetDatabase.LoadAssetAtPath<MBEditorSettings>(MBPathHelpers.MBEditorSettings);
            warbandPath = settings != null ? settings.MbPath : null;
        }

        report.WarbandPath = warbandPath ?? "";
        report.WarbandPathValid = MBEditorSettings.ValidateWarbandPath(report.WarbandPath, out string reason);
        report.WarbandPathMessage = reason;

        report.KnownLimitations.Add(
            "Native Linux tools (texconv, brf_sync, ms_converter, mab_sco_unpack/repack, TerrainGenerator) " +
            "live under Assets/MBEditor/ExternalTools/linux/. Run scripts/linux/setup-tools.sh to check " +
            "dependencies and executable bits.");
        report.KnownLimitations.Add(
            "Windows executable tools are never executed on Linux and there is no command-shell or Wine fallback.");
        report.KnownLimitations.Add(
            "ExternalTools root can be overridden with the " + MBToolResolver.ToolsRootEnvironmentVariable + " environment variable.");
        report.KnownLimitations.Add(
            "GPU / Compute Shader rendering paths (Erosion, Tint preview) are not verified by -nographics and need a " +
            "desktop GPU session. Use MBToolset/Diagnostics/Run GPU / Shader Verification or scripts/linux/verify_gpu.sh " +
            "(see docs/linux/gpu-shader-verification.md).");

        return report;
    }

    private static string ReadProjectUnityVersion()
    {
        try
        {
            string projectRoot = MBPathHelpers.UnityProjectFolderPath();
            string versionPath = string.IsNullOrEmpty(projectRoot)
                ? ProjectVersionPath
                : Path.Combine(projectRoot, ProjectVersionPath);

            if (!File.Exists(versionPath))
                return "";

            string[] lines = File.ReadAllLines(versionPath);
            foreach (string line in lines)
            {
                if (line.StartsWith("m_EditorVersionWithRevision:", StringComparison.Ordinal))
                    return line.Substring("m_EditorVersionWithRevision:".Length).Trim();
            }

            foreach (string line in lines)
            {
                if (line.StartsWith("m_EditorVersion:", StringComparison.Ordinal))
                    return line.Substring("m_EditorVersion:".Length).Trim();
            }
        }
        catch (Exception)
        {
        }

        return "";
    }

    public static string FormatText(MBPreflightReport report)
    {
        if (report == null)
            return "No preflight report.";

        var builder = new StringBuilder();
        builder.AppendLine("UnityMBToolset Linux Preflight");
        builder.AppendLine($"Platform: {report.Platform}");
        builder.AppendLine($"Unity Version: {report.UnityVersion}");
        builder.AppendLine($"Project Version: {report.ProjectUnityVersion}");
        builder.AppendLine($"Tools Root: {report.ToolsRoot}");
        builder.AppendLine($"Warband Path: {(string.IsNullOrEmpty(report.WarbandPath) ? "(not configured)" : report.WarbandPath)}");
        builder.AppendLine($"Warband Valid: {report.WarbandPathValid} - {report.WarbandPathMessage}");
        builder.AppendLine("External Tools:");

        foreach (MBToolResolution tool in report.Tools)
        {
            builder.AppendLine($"  [{tool.StatusText}] {tool.DisplayName} -> {tool.Path}");
            if (!tool.IsAvailable && !string.IsNullOrEmpty(tool.ErrorMessage))
                builder.AppendLine($"      {tool.ErrorMessage}");
        }

        builder.AppendLine("Known Limitations:");
        foreach (string limitation in report.KnownLimitations)
            builder.AppendLine($"  - {limitation}");

        return builder.ToString();
    }
}

/// <summary>
/// Menu entry: MBToolset/Diagnostics/Linux Preflight.
/// Shows platform, Unity version, Warband path validation and external tool resolution status.
/// </summary>
public class MBLinuxPreflightWindow : EditorWindow
{
    private MBPreflightReport _report;
    private Vector2 _scrollPosition;

    [MenuItem("MBToolset/Diagnostics/Linux Preflight", false, 80)]
    public static void ShowWindow()
    {
        GetWindow<MBLinuxPreflightWindow>("Linux Preflight");
    }

    private void OnEnable()
    {
        RefreshReport();
    }

    private void RefreshReport()
    {
        _report = MBPreflightDiagnostics.Collect();
    }

    private void OnGUI()
    {
        if (_report == null)
            RefreshReport();

        EditorGUILayout.BeginHorizontal();
        EditorGUILayout.LabelField("Linux Preflight", EditorStyles.boldLabel);
        GUILayout.FlexibleSpace();
        if (GUILayout.Button("Refresh", GUILayout.Width(80)))
            RefreshReport();
        EditorGUILayout.EndHorizontal();

        EditorGUILayout.HelpBox(
            "Read-only diagnostics. No external tool is executed from this window.",
            MessageType.Info);

        _scrollPosition = EditorGUILayout.BeginScrollView(_scrollPosition);

        EditorGUILayout.LabelField("Environment", EditorStyles.boldLabel);
        EditorGUILayout.LabelField("Platform", _report.Platform.ToString());
        EditorGUILayout.LabelField("Unity Version", _report.UnityVersion);
        EditorGUILayout.LabelField("Project Version", string.IsNullOrEmpty(_report.ProjectUnityVersion) ? "(unknown)" : _report.ProjectUnityVersion);
        EditorGUILayout.LabelField("Tools Root", _report.ToolsRoot);
        EditorGUILayout.Space(6);

        EditorGUILayout.LabelField("Mount&Blade Warband Path", EditorStyles.boldLabel);
        EditorGUILayout.LabelField("Path", string.IsNullOrEmpty(_report.WarbandPath) ? "(not configured)" : _report.WarbandPath);
        EditorGUILayout.HelpBox(
            (_report.WarbandPathValid ? "Valid: " : "Invalid: ") + _report.WarbandPathMessage,
            _report.WarbandPathValid ? MessageType.None : MessageType.Warning);
        EditorGUILayout.Space(6);

        EditorGUILayout.LabelField("External Tools", EditorStyles.boldLabel);
        foreach (MBToolResolution tool in _report.Tools)
        {
            EditorGUILayout.BeginHorizontal();
            EditorGUILayout.LabelField(tool.DisplayName, GUILayout.Width(140));
            EditorGUILayout.LabelField(tool.StatusText, GUILayout.Width(100));
            EditorGUILayout.SelectableLabel(tool.Path, GUILayout.Height(18));
            EditorGUILayout.EndHorizontal();

            if (!tool.IsAvailable && !string.IsNullOrEmpty(tool.ErrorMessage))
                EditorGUILayout.LabelField("  " + tool.ErrorMessage, EditorStyles.miniLabel);
        }

        EditorGUILayout.Space(6);
        EditorGUILayout.LabelField("Known Limitations (Iteration 1)", EditorStyles.boldLabel);
        foreach (string limitation in _report.KnownLimitations)
            EditorGUILayout.HelpBox(limitation, MessageType.None);

        EditorGUILayout.EndScrollView();
    }
}
