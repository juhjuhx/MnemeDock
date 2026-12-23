#!/data/data/com.termux/files/usr/bin/bash
set -eu
# Termux:Widget foreground shortcut. No tokens are stored on the phone.
target="$HOME/.mneme-ssh-target"
if [[ ! -f "$target" ]]; then
    read -r -p 'SSH user@host: ' host
    [[ $host =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 1
    (umask 077; printf '%s\n' "$host" > "$target")
fi
host=$(cat "$target")
[[ $host =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 1
echo "After SSH login open http://127.0.0.1:8435/ . Ctrl+C to stop."
exec ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:8435:127.0.0.1:8435 "$host"
