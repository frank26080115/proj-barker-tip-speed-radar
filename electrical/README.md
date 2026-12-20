# Barker EAGLE exports

Save the design in EAGLE before exporting. These scripts use Windows, EAGLE 7.6
with eaglecon.exe, Python 3, gerbv, Pillow and CairoSVG with the Cairo runtime.

## Manufacturing

Double-click `mfg\generate_all.bat`. It runs `generate_gerbers.bat` followed
by `generate_bom_cpl.bat`. You can also run either step separately.

The scripts write these files under `electrical\mfg`.

- `gerbers-barker-YYYYMMDDHHMM.zip` contains the CAM outputs for fabrication.
- `gerbers\` contains loose CAM files, PCB previews and illustrations. This
  directory is regenerated. Keep hand-edited files elsewhere.
- `barker-bom.csv` is the shopping list.
- `barker-bom-jlc.csv` and `barker-cpl.csv` are the assembly exports.

Review missing LCSC numbers, hand-installed parts, mounting features and
placement rotations before ordering assembly.

## Schematic preview

Run this from the repository root to create `electrical\barker.sch_preview.pdf`.

```powershell
python tools\eagle_schematic_preview.py
```
