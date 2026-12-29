#!/bin/bash
# MnemeDock private SSH client for macOS, Linux and Termux
set -eu
umask 077
die(){ echo "$*" >&2; exit 1; }
dir="$HOME/.mneme-client"
mkdir -p "$dir"
revision="$(dirname "$0")/REVISION"
if [[ ${1:-} == --install ]]; then
    [[ -n ${PREFIX:-} ]] || die 'Run --install in Termux'
    command -v ssh >/dev/null && command -v curl >/dev/null || die '請先安裝 openssh curl'
    [[ -f $revision ]] && grep -Eq '^[0-9a-f]{40}$' "$revision" || die '請使用校驗過的同版配對包（缺 REVISION）'
    mkdir -p "$HOME/.shortcuts"
    link="$PREFIX/bin/mneme"
    dest="$HOME/.shortcuts/MnemeDock"
    if [[ -e $link || -L $link ]]; then
        [[ -L $link && $(readlink "$link") == "$dest" ]] || die 'Existing mneme command preserved'
    fi
    [[ ! -L $dest ]] || die 'Existing shortcut is a symlink'
    if [[ -e $dest ]] && ! cmp -s <(tail -n +2 "$0") <(tail -n +2 "$dest"); then
        backup="$HOME/.mneme-previous-$(date +%s)"
        [[ ! -e $backup ]] || die 'Backup exists'
        mv "$dest" "$backup"
    fi
    if [[ ! -e $dest ]]; then
        (set -C; { printf '#!%s/bin/bash\n' "$PREFIX"; tail -n +2 "$0"; } > "$dest")
        chmod 700 "$dest"
    fi
    [[ -L $link ]] || ln -s "$dest" "$link"
    cp "$revision" "$dir/REVISION.new"
    mv "$dir/REVISION.new" "$dir/REVISION"
    exec bash "$dest"
fi
slot=${1:-default}
case "$slot" in
    --setup|--stop) slot=default;;
    default|m1|a770) ;;
    *) die 'mneme [m1|a770|--setup|--stop]' ;;
esac
sock="$dir/control"
file="$dir/$slot"
valid(){ [[ $1 =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; }
old=''
if [[ -f $dir/current ]]; then
    old=$(cat "$dir/current"); valid "$old" || die 'Invalid previous target'
fi
stop(){
    if [[ -n $old ]] && ssh -S "$sock" -O check "$old" 2>/dev/null; then
        ssh -S "$sock" -O exit "$old"
    fi
}
if [[ ${1:-} == --stop ]]; then stop; exit; fi
if [[ $0 == "$HOME/.shortcuts/MnemeDock" || $0 == "${PREFIX:-}/bin/mneme" ]]; then revision="$dir/REVISION"; fi
[[ -f $revision ]] || die '同版配對包缺少 REVISION'
expected=$(cat "$revision")
[[ $expected =~ ^[a-f0-9]{40}$ ]] || die '版本檔案無效，請使用同版配對包'
if [[ ! -s $file || ${1:-} == --setup ]]; then
    read -r -p '主機 SSH 帳號@私網主機 (user@host): ' host
    valid "$host" || die 'Expected user@host'
    printf '%s\n' "$host" > "$file"
fi
host=$(cat "$file")
valid "$host" || die 'Invalid SSH target'
if [[ $old != "$host" ]]; then stop; fi
if [[ $old != "$host" ]] || ! ssh -S "$sock" -O check "$host" 2>/dev/null; then
    ssh -M -S "$sock" -fNT -o StrictHostKeyChecking=ask -o ConnectTimeout=10 -o ForwardAgent=no -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -L 127.0.0.1:8435:127.0.0.1:8435 "$host"
    printf '%s\n' "$host" > "$dir/current"
fi
url=http://127.0.0.1:8435/
banner=$(curl --noproxy '*' -fsS --max-time 4 "${url}mneme-version") || die '無法確認新版 Hub，請檢查主機或執行 mneme --stop 後重連'
[[ $banner == "MnemeDock/1 $expected "* ]] || die 'Hub 版本不符，未開啟頁面。請核對配對包及主機'
echo "MnemeDock ${expected:0:8}  $url"
if command -v termux-open-url >/dev/null; then termux-open-url "$url"
elif command -v open >/dev/null; then open "$url"
elif command -v xdg-open >/dev/null; then xdg-open "$url"; fi
