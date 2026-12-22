#!/bin/bash
# Runs one e2e file inside a debian:trixie container, in the environment of issue #635 (Codex Cloud: Debian 13, no display, a read-only home).
#
#   docker run --rm --privileged --volume "$PWD:/work:ro" --workdir /work debian:trixie@sha256:... \
#       bash scripts/ci_pid_namespaces_in_debian.sh tests/test_sessions_in_other_pid_namespaces_e2e.py
#
# user-install.yml (job pid-namespaces) is the only caller. What it needs from the container, and why:
#   * root and --privileged: `unshare --pid --fork --mount-proc` makes a pid namespace and mounts a /proc of its own (Docker's default seccomp profile and its
#     masked /proc refuse both), and the read-only HOME below is a bind mount;
#   * the checkout mounted read-only: nothing here writes to it (pytest's cache is off, the test's workspace is a directory of the container).
#
# The apt of this script reads Debian's archive: the Debian image is not the Ubuntu runner, so the linux-deps repository of the other jobs (Ubuntu's closure)
# does not apply to it. The harness is the one of the install job: pytest and uv from the hashed lock, into a venv of the container (Debian's python is
# managed by apt: pip does not write to it), and neither of our two packages: the test installs the published one itself, with uv, into a venv of its own.
set -euo pipefail

test_file="${1:?the e2e file to run}"

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
# The libraries the engine links (GTK and its closure, D-Bus, ALSA, X) so that a headless Firefox starts with no display server; util-linux has `unshare`.
apt-get install -y -qq --no-install-recommends \
    ca-certificates python3 python3-venv util-linux \
    libgtk-3-0t64 libdbus-glib-1-2 libasound2t64 libx11-xcb1 libxtst6 libxt6t64

python3 -m venv /opt/harness
/opt/harness/bin/python -m pip install --disable-pip-version-check --quiet --require-hashes -r ci/py-lock/gate.txt

# HOME: a directory nothing can write to (a read-only mount, so root cannot either), as in the sandbox of the report.
mkdir -p /home/sandbox
mount --bind /home/sandbox /home/sandbox
mount -o remount,ro,bind /home/sandbox
export HOME=/home/sandbox

# No display of any kind: not set, and no server installed.
unset DISPLAY WAYLAND_DISPLAY XAUTHORITY

exec /opt/harness/bin/python -m pytest "$test_file" -m e2e -o addopts="" -p no:cacheprovider -v -rs
