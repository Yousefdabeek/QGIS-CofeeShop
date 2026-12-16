#!/bin/bash
set -eu
cd "$(dirname "$0")"
case "$(uname -m)" in
  arm64) arch=arm64; digest=3bb0733d4273d1caadd5244f0cbdef4a3da9c3eb3aa122abeb0d82df9370a3a8 ;;
  x86_64) arch=x64; digest=fa1dd1c5ac061867aeac010db5c9b3f5b79d4f98f53b273a394867928a6fea48 ;;
  *) echo "This demo supports Apple Silicon and Intel Mac computers."; exit 1 ;;
esac
if ! python3 -c 'import sqlite3,sys; sys.exit(sys.version_info < (3,10))'; then
  echo "Install Python 3.10 or newer for macOS from python.org, then restart."
  exit 1
fi
archive="macOS/llama-b13006-bin-macos-${arch}.tar.gz"
printf '%s  %s\n' "$digest" "$archive" | shasum -a 256 -c -
runtime="$(mktemp -d "${TMPDIR:-/tmp}/nablus-model.XXXXXXXX")"
trap 'rm -rf "$runtime"' EXIT
tar -xzf "$archive" -C "$runtime"
export NABLUS_LLAMA_SERVER="$runtime/llama-b13006/llama-server"
python3 -B launch.py "$@"
