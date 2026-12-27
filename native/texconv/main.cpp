// Linux-native texconv subset for UnityMBToolset.
// Uses DirectXTex (MIT, commit pinned in PROVENANCE.md) to reproduce the exact
// operations used by DDSProccesHelpers.cs / TerrainPalleteHelpers.cs:
//   texconv -m N -keepcoverage 1.0 -y -o <dir> <file.dds>
//   texconv -w W -h H -keepcoverage 1.0 -y -o <dir> <file.dds>
//   texconv <file.dds> -ft png -srgb -y -o <dir> -nologo
// The processing sequence mirrors Texconv/texconv.cpp (DirectXTex oct2024).

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

#include "DirectXTex.h"
#include <png.h>

namespace fs = std::filesystem;
using namespace DirectX;

static size_t CountMips(size_t width, size_t height) noexcept
{
    size_t mipLevels = 1;
    while (height > 1 || width > 1)
    {
        if (height > 1)
            height >>= 1;
        if (width > 1)
            width >>= 1;
        ++mipLevels;
    }
    return mipLevels;
}

// Default-filter (no -if) behaviour observed in the Windows texconv.exe baseline.
// On Windows texconv delegates default resizing/mip generation to WIC Fant; the
// Wine WIC bitmap scaler only implements NearestNeighbor and falls back to it
// for every other mode, with top-left integer sampling:
//   src = (dst * srcSize) / dstSize
// Reproducing that mapping makes the Linux tool byte-compatible with the
// committed Windows baseline for the default invocation used by the C# callers.
// Formats for which Wine's WIC bitmap scaler is selected by upstream texconv
// (32bpp RGBA/BGRA); DirectXTex built-in filters are used for formats WIC cannot map.
static bool IsNearestBaselineFormat(DXGI_FORMAT format) noexcept
{
    return format == DXGI_FORMAT_R8G8B8A8_UNORM || format == DXGI_FORMAT_B8G8R8A8_UNORM;
}

static HRESULT CopyNearestBaseline(const Image& src, const Image& dst)
{
    if (src.format != dst.format || !IsNearestBaselineFormat(src.format))
        return E_NOTIMPL;
    const size_t bpp = 4;
    for (size_t y = 0; y < dst.height; ++y)
    {
        const size_t sy = std::min(src.height - 1, (y * src.height) / dst.height);
        const uint8_t* srow = src.pixels + sy * src.rowPitch;
        uint8_t* drow = dst.pixels + y * dst.rowPitch;
        for (size_t x = 0; x < dst.width; ++x)
        {
            const size_t sx = std::min(src.width - 1, (x * src.width) / dst.width);
            memcpy(drow + x * bpp, srow + sx * bpp, bpp);
        }
    }
    return S_OK;
}

static HRESULT ResizeNearestBaseline(const Image* srcImages, size_t nimages, const TexMetadata& metadata,
                                     size_t width, size_t height, ScratchImage& result)
{
    UNREFERENCED_PARAMETER(nimages);
    TexMetadata mdata = metadata;
    mdata.width = width;
    mdata.height = height;
    mdata.mipLevels = 1;
    HRESULT hr = result.Initialize(mdata);
    if (FAILED(hr))
        return hr;
    for (size_t item = 0; item < mdata.arraySize; ++item)
    {
        const Image* src = &srcImages[item];
        const Image* dst = result.GetImage(0, item, 0);
        hr = CopyNearestBaseline(*src, *dst);
        if (FAILED(hr))
            return hr;
    }
    return S_OK;
}

static HRESULT GenerateMipMapsNearestBaseline(const Image& baseImage, size_t levels, ScratchImage& mipChain)
{
    const size_t mipLevels = (levels == 0) ? CountMips(baseImage.width, baseImage.height)
                                           : std::min(levels, CountMips(baseImage.width, baseImage.height));
    TexMetadata mdata;
    memset(&mdata, 0, sizeof(mdata));
    mdata.width = baseImage.width;
    mdata.height = baseImage.height;
    mdata.depth = 1;
    mdata.arraySize = 1;
    mdata.mipLevels = mipLevels;
    mdata.format = baseImage.format;
    mdata.dimension = TEX_DIMENSION_TEXTURE2D;

    HRESULT hr = mipChain.Initialize(mdata);
    if (FAILED(hr))
        return hr;

    const Image* img0 = mipChain.GetImage(0, 0, 0);
    for (size_t y = 0; y < baseImage.height; ++y)
        memcpy(img0->pixels + y * img0->rowPitch, baseImage.pixels + y * baseImage.rowPitch,
               std::min(img0->rowPitch, baseImage.rowPitch));

    size_t width = baseImage.width;
    size_t height = baseImage.height;
    for (size_t level = 1; level < mipLevels; ++level)
    {
        if (width > 1) width >>= 1;
        if (height > 1) height >>= 1;
        const Image* img = mipChain.GetImage(level, 0, 0);
        if (!img)
            return E_POINTER;
        hr = CopyNearestBaseline(baseImage, *img);
        if (FAILED(hr))
            return hr;
    }
    return S_OK;
}

static bool ReadFileBytes(const fs::path& path, std::vector<uint8_t>& out)
{
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in)
        return false;
    std::streamsize size = in.tellg();
    if (size <= 0)
        return false;
    in.seekg(0, std::ios::beg);
    out.resize(static_cast<size_t>(size));
    return static_cast<bool>(in.read(reinterpret_cast<char*>(out.data()), size));
}

static bool WriteFileBytes(const fs::path& path, const uint8_t* data, size_t size)
{
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out)
        return false;
    out.write(reinterpret_cast<const char*>(data), static_cast<std::streamsize>(size));
    return static_cast<bool>(out);
}

static bool SavePngRgba8(const fs::path& path, const Image& img)
{
    if (img.format != DXGI_FORMAT_R8G8B8A8_UNORM)
    {
        std::cerr << "texconv: unsupported PNG source format " << img.format << "\n";
        return false;
    }

    FILE* fp = fopen(path.c_str(), "wb");
    if (!fp)
        return false;

    png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, nullptr, nullptr, nullptr);
    if (!png)
    {
        fclose(fp);
        return false;
    }
    png_infop info = png_create_info_struct(png);
    if (!info)
    {
        png_destroy_write_struct(&png, nullptr);
        fclose(fp);
        return false;
    }
    if (setjmp(png_jmpbuf(png)))
    {
        png_destroy_write_struct(&png, &info);
        fclose(fp);
        return false;
    }

    png_init_io(png, fp);
    png_set_IHDR(png, info, static_cast<png_uint_32>(img.width), static_cast<png_uint_32>(img.height),
                 8, PNG_COLOR_TYPE_RGBA, PNG_INTERLACE_NONE,
                 PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
    png_write_info(png, info);

    std::vector<png_bytep> rows(img.height);
    for (size_t y = 0; y < img.height; ++y)
        rows[y] = const_cast<png_bytep>(img.pixels + y * img.rowPitch);
    png_write_image(png, rows.data());
    png_write_end(png, nullptr);

    png_destroy_write_struct(&png, &info);
    fclose(fp);
    return true;
}

static void PrintUsage(const char* argv0)
{
    std::cout << "Linux texconv (DirectXTex subset, UnityMBToolset)\n"
              << "Usage: " << argv0 << " [options] <file.dds>\n"
              << "  -w <n>            width for output\n"
              << "  -h <n>            height for output\n"
              << "  -m <n>            maximum mip levels for output\n"
              << "  -f <format>       pixel format for output (R8G8B8A8_UNORM)\n"
              << "  -keepcoverage <f> preserve alpha coverage reference (0..1)\n"
              << "  -ft <fmt>         output file type: dds (default) or png\n"
              << "  -srgb             sRGB filter mode (accepted for compatibility)\n"
              << "  -o <dir>          output directory\n"
              << "  -y                overwrite existing output\n"
              << "  -nologo           suppress banner\n";
}

static bool ParseUInt(const char* s, size_t& value)
{
    if (!s || !*s)
        return false;
    char* end = nullptr;
    unsigned long long v = strtoull(s, &end, 10);
    if (!end || *end != 0)
        return false;
    value = static_cast<size_t>(v);
    return true;
}

int main(int argc, char** argv)
{
    size_t width = 0;
    size_t height = 0;
    size_t mipLevels = 0;
    DXGI_FORMAT requestedFormat = DXGI_FORMAT_UNKNOWN;
    float preserveAlphaCoverageRef = 0.0f;
    TEX_FILTER_FLAGS dwFilter = TEX_FILTER_DEFAULT;
    TEX_FILTER_FLAGS dwSRGB = TEX_FILTER_DEFAULT;
    TEX_FILTER_FLAGS dwFilterOpts = TEX_FILTER_DEFAULT;
    bool overwrite = false;
    bool nologo = false;
    bool pngOutput = false;
    fs::path outputDir;
    std::string inputArg;

    for (int i = 1; i < argc; ++i)
    {
        std::string arg = argv[i];
        auto needValue = [&](const char* opt) -> const char* {
            if (i + 1 >= argc)
            {
                std::cerr << "texconv: missing value for " << opt << "\n";
                std::exit(1);
            }
            return argv[++i];
        };
        if (arg == "-w")
        {
            size_t v = 0;
            const char* s = needValue("-w");
            if (!ParseUInt(s, v)) { std::cerr << "texconv: invalid -w value: " << s << "\n"; return 1; }
            width = v;
        }
        else if (arg == "-h")
        {
            size_t v = 0;
            const char* s = needValue("-h");
            if (!ParseUInt(s, v)) { std::cerr << "texconv: invalid -h value: " << s << "\n"; return 1; }
            height = v;
        }
        else if (arg == "-m")
        {
            size_t v = 0;
            const char* s = needValue("-m");
            if (!ParseUInt(s, v)) { std::cerr << "texconv: invalid -m value: " << s << "\n"; return 1; }
            mipLevels = v;
        }
        else if (arg == "-f")
        {
            const char* s = needValue("-f");
            if (strcmp(s, "R8G8B8A8_UNORM") == 0)
                requestedFormat = DXGI_FORMAT_R8G8B8A8_UNORM;
            else if (strcmp(s, "B8G8R8A8_UNORM") == 0)
                requestedFormat = DXGI_FORMAT_B8G8R8A8_UNORM;
            else
            {
                std::cerr << "texconv: unsupported -f format (Linux subset): " << s << "\n";
                return 1;
            }
        }
        else if (arg == "-keepcoverage")
        {
            const char* s = needValue("-keepcoverage");
            char* end = nullptr;
            float f = strtof(s, &end);
            if (!end || *end != 0 || f < 0.0f || f > 1.0f)
            {
                std::cerr << "texconv: invalid -keepcoverage value: " << s << "\n";
                return 1;
            }
            preserveAlphaCoverageRef = f;
        }
        else if (arg == "-ft")
        {
            const char* s = needValue("-ft");
            if (strcmp(s, "png") == 0) pngOutput = true;
            else if (strcmp(s, "dds") == 0) pngOutput = false;
            else { std::cerr << "texconv: unsupported -ft value: " << s << "\n"; return 1; }
        }
        else if (arg == "-srgb")
        {
            dwSRGB |= TEX_FILTER_SRGB;
        }
        else if (arg == "-srgbi" || arg == "--srgb-in")
        {
            dwSRGB |= TEX_FILTER_SRGB_IN;
        }
        else if (arg == "-srgb-out" || arg == "--srgb-out")
        {
            dwSRGB |= TEX_FILTER_SRGB_OUT;
        }
        else if (arg == "-o")
        {
            outputDir = fs::path(needValue("-o"));
        }
        else if (arg == "-y" || arg == "--overwrite")
        {
            overwrite = true;
        }
        else if (arg == "-nologo")
        {
            nologo = true;
        }
        else if (arg == "--help")
        {
            PrintUsage(argv[0]);
            return 0;
        }
        else if (!arg.empty() && arg[0] == '-' && arg != "-")
        {
            std::cerr << "texconv: unsupported option (Linux subset): " << arg << "\n";
            return 1;
        }
        else
        {
            if (!inputArg.empty())
            {
                std::cerr << "texconv: only one input file is supported\n";
                return 1;
            }
            inputArg = arg;
        }
    }

    if (inputArg.empty())
    {
        PrintUsage(argv[0]);
        return 1;
    }
    if (!nologo)
        std::cout << "Linux texconv (DirectXTex " << "oct2024" << ")\n";

    if (pngOutput)
        mipLevels = 1;

    fs::path inPath(inputArg);
    std::vector<uint8_t> inputBytes;
    if (!ReadFileBytes(inPath, inputBytes))
    {
        std::cerr << "texconv: failed to read input: " << inPath.string() << "\n";
        return 1;
    }

    TexMetadata info;
    auto image = std::make_unique<ScratchImage>();
    HRESULT hr = LoadFromDDSMemory(inputBytes.data(), inputBytes.size(), DDS_FLAGS_NONE, &info, *image);
    if (FAILED(hr))
    {
        std::cerr << "texconv: failed to load DDS: " << inPath.string() << " (hr=" << std::hex << static_cast<unsigned long>(hr) << ")\n";
        return 1;
    }

    size_t tMips = (!mipLevels && info.mipLevels > 1) ? info.mipLevels : mipLevels;

    DXGI_FORMAT tformat = requestedFormat != DXGI_FORMAT_UNKNOWN ? requestedFormat : info.format;

    std::unique_ptr<ScratchImage> cimage;
    if (IsCompressed(info.format))
    {
        auto timage = std::make_unique<ScratchImage>();
        hr = Decompress(image->GetImages(), image->GetImageCount(), image->GetMetadata(), DXGI_FORMAT_UNKNOWN, *timage);
        if (FAILED(hr))
        {
            std::cerr << "texconv: failed to decompress input\n";
            return 1;
        }
        info.format = timage->GetMetadata().format;
        if (!pngOutput)
        {
            cimage.reset(image.release());
            image.reset(timage.release());
        }
        else
        {
            image.swap(timage);
        }
    }

    // --- Resize ---
    size_t twidth = (!width) ? info.width : width;
    size_t theight = (!height) ? info.height : height;
    if (info.width != twidth || info.height != theight)
    {
        auto timage = std::make_unique<ScratchImage>();
        if ((dwFilter & TEX_FILTER_MODE_MASK) == 0 && IsNearestBaselineFormat(info.format))
            hr = ResizeNearestBaseline(image->GetImages(), image->GetImageCount(), image->GetMetadata(),
                                       twidth, theight, *timage);
        else
            hr = Resize(image->GetImages(), image->GetImageCount(), image->GetMetadata(),
                        twidth, theight, dwFilter | dwFilterOpts, *timage);
        if (FAILED(hr))
        {
            std::cerr << "texconv: resize failed\n";
            return 1;
        }
        const TexMetadata& tinfo = timage->GetMetadata();
        info.width = tinfo.width;
        info.height = tinfo.height;
        info.mipLevels = 1;
        image.swap(timage);
        cimage.reset();

        if (tMips > 0)
        {
            const size_t maxMips = CountMips(info.width, info.height);
            if (tMips > maxMips)
                tMips = maxMips;
        }
    }

    // --- Determine whether preserve alpha coverage is required ---
    bool preserveAlphaCoverage = false;
    if (preserveAlphaCoverageRef > 0.0f && HasAlpha(info.format) && !image->IsAlphaAllOpaque())
        preserveAlphaCoverage = true;

    // --- Strip existing mip levels when regenerating ---
    if ((!tMips || info.mipLevels != tMips || preserveAlphaCoverage) && (info.mipLevels != 1))
    {
        TexMetadata mdata = info;
        mdata.mipLevels = 1;
        auto timage = std::make_unique<ScratchImage>();
        hr = timage->Initialize(mdata);
        if (FAILED(hr))
        {
            std::cerr << "texconv: failed to allocate single mip level\n";
            return 1;
        }
        for (size_t i = 0; i < info.arraySize; ++i)
        {
            hr = CopyRectangle(*image->GetImage(0, i, 0), Rect(0, 0, info.width, info.height),
                               *timage->GetImage(0, i, 0), TEX_FILTER_DEFAULT, 0, 0);
            if (FAILED(hr))
            {
                std::cerr << "texconv: failed to copy base mip level\n";
                return 1;
            }
        }
        image.swap(timage);
        info.mipLevels = 1;

        if (cimage && tMips == 1)
        {
            mdata = cimage->GetMetadata();
            mdata.mipLevels = 1;
            auto cbase = std::make_unique<ScratchImage>();
            hr = cbase->Initialize(mdata);
            if (FAILED(hr))
            {
                std::cerr << "texconv: failed to allocate compressed base\n";
                return 1;
            }
            for (size_t i = 0; i < mdata.arraySize; ++i)
            {
                const Image* simg = cimage->GetImage(0, i, 0);
                const Image* dimg = cbase->GetImage(0, i, 0);
                memcpy(dimg->pixels, simg->pixels, std::min(dimg->slicePitch, simg->slicePitch));
            }
            cimage.swap(cbase);
        }
        else
        {
            cimage.reset();
        }
    }

    // --- Generate mipmaps ---
    if ((!tMips || info.mipLevels != tMips) && (info.width > 1 || info.height > 1 || info.depth > 1))
    {
        auto timage = std::make_unique<ScratchImage>();
        if ((dwFilter & TEX_FILTER_MODE_MASK) == 0 && IsNearestBaselineFormat(info.format)
            && info.arraySize == 1 && info.dimension == TEX_DIMENSION_TEXTURE2D)
            hr = GenerateMipMapsNearestBaseline(*image->GetImage(0, 0, 0), tMips, *timage);
        else
            hr = GenerateMipMaps(image->GetImages(), image->GetImageCount(), image->GetMetadata(),
                                 dwFilter | dwFilterOpts, tMips, *timage);
        if (FAILED(hr))
        {
            std::cerr << "texconv: mipmap generation failed\n";
            return 1;
        }
        info.mipLevels = timage->GetMetadata().mipLevels;
        image.swap(timage);
        cimage.reset();
    }

    // --- Preserve mipmap alpha coverage ---
    if (preserveAlphaCoverage && info.mipLevels != 1 && info.dimension != TEX_DIMENSION_TEXTURE3D)
    {
        auto timage = std::make_unique<ScratchImage>();
        hr = timage->Initialize(image->GetMetadata());
        if (FAILED(hr))
        {
            std::cerr << "texconv: failed to allocate keepcoverage target\n";
            return 1;
        }
        const size_t items = image->GetMetadata().arraySize;
        for (size_t item = 0; item < items; ++item)
        {
            auto img = image->GetImage(0, item, 0);
            hr = ScaleMipMapsAlphaForCoverage(img, info.mipLevels, info, item,
                                              preserveAlphaCoverageRef, *timage);
            if (FAILED(hr))
            {
                std::cerr << "texconv: keepcoverage failed\n";
                return 1;
            }
        }
        image.swap(timage);
        cimage.reset();
    }

    // --- Compress back to the original DDS format ---
    if (!pngOutput)
    {
        if (IsCompressed(tformat))
        {
            if (cimage && cimage->GetMetadata().format == tformat)
            {
                image.reset(cimage.release());
                info.format = image->GetMetadata().format;
            }
            else
            {
                cimage.reset();
                const Image* img = image->GetImage(0, 0, 0);
                const size_t nimg = image->GetImageCount();
                auto timage = std::make_unique<ScratchImage>();
                TEX_COMPRESS_FLAGS cflags = TEX_COMPRESS_DEFAULT;
#ifdef _OPENMP
                cflags |= TEX_COMPRESS_PARALLEL;
#endif
                hr = Compress(img, nimg, info, tformat, cflags | dwSRGB,
                              TEX_THRESHOLD_DEFAULT, *timage);
                if (FAILED(hr))
                {
                    std::cerr << "texconv: compression failed\n";
                    return 1;
                }
                info.format = timage->GetMetadata().format;
                image.swap(timage);
            }
        }
    }
    // --- Convert to requested uncompressed output format ---
    if (!pngOutput && info.format != tformat)
    {
        auto converted = std::make_unique<ScratchImage>();
        hr = Convert(image->GetImages(), image->GetImageCount(), image->GetMetadata(),
                     tformat, TEX_FILTER_DEFAULT, 0.0f, *converted);
        if (FAILED(hr))
        {
            std::cerr << "texconv: format conversion failed\n";
            return 1;
        }
        image.swap(converted);
        info.format = image->GetMetadata().format;
        cimage.reset();
    }
    cimage.reset();

    // --- Set alpha mode (same logic as texconv) ---
    if (HasAlpha(info.format) && info.format != DXGI_FORMAT_A8_UNORM)
    {
        if (image->IsAlphaAllOpaque())
            info.SetAlphaMode(TEX_ALPHA_MODE_OPAQUE);
        else if (info.IsPMAlpha())
        {
            // keep premultiplied
        }
        else if (info.GetAlphaMode() == TEX_ALPHA_MODE_UNKNOWN)
            info.SetAlphaMode(TEX_ALPHA_MODE_STRAIGHT);
    }
    else
    {
        info.SetAlphaMode(TEX_ALPHA_MODE_UNKNOWN);
    }

    // --- Save ---
    fs::path destDir = outputDir.empty() ? inPath.parent_path() : outputDir;
    std::error_code ec;
    if (!destDir.empty())
        fs::create_directories(destDir, ec);
    fs::path dest = destDir / inPath.stem();
    dest += pngOutput ? ".png" : ".dds";

    if (!overwrite && fs::exists(dest))
    {
        std::cerr << "texconv: output file already exists (use -y to overwrite): " << dest.string() << "\n";
        return 1;
    }

    if (pngOutput)
    {
        if (info.mipLevels != 1)
        {
            // PNG output is always a single image (texconv forces mipLevels = 1 for non-DDS).
            std::cerr << "texconv: internal error: PNG output has multiple mips\n";
            return 1;
        }
        const Image* img = image->GetImage(0, 0, 0);
        if (!img)
        {
            std::cerr << "texconv: no image to write\n";
            return 1;
        }
        if (img->format != DXGI_FORMAT_R8G8B8A8_UNORM)
        {
            // The PNG writer stores RGBA8; legacy uncompressed DDS files load as
            // B8G8R8A8_UNORM (or other formats), so convert before encoding.
            auto converted = std::make_unique<ScratchImage>();
            hr = Convert(image->GetImages(), image->GetImageCount(), image->GetMetadata(),
                         DXGI_FORMAT_R8G8B8A8_UNORM, TEX_FILTER_DEFAULT, 0.0f, *converted);
            if (FAILED(hr))
            {
                std::cerr << "texconv: failed to convert image for PNG output\n";
                return 1;
            }
            image.swap(converted);
            img = image->GetImage(0, 0, 0);
            if (!img)
            {
                std::cerr << "texconv: no image to write\n";
                return 1;
            }
        }
        if (!SavePngRgba8(dest, *img))
        {
            std::cerr << "texconv: failed to write PNG: " << dest.string() << "\n";
            return 1;
        }
    }
    else
    {
        Blob blob;
        hr = SaveToDDSMemory(image->GetImages(), image->GetImageCount(), info,
                             DDS_FLAGS_NONE, blob);
        if (FAILED(hr))
        {
            std::cerr << "texconv: failed to encode DDS\n";
            return 1;
        }
        if (!WriteFileBytes(dest, static_cast<const uint8_t*>(blob.GetBufferPointer()), blob.GetBufferSize()))
        {
            std::cerr << "texconv: failed to write DDS: " << dest.string() << "\n";
            return 1;
        }
    }

    return 0;
}
