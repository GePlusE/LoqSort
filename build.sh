#!/bin/zsh
# Build and sign the Apple Silicon app with its frozen Python engine.
set -euo pipefail
here=${0:A:h}
cd "$here"
config=release
if [[ "${LOQSORT_REVIEW_BUILD:-0}" == 1 && " $* " == *" --install "* ]]; then
    echo "The isolated review build cannot replace the installed app."
    exit 1
fi
[[ " $* " != *" --debug "* ]] || config=debug
export CLANG_MODULE_CACHE_PATH="$here/.build/clang"
export SWIFTPM_MODULECACHE_OVERRIDE="$here/.build/modules"
export PYINSTALLER_CONFIG_DIR="$here/.build/pyinstaller-cache"
scratch="$here/.build"
identity="${SIGN_IDENTITY:-}"
if [[ -z "$identity" ]]; then
    identity=$(security find-identity -v -p codesigning 2>/dev/null | grep -m1 -o '"Apple Development: [^"]*"' | tr -d '"' || true)
fi
[[ -n "$identity" ]] || identity=-
swift build --disable-sandbox --arch arm64 -c "$config" --scratch-path "$scratch"
bin=$(swift build --disable-sandbox --arch arm64 -c "$config" --scratch-path "$scratch" --show-bin-path)
pyi=${PYINSTALLER:-"$here/.venv/bin/pyinstaller"}
[[ -x "$pyi" ]] || { echo "Install engine/requirements-dev.txt in .venv before building."; exit 1; }
# Use the same interpreter as PyInstaller. No installs or network access at build time.
python_bin="${pyi:h}/python"
"$python_bin" tools/classifier_licenses.py
outdir=${LOQSORT_DIST:-"$here/dist"}
mkdir -p "$scratch/freeze" "$outdir"
"$python_bin" -m PyInstaller --noconfirm --log-level WARN --onefile --target-architecture arm64 --name loqsort-engine \
    --workpath "$scratch/freeze/work" --distpath "$scratch/freeze/bin" --specpath "$scratch/freeze" \
    --paths "$here/engine" "$here/engine/cli.py"
# Stage first. Only replace the previous product after all signing and checks succeed.
stage=$(mktemp -d "$outdir/.stage.XXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/LoqSort.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/Fixtures"
cp "$bin/LoqSort" "$bin/LoqSortReader" "$app/Contents/MacOS/"
cp "$scratch/freeze/bin/loqsort-engine" "$app/Contents/MacOS/"
cp "$here"/fixtures/*.json "$app/Contents/Resources/Fixtures/"
"$python_bin" tools/classifier_licenses.py "$app/Contents/Resources/ThirdPartyLicenses"
cp "$here/LICENSES/BAMA-MIT.txt" "$app/Contents/Resources/ThirdPartyLicenses/"
cp "$here/NOTICE" "$app/Contents/Resources/ThirdPartyLicenses/"
cp "$here/LICENSE" "$app/Contents/Resources/ThirdPartyLicenses/LoqSort-GPL-3.0.txt"
sed "s/__BUILD__/$(date +%Y%m%d%H%M)/" Info.plist.in > "$app/Contents/Info.plist"
if [[ "${LOQSORT_REVIEW_BUILD:-0}" == 1 ]]; then
    /usr/libexec/PlistBuddy -c "Set CFBundleIdentifier com.loqsort.review" -c "Set CFBundleDisplayName LoqSort Review" "$app/Contents/Info.plist"
fi
if [[ ! -f Resources/AppIcon.icns || -n "$(find Icon/AppIcon.icon -newer Resources/AppIcon.icns 2>/dev/null | head -1)" ]]; then
    DEVELOPER_DIR="${ICON_DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}" tools/make_icon.sh
fi
cp Resources/AppIcon.icns "$app/Contents/Resources/"
/usr/bin/sips -s format png "$here/Icon/MenuBarIcon.svg" --out "$app/Contents/Resources/MenuBarIcon.png" >/dev/null
[[ ! -f Resources/Assets.car ]] || cp Resources/Assets.car "$app/Contents/Resources/"
xattr -cr "$app"
codesign --force --deep --sign "$identity" "$app"
codesign --verify --deep --strict "$app"
if [[ -d "$outdir/LoqSort.app" ]]; then mv "$outdir/LoqSort.app" "$stage/previous.app"; fi
mv "$app" "$outdir/LoqSort.app"
echo "Built $outdir/LoqSort.app"
if [[ " $* " == *" --install "* ]]; then
    mkdir -p "$HOME/Applications"
    if [[ -e "$HOME/Applications/LoqSort.app" ]]; then
        installed_id=$(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$HOME/Applications/LoqSort.app/Contents/Info.plist")
        [[ "$installed_id" == "com.loqsort.local" ]] || { echo "The installation path belongs to a different app. The verified build is in dist/."; exit 1; }
    fi
    ditto "$outdir/LoqSort.app" "$HOME/Applications/LoqSort.app"
    codesign --verify --deep --strict "$HOME/Applications/LoqSort.app"
    app="$HOME/Applications/LoqSort.app"
else
    app="$outdir/LoqSort.app"
fi
[[ " $* " != *" --open "* ]] || open "$app"
