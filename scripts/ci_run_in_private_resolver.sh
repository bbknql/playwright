#!/bin/bash
# Runs a command as root with a PRIVATE /etc/resolv.conf: a mount namespace of its own, in which a copy of the file is mounted over the machine's.
#
# Why. The resolver trap of the e2e (tests/_leaks.py ResolverTrap) points /etc/resolv.conf at a counting resolver on 127.0.0.1:53 and puts the file back only when its
# `__exit__` runs. A pytest that is stuck and killed by the step's timeout never runs it: the machine's file stays on the trap, the agent of the runner can no longer resolve
# GitHub (`getaddrinfo EAI_AGAIN results-receiver.actions.githubusercontent.com`, jobs 156356711370, 156361100973, 156361259018), and the job that had finished its steps stays
# open until the platform cancels it at 45 minutes (job 156361259018: "Complete job" at 20:14:35, cancelled 20:46:07). With the namespace the file the trap rewrites is the copy:
# the machine's file and the runner's agent never see the trap, and a kill leaves nothing to put back (the namespace goes with its last process).
# What the browser reads does not change: it runs inside the namespace and reads the trap through the same path, /etc/resolv.conf.
#
# usage (as root): bash scripts/ci_run_in_private_resolver.sh COMMAND [ARGS...]
set -eu
if [ "${INVPW_PRIVATE_RESOLVER:-}" != 1 ]; then
  # `--propagation private`: nothing mounted in here reaches the machine's namespace.
  exec unshare --mount --propagation private env INVPW_PRIVATE_RESOLVER=1 bash "$0" "$@"
fi
copy="$(mktemp /tmp/private-resolv.conf.XXXXXX)"
# `cat` follows the symlink the file usually is (systemd-resolved); `mount --bind` over a symlink binds its target, which is what `open()` of the path reaches.
cat /etc/resolv.conf > "$copy"
# mktemp makes it 0600: the processes of the browser that are not root (the socket process, in its user namespace) must read it as they read the machine's 0644 file.
chmod 644 "$copy"
mount --bind "$copy" /etc/resolv.conf
exec "$@"
