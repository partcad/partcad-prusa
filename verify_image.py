#!/usr/bin/env python3
#
# PartCAD, 2026
#
# Licensed under Apache License, Version 2.0.
#
"""Whether this image can slice a part the way the route slices one.

Run at build time, so that an image which cannot is never published: a 10 mm
cube, written as the ASCII STL a slicer reads, sliced headless by the
PrusaSlicer on this PATH into G-code that extrudes.
"""

import os
import shutil
import subprocess
import sys
import tempfile

CUBE = """solid cube
facet normal 0 0 -1
outer loop
vertex 0 0 0
vertex 10 10 0
vertex 10 0 0
endloop
endfacet
facet normal 0 0 -1
outer loop
vertex 0 0 0
vertex 0 10 0
vertex 10 10 0
endloop
endfacet
facet normal 0 0 1
outer loop
vertex 0 0 10
vertex 10 0 10
vertex 10 10 10
endloop
endfacet
facet normal 0 0 1
outer loop
vertex 0 0 10
vertex 10 10 10
vertex 0 10 10
endloop
endfacet
facet normal 0 -1 0
outer loop
vertex 0 0 0
vertex 10 0 0
vertex 10 0 10
endloop
endfacet
facet normal 0 -1 0
outer loop
vertex 0 0 0
vertex 10 0 10
vertex 0 0 10
endloop
endfacet
facet normal 0 1 0
outer loop
vertex 0 10 0
vertex 10 10 10
vertex 10 10 0
endloop
endfacet
facet normal 0 1 0
outer loop
vertex 0 10 0
vertex 0 10 10
vertex 10 10 10
endloop
endfacet
facet normal -1 0 0
outer loop
vertex 0 0 0
vertex 0 0 10
vertex 0 10 10
endloop
endfacet
facet normal -1 0 0
outer loop
vertex 0 0 0
vertex 0 10 10
vertex 0 10 0
endloop
endfacet
facet normal 1 0 0
outer loop
vertex 10 0 0
vertex 10 10 0
vertex 10 10 10
endloop
endfacet
facet normal 1 0 0
outer loop
vertex 10 0 0
vertex 10 10 10
vertex 10 0 10
endloop
endfacet
endsolid cube
"""


def main() -> int:
    executable = shutil.which("prusa-slicer")
    if executable is None:
        print("prusa-slicer is not on the PATH", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as work:
        model = os.path.join(work, "cube.stl")
        with open(model, "w") as f:
            f.write(CUBE)
        program = os.path.join(work, "cube.gcode")
        done = subprocess.run(
            [executable, "--export-gcode", "--output", program, model], capture_output=True, text=True, timeout=600
        )
        if done.returncode != 0 or not os.path.exists(program):
            print("prusa-slicer did not slice a cube:\n%s%s" % (done.stdout, done.stderr), file=sys.stderr)
            return 1
        with open(program) as f:
            text = f.read()
        if " E" not in text or "; estimated printing time" not in text:
            print("prusa-slicer's program for a cube extrudes nothing", file=sys.stderr)
            return 1
    print("prusa-slicer slices: %s" % executable)
    return 0


if __name__ == "__main__":
    sys.exit(main())
