#!/bin/zsh
set -eu
here=${0:A:h:h}
app=${LOQSORT_APP:-"$here/dist/LoqSort.app"}
export APP_SNAPSHOT=${APP_SNAPSHOT:-"$here/shots"}
exec "$app/Contents/MacOS/LoqSort" "$@"
