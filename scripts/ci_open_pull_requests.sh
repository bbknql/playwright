#!/usr/bin/env bash
# Prints the numbers of the open pull requests of a branch against main (separated by a space; nothing when there is none), and tries again, at most three
# times in all, ONLY when the API answered a 5xx or a reply that is not JSON. Used by the job `route` of .github/workflows/branch.yml.
#
# "No pull request" and "the API could not say" are never the same thing: the first makes the round run here, the second would be read as the first and
# double the round (or, the other way, a round that did not run at all). So a call that could not be answered is a FAIL, never an empty list.
#
#   env: GH_TOKEN (the token of the run, with `pull-requests: read`), REPO (owner/name), OWNER (the owner of the repository), BRANCH (the name of the branch)
#
# What is tried again: HTTP 500 to 599 (a 503 of the API), and a reply that gh could not read as JSON ("invalid character 'S' looking for beginning of
# value": the body of an error page, run 50618611442, 50619183842 and 50619333554). Everything else (401, 403, 404, 422, any other text) is the end:
# one FAIL line with the status and the first line of the body, exit 1, no second try.
# The waits grow: 5 s before the second try, 15 s before the third. Each try that falls says which error, which try of 3 and how long it waits;
# three falls say that the API answered a 5xx or a reply that is not JSON three times. The numbers are the only thing written on stdout.
set -u

TRIES=3
WAIT_S=5
SERVER='HTTP 5[0-9][0-9]'
NOT_JSON="invalid character|looking for beginning of value|unexpected end of JSON input"

for name in GH_TOKEN REPO OWNER BRANCH; do
  if [ -z "${!name:-}" ]; then
    echo "FAIL ci_open_pull_requests.sh needs $name" >&2
    exit 1
  fi
done

n=1
while :; do
  err="$(mktemp)"
  out="$(gh api -X GET "repos/$REPO/pulls" -f state=open -f base=main -f head="$OWNER:$BRANCH" --jq 'map(.number|tostring)|join(" ")' 2>"$err")"
  rc=$?
  cat "$err" >&2
  if [ "$rc" -eq 0 ]; then
    rm -f "$err"
    echo "$out"
    exit 0
  fi
  first="$(head -n 1 "$err" | cut -c1-200)"
  if grep -Eq "HTTP 4[0-9][0-9]" "$err" || ! grep -Eqi "$SERVER|$NOT_JSON" "$err"; then
    rm -f "$err"
    echo "FAIL the list of the open pull requests of $BRANCH failed with an error that is not a 5xx nor a reply that is not JSON (gh exit $rc: $first), so it is not tried again" >&2
    exit 1
  fi
  matched="$(grep -Eio "$SERVER|$NOT_JSON" "$err" | head -n 1)"
  rm -f "$err"
  if [ "$n" -ge "$TRIES" ]; then
    echo "FAIL the pulls API answered with a 5xx or a reply that is not JSON $TRIES times in a row (last error: $matched)" >&2
    exit 1
  fi
  echo "the pulls API answered with a 5xx or a reply that is not JSON ($matched): try $n of $TRIES fell, waiting $WAIT_S s before try $((n + 1))" >&2
  sleep "$WAIT_S"
  WAIT_S=$((WAIT_S * 3))
  n=$((n + 1))
done
