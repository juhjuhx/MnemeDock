#!/data/data/com.termux/files/usr/bin/bash
set -eu
target="$HOME/.mneme-ssh-target"
if [[ ! -f "$target" || ${1:-} == --setup ]]; then
    read -r -p 'A770 SSH user@host: ' host
    [[ $host =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 1
    (umask 077; printf '%s\n' "$host" > "$target")
fi
host=$(cat "$target")
[[ $host =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 1
sock="$HOME/.mneme-%C"
if [[ ${1:-} == --stop ]]; then
    exec ssh -S "$sock" -O exit "$host"
fi
if ! ssh -S "$sock" -O check "$host" 2>/dev/null; then
    ssh -M -S "$sock" -fNT -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -L 127.0.0.1:8435:127.0.0.1:8435 "$host"
fi
url='http://127.0.0.1:8435/'
echo "$url"
termux-open-url "$url"
