#!/usr/bin/env bash
set -Eeuo pipefail

LABS_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV="$LABS_DIR/.venv"
TOOLS="$VENV/.tools"
NODE_VERSION=26.12.1
INSPECTOR_VERSION=2.18.0
export PATH="$PATH:/usr/sbin:/sbin"

usage() {
    cat <<'HELP'
Usage: bash labs/install.sh

Set up all seven MCP labs on an Ubuntu 24.04 x86-64 workstation or VM.
Run as your normal user. The script uses sudo for missing system packages.
Lab 6's natural-language exercise uses the OpenAI API. Set OPENAI_API_KEY
in your shell before running that exercise.

After setup, run the lab commands from labs/ with .venv activated.
HELP
}

case "${1:-}" in
    "") ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
if (( $# > 1 )); then
    usage >&2
    exit 2
fi

fail() {
    printf 'Setup failed. %s\n' "$*" >&2
    exit 1
}

step() {
    printf '\n%s\n' "$1"
}

require_platform() {
    local ID="" VERSION_ID=""
    source /etc/os-release
    if [[ "$ID" != ubuntu || "$VERSION_ID" != 24.04 || "$(uname -m)" != x86_64 ]]; then
        fail 'This installer targets Ubuntu 24.04 on x86-64.'
    fi
    if (( EUID != 0 )); then
        AS_ROOT=(sudo --)
    fi
}

apt_install() {
    if [[ "$APT_UPDATED" == false ]]; then
        "${AS_ROOT[@]}" apt-get update
        APT_UPDATED=true
    fi
    "${AS_ROOT[@]}" apt-get install -y "$@"
}

install_system_dependencies() {
    local -a packages=()
    local compose_package=docker-compose-v2 buildx_package=docker-buildx docker_status
    command -v curl >/dev/null || packages+=(curl ca-certificates)
    command -v nginx >/dev/null || packages+=(nginx)
    command -v openssl >/dev/null || packages+=(openssl)
    command -v certutil >/dev/null || packages+=(libnss3-tools)
    command -v xz >/dev/null || packages+=(xz-utils)
    command -v ss >/dev/null || packages+=(iproute2)
    if ! /usr/bin/python3 -c 'import ensurepip, venv' >/dev/null 2>&1; then
        packages+=(python3 python3-venv)
    fi
    if ! command -v docker >/dev/null; then
        packages+=(docker.io "$compose_package" "$buildx_package")
    else
        docker_status="$(dpkg-query -W -f='${Status}' docker-ce 2>/dev/null || true)"
        if [[ "$docker_status" == 'install ok installed' ]]; then
            compose_package=docker-compose-plugin
            buildx_package=docker-buildx-plugin
        fi
        docker compose version >/dev/null 2>&1 || packages+=("$compose_package")
        docker buildx version >/dev/null 2>&1 || packages+=("$buildx_package")
    fi
    if (( ${#packages[@]} )); then
        apt_install "${packages[@]}"
    fi

    if ! command -v google-chrome >/dev/null; then
        local chrome="$SCRATCH/google-chrome-stable_current_amd64.deb"
        local chrome_url='https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb'
        curl -fSL --retry 3 --output "$chrome" "$chrome_url"
        # Let apt's unprivileged download worker read the vendor package in this scratch directory.
        chmod 755 "$SCRATCH"
        apt_install "$chrome"
        chmod 700 "$SCRATCH"
    fi
}

setup_python() {
    if [[ ! -x "$VENV/bin/python" ]]; then
        /usr/bin/python3 -m venv "$VENV"
    fi
    "$VENV/bin/python" -m pip install -r "$LABS_DIR/lab6/requirements.txt"
    mkdir -p "$TOOLS"
}

setup_node() {
    local release="node-v$NODE_VERSION-linux-x64"
    local archive="$release.tar.xz"
    local base="https://nodejs.org/dist/v$NODE_VERSION"
    local binary
    if [[ ! -x "$TOOLS/$release/bin/node" ]]; then
        curl -fSL --retry 3 --output "$SCRATCH/$archive" "$base/$archive"
        curl -fsSL --retry 3 --output "$SCRATCH/SHASUMS256.txt" "$base/SHASUMS256.txt"
        awk -v file="$archive" '$2 == file {print $1 "  " $2}' \
            "$SCRATCH/SHASUMS256.txt" > "$SCRATCH/node.sha256"
        (cd "$SCRATCH" && sha256sum --check node.sha256 && tar -xJf "$archive")
        mv -- "$SCRATCH/$release" "$TOOLS/$release"
    fi
    for binary in node npm npx; do
        ln -sfn "$TOOLS/$release/bin/$binary" "$VENV/bin/$binary"
    done
    export PATH="$VENV/bin:$PATH"
    node --version
    npx -y "@modelcontextprotocol/inspector@$INSPECTOR_VERSION" --version
}

prepare_docker() {
    local cli
    cli="$(type -aP docker |
        awk -v wrapper="$VENV/bin/docker" '$0 != wrapper && !seen {print; seen=1}')"
    [[ -n "$cli" ]] || fail 'Docker CLI is missing.'
    if ! "$cli" info >/dev/null 2>&1; then
        if ! systemctl is-active --quiet docker; then
            "${AS_ROOT[@]}" systemctl start docker
        fi
        "${AS_ROOT[@]}" "$cli" info >/dev/null
        if (( EUID != 0 )); then
            # Use sudo for this environment when the user has no access to the Docker socket.
            printf '#!/usr/bin/env bash\nexec sudo -- %q "$@"\n' "$cli" > "$VENV/bin/docker"
            chmod +x "$VENV/bin/docker"
        fi
    fi
    docker compose version
    docker compose -f "$LABS_DIR/lab4/compose.yaml" pull
    docker compose -f "$LABS_DIR/lab6/compose.yaml" pull
    docker compose -f "$LABS_DIR/lab7/compose.yaml" build inventory
}

AS_ROOT=()
APT_UPDATED=false
require_platform
SCRATCH="$(mktemp -d)"
trap 'rm -rf -- "$SCRATCH"' EXIT
trap 'printf "Setup stopped at line %s. See the preceding error.\n" "$LINENO" >&2' ERR

step '1. Check and install system dependencies'
install_system_dependencies
step '2. Install the Python packages in labs/.venv'
setup_python
step '3. Install Node.js and cache MCP Inspector'
setup_node
step '4. Cache the Docker images used by the labs'
prepare_docker
printf '\nSetup complete. Run the labs from this directory:\n'
printf '  cd %q\n  source .venv/bin/activate\n' "$LABS_DIR"
