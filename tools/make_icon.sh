#!/bin/zsh
# Compiles Icon/AppIcon.icon (an Icon Composer file) with actool and writes:
#   Resources/Assets.car     the Liquid Glass icon (light, dark, tinted, clear)
#   Resources/AppIcon.icns   flat fallback for Finder views that read .icns
# build.sh runs this when the .icon changed. Run it by hand to check errors.
set -euo pipefail
here=${0:A:h}
repo=${here:h}
icon="$repo/Icon/AppIcon.icon"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$repo/Resources"

# actool fails on a missing layer image, so it doubles as the validator.
# The .icon must be named AppIcon.icon to match --app-icon, or actool
# writes nothing and still exits 0. Check the output to catch that.
xcrun actool "$icon" --compile "$work" --platform macosx \
  --minimum-deployment-target 26.0 --app-icon AppIcon \
  --output-partial-info-plist "$work/partial.plist" \
  --output-format human-readable-text --errors --warnings >"$work/log" 2>&1 || {
    echo "Using the Command Line Tools Finder icon renderer."
    mkdir "$work/AppIcon.iconset"
    env -u DEVELOPER_DIR swift "$repo/tools/fallback-icon.swift" "$work/AppIcon.iconset"
    env -u DEVELOPER_DIR /usr/bin/python3 - "$work/AppIcon.iconset" "$repo/Resources/AppIcon.icns" <<'ICON'
import pathlib, struct, sys
folder, output = map(pathlib.Path, sys.argv[1:])
sizes = {'icp4':16,'icp5':32,'icp6':64,'ic07':128,'ic08':256,'ic09':512,'ic10':1024}
parts = []
for tag, size in sizes.items():
    name = {64:'32x32@2x',1024:'512x512@2x'}.get(size, f'{size}x{size}')
    png = (folder / f'icon_{name}.png').read_bytes()
    parts.append(tag.encode() + struct.pack('>I', 8 + len(png)) + png)
data = b''.join(parts)
output.write_bytes(b'icns' + struct.pack('>I', len(data) + 8) + data)
ICON
    exit 0
}
[[ -f "$work/Assets.car" && -f "$work/AppIcon.icns" ]] || { cat "$work/log"; echo "actool wrote no icon"; exit 1; }
cp "$work/Assets.car" "$work/AppIcon.icns" "$repo/Resources/"
echo "wrote Resources/Assets.car and Resources/AppIcon.icns"
