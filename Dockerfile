# The runtime PrusaSlicer routes run in: PartCAD's Python base image, with
# PrusaSlicer in it.
#
# PartCAD runs this package's script in the `docker` sandbox wherever a
# container runtime answers, in the image `partcad.yaml` names as
# `dockerImage:`, and builds the sandbox's environment in it from
# `pythonRequirements:` -- so all this image adds is what pip cannot install:
# PrusaSlicer itself. See PartCAD's `tools/containers/README.md`, "Base image
# contract", for what a derived image may change (the packages in it) and may
# not (the service, the user, the allowlist).
#
# The tag it is published under is a digest of this file and the check below
# (`image-tag.sh`), and `partcad.yaml` pins that tag.

ARG PYTHON_VERSION=3.11
ARG ARCH=amd64
FROM ghcr.io/partcad/partcad-container-python:py${PYTHON_VERSION}-${ARCH}

LABEL partcad.image="1"
LABEL org.opencontainers.image.source="https://github.com/partcad/partcad-cam-prusaslicer"

USER root
ENV DEBIAN_FRONTEND=noninteractive

# PrusaSlicer from the distribution the base image is built on, for every
# architecture it builds for. Its command line slices headless; the GUI
# libraries it depends on come with it and are never opened. A distribution
# that has no 'prusa-slicer' says so here rather than in a user's route.
RUN apt-get update \
  && { apt-get install --yes --no-install-recommends prusa-slicer \
       || { echo "=== apt cannot install what this image is for ==="; \
            . /etc/os-release && echo "base: ${PRETTY_NAME}"; \
            apt-cache policy prusa-slicer || true; \
            exit 1; }; } \
  && rm -rf /var/lib/apt/lists/*

# Allowlisted, so a script run in this container may run it.
ENV PC_CONTAINER_ALLOWED_COMMANDS='{"python": "/usr/local/bin/python3", "prusa-slicer": "/usr/bin/prusa-slicer"}'

# The base image's contract check, and this image's own: that PrusaSlicer
# slices, headless, as the route will run it.
COPY verify_image.py /tmp/verify_image.py
RUN python3 /pc/verify.py \
  && python3 /tmp/verify_image.py \
  && rm /tmp/verify_image.py

USER pc
