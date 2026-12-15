#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
LABS_DIR="$ROOT/labs"
DRY_RUN=false

usage() {
    cat <<'HELP'
Usage: bash reset-env.sh [--dry-run]

Remove the disposable state created by the MCP training labs. Run as the same
normal user who ran the labs. Use --dry-run to preview the exact targets.

This removes Lab 4, 6, and 7 Compose containers, networks, and volumes; the
lab nginx instance; labs/.state and .state-run-*; the Python environment;
labs/.env; learner participant.py files; Python caches; and the Lab 6 query log.
Docker images, source files, and unrelated containers are retained.
HELP
}

case "${1:-}" in
    "") ;;
    --dry-run) DRY_RUN=true ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
if (( $# > 1 )); then
    usage >&2
    exit 2
fi

fail() {
    printf 'Reset stopped: %s\n' "$*" >&2
    exit 1
}

[[ -d "$LABS_DIR" && ! -L "$LABS_DIR" ]] || fail 'The labs directory must be local.'
[[ -f "$LABS_DIR/lab4/compose.yaml" ]] || fail 'Lab files are missing beside reset-env.sh.'
[[ -f "$LABS_DIR/lab6/compose.yaml" ]] || fail 'Lab 6 Compose file is missing.'
[[ -f "$LABS_DIR/lab7/compose.yaml" ]] || fail 'Lab 7 Compose file is missing.'
(( EUID != 0 )) || fail 'Run as your normal lab user, without sudo.'

show_command() {
    printf '%s' "$1"
    shift
    printf ' %q' "$@"
    printf '\n'
}

remove_path() {
    local target="$1"
    if [[ ! -e "$target" && ! -L "$target" ]]; then
        return
    fi
    if [[ "$DRY_RUN" == true ]]; then
        show_command 'Remove:' "$target"
    elif [[ -d "$target" && ! -L "$target" ]]; then
        rm -r -- "$target"
    else
        rm -f -- "$target"
    fi
}

check_foreground_processes() {
    local process cwd command_line
    for process in /proc/[0-9]*; do
        [[ -r "$process/cmdline" ]] || continue
        cwd="$(readlink "$process/cwd" 2>/dev/null || true)"
        [[ "$cwd" == "$LABS_DIR" || "$cwd" == "$ROOT" ]] || continue
        command_line="$(tr '\0' ' ' < "$process/cmdline" 2>/dev/null || true)"
        case "$command_line" in
            *lab4.protected_server*|*lab2/local_server.py*|*common.client*|\
            *lab6.participant*|*lab6.server*|*lab6.ask*)
                fail "Stop the foreground lab process ${process##*/} before resetting."
                ;;
        esac
    done
}

find_docker() {
    if [[ -x "$LABS_DIR/.venv/bin/docker" ]]; then
        DOCKER="$LABS_DIR/.venv/bin/docker"
    elif command -v docker >/dev/null 2>&1; then
        DOCKER="$(command -v docker)"
    else
        fail 'Docker is unavailable. Install or start Docker before resetting its lab projects.'
    fi
    "$DOCKER" info >/dev/null || fail 'Docker is not responding.'
}

stop_compose_projects() {
    local lab compose_file
    for lab in lab7 lab6 lab4; do
        compose_file="$LABS_DIR/$lab/compose.yaml"
        if [[ "$DRY_RUN" == true ]]; then
            show_command 'Would run:' docker compose -f "$compose_file" down -v --remove-orphans
        else
            "$DOCKER" compose -f "$compose_file" down -v --remove-orphans
        fi
    done
}

stop_lab_nginx() {
    local state="$LABS_DIR/.state"
    local pid_file="$state/nginx.pid"
    local pid command_line nginx_bin
    [[ -f "$pid_file" && ! -L "$state" ]] || return 0
    pid="$(< "$pid_file")"
    [[ "$pid" =~ ^[0-9]+$ ]] || fail 'The lab nginx PID file is invalid.'
    command_line="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    [[ -n "$command_line" ]] || return 0
    if [[ "$command_line" != *'nginx: master process'* ||
          "$command_line" != *"$state/nginx.conf"* ]]; then
        fail 'The lab nginx PID belongs to another process; inspect it before resetting.'
    fi
    if [[ "$DRY_RUN" == true ]]; then
        show_command 'Would run:' nginx -p "$state/" -c "$state/nginx.conf" -s quit
        return
    fi
    nginx_bin="$(command -v nginx || true)"
    [[ -n "$nginx_bin" ]] || fail 'nginx is unavailable; stop the lab proxy first.'
    "$nginx_bin" -p "$state/" -c "$state/nginx.conf" -s quit
}

remove_python_caches() {
    local directory cache
    for directory in "$LABS_DIR/common" "$LABS_DIR"/lab[0-9]*; do
        [[ -d "$directory" ]] || continue
        while IFS= read -r -d '' cache; do
            remove_path "$cache"
        done < <(find "$directory" -type d -name __pycache__ -prune -print0)
    done
}

remove_local_files() {
    local archive
    remove_path "$LABS_DIR/.state"
    for archive in "$LABS_DIR"/.state-run-*; do
        remove_path "$archive"
    done
    remove_path "$LABS_DIR/lab2/participant.py"
    remove_path "$LABS_DIR/lab6/participant.py"
    remove_path "$LABS_DIR/.env"
    remove_path "/tmp/mcp-lab6-queries-$(id -u).jsonl"
    remove_python_caches
    remove_path "$LABS_DIR/.pytest_cache"
    remove_path "$LABS_DIR/.ruff_cache"
    remove_path "$LABS_DIR/.venv"
}

if [[ "$DRY_RUN" != true ]]; then
    check_foreground_processes
    find_docker
fi
stop_compose_projects
stop_lab_nginx
remove_local_files
printf 'Lab reset %s.\n' "$([[ "$DRY_RUN" == true ]] && echo previewed || echo complete)"
