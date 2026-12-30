#!/usr/bin/env bash
# Only on an ephemeral runner. The caller has unpacked the verified candidate.
set -euo pipefail
cd "$RUNNER_TEMP"
export HOME="$RUNNER_TEMP/blank"
test -d "$HOME"
function checkout_pin() {
  local project=$1 dir=$2 commit=$3 part=$4
  git init -q "$dir"
  git -C "$dir" remote add origin "https://github.com/$project.git"
  git -C "$dir" sparse-checkout set "$part"
  git -C "$dir" fetch -q --depth=1 --filter=blob:none origin "$commit"
  git -C "$dir" checkout -q --detach FETCH_HEAD
  test "$(git -C "$dir" rev-parse HEAD)" = "$commit"
}
case "$TEST_PLUGIN" in
  magpie)
    curl -fsSL https://github.com/yetone/magpie/releases/download/v0.1.8056/magpie-cli-linux-amd64 -o magpie
    echo 'bc68fc790ca5d3749ea488b27fe81f8d4eeae0c57e5281bb30d7bb4b3ac632f5  magpie' | sha256sum -c -
    chmod 700 magpie
    export MAGPIE_HOME="$HOME/state"
    ./magpie library mcp add mnemedock python3 -I "$PWD/plugin/dock_bridge.py" agents=none --local
    ./magpie library check mcp mnemedock --json
    ./magpie library mcp rm mnemedock ;;
  alma|orca)
    echo '{"private":true}' > package.json
    npm install --prefix "$PWD" --no-audit --no-fund --ignore-scripts @oven/bun-linux-x64@1.4.5 jszip@3.10.1 zod@4.6.7 semver@7.8.6
    # Bun's native optional dependency supplies the binary without a postinstall.
    bun=node_modules/@oven/bun-linux-x64/bin/bun
    test -x "$bun"
    if [[ $TEST_PLUGIN = alma ]]; then
      checkout_pin yetone/alma almah 95894901c6fb24366683bb98f5c90a8e99a6aba4 electron/plugins
      mkdir -p almah/electron/{headless,tools}
      touch almah/electron/{headless/electron-shim,tools/webGuard,network,bunPath}.ts
      cp "$GITHUB_WORKSPACE/tools/hosts/alma.test.ts" .
      ALMA_PLUGINS_DIR="$HOME/plugins" "$bun" test ./alma.test.ts
    else
      checkout_pin stablyai/orca orca 6ef3852a2ecec25b48e157be2bd043b44e07cff4 src/shared
      cp "$GITHUB_WORKSPACE/tools/hosts/orca.ts" .
      "$bun" --no-install orca.ts
    fi ;;
  paseo)
    mkdir -p "$HOME/paseo"
    export PASEO_HOME="$HOME/paseo"
    python3 -c 'import json,os;json.dump(dict(version=1,pluginsEnabled=True,features=dict(voiceMode=dict(enabled=False)),daemon=dict(listen=os.environ["HOME"]+"/d.sock",relay=dict(enabled=False),mcp=dict(enabled=False,injectIntoAgents=False),mcpServer=dict(enabled=False))),open(os.environ["PASEO_HOME"]+"/config.json","w"))'
    npm install --prefix "$HOME" --ignore-scripts --no-audit --no-fund @getpaseo/cli@0.23.2
    cli="$HOME/node_modules/.bin/paseo"
    "$cli" daemon start --timeout 30
    trap '"$cli" daemon stop' EXIT
    "$cli" plugin install "$PWD/plugin" --json
    "$cli" plugin ls --json | jq -e 'any(.[]; .id=="mnemedock" and .status=="running")'
    "$cli" plugin remove mnemedock ;;
esac
