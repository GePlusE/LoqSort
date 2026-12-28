#!/bin/zsh
# Run the shared transport checks with the standalone Command Line Tools.
set -eu
here=${0:A:h:h}
mkdir -p "$here/.build/core-checks"
swiftc -DLOQSORT_STANDALONE_TEST -swift-version 6 -parse-as-library -module-cache-path "$here/.build/modules" \
    "$here/Sources/LoqSortKit/EngineProcess.swift" "$here/Tests/LoqSortKitTests/EngineProcessTests.swift" \
    -o "$here/.build/core-checks/test-transport"
"$here/.build/core-checks/test-transport"
