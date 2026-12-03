#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source="$repo/branding/cursors"
out="$repo/build/branding/LunaraCursor"
mkdir -p "$out/cursors"
install -m644 "$source/index.theme" "$out/index.theme"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
while read -r name x y; do
    config="$work/$name.conf"
    : > "$config"
    for size in 24 32 48; do
        png="$work/$name-$size.png"
        rsvg-convert -w "$size" -h "$size" "$source/svg/$name.svg" -o "$png"
        printf '%s %s %s %s\n' "$size" "$(( (x * size + 16) / 32 ))" "$(( (y * size + 16) / 32 ))" "$png" >> "$config"
    done
    xcursorgen "$config" "$out/cursors/$name"
    test -s "$out/cursors/$name"
done < "$source/hotspots.txt"
while read -r alias target; do
    test -s "$out/cursors/$target"
    ln -sfn "$target" "$out/cursors/$alias"
done < "$source/aliases.txt"
