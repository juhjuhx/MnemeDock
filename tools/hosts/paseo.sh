#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$HOME/paseo"
    export PASEO_HOME="$HOME/paseo"
    python3 -c 'import json,os;json.dump(dict(version=1,pluginsEnabled=True,features=dict(voiceMode=dict(enabled=False)),daemon=dict(listen=os.environ["HOME"]+"/d.sock",relay=dict(enabled=False),mcp=dict(enabled=False,injectIntoAgents=False),mcpServer=dict(enabled=False))),open(os.environ["PASEO_HOME"]+"/config.json","w"))'
cli="$PWD/node_modules/.bin/paseo"
"$cli" daemon start --timeout 30
trap '"$cli" daemon stop' EXIT
"$cli" plugin install "$PWD/plugin" --json
"$cli" plugin ls --json | jq -e 'any(.[]; .id=="mnemedock" and .status=="running")'
node paseo.mjs
"$cli" plugin remove mnemedock
