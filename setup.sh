#!/usr/bin/env bash
# Fetch ChiselBench at a pinned commit and copy the three benchmark programs.
set -euo pipefail
CHISEL_COMMIT=490ae19d7f9cd49185e6fd70541785ad78a82dc5
ROOT="$(cd "$(dirname "$0")" && pwd)"
VENDOR="$ROOT/vendor/chiselbench"

if [ ! -d "$VENDOR/.git" ]; then
  git clone -q https://github.com/aspire-project/chiselbench "$VENDOR"
fi
git -C "$VENDOR" checkout -q "$CHISEL_COMMIT"

copy() {  # $1 = our name, $2 = chiselbench name
  local dst="$ROOT/programs/$1/src"
  mkdir -p "$dst"
  cp "$VENDOR/benchmark/$2/merged/$2.c.origin.c" "$dst/$1.c"
}
copy mkdir mkdir-5.2.1
copy uniq  uniq-8.16
copy sort  sort-8.16

# Fix: sort calls fopen() with no prototype, so on 64-bit builds the returned
# FILE* is truncated to int and every run segfaults. Add the missing declaration.
sed -i '0,/^FILE \*fopen_safer(char const \*file, char const \*mode);$/s//&\nextern FILE *fopen(char const *__filename, char const *__modes);/' \
  "$ROOT/programs/sort/src/sort.c"

# fixture files used by the uniq and sort inputs
mkdir -p "$ROOT/programs/uniq/fixtures" "$ROOT/programs/sort/fixtures"
cp "$VENDOR/benchmark/uniq-8.16/merged/data.txt" "$ROOT/programs/uniq/fixtures/data.txt"
cp "$VENDOR/benchmark/uniq-8.16/merged/input"    "$ROOT/programs/uniq/fixtures/input"
rm -rf "$ROOT/programs/sort/fixtures/afl"
cp -r "$VENDOR/benchmark/sort-8.16/merged/input" "$ROOT/programs/sort/fixtures/afl"
rm -f "$ROOT/programs/sort/fixtures/afl/README.txt"
echo "setup done (ChiselBench $CHISEL_COMMIT)"
