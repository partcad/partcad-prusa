# partcad-cam-prusaslicer

A PartCAD package that prints a part with [PrusaSlicer](https://www.prusa3d.com/prusaslicer/):
`pc cam` writes the part's G-code with PrusaSlicer rather than with PartCAD's own route
(`//builtin/cam:gcode`), sliced with what the part's printer states and with support wherever
the print needs it.

Published in the PartCAD index as `//pub/feature/cam/prusaslicer` (once it is: see PartCAD's
`incubator/README.md`).

## Using it

A printed part names it as the implementation of its route:

```yaml
parts:
  bracket:
    properties:
      material: //pub/std/manufacturing/material/plastic:pla
    manufacturing:
      method: additive
      source: bracket-design
      fff:
        implementation: //pub/feature/cam/prusaslicer:gcode
        layerHeight: 0.2 mm
        lineWidth: 0.45 mm
        walls: 2
        infill: 15%
        feed: 45 mm/s
        travel: 180 mm/s
        acceleration: 1000 mm/s^2
        jerk: 8 mm/s
```

```shell
pc cam bracket                                             # bracket.gcode, by PrusaSlicer
pc cam -i //pub/feature/cam/prusaslicer:gcode bracket      # the same, for one run
```

**What the part states is what it is printed with**: its line, its layer, its walls and skins,
its infill and its pattern, its speed (every speed PrusaSlicer extrudes at but the first
layer's), and how its printer travels, accelerates and jerks -- written into the program as the
machine limits (`machine_limits_usage = emit_to_gcode`), so the printer runs it at the limits
it was sliced and timed at.

**What it does not state is PrusaSlicer's to decide**: temperatures, cooling, retraction, the
bed, the firmware's flavour, a slower first layer. Name a PrusaSlicer config of the package's
own (*File > Export > Export Config*) and it is sliced under the part's settings:

```yaml
cam:
  gcode:
    profile: mk3s.ini           # a file of this package, for every part it prints
```

With none, PrusaSlicer's own defaults are used, and nothing is assumed here in their place.

**Support is always on**, whatever a profile says. This package declares
`maxOverhangArea: .inf` -- its routes print whatever hangs -- and PartCAD's `printability` check
reads that declaration: a part routed here is warned of no overhang, where the same part routed
by PartCAD's own route, which lays no support, is.

## Where PrusaSlicer comes from

- In PartCAD's `docker` sandbox -- the default wherever a container runtime answers -- from this
  repository's image (`Dockerfile`): PartCAD's Python base image with Debian's `prusa-slicer`,
  checked at build time by slicing a cube (`verify_image.py`), and pinned in `partcad.yaml` at
  the tag `./image-tag.sh` prints. `.github/workflows/image.yml` builds and publishes it.
- Anywhere else, the machine's own: on the `PATH` (`prusa-slicer`, `PrusaSlicer`), where its
  installers put it, or wherever `PARTCAD_PRUSA_SLICER` points. A machine with none is told what
  to install.

## What it reports

`pc cam --json` reports PrusaSlicer's program's `layers`, the `filament_length` it feeds and the
`volume` of that filament (mm³, which at the material's density is what the print weighs), the
`cut_length` it extrudes along, PrusaSlicer's own estimate of its time (`slicer_estimate`,
seconds) and which PrusaSlicer wrote it. PartCAD times the program with its own estimator too
(`print_time`), as it times every printer's route.
`pc qual test -f print` times this program, supports and all, for a part routed here (`prints in
about ... on its router's program (...)`), where it would otherwise time PartCAD's own route.

## Tests

```shell
pytest -c /dev/null --rootdir . .
```

The settings are checked as text everywhere; the slices run where PrusaSlicer is installed and
are skipped where it is not. `.github/workflows/test.yml` runs them against the PrusaSlicer
Ubuntu ships.

`slicer.py`, `conftest.py` and `test_slicer.py` are shared by every slicer package, byte for
byte: edit them in PartCAD's `incubator/_shared_slicer/` and run its `copy.sh`; `slicer.sha256`
is what that wrote, and a test holds this copy to it.
