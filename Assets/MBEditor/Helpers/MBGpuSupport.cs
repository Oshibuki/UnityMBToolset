using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Central GPU/Compute Shader capability probe with user-facing degradation reasons.
/// Linux -nographics (Null device) and remote/headless sessions do not support compute shaders.
/// </summary>
public static class MBGpuSupport
{
    public static bool SupportsComputeShaders
    {
        get
        {
#if UNITY_EDITOR
            return SystemInfo.supportsComputeShaders &&
                   SystemInfo.graphicsDeviceType != GraphicsDeviceType.Null;
#else
            return SystemInfo.supportsComputeShaders;
#endif
        }
    }

    public static bool IsNullGraphicsDevice
    {
        get { return SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null; }
    }

    /// <summary>Returns null when compute shaders are available, otherwise a readable reason.</summary>
    public static string GetUnavailableReason()
    {
        if (IsNullGraphicsDevice)
            return "Unity is running with the Null graphics device (-nographics).";

        if (!SystemInfo.supportsComputeShaders)
            return $"Compute shaders are not supported by the active graphics device ({SystemInfo.graphicsDeviceType}).";

        return null;
    }

    public static string FormatDeviceSummary()
    {
        return $"{SystemInfo.graphicsDeviceType} | {SystemInfo.graphicsDeviceName} | " +
               $"{SystemInfo.graphicsDeviceVendor} | {SystemInfo.graphicsDeviceVersion} | " +
               $"shaderLevel={SystemInfo.graphicsShaderLevel} | compute={SystemInfo.supportsComputeShaders}";
    }
}
