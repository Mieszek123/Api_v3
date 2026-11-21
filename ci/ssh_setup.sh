#!/bin/sh
set -eu
apk add --no-cache openssh-client >/dev/null
mkdir -p ~/.ssh
chmod 700 ~/.ssh
printf '%s' "$CONTABO_SSH_KEY" | base64 -d > ~/.ssh/id_rsa
chmod 600 ~/.ssh/id_rsa
eval "$(ssh-agent -s)"
ssh-add ~/.ssh/id_rsa
