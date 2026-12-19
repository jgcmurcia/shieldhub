#!/bin/sh
# A mirror can retire a package between index refresh and download.
# Refresh the signed indexes before every bounded installation attempt;
# never accept stale indexes, missing packages or unsigned repositories.
set -eu
[ "$#" -gt 0 ] || exit 2
export DEBIAN_FRONTEND=noninteractive
apt_safe() {
    apt-get -o Acquire::Retries=2 \
        -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 \
        -o Acquire::http::No-Cache=true -o Acquire::https::No-Cache=true "$@"
}
for attempt in 1 2 3; do
    rm -rf /var/lib/apt/lists/*
    if apt_safe -o APT::Update::Error-Mode=any update &&
       apt_safe upgrade -y &&
       apt_safe install -y --no-install-recommends "$@"; then
        rm -rf /var/lib/apt/lists/*
        exit 0
    fi
    if [ "$attempt" -eq 3 ]; then
        echo 'APT failed after three fresh-index attempts; refusing to build.' >&2
        exit 1
    fi
    echo "APT attempt $attempt failed; refreshing package indexes before retry." >&2
    sleep "$((attempt * 15))"
done
exit 1
