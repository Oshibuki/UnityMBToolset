using UnityEditor;
using System;
using System.IO;

public static class DDSPostprocessor
{
    private const int DDPF_ALPHAPIXELS = 0x1;
    private const int DDPF_FOURCC = 0x4;
    private const int DDPF_PALETTEINDEXED8 = 0x20;
    private const int DDPF_RGB = 0x40;
    private const int DDPF_LUMINANCE = 0x20000;

    public static void Procces(string texturesFolder)
    {
        string[] files = MBFileSystemUtil.GetFilesCaseInsensitive(texturesFolder, "*.dds", SearchOption.AllDirectories);
        foreach (string file in files)
        {
            ProcessDDSTexture(file);
        }
    }

    public static void ProcessDDSTexture(string path)
    {
        if (!File.Exists(path))
        {
            UnityEngine.Debug.LogError($"DDS file not found: {path}");
            return;
        }

        byte[] fileData = File.ReadAllBytes(path);

        // Basic DDS header check
        if (fileData.Length < 128 || fileData[0] != 'D' || fileData[1] != 'D' || fileData[2] != 'S' || fileData[3] != ' ')
        {
            UnityEngine.Debug.LogError($"Invalid DDS file: {path} (Header mismatch)");
            return;
        }

        // Header size validation
        int headerSize = BitConverter.ToInt32(fileData, 4);
        if (headerSize != 124)
        {
            UnityEngine.Debug.LogError($"Invalid DDS header size: {path} (Expected 124, got {headerSize})");
            return;
        }

        // Get texture dimensions
        int height = BitConverter.ToInt32(fileData, 12);
        int width = BitConverter.ToInt32(fileData, 16);

        if (width <= 0 || height <= 0)
        {
            UnityEngine.Debug.LogError($"Invalid DDS dimensions: {path} (Width: {width}, Height: {height})");
            return;
        }

        // Check if dimensions are suitable for DXT compression
        if (HasInvalidDimensions(width, height))
        {
            DDSProccesHelpers.FixDimensions(path, width, height);
        }

        // Calculate expected mipmaps
        int expectedMipCount = (int)Math.Floor(Math.Log(Math.Max(width, height), 2)) + 1;

        // Read actual mipmap count from DDS header
        int mipMapCount = BitConverter.ToInt32(fileData, 28);
        if (mipMapCount != expectedMipCount)
        {
            DDSProccesHelpers.FixMipmaps(path, expectedMipCount);
        }

        // Legacy uncompressed 16/24-bit (and RGBA8-masked) DDS formats cannot be
        // imported by Unity's DDS importer; convert them to B8G8R8A8 in place.
        if (NeedsUncompressedConversion(fileData))
        {
            DDSProccesHelpers.ConvertToBgra8(path);
            fileData = File.ReadAllBytes(path);
        }

        // Format Check (compressed DXT/BC fourCC and uncompressed RGB/LUMINANCE legacy formats)
        string format = GetDDSFormat(fileData);
        if (format == "UNKNOWN")
        {
            int pixelFlags = BitConverter.ToInt32(fileData, 80);
            int fourCC = BitConverter.ToInt32(fileData, 84);
            int bitCount = BitConverter.ToInt32(fileData, 88);
            UnityEngine.Debug.LogError(
                $"Unsupported DDS format: {path} (flags=0x{pixelFlags:X}, fourCC=0x{fourCC:X8}, bits={bitCount})");
        }
    }

    private static bool HasInvalidDimensions(int width, int height)
    {
        if (width % 4 != 0 || height % 4 != 0)
        {
            UnityEngine.Debug.LogWarning($"Invalid dimensions: Width ({width}) and Height ({height}) must be multiples of 4.");
            return true;
        }
        return false;
    }

    /// <summary>
    /// Unity's built-in DDS importer supports DXT/BC and 32-bit uncompressed A8R8G8B8
    /// (r=0x00FF0000, g=0x0000FF00, b=0x000000FF), but rejects legacy uncompressed
    /// 16-bit/24-bit formats and RGBA8-masked 32-bit files. Returns true for those files.
    /// </summary>
    public static bool NeedsUncompressedConversion(byte[] fileData)
    {
        if (fileData == null || fileData.Length < 128)
            return false;

        int pixelFlags = BitConverter.ToInt32(fileData, 80);
        int fourCC = BitConverter.ToInt32(fileData, 84);
        if ((pixelFlags & DDPF_FOURCC) != 0 || fourCC != 0)
            return false;

        int bitCount = BitConverter.ToInt32(fileData, 88);
        uint rMask = BitConverter.ToUInt32(fileData, 92);
        uint gMask = BitConverter.ToUInt32(fileData, 96);
        uint bMask = BitConverter.ToUInt32(fileData, 100);
        uint aMask = BitConverter.ToUInt32(fileData, 104);
        bool standard32 = (pixelFlags & DDPF_RGB) != 0 && bitCount == 32 &&
            rMask == 0x00FF0000 && gMask == 0x0000FF00 && bMask == 0x000000FF &&
            (aMask == 0 || aMask == 0xFF000000);
        return !standard32;
    }

    /// <summary>
    /// Classifies the DDS pixel format. Legacy uncompressed formats (valid in real Warband
    /// textures, e.g. A8R8G8B8 UI icons or L16 skyboxes) are accepted instead of being
    /// reported as unsupported just because their fourCC is zero.
    /// </summary>
    public static string GetDDSFormat(byte[] fileData)
    {
        if (fileData == null || fileData.Length < 128)
            return "UNKNOWN";

        int pixelFlags = BitConverter.ToInt32(fileData, 80);
        int fourCC = BitConverter.ToInt32(fileData, 84);
        int bitCount = BitConverter.ToInt32(fileData, 88);
        uint rMask = BitConverter.ToUInt32(fileData, 92);
        uint gMask = BitConverter.ToUInt32(fileData, 96);
        uint bMask = BitConverter.ToUInt32(fileData, 100);
        uint aMask = BitConverter.ToUInt32(fileData, 104);

        if ((pixelFlags & DDPF_FOURCC) != 0 || fourCC != 0)
        {
            switch (fourCC)
            {
                case 0x31545844: return "DXT1"; // "DXT1"
                case 0x33545844: return "DXT3"; // "DXT3"
                case 0x35545844: return "DXT5"; // "DXT5"
                case 0x30315844: return "BC1";  // "DX10" header with BC1? kept for compatibility
                case 0x30325844: return "BC2";
                case 0x30335844: return "BC3";
                default: return "UNKNOWN";
            }
        }

        bool hasAlpha = (pixelFlags & DDPF_ALPHAPIXELS) != 0 && aMask != 0;
        if ((pixelFlags & DDPF_RGB) != 0)
        {
            if (bitCount == 32)
            {
                if (rMask == 0x00FF0000 && gMask == 0x0000FF00 && bMask == 0x000000FF)
                    return hasAlpha ? "A8R8G8B8" : "X8R8G8B8";
                if (rMask == 0x000000FF && gMask == 0x0000FF00 && bMask == 0x00FF0000)
                    return hasAlpha ? "A8B8G8R8" : "X8B8G8R8";
                return hasAlpha ? "RGBA32" : "RGBX32";
            }
            if (bitCount == 24)
                return "RGB24";
            if (bitCount == 16)
            {
                if (rMask == 0xF800 && gMask == 0x07E0 && bMask == 0x001F)
                    return "R5G6B5";
                if (rMask == 0x7C00 && gMask == 0x03E0 && bMask == 0x001F)
                    return hasAlpha && aMask == 0x8000 ? "A1R5G5B5" : "X1R5G5B5";
                if (rMask == 0x0F00 && gMask == 0x00F0 && bMask == 0x000F)
                    return hasAlpha && aMask == 0xF000 ? "A4R4G4B4" : "X4R4G4B4";
                return "RGB16";
            }
            return "UNKNOWN";
        }

        if ((pixelFlags & DDPF_LUMINANCE) != 0)
        {
            if (bitCount == 8)
                return hasAlpha ? "A8L8" : "L8";
            if (bitCount == 16)
                return hasAlpha ? "A8L8" : "L16";
            return "UNKNOWN";
        }

        if ((pixelFlags & DDPF_PALETTEINDEXED8) != 0 && bitCount == 8)
            return "P8";

        return "UNKNOWN";
    }
}
