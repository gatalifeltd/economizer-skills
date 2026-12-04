#!/usr/bin/env bash
# Multi-turn benchmark: one persistent session of N turns over a ~120k-token codebase fixture, per policy arm.
#
# In a long session every call re-reads the whole context from cache, so what an agent pulls in early
# (whole files, repeated reads, screenshots, verbose answers) is paid again on every later call. This is
# where the cache rules (4-7) can act; analyze_cost.py totals price-weighted cost per session.
#
# Arms: without (no policy), min (the 3 output rules, policy_min/; shipped verbatim since v2.0.1),
#       four (the v2.0.0 4-rule file, policy_4/), root (the repo root as it is now),
#       shipped (the 7-rule file until v2.0.0, policy_7/);
#       full (old 12-rule policy_full/) is available but off by default.
# Isolation as in run_min.sh: claude --setting-sources project,local; Codex in a temporary CODEX_HOME.
#
# Usage: REPS=2 bash run_heavy.sh                         # step 1; sessions already in the manifest are skipped
#        REPS=3 AGENTS="sol" bash run_heavy.sh              # step 2: third rep only where still unclear
#        AGENTS="terra sol" bash run_heavy.sh & AGENTS="composer grok" bash run_heavy.sh & ...  # one process per provider
#        REPS=1 AGENTS=sonnet TURNS=2 TAG=smoke-heavy bash run_heavy.sh   # smoke test
#        TAG=heavy POLICY=... CONDITIONS="without with"   # the June 2026 layout is in git history
set -u

TERRA_MODEL="${TERRA_MODEL:-gpt-6.1-terra}"
SOL_MODEL="${SOL_MODEL:-gpt-6.2-sol}"
COMPOSER_MODEL="${COMPOSER_MODEL:-composer-2.5}"
GROK_MODEL="${GROK_MODEL:-grok-4.7-medium}"
OPUS_MODEL="${OPUS_MODEL:-claude-opus-5-5}"
SONNET_MODEL="${SONNET_MODEL:-claude-sonnet-5-5}"
CODEX_EFFORT="${CODEX_EFFORT:-medium}"

REPS="${REPS:-3}"
AGENTS="${AGENTS:-terra sol composer grok opus sonnet}"
CONDITIONS="${CONDITIONS:-without min}"
TURNS="${TURNS:-6}"                        # 0 = all lines in session.txt
TAG="${TAG:-heavy-2026-12}"
DRY_RUN="${DRY_RUN:-0}"

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
FIX="$HERE/tasks_heavy/codebase"
SESSION="$HERE/tasks_heavy/session.txt"
RUNS="$HERE/runs/$TAG"; mkdir -p "$RUNS"
MANIFEST="$RUNS/manifest.jsonl"

now_ms() { python3 -c 'import time;print(int(time.time()*1000))'; }
jstr()   { python3 -c 'import json,sys;print(json.dumps(sys.argv[1]))' "$1"; }

CODEX_HOME_ISO="$(mktemp -d)"
ln -s "$HOME/.codex/auth.json" "$CODEX_HOME_ISO/auth.json"
printf 'model_reasoning_effort = "%s"\n' "$CODEX_EFFORT" > "$CODEX_HOME_ISO/config.toml"
cleanup() {
  if [ -f "$CODEX_HOME_ISO/auth.json" ] && [ ! -L "$CODEX_HOME_ISO/auth.json" ]; then
    cp "$HOME/.codex/auth.json" "$HOME/.codex/auth.json.bak-bench" && cp "$CODEX_HOME_ISO/auth.json" "$HOME/.codex/auth.json"
    echo "codex auth refreshed during the run; copied back (old one in ~/.codex/auth.json.bak-bench)"
  fi
  rm -rf "$CODEX_HOME_ISO"
}
trap cleanup EXIT

PROMPTS=()
while IFS= read -r _line || [ -n "$_line" ]; do
  [ -n "$_line" ] && PROMPTS+=("$_line")
done < "$SESSION"
[ "$TURNS" -gt 0 ] && PROMPTS=("${PROMPTS[@]:0:$TURNS}")
NTURNS=${#PROMPTS[@]}

inject() {  # $1=condition $2=workdir
  local src
  case "$1" in
    full)    src="$HERE/policy_full" ;;
    min)     src="$HERE/policy_min" ;;
    shipped) src="$HERE/policy_7" ;;   # the 7-rule file shipped until v2.0.0
    four)    src="$HERE/policy_4" ;;   # the 4-rule file of v2.0.0
    root)    src="$ROOT" ;;              # whatever the repo root ships now (the 3-rule text since v2.0.1)
    *)       return 0 ;;
  esac
  cp "$src/CLAUDE.md" "$src/AGENTS.md" "$2/"
  mkdir -p "$2/.cursor/rules"; cp "$src/.cursor/rules/token-economy.mdc" "$2/.cursor/rules/"
}

sid_of() {  # $1=family $2=raw output of the first turn
  python3 - "$1" "$2" <<'EOF'
import json, sys
fam, path = sys.argv[1], sys.argv[2]
text = open(path, errors="replace").read()
if fam == "codex":
    for l in text.splitlines():
        if "thread_id" in l:
            print(json.loads(l).get("thread_id", "")); break
else:
    try: print(json.loads(text, strict=False).get("session_id", ""))
    except Exception: print("")
EOF
}

run_session() {
  local agent="$1" cond="$2" rep="$3"
  local id="heavy__${agent}__${cond}__r${rep}"
  if [ -f "$MANIFEST" ] && grep -q "\"id\":\"$id\".*\"failed_turns\":0" "$MANIFEST"; then return 0; fi  # done before
  local wd; wd="$(mktemp -d)"
  cp -R "$FIX/." "$wd/"
  inject "$cond" "$wd"

  local model family
  case "$agent" in
    terra|sol)     family=codex;  [ "$agent" = terra ] && model="$TERRA_MODEL" || model="$SOL_MODEL" ;;
    composer|grok) family=cursor; [ "$agent" = composer ] && model="$COMPOSER_MODEL" || model="$GROK_MODEL" ;;
    opus|sonnet)   family=claude; [ "$agent" = opus ] && model="$OPUS_MODEL" || model="$SONNET_MODEL" ;;
    *) echo "unknown agent $agent" >&2; rm -rf "$wd"; return 1 ;;
  esac

  echo ">> $id ($NTURNS turns, model=$model)"
  local raws=() sid="" k=0 fails=0 t0 t1; t0="$(now_ms)"
  for prompt in "${PROMPTS[@]}"; do
    k=$((k+1))
    local raw; raw="$RUNS/${id}__t$(printf '%02d' "$k").out"
    raws+=("runs/$TAG/$(basename "$raw")")
    if [ "$DRY_RUN" = "1" ]; then echo "  [dry] turn $k"; continue; fi
    local cmd
    case "$family" in
      codex)
        if [ "$k" -eq 1 ]; then cmd=(env CODEX_HOME="$CODEX_HOME_ISO" codex exec --json --skip-git-repo-check -m "$model" "$prompt")
        else cmd=(env CODEX_HOME="$CODEX_HOME_ISO" codex exec resume "$sid" --json --skip-git-repo-check "$prompt"); fi ;;
      cursor)
        if [ "$k" -eq 1 ]; then cmd=(cursor-agent -p --output-format json --force --trust --model "$model" "$prompt")
        else cmd=(cursor-agent -p --output-format json --resume "$sid" --force --trust --model "$model" "$prompt"); fi ;;
      claude)
        # prompt right after -p: --allowedTools takes several values and would swallow it
        cmd=(claude -p "$prompt" --output-format json --model "$model" --setting-sources project,local
             --permission-mode dontAsk --allowedTools "Read,Grep,Glob,Bash")
        [ "$k" -gt 1 ] && cmd+=(--resume "$sid") ;;
    esac
    ( cd "$wd" && "${cmd[@]}" ) </dev/null >"$raw" 2>/dev/null || fails=$((fails+1))
    [ "$k" -eq 1 ] && sid="$(sid_of "$family" "$raw")"
    [ -z "$sid" ] && { echo "  no session id after turn 1; stopping this session" >&2; fails=$((fails+1)); break; }
  done
  t1="$(now_ms)"

  [ "$DRY_RUN" = "1" ] && { rm -rf "$wd"; return 0; }
  local raws_json; raws_json="$(printf '%s\n' "${raws[@]}" | python3 -c 'import json,sys;print(json.dumps([l.strip() for l in sys.stdin if l.strip()]))')"
  printf '{"id":%s,"agent":%s,"family":%s,"condition":%s,"rep":%d,"model":%s,"turns":%d,"failed_turns":%d,"wall_ms":%d,"session_id":%s,"raws":%s}\n' \
    "$(jstr "$id")" "$(jstr "$agent")" "$(jstr "$family")" "$(jstr "$cond")" "$rep" "$(jstr "$model")" \
    "$NTURNS" "$fails" "$((t1-t0))" "$(jstr "$sid")" "$raws_json" >>"$MANIFEST"
  rm -rf "$wd"
}

echo "$TAG: agents=[$AGENTS] conditions=[$CONDITIONS] reps=$REPS turns=$NTURNS"
for rep in $(seq 1 "$REPS"); do        # reps outermost: a stopped run still covers every cell
  for agent in $AGENTS; do for cond in $CONDITIONS; do run_session "$agent" "$cond" "$rep"; done; done
done
echo "done -> $MANIFEST ; next: TAG=$TAG python3 -I analyze_cost.py"
