#
# PartCAD, 2026
#
# Licensed under Apache License, Version 2.0.
#
"""PrusaSlicer as the route a printed part is printed with (see this package's `partcad.yaml`).

PartCAD hands it a printed part's design and its printer -- the `fff:` subsection
of the part's `manufacturing:`, already numbers (see `slicer.Job`) -- and it
hands back the G-code PrusaSlicer writes for them:

    the design  --  slicer.write_mesh  -->  model.stl
    the printer --  settings()         -->  job.ini, over the package's 'profile'
    prusa-slicer --export-gcode        -->  the route

What the part states is what it is printed with: its line, its layer, its walls
and skins, its infill, its speed, how its printer travels, accelerates and
jerks. What it does not state is PrusaSlicer's to decide, from the profile the
package names ('profile:', a config PrusaSlicer exported) or from its own
defaults: temperatures, cooling, retraction, the bed, a slower first layer.
Nothing is assumed here in their place.

Support is always on, whatever the profile says: this package declares
`maxOverhangArea: .inf` -- it supports whatever hangs -- and PartCAD's
`printability` check judges a part's overhangs by that declaration.
"""

import os
import re
import sys
import tempfile

# PartCAD runs this script by its path, not as a module of a package, and puts
# neither its directory nor the package's on 'sys.path': so the sibling below
# is found by putting this file's directory there.
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import slicer  # noqa: E402

# Where PrusaSlicer is looked for: its executable's names, on the PATH and then
# where its packages and installers put it, and the variable that overrides both.
NAMES = ("prusa-slicer", "PrusaSlicer", "prusa-slicer-console", "PrusaSlicer-console")
DIRECTORIES = (
    "/usr/bin",
    "/usr/local/bin",
    "/opt/PrusaSlicer",
    "/opt/PrusaSlicer/bin",
    "/Applications/PrusaSlicer.app/Contents/MacOS",
    "C:\\Program Files\\Prusa3D\\PrusaSlicer",
)
ENV = "PARTCAD_PRUSA_SLICER"
ADVICE = (
    "Run where a container runtime is available, which gets the image this package's 'dockerImage:' names, "
    "with PrusaSlicer in it; or install PrusaSlicer here (https://www.prusa3d.com/prusaslicer/, or your "
    "distribution's 'prusa-slicer' package), or point %s at its executable." % ENV
)

# PartCAD's infill patterns, as PrusaSlicer names them. A pattern PartCAD's own
# route does not draw is handed over as written: PrusaSlicer draws more, and
# refuses a name it does not know.
PATTERNS = {"rectilinear": "rectilinear", "grid": "grid", "lines": "line", "concentric": "concentric"}

# Every width PrusaSlicer extrudes at: one line width, as PartCAD's printer lays.
WIDTHS = (
    "extrusion_width",
    "first_layer_extrusion_width",
    "perimeter_extrusion_width",
    "external_perimeter_extrusion_width",
    "infill_extrusion_width",
    "solid_infill_extrusion_width",
    "top_infill_extrusion_width",
    "support_material_extrusion_width",
)

# Every speed it extrudes at, but the first layer's, which a profile slows for
# adhesion: one speed, as PartCAD's printer prints at ('feed').
SPEEDS = (
    "perimeter_speed",
    "small_perimeter_speed",
    "external_perimeter_speed",
    "infill_speed",
    "solid_infill_speed",
    "top_solid_infill_speed",
    "gap_fill_speed",
    "bridge_speed",
    "support_material_speed",
    "support_material_interface_speed",
    "ironing_speed",
    "max_print_speed",
)

# The machine limits PrusaSlicer writes into the program (M201, M204) and times
# it by, from the printer's acceleration.
ACCELERATIONS = (
    "default_acceleration",
    "machine_max_acceleration_extruding",
    "machine_max_acceleration_retracting",
    "machine_max_acceleration_travel",
    "machine_max_acceleration_x",
    "machine_max_acceleration_y",
)

# The request key naming a PrusaSlicer config in the part's package.
PROFILE_KEY = "profile"


def settings(job: slicer.Job) -> dict:
    """What the part states, as PrusaSlicer's settings; and support, always on."""
    said = {}
    if job.layer_height is not None:
        said["layer_height"] = job.layer_height
        said["first_layer_height"] = job.layer_height
    if job.nozzle is not None:
        said["nozzle_diameter"] = job.nozzle
    if job.filament is not None:
        said["filament_diameter"] = job.filament
    if job.line_width is not None:
        for key in WIDTHS:
            said[key] = job.line_width
    if job.walls is not None:
        said["perimeters"] = job.walls
    if job.top_layers is not None:
        said["top_solid_layers"] = job.top_layers
    if job.bottom_layers is not None:
        said["bottom_solid_layers"] = job.bottom_layers
    if job.infill is not None:
        said["fill_density"] = "%s%%" % _number(job.infill * 100.0)
    if job.pattern is not None:
        said["fill_pattern"] = PATTERNS.get(job.pattern, job.pattern)
    if job.speed is not None:
        for key in SPEEDS:
            said[key] = job.speed
    if job.travel is not None:
        said["travel_speed"] = job.travel
        said["machine_max_feedrate_x"] = max(job.travel, job.speed or 0.0)
        said["machine_max_feedrate_y"] = max(job.travel, job.speed or 0.0)
    if job.acceleration is not None:
        for key in ACCELERATIONS:
            said[key] = job.acceleration
    if job.jerk is not None:
        said["machine_max_jerk_x"] = job.jerk
        said["machine_max_jerk_y"] = job.jerk
    if job.acceleration is not None or job.jerk is not None or job.travel is not None:
        # Written into the program, so the printer runs it at the limits it
        # was sliced and timed at.
        said["machine_limits_usage"] = "emit_to_gcode"
    # What 'maxOverhangArea: .inf' promises.
    said["support_material"] = 1
    said["support_material_auto"] = 1
    return said


def _number(value) -> str:
    return ("%.6f" % value).rstrip("0").rstrip(".")


def config_text(said: dict) -> str:
    """A PrusaSlicer config: 'key = value', one to a line."""
    lines = ["# What the part's printer states, written by PartCAD's PrusaSlicer route."]
    for key, value in said.items():
        lines.append("%s = %s" % (key, _number(value) if isinstance(value, float) else value))
    return "\n".join(lines) + "\n"


def profile(request: dict):
    """The PrusaSlicer config the package names ('profile:'), as a path; None where it names none.

    Read from the part's package and never from outside it.
    """
    named = request.get(PROFILE_KEY)
    if not named:
        return None
    if isinstance(named, dict):
        named = named.get("path")
    package = request.get("package_dir") or os.getcwd()
    path = os.path.abspath(os.path.join(package, str(named)))
    root = os.path.abspath(package)
    if os.path.commonpath([root, path]) != root:
        raise ValueError("'%s' names a file outside the part's package: %s" % (PROFILE_KEY, named))
    if not os.path.isfile(path):
        raise ValueError("'%s' names no file: %s" % (PROFILE_KEY, path))
    return path


_TIME = re.compile(r"(\d+)\s*([dhms])")


def estimate(text: str):
    """PrusaSlicer's own estimate of the program's time, in seconds; None where it wrote none."""
    found = re.search(r"^; estimated printing time \(normal mode\) = (.+)$", text, re.MULTILINE)
    if not found:
        return None
    seconds = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return float(sum(int(amount) * seconds[unit] for amount, unit in _TIME.findall(found.group(1))))


def _header(text: str, key: str):
    found = re.search(r"^; %s = ([-+0-9.eE]+)\s*$" % re.escape(key), text, re.MULTILINE)
    return float(found.group(1)) if found else None


def version(text: str):
    """The PrusaSlicer that wrote the program, from its first line."""
    found = re.search(r"generated by (PrusaSlicer[^ ]* [^ ]+)", text[:400])
    return found.group(1) if found else "PrusaSlicer"


def reproducible(path: str) -> None:
    """Take the clock out of the program, for a file a repository keeps (the request's 'reproducible')."""
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    text = re.sub(r"^(; generated by \S+ \S+) on .*$", r"\1", text, count=1, flags=re.MULTILINE)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def process(path, request):
    """Write the G-code PrusaSlicer slices the part into, and say what it came to.

    Returns:
        `slicer.answer`: 'stats' with the program's 'layers', 'filament_length'
        and 'cut_length' read off its moves, the filament's 'volume' (mm³),
        PrusaSlicer's own estimate of its time ('slicer_estimate', seconds) and
        which PrusaSlicer wrote it. PartCAD times it again with its own
        estimator, as it times every printer's route.
    """
    try:
        if str(request.get("machine") or "fff").lower() != "fff":
            raise ValueError("PrusaSlicer slices for a filament printer, not a '%s'" % request.get("machine"))
        job = slicer.Job(request)
        executable = slicer.find(NAMES, DIRECTORIES, ENV, ADVICE)
        loaded = profile(request)
        with tempfile.TemporaryDirectory(prefix="partcad-prusaslicer-") as work:
            model = os.path.join(work, "model.stl")
            slicer.write_mesh(request["wrapped"], job.axis, model)
            job_ini = os.path.join(work, "job.ini")
            with open(job_ini, "w", encoding="utf-8") as f:
                f.write(config_text(settings(job)))
            argv = [executable, "--export-gcode"]
            if loaded:
                argv += ["--load", loaded]
            argv += ["--load", job_ini, "--output", path, model]
            slicer.run(argv, cwd=work)
        if not os.path.exists(path):
            raise slicer.SlicerFailed("PrusaSlicer finished and wrote no program")
        if request.get("reproducible"):
            reproducible(path)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        stats = {"machine": "fff", "operation": "print"}
        stats.update(slicer.program_stats(path))
        # From the length and the diameter rather than PrusaSlicer's
        # "filament used [cm3]", which it rounds to a hundredth of a cm³.
        diameter = job.filament if job.filament is not None else _header(text, "filament_diameter")
        volume = slicer.filament_volume(stats["filament_length"], diameter)
        if volume is not None:
            stats["volume"] = volume
        stats["slicer"] = version(text)
        stats["slicer_estimate"] = estimate(text)
        return slicer.answer(stats)
    except Exception as e:  # one part's failure must not stop a run over a package
        return slicer.refusal(e)
