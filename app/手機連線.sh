#!/data/data/com.termux/files/usr/bin/bash
# Termux:Widget。需預先設定私人 SSH 別名 mneme-mac，並核對主機指紋。
set -eu
umask 077
socket="$HOME/.ssh/mneme-phone.sock"
if ! ssh -S "$socket" -O check mneme-mac >/dev/null 2>&1; then
    ssh -M -S "$socket" -fNT -o BatchMode=yes -o StrictHostKeyChecking=yes \
        -o ForwardAgent=no -o ExitOnForwardFailure=yes -o ConnectTimeout=8 \
        -o ServerAliveInterval=20 -o ServerAliveCountMax=2 \
        -L 127.0.0.1:19436:127.0.0.1:19436 mneme-mac || {
            echo '請先確認私網、mneme-mac 登入與主機指紋。'
            exit 1
        }
fi
am start -n io.github.juhjuhx.mnemedock.internalqa/.Phone
