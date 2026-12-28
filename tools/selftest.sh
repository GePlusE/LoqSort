#!/bin/zsh
set -eu
here=${0:A:h:h}
app=${LOQSORT_APP:-"$here/dist/LoqSort.app"}
exec "$app/Contents/MacOS/LoqSort" --selftest
