#!/usr/bin/env bash
# Fetch GUT, the Godot unit test framework (MIT, https://github.com/bitwes/Gut), into
# client/addons/gut at a pinned commit. The addon isn't committed; CI and developers fetch it.
#   client/tests/get_gut.sh
# GUT 9.7.1 is the release made for Godot 4.7 (its README's version table).
set -euo pipefail
GUT_TAG="v9.7.1"
GUT_COMMIT="aeb5d4f3f7f0a6c9b5e178876d6c99b791fda605"

cd "$(dirname "$0")/.."
work="$(mktemp -d)"
git clone --quiet --depth 1 --branch "$GUT_TAG" https://github.com/bitwes/Gut.git "$work/gut"
got="$(git -C "$work/gut" rev-parse HEAD)"
if [ "$got" != "$GUT_COMMIT" ]; then
  echo "GUT $GUT_TAG points at $got, not the pinned $GUT_COMMIT; refusing to use it." >&2
  exit 1
fi
rm -rf addons/gut
mkdir -p addons
cp -R "$work/gut/addons/gut" addons/gut
echo "GUT $GUT_TAG ($GUT_COMMIT) is in client/addons/gut"
