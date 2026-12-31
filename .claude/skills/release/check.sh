#!/usr/bin/env bash
# Pre-release checks, in parallel: each test file, mypy, wheel build; then the
# wheel in an isolated environment. Prints ALL OK only if everything passed.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 1
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
export out

job() { # name, command...
  local name=$1; shift
  if "$@" >"$out/$name.log" 2>&1; then
    echo "ok    $name: $(tail -1 "$out/$name.log")"
  else
    echo "FAIL  $name"; tail -40 "$out/$name.log"; touch "$out/failed"
  fi
}
export -f job

rm -rf tmp/dist
job mypy uv run --frozen mypy --config-file mypy.ini &
job build uv build --wheel -o tmp/dist &
# shellcheck disable=SC2016
printf '%s\0' tests/test_*.py | xargs -0 -P 4 -I{} bash -c \
  'job "$(basename "$1")" uv run --frozen pytest -q -p no:cacheprovider "$1"' _ {}
wait

version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
wheel=tmp/dist/csvnorm-$version-py3-none-any.whl
installed=$(uv tool run --isolated --from "$wheel" csvnorm -v 2>/dev/null)
echo "wheel: ${installed:-does not run}"
[ "$installed" = "csvnorm $version" ] || touch "$out/failed"
uv tool run --isolated --from "$wheel" csvnorm test/utf8_basic.csv 2>/dev/null \
  | cmp - <(uv run --frozen csvnorm test/utf8_basic.csv 2>/dev/null) || touch "$out/failed"

[ -e "$out/failed" ] && { echo "CHECKS FAILED"; exit 1; }
echo "ALL OK ($version)"
