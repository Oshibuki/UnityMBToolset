# Linux port notes

This directory contains the Linux-native rebuild of the repository's
`Assets/MBEditor/ExternalTools/TerrainGenerator/TerrainGenerator.exe`.

## Upstream core

- Source: <https://github.com/Swyter/warband-terraingen>
- Pinned commit: `41e221857a55219d1e9ba01f08d255cc0fd5fc2d`
- Upstream files kept close to original:
  `TerrainGenerator.{cpp,h}`, `Perlin.{cpp,h}`, `Utils.{cpp,h}`,
  `Vector2.{cpp,h}`, `Vector4.{cpp,h}`, `README.md`.
- The upstream repository has **no LICENSE file**; its README credits
  `@cmpxchg8b` / Swyter. See `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md`
  for the licensing caveat and the Windows-exe extension provenance.

## Locally added for this toolset

The public upstream core only implements terrain generation (heightmap,
normals, layers). The Windows exe in this repository additionally ships:

- the CLI argument parser and console output;
- exporters (`heightmap.txt`, `normals.txt`, `layers_info.txt`,
  `region_config.txt`, `tlt_*.txt`);
- flora generation (`--flora`, `--flora-db`, `--flora-json`, `--flora-csv`,
  `--all`).

No source for those extensions is publicly available. They were reconstructed
for this port by observing the original Windows exe under Wine and examining
its disassembly, then checked against Wine baselines on synthetic fixtures.
See `Exporter.*`, `FloraGenerator.*`, and `main.cpp`.

## Linux-specific differences

- Removed Windows-only headers/calls; standard C++17 + libstdc++ only.
- `m_positionNoiseRandomness` is deterministically zero-initialized (the
  original leaves it zero-initialized in practice for this code path).
- Standard-library transcendental functions are used; a small print/rounding
  difference on some floats is expected and covered by the baseline tolerances.
- Output uses LF newlines (the Windows exe writes CRLF; compare tools
  normalize newlines).

## Build

```bash
bash scripts/linux/build_terraingen.sh
```

Runtime dependencies: libstdc++, libm, libgcc_s, libc.
