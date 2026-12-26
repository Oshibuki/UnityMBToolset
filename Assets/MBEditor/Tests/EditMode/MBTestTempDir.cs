using System;
using System.IO;

/// <summary>
/// Creates a unique temp directory under Path.GetTempPath() and removes it on Dispose.
/// </summary>
public sealed class MBTestTempDir : IDisposable
{
    public string Root { get; }

    public MBTestTempDir(string prefix = "umb-test-")
    {
        Root = Path.Combine(Path.GetTempPath(), prefix + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(Root);
    }

    public string Combine(string relative)
    {
        return Path.Combine(Root, relative);
    }

    public void Dispose()
    {
        try
        {
            if (!Directory.Exists(Root))
                return;

            foreach (string file in Directory.GetFiles(Root, "*", SearchOption.AllDirectories))
                MBFileSystemUtil.ClearReadOnlyAttribute(file);

            Directory.Delete(Root, true);
        }
        catch (Exception)
        {
        }
    }
}
