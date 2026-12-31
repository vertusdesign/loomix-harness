#!/usr/bin/env bash
# Run in a disposable GitHub-hosted Linux runner, without credentials or live model calls.
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_OS" == Linux ]]
kit="$PWD/scripts/loomix.py"
sample="$PWD/examples/routing.json"
work=$(mktemp -d)
cd "$work"
export HOME="$work/home" XDG_CONFIG_HOME="$work/config" XDG_STATE_HOME="$work/state"
mkdir -p "$HOME" server project
# Only these two small test doubles run as providers. No account or API is configured.
mkdir "$HOME/bin"
cat >"$HOME/bin/codex" <<'SH'
#!/bin/sh
name=$(basename "$0")
if [ "$1" = "--version" ]; then
  echo "$name 1.0.0"
  exit 0
fi
case "$*" in
  *'Loomix Harness task DEMO'*'route resume'*) printf '%s\n' "$name" > "$HOME/$name.receipt" ;;
  *'Loomix Harness. Read only.'*'models brief'*)
    case "$*" in
      *claude-example*)
        case "$*" in
          *'--effort xhigh'*|*'--effort=xhigh'*) printf '%s\n' "$name" > "$HOME/$name.auto" ;;
        esac ;;
    esac ;;
  *) touch "$HOME/$name.other" ;;
esac
sleep 5
SH
chmod +x "$HOME/bin/codex"
cp "$HOME/bin/codex" "$HOME/bin/claude"
export PATH="$HOME/bin:$PATH"
[[ "$(command -v codex)" == "$HOME/bin/codex" && "$(command -v claude)" == "$HOME/bin/claude" ]]
curl --silent --show-error --fail --location --retry 3 \
  https://github.com/stablyai/orca/releases/download/v1.4.322/orca-server-linux-x64.tar.gz -o server.tar.gz
echo 'e7c4d8db8571d7b16382e9c9bb4c79ef839fc83189cf99311d5bd7aa49a071ee  server.tar.gz' | sha256sum --check
tar -xzf server.tar.gz -C server --strip-components=1
cli="$work/server/bin/orca-ide"
git -C project init -q
git -C project -c user.name=fixture -c user.email=fixture@example.invalid commit --allow-empty -qm fixture
git -C project worktree add -q -b second "$work/second"
"$cli" serve --bind 127.0.0.1 --no-pairing >server.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for attempt in {1..40}; do
  if "$cli" repo list --json >/dev/null 2>&1; then break; fi
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "Runtime exited"
    grep -Eio 'E[A-Z]{3,12}|invalid argument|not supported|pairing address|permission denied|missing dependency|bind address|unknown option' server.log | sort -u | head -20
    exit 1
  fi
  sleep 1
done
echo "Checking the isolated runtime"
"$cli" repo list --json >/dev/null
echo "Registering temporary checkout"
if ! "$cli" repo add --path "$work/project" --json >repo.json; then
  python3 - <<'PY'
import json,re
packet=json.load(open("repo.json"))
err=packet.get("error", {})
print("Orca error", re.sub("[^a-zA-Z0-9_-]", "", str(err.get("code","unknown")))[:60])
print("Category", [k for k in ["trust","desktop","permission","not running","confirm","already","invalid","path","timeout","unavailable","default branch","git","connection","add","local"] if k in str(err).lower()])
PY
  exit 1
fi
for tree in project second; do
  echo "Checking $tree"
  python3 -I -B "$kit" --root "$work/$tree" orca probe --bin "$cli"
done
loom() { python3 -I -B "$kit" --root "$work/project" "$@" ; }
check_receipt() {
  local agent="$1"
  for attempt in {1..30}; do
    if [[ -s "$HOME/$agent.receipt" ]]; then
      grep -Fx "$agent" "$HOME/$agent.receipt"
      return
    fi
    sleep 1
  done
  if [[ -f "$HOME/$agent.other" ]]; then echo "Fixture started without expected prompt"; fi
  echo "No confirmed receipt for $agent"
  return 1
}
mkdir project/tests
printf 'import unittest\nclass Demo(unittest.TestCase):\n    def test_local(self): pass\n' > project/tests/test_demo.py
echo 'Use only the offline fixture' > project/spec.txt
loom init --goal "Offline provider adapters" >/dev/null
loom start --task DEMO --mode FULL >/dev/null
python3 -I - <<'PY'
from pathlib import Path
import json
path = Path("project/.loom/task.json")
task = json.loads(path.read_bytes())
task.update(owner="fixture", requirements=[dict(id="R-1", source="spec.txt", text="Offline",
                                                expect="Only the local fixture", check="unit")])
path.write_text(json.dumps(task))
PY
arrival() {
  loom --session "$1" route resume | python3 -I -c '
import json, sys
s = json.load(sys.stdin)["status"]
r = s["relay"]
assert s["task"] == "DEMO" and r["owner"]["session"] == sys.argv[1]
assert r["owner"]["provider"] == sys.argv[2] and r["unknown_count"] == 0
assert r["assignment"] == sys.argv[3] and r["member"]["session"] == sys.argv[4]
assert s["state"] == ("INTAKE" if sys.argv[3] == "current" else "BLOCKED")
assert "events" not in r and "history" not in s
print("Arrival", r["assignment"], r["member"]["session"])
' "$2" "$3" "$4" "$1"
}
loom relay open --actor A --new-session A1 --provider fixture1 --agent codex --model stub --brief
arrival A1 A1 fixture1 current
loom --session A1 orca dispatch --target A1 --bin "$cli" --configured-model --apply --manual-permissions
check_receipt codex
loom --session A1 relay switch --actor B --new-session B1 --provider fixture2 --agent claude --model stub --reason "Fixture quota" --brief
arrival A1 B1 fixture2 retired
arrival B1 B1 fixture2 current
loom --session B1 orca dispatch --target B1 --bin "$cli" --configured-model --apply --manual-permissions
check_receipt claude
loom --session B1 relay switch --actor C --new-session C1 --provider openai --agent codex --model gpt-example --reason "Return" --brief
arrival B1 C1 openai retired
arrival C1 C1 openai current

# Exercise the policy path with the real RPC and local fixtures in a simulated owner session.
export ORCA_WORKTREE_PATH="$work/project"
loom --session C1 e1 >/dev/null
python3 -I - "$cli" "$sample" <<'PY'
from pathlib import Path
import sys, json, hashlib, time
binary = Path(sys.argv[1]).resolve()
policy = json.loads(Path(sys.argv[2]).read_bytes())
policy.update(allow_cross_vendor=True, executable=str(binary), expires=int(time.time())+600,
              sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
for row in policy["models"]:
    row["available"] = row["agent"] in {"codex", "claude"}
Path("fixture.json").write_text(json.dumps(policy))
PY
approval=$(loom setup --policy "$work/fixture.json" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["approval"])')
loom setup --policy "$work/fixture.json" --apply --approve "$approval" >/dev/null
loom --session C1 models auto --role advisor --skill architecture --part fixture >auto.json
python3 -I - <<'PY'
import json
data = json.load(open("auto.json"))
assert data["status"] == "launched" and data["choice"]["model"] == "claude-example"
assert data["min_effort"] == "medium" and data["choice"]["effort"] == "xhigh"
PY
for attempt in {1..30}; do
  if [[ -s "$HOME/claude.auto" ]]; then break; fi
  sleep 1
done
grep -Fx claude "$HOME/claude.auto"
session=$(python3 -I -c 'import json; print(json.load(open("auto.json"))["session"])')
operation=$(python3 -I -c 'import json; print(json.load(open("auto.json"))["operation"])')
loom --session "$session" models brief >/dev/null
loom --session C1 models finish --operation "$operation" --outcome stopped --actual-cents 0 --confirmed
