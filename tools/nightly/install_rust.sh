#!/bin/sh
# Install Rust in the robco-ci container, which has none, the way
# RobCo-Studio's own CI does it in its job "agreement": rustup-init at a
# pinned release, checked by its SHA-256, then the toolchain that
# rust-toolchain.toml in the RobCo-Studio checkout pins.
#
#     tools/nightly/install_rust.sh STUDIO_DIR
#
# It adds $HOME/.cargo/bin to $GITHUB_PATH when that variable is set, so
# the later steps find cargo. Linux x86_64 only, the host of the container.
set -eu

RUSTUP_VERSION=1.28.2
RUSTUP_SHA256=20a06e644b0d9bd2fbdbfd52d42540bdde820ea7df86e92e533c073da0cdd43c

if [ "$#" -ne 1 ] || [ ! -f "$1/rust-toolchain.toml" ]; then
    echo "install_rust: usage: install_rust.sh STUDIO_DIR, a folder with rust-toolchain.toml" >&2
    exit 2
fi
studio=$1

dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
f="$dir/rustup-init"
curl -fsSLo "$f" \
    "https://static.rust-lang.org/rustup/archive/$RUSTUP_VERSION/x86_64-unknown-linux-gnu/rustup-init"
echo "$RUSTUP_SHA256  $f" | sha256sum -c -
chmod +x "$f"
"$f" -y --no-modify-path --profile minimal --default-toolchain none
if [ -n "${GITHUB_PATH:-}" ]; then
    echo "$HOME/.cargo/bin" >> "$GITHUB_PATH"
fi
cd "$studio"
"$HOME/.cargo/bin/rustup" toolchain install
