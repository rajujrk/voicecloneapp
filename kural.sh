#!/bin/bash
# Opens Kural on Mac and Linux. Nothing needs to be installed first: whatever is missing is downloaded
# into this folder. Options: --setup-only  --all-models  --no-models
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export KURAL_HOME="$PWD"

NODE_VERSION=24.24.0
NPM_VERSION=11.21.3
NPM_SHA=e427fe8c4f9772d6e11ffce338ea970be8adcbb79e73f4e4938425dfcb5feb0fb586da76c183c7984e1cd51d44b370d8db6ec0735e3e48bae5609c2406271b4e

system="$(uname -s)-$(uname -m)"
# A terminal running under Rosetta reports an Intel processor on an M-series Mac
if [ "$system" = Darwin-x86_64 ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then system=Darwin-arm64; fi
case "$system" in
  Darwin-arm64)               node_pkg=node-bin-darwin-arm64; node_sha=2b6a8333c1a1f1029e44fc90f959ba2d55d471140c6a102e8a5af0a08a2cdbf14e24686f3828e929313ce3871c0d92094477a8277ddb7d67f0abf99edc3378f2 ;;
  Linux-x86_64)               node_pkg=node-linux-x64;        node_sha=c5837803b5c0718c66a8806db5293b7ea73e6c9cec668203eef3a446dd10d793f6d528dcf4d7683905a4f78618b3c2d035a09484decfd0acf4aae0bb43afbf4c ;;
  Linux-aarch64|Linux-arm64)  node_pkg=node-linux-arm64;      node_sha=a71420e8d4b23526c391cfe4a7533e0225562f9a629a5f86c00eea565868fdcc1d27fec41dbc561a5c8ce2b9da0edb1237aa294484506f79add2dce8b250e8b5 ;;
  Darwin-x86_64) echo "Kural needs a Mac with Apple silicon (M1 or newer). The speech engine is no longer built for Intel Macs."; exit 1 ;;
  *) echo "Kural does not support this system: $system"; exit 1 ;;
esac

fetch() { # fetch <package> <version> <sha512> <folder>
  local target=".tools/$4" work
  [ "$(cat "$target/.version" 2>/dev/null || true)" = "$2" ] && return
  echo "Downloading $1 $2"
  mkdir -p .tools
  rm -rf .tools/download*  # left over if an earlier start was interrupted
  work="$(mktemp -d .tools/download.XXXXXX)"
  local url="https://registry.npmjs.org/$1/-/$1-$2.tgz"
  if command -v curl >/dev/null; then curl -fL --retry 3 --progress-bar -o "$work/file.tgz" "$url"
  elif command -v wget >/dev/null; then wget -q --show-progress -O "$work/file.tgz" "$url"
  else echo "Kural needs curl or wget to download its parts. Install one of them and try again."; exit 1; fi
  local sum
  if command -v sha512sum >/dev/null; then sum="$(sha512sum "$work/file.tgz")"; else sum="$(shasum -a 512 "$work/file.tgz")"; fi
  if [ "${sum%% *}" != "$3" ]; then echo "The download of $1 is damaged. Try again."; rm -rf "$work"; exit 1; fi
  mkdir "$work/unpacked"
  tar -xzf "$work/file.tgz" -C "$work/unpacked" --strip-components 1
  echo "$2" > "$work/unpacked/.version"
  rm -rf "$target"
  mv "$work/unpacked" "$target"
  rm -rf "$work"
}
fetch "$node_pkg" "$NODE_VERSION" "$node_sha" node
fetch npm "$NPM_VERSION" "$NPM_SHA" npm

export PATH="$PWD/.tools/node/bin:$PATH" NODE_USE_ENV_PROXY=1
exec "$PWD/.tools/node/bin/node" scripts/start.mjs "$@"
