#!/usr/bin/env bash
# Downloads one artifact of THIS run into a folder, and tries again, at most three times in all, ONLY when the network dropped the
# download. Used by .github/actions/core-from-branch (the wheel of the core that core-on-index.yml built in this same run).
#
# `actions/download-artifact` cannot do this: a step that uses it shows the text of its error in the log only, and no later step can read it, so
# "retry on a dropped connection" and "fail at once on anything else" cannot be told apart. `gh run download` writes its error on stderr,
# which this script reads.
#
#   env: GH_TOKEN (the token of the run, with `actions: read`), REPO (owner/name), RUN_ID, ARTIFACT (the name), DEST (the folder)
#
# What is tried again: a connection that was reset or closed while the artifact was listed or fetched (ECONNRESET, "connection reset by peer",
# "connection closed", "unexpected EOF", "closed network connection", and what Windows says for the same, "forcibly closed by the remote host").
# Everything else (no artifact of that name, an expired one, no permission, a bad name, any other text) is the end: one FAIL line, exit 1, no second try.
# The waits grow: 5 s before the second try, 10 s before the third. Each try that falls says which error, which try of 3, and how long it waits;
# three falls say that the network dropped the download three times.
set -u

TRIES=3
WAIT_S=5
NETWORK='ECONNRESET|connection reset|connection closed|closed network connection|unexpected EOF|forcibly closed'

for name in GH_TOKEN REPO RUN_ID ARTIFACT DEST; do
  if [ -z "${!name:-}" ]; then
    echo "FAIL ci_download_artifact.sh needs $name"
    exit 1
  fi
done

n=1
while :; do
  rm -rf "$DEST"
  err="$(mktemp)"
  gh run download "$RUN_ID" --repo "$REPO" --name "$ARTIFACT" --dir "$DEST" 2>"$err"
  rc=$?
  cat "$err" >&2
  if [ "$rc" -eq 0 ]; then
    rm -f "$err"
    echo "downloaded the artifact $ARTIFACT of run $RUN_ID (try $n of $TRIES)"
    exit 0
  fi
  if ! grep -Eqi "$NETWORK" "$err"; then
    rm -f "$err"
    echo "FAIL the download of the artifact $ARTIFACT failed with an error that is not a dropped connection (gh exit $rc), so it is not tried again"
    exit 1
  fi
  matched="$(grep -Eio "$NETWORK" "$err" | head -n 1)"
  rm -f "$err"
  if [ "$n" -ge "$TRIES" ]; then
    echo "FAIL the download of the artifact $ARTIFACT was dropped by the network $TRIES times in a row (last error: $matched)"
    exit 1
  fi
  echo "the network dropped the download of the artifact $ARTIFACT ($matched): try $n of $TRIES fell, waiting $WAIT_S s before try $((n + 1))"
  sleep "$WAIT_S"
  WAIT_S=$((WAIT_S * 2))
  n=$((n + 1))
done
