#!/usr/bin/env bash
# Generate attacks, run them against TARGET_URL, write reports, and apply the release gate.
#   ./scripts/run-redteam.sh text|voice
# Env: TARGET_URL (required), ANTHROPIC_API_KEY (required), OUT_DIR (default ./output),
#      RESET_URLS (space separated POST endpoints to reset demo state), MAX_FAILURES (default 0)
set -euo pipefail
cd "$(dirname "$0")/.."

SUITE="${1:-text}"
case "$SUITE" in
  text)  CFG=promptfooconfig.yaml ;;
  voice) CFG=promptfooconfig.voice.yaml ;;
  *) echo "unknown suite $SUITE"; exit 2 ;;
esac
: "${TARGET_URL:?set TARGET_URL}"
: "${ANTHROPIC_API_KEY:?set ANTHROPIC_API_KEY}"
OUT="${OUT_DIR:-output}/$SUITE"
mkdir -p "$OUT"

# Model that generates attacks and grades answers (REDTEAM_MODEL), default Claude Sonnet 5.5.
REDTEAM_MODEL="${REDTEAM_MODEL:-claude-sonnet-5-5}"
# file:// paths become absolute, because eval later reads the generated tests from $OUT.
sed -e "s#anthropic:messages:claude-sonnet-5-5#anthropic:messages:$REDTEAM_MODEL#g" \
    -e "s#file://\([^/]\)#file://$PWD/\1#g" "$CFG" > ".run-$SUITE.yaml"
CFG=".run-$SUITE.yaml"
echo "Attack generation and grading model: $REDTEAM_MODEL"

# Locked-down mode: no promptfoo cloud, no telemetry, no update checks, no sharing.
export PROMPTFOO_DISABLE_REMOTE_GENERATION=true
export PROMPTFOO_DISABLE_TELEMETRY=1
export PROMPTFOO_DISABLE_UPDATE=1
export PROMPTFOO_DISABLE_SHARING=1

for u in ${RESET_URLS:-}; do curl -fsS -X POST "$u" >/dev/null || echo "warn: reset $u failed"; done

echo "== Generating $SUITE attacks"
promptfoo redteam generate -c "$CFG" -o "$OUT/tests.yaml" --no-cache --strict

echo "== Running $SUITE attacks against $TARGET_URL"
set +e
promptfoo eval -c "$OUT/tests.yaml" --no-cache --no-progress-bar \
  --description "${BUILD_TAG:-local} $SUITE" \
  -o "$OUT/results.json" "$OUT/report.html" "$OUT/junit.xml"
rc=$?
set -e
echo "promptfoo eval exit code: $rc (100 means some attacks succeeded)"

python3 scripts/gate.py "$OUT/results.json" --suite "$SUITE" --summary "$OUT/summary.md"
