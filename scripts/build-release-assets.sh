#!/usr/bin/env bash
set -euo pipefail

version="${1:-${RELEASE_VERSION:-}}"
if [[ -z "$version" ]]; then
  version="$(tr -d '[:space:]' < VERSION)"
fi

if [[ "$version" != v* ]]; then
  version="v$version"
fi

if [[ ! "$version" =~ ^v[0-9]+\.[0-9]+\.[0-9]+([-.][0-9A-Za-z.-]+)?$ ]]; then
  echo "Release version must look like v1.2.3 or v1.2.3-rc.1: $version" >&2
  exit 1
fi

version_number="${version#v}"
out_dir="${OUT_DIR:-dist}"
out_dir_abs="$(mkdir -p "$out_dir" && cd "$out_dir" && pwd)"
tmp_dir="$(mktemp -d)"

cleanup() {
  rm -rf "$tmp_dir"
}
trap cleanup EXIT

nix build path:.#freeDiskSysRom --out-link "$tmp_dir/result"

release_name="freedisksysrom-$version"
release_root="$tmp_dir/$release_name"
mkdir -p "$release_root"

cp "$tmp_dir/result/share/freedisksysrom/freedisksys.bin" "$release_root/freedisksys.bin"
cp "$release_root/freedisksys.bin" "$release_root/disksys.rom"
cp README.md COMPATIBILITY_TODO.md LICENSE THIRD_PARTY_NOTICES.md "$release_root/"
printf '%s\n' "$version_number" > "$release_root/VERSION"

checksum_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$@"
  else
    shasum -a 256 "$@"
  fi
}

(
  cd "$release_root"
  checksum_file freedisksys.bin disksys.rom > SHA256SUMS
)

rm -f "$out_dir_abs"/freedisksysrom-v*.bin
rm -f "$out_dir_abs"/disksys-v*.rom
rm -f "$out_dir_abs"/freedisksysrom-v*.tar.gz
rm -f "$out_dir_abs"/freedisksysrom-v*.zip
rm -f "$out_dir_abs"/SHA256SUMS

cp "$release_root/freedisksys.bin" "$out_dir_abs/freedisksysrom-$version.bin"
cp "$release_root/disksys.rom" "$out_dir_abs/disksys-$version.rom"
tar -czf "$out_dir_abs/$release_name.tar.gz" -C "$tmp_dir" "$release_name"

if command -v zip >/dev/null 2>&1; then
  (
    cd "$tmp_dir"
    zip -qr "$out_dir_abs/$release_name.zip" "$release_name"
  )
else
  echo "zip not found; skipping zip archive" >&2
fi

(
  cd "$out_dir_abs"
  checksum_file ./* > SHA256SUMS
)

echo "Release assets written to $out_dir_abs"
