#!/usr/bin/env bash
# ci-wait.sh <sha>: pass once GitHub Actions' CI and CodeQL workflows have both passed on <sha>, waiting while they run.
# tools/release-push runs it after pushing release/v<version> to GitHub, so a release is tagged only on a commit both passed, and
# main then moves to a commit that already carries their checks. It reads the workflow runs for the exact commit, looked up by
# sha. For each workflow one passing run is enough (a re-run that passed after a flaky one counts), a run still going postpones a
# failure, and a workflow with only finished runs that did not pass fails the wait at once. A passing CodeQL run says the
# analysis ran, not that it raised no alerts. Adapted from Cat Herder's tools/ci-wait.sh.
# Env: CI_REPO (owner/name), CI_POLL (seconds between looks), CI_WAIT (most seconds for the whole wait, both workflows),
# CI_GRACE (seconds to wait for a workflow's run to appear after a push), GH (the gh to run).
set -u
workflows="CI CodeQL"   # the workflows a release waits for, each by its `name:`; each needs a hint below
hint() {   # what to check when a workflow has no run at all
  case $1 in
    CI) echo "CI starts when the release branch is pushed to GitHub, so look in its Actions tab" ;;
    CodeQL) echo "CodeQL starts when the release branch is pushed; check codeql.yml's triggers" ;;
  esac
}
sha=${1:?usage: ci-wait.sh <sha>}
# the API matches full SHAs only; expand an abbreviation or a ref here, when this repo knows it
sha=$(git rev-parse -q --verify "$sha^{commit}" 2>/dev/null || echo "$sha")
repo=${CI_REPO:-jerrydboonstra/neckbeard} poll=${CI_POLL:-20} wait=${CI_WAIT:-1500} grace=${CI_GRACE:-90}
gh=${GH:-gh}
filter=
for w in $workflows; do filter="$filter${filter:+ or }.name == \"$w\""; done
passed=" " said=" "   # the workflows whose ok line and waiting line have been printed
SECONDS=0   # time spent here; a slow gh counts too
while :; do
  runs=$("$gh" api "repos/$repo/actions/runs?head_sha=$sha&per_page=50" \
         --jq ".workflow_runs[] | select($filter) | [.name, .status, (.conclusion // \"\"), .html_url] | @tsv") ||
    { echo "ci: can't read workflow runs for ${sha:0:7} from $repo (is gh signed in?)"; exit 1; }
  waited=$SECONDS
  failed= missing= pending=
  for w in $workflows; do
    mine=$(awk -F'\t' -v w="$w" '$1 == w' <<<"$runs")
    ok=$(awk -F'\t' '$2 == "completed" && $3 == "success" { print $4; exit }' <<<"$mine")
    active=$(awk -F'\t' '$1 != "" && $2 != "completed" { print $4; exit }' <<<"$mine")
    if [ -n "$ok" ]; then
      case $passed in *" $w "*) ;; *) echo "ok   $w passed on ${sha:0:7}: $ok"; passed="$passed$w " ;; esac
    elif [ -z "$mine" ]; then
      missing="$missing $w"
    elif [ -n "$active" ]; then
      pending="$pending $w"
      case $said in *" $w "*) ;; *) echo "ci: waiting for $w on ${sha:0:7}: $active"; said="$said$w " ;; esac
    else
      failed=1
      echo "ci: $w didn't pass on ${sha:0:7}:"
      awk -F'\t' '{ print "     " $3 "\t" $4 }' <<<"$mine"
    fi
  done
  [ -n "$failed" ] && exit 1
  [ -z "$missing$pending" ] && exit 0
  if [ "$waited" -ge "$grace" ] && [ -n "$missing" ]; then
    for w in $missing; do echo "ci: no $w run for ${sha:0:7} on $repo; $(hint "$w")"; done
    exit 1
  fi
  if [ "$waited" -ge "$wait" ]; then
    for w in $pending; do
      echo "ci: $w on ${sha:0:7} still hasn't finished after ${wait}s: $(awk -F'\t' -v w="$w" '$1 == w && $2 != "completed" { print $4; exit }' <<<"$runs")"
    done
    for w in $missing; do echo "ci: $w on ${sha:0:7} still hasn't finished after ${wait}s: no run of it ever started"; done
    exit 1
  fi
  sleep "$poll"
done
