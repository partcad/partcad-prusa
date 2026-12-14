#
# PartCAD, 2026
#
# Licensed under Apache License, Version 2.0.
#
"""PrusaSlicer as a printed part's route: what it is told, and what it writes.

The settings are checked as text; the slices are PrusaSlicer's own, run where
it is installed (PARTCAD_PRUSA_SLICER, the PATH, or this package's image) and
skipped where it is not. The parts are OCP solids, which is what PartCAD hands
a route ('request["wrapped"]').
"""

import re

import cam_prusaslicer as prusa
import pytest
import slicer

# What PartCAD hands a printer's route, as a request carries it: an Original
# Prusa i3 MK3S at its 0.20mm QUALITY profile's figures (feeds in mm/min).
REQUEST = {
    "machine": "fff",
    "layerHeight": 0.2,
    "lineWidth": 0.45,
    "nozzle": 0.4,
    "filament": 1.75,
    "walls": 2,
    "topLayers": 5,
    "bottomLayers": 4,
    "infill": 0.15,
    "infillPattern": "grid",
    "feed": 2700.0,
    "travel": 10800.0,
    "acceleration": 1000.0,
    "jerk": 480.0,
    "tool_axis_vector": [0.0, 0.0, -1.0],
}


def _installed():
    try:
        return slicer.find(prusa.NAMES, prusa.DIRECTORIES, prusa.ENV)
    except slicer.SlicerMissing:
        return None


needs_prusaslicer = pytest.mark.skipif(_installed() is None, reason="PrusaSlicer is not installed here")


def test_what_the_part_states_is_what_prusaslicer_is_told():
    said = prusa.settings(slicer.Job(REQUEST))
    assert said["layer_height"] == said["first_layer_height"] == 0.2
    assert (said["nozzle_diameter"], said["filament_diameter"]) == (0.4, 1.75)
    assert all(said[key] == 0.45 for key in prusa.WIDTHS)
    assert (said["perimeters"], said["top_solid_layers"], said["bottom_solid_layers"]) == (2, 5, 4)
    assert (said["fill_density"], said["fill_pattern"]) == ("15%", "grid")
    assert all(said[key] == 45.0 for key in prusa.SPEEDS)
    assert said["travel_speed"] == 180.0
    assert all(said[key] == 1000.0 for key in prusa.ACCELERATIONS)
    assert (said["machine_max_jerk_x"], said["machine_max_jerk_y"]) == (8.0, 8.0)
    assert said["machine_limits_usage"] == "emit_to_gcode"
    assert (said["support_material"], said["support_material_auto"]) == (1, 1)


def test_what_the_part_does_not_state_is_left_to_the_profile_and_support_is_always_on():
    assert prusa.settings(slicer.Job({"machine": "fff"})) == {"support_material": 1, "support_material_auto": 1}


def test_partcad_s_patterns_are_prusaslicer_s_and_others_pass_through():
    assert prusa.settings(slicer.Job({"infillPattern": "lines"}))["fill_pattern"] == "line"
    assert prusa.settings(slicer.Job({"infillPattern": "gyroid"}))["fill_pattern"] == "gyroid"


def test_the_config_is_one_setting_to_a_line():
    text = prusa.config_text({"layer_height": 0.2, "fill_density": "15%", "perimeters": 2, "travel_speed": 180.0})
    assert text.splitlines()[1:] == ["layer_height = 0.2", "fill_density = 15%", "perimeters = 2", "travel_speed = 180"]


def test_the_profile_is_a_file_of_the_part_s_package(tmp_path):
    (tmp_path / "mine.ini").write_text("temperature = 215\n")
    assert prusa.profile({"package_dir": str(tmp_path), "profile": "mine.ini"}) == str(tmp_path / "mine.ini")
    assert prusa.profile({"package_dir": str(tmp_path)}) is None
    with pytest.raises(ValueError, match="names a file outside the part's package"):
        prusa.profile({"package_dir": str(tmp_path), "profile": "../elsewhere.ini"})
    with pytest.raises(ValueError, match="names no file"):
        prusa.profile({"package_dir": str(tmp_path), "profile": "missing.ini"})


def test_prusaslicer_s_estimate_is_read_in_seconds():
    assert prusa.estimate("; estimated printing time (normal mode) = 1d 2h 3m 4s\n") == 93784.0
    assert prusa.estimate("; estimated printing time (normal mode) = 21m 22s\n") == 1282.0
    assert prusa.estimate("G1 X0\n") is None


def test_a_machine_that_is_not_a_printer_is_refused():
    said = prusa.process("/nowhere.gcode", {"machine": "cnc"})
    assert said == {"success": False, "exception": "PrusaSlicer slices for a filament printer, not a 'cnc'"}


def _box(x, y, z):
    pytest.importorskip("OCP")
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox

    return BRepPrimAPI_MakeBox(float(x), float(y), float(z)).Shape()


def _tee():
    """A T standing on its stem: a 10 x 10 x 10 stem under a 40 x 10 x 3 plate, which hangs 15 mm each side."""
    pytest.importorskip("OCP")
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt

    stem = BRepPrimAPI_MakeBox(gp_Pnt(15, 0, 0), 10.0, 10.0, 10.0).Shape()
    plate = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 10), 40.0, 10.0, 3.0).Shape()
    return BRepAlgoAPI_Fuse(stem, plate).Shape()


@needs_prusaslicer
def test_a_part_is_sliced_into_a_program_with_what_it_states(tmp_path):
    path = tmp_path / "box.gcode"
    said = prusa.process(str(path), dict(REQUEST, wrapped=_box(20, 20, 10)))
    assert said["success"] is True, said.get("exception")
    stats = said["stats"]
    assert stats["machine"] == "fff" and stats["operation"] == "print"
    assert stats["layers"] == 50
    assert stats["slicer"].startswith("PrusaSlicer")
    assert stats["slicer_estimate"] > 0
    assert stats["filament_length"] > 0
    assert stats["volume"] == pytest.approx(stats["filament_length"] * 3.14159265 * 0.875**2)
    text = path.read_text()
    assert re.search(r"^; layer_height = 0\.2$", text, re.MULTILINE)
    assert re.search(r"^; perimeters = 2$", text, re.MULTILINE)
    assert re.search(r"^; fill_density = 15%$", text, re.MULTILINE)
    # Written into the program, so the printer runs it at the limits it was timed at, in
    # whichever spelling the profile's firmware takes ('reprap' when there is none).
    assert re.search(r"^M204 .*\b[SP]1000\b", text, re.MULTILINE)


@needs_prusaslicer
def test_what_hangs_is_supported(tmp_path):
    path = tmp_path / "tee.gcode"
    said = prusa.process(str(path), dict(REQUEST, wrapped=_tee()))
    assert said["success"] is True, said.get("exception")
    assert ";TYPE:Support material" in path.read_text()


@needs_prusaslicer
def test_the_part_is_printed_along_its_axis(tmp_path):
    """A 10 x 10 x 30 post printed along +X lies down: 10 mm tall, 50 layers."""
    path = tmp_path / "post.gcode"
    said = prusa.process(str(path), dict(REQUEST, wrapped=_box(10, 10, 30), tool_axis_vector=[1.0, 0.0, 0.0]))
    assert said["success"] is True, said.get("exception")
    assert said["stats"]["layers"] == 50


@needs_prusaslicer
def test_the_profile_says_what_the_part_does_not(tmp_path):
    (tmp_path / "mine.ini").write_text(
        "gcode_flavor = marlin2\ntemperature = 215\nfirst_layer_temperature = 220\nlayer_height = 0.3\n"
    )
    path = tmp_path / "box.gcode"
    request = dict(REQUEST, wrapped=_box(20, 20, 4), package_dir=str(tmp_path), profile="mine.ini")
    said = prusa.process(str(path), request)
    assert said["success"] is True, said.get("exception")
    text = path.read_text()
    assert re.search(r"^M104 S215", text, re.MULTILINE)
    # The part's layer outranks the profile's.
    assert re.search(r"^; layer_height = 0\.2$", text, re.MULTILINE)
    # And its printer's limits are written in the profile's firmware's words.
    assert re.search(r"^M201 X1000 Y1000", text, re.MULTILINE)
    assert re.search(r"^M205 X8(\.00)? Y8(\.00)?", text, re.MULTILINE)


@needs_prusaslicer
def test_a_reproducible_program_carries_no_clock(tmp_path):
    path = tmp_path / "box.gcode"
    said = prusa.process(str(path), dict(REQUEST, wrapped=_box(10, 10, 2), reproducible=True))
    assert said["success"] is True, said.get("exception")
    first = path.read_text().splitlines()[0]
    assert first.startswith("; generated by PrusaSlicer") and " on " not in first


def test_a_missing_prusaslicer_is_a_refusal_naming_what_to_install(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.delenv(prusa.ENV, raising=False)
    monkeypatch.setattr(prusa, "DIRECTORIES", ())
    said = prusa.process(str(tmp_path / "x.gcode"), dict(REQUEST, wrapped=None))
    assert said["success"] is False
    assert said["exception"].startswith("prusa-slicer is not installed")
    assert "PARTCAD_PRUSA_SLICER" in said["exception"]
