#!/usr/bin/env bash
set -euo pipefail

readonly version='@INSTALLER_VERSION@'
readonly portable_root='@PORTABLE_ROOT@'
runtime_version=${portable_root#power-dozer-v}
readonly runtime_version=${runtime_version%-linux-x86_64}
readonly payload_hash='@PAYLOAD_SHA256@'
readonly icon_hash='@ICON_SHA256@'
readonly icon_length='@ICON_LENGTH@'
readonly header_bytes=$((10#@HEADER_BYTES@))
readonly desktop_name=io.github.djultra64.PowerDozer.desktop
readonly owner_id=io.github.djultra64.PowerDozer
readonly scratch_owner="$owner_id.scratch"

die() {
    printf 'Power Dozer installer: %s\n' "$*" >&2
    exit 1
}

exists() {
    [[ -e "$1" || -L "$1" ]]
}

owned_directory() {
    [[ -d "$1" && ! -L "$1" && -f "$1/.installer-owner" && ! -L "$1/.installer-owner" ]] &&
        [[ $(<"$1/.installer-owner") == "$2" ]]
}

owned_app() {
    owned_directory "$1" "$owner_id"
}

make_scratch() {
    local directory
    directory=$(mktemp -d -- "$root/.$1.XXXXXXXX") || return
    printf '%s\n' "$scratch_owner" > "$directory/.installer-owner" || return
    printf '%s\n' "$directory"
}

remove_scratch() {
    local directory=$1 entry
    owned_directory "$directory" "$scratch_owner" || return 0
    # Keep ownership recorded until every other entry is gone so cleanup can be retried.
    for entry in "$directory"/{*,.[!.]*,..?*}; do
        if [[ $entry != "$directory/.installer-owner" ]]; then rm -rf -- "$entry"; fi
    done
    rm -- "$directory/.installer-owner"
    rmdir -- "$directory"
}

discard_app() {
    local discarded
    discarded=$(make_scratch retired)
    mv -T -- "$1" "$discarded/app"
    remove_scratch "$discarded"
}

guard_app() {
    local path=$1 executable
    if ! exists "$path"; then return 0; fi
    owned_app "$path" || die "An unmanaged application directory already exists at $path."
    if exists "$path/data" && [[ ! -L "$path/data" || $(readlink -- "$path/data") != ../data ]]; then
        die "Move the existing game data at $path/data to a safe location and try again."
    fi
    if [[ -e "$path/power-dozer" ]]; then
        for executable in /proc/[0-9]*/exe; do
            if [[ $executable -ef "$path/power-dozer" ]]; then
                die 'Close Power Dozer before upgrading or uninstalling.'
            fi
        done
    fi
}

owned_desktop() {
    [[ -L "$desktop" && $(readlink -- "$desktop") == "$app/$desktop_name" ]]
}

# Desktop Exec values undergo desktop-string unescaping before argument unescaping.
desktop_string() {
    local value=${1//\\/\\\\}
    value=${value//$'\t'/\\t}
    value=${value//$'\r'/\\r}
    value=${value//$'\n'/\\n}
    printf '%s' "$value"
}

desktop_exec() {
    local value=${1//\\/\\\\}
    value=${value//\"/\\\"}
    value=${value//\$/\\\$}
    value=${value//\`/\\\`}
    value=${value//%/%%}
    desktop_string "\"$value\""
}

check_digest() {
    local actual
    actual=$(sha256sum < "$2")
    [[ ${actual%% *} == "$1" ]] || die "$3 checksum failed. Download the installer again."
}

stage=
swapped=false
registered=false
completed=false

cleanup() {
    if [[ $completed == false ]]; then
        if [[ $registered == true ]] && owned_desktop; then
            rm -f -- "$desktop"
        fi
        if [[ $swapped == true ]] && owned_app "$app"; then
            discard_app "$app"
        fi
        if owned_app "$backup" && ! exists "$app"; then
            mv -T -- "$backup" "$app"
        fi
    fi
    if [[ -n $stage ]]; then remove_scratch "$stage"; fi
}

main() {
    local action=${1:---install} stale
    [[ $# -le 1 ]] || die "Use --help for usage."
    case "$action" in
        --help|-h)
            printf 'Power Dozer Linux installer v%s (runtime v%s)\n\n' "$version" "$runtime_version"
            printf '  --install    Install or refresh Power Dozer for this user (default)\n'
            printf '  --uninstall  Remove the application and menu entry, retaining game data\n'
            return
            ;;
        --install|--uninstall) ;;
        *) die "Use --help for usage." ;;
    esac
    [[ $EUID != 0 ]] || die 'Run as your desktop user without sudo.'
    [[ ${HOME:-} == /* ]] || die 'HOME must be an absolute path.'
    local data_home=${XDG_DATA_HOME:-}
    [[ $data_home == /* ]] || data_home="$HOME/.local/share"
    data_home=${data_home%/}
    [[ $data_home != *:* && $data_home != *$'\n'* && $data_home != *$'\r'* && $data_home != *$'\t'* ]] ||
        die 'The user data directory cannot contain a colon or control whitespace.'
    root="$data_home/power-dozer"
    app="$root/app"
    backup="$root/.app-backup"
    desktop="$data_home/applications/$desktop_name"

    if [[ $action == --uninstall ]] && ! exists "$root" && ! exists "$desktop"; then
        printf 'Power Dozer is already removed.\n'
        return
    fi
    [[ ! -L "$root" ]] || die "Refusing to use a symbolic link at $root."
    mkdir -p -- "$root"
    exec {lock}<"$root"
    flock -xn "$lock" || die 'Close Power Dozer and any other installer before trying again.'
    for stale in "$root"/.install.* "$root"/.retired.*; do
        remove_scratch "$stale"
    done
    guard_app "$app"
    guard_app "$backup"
    if exists "$desktop" && ! owned_desktop; then
        die "An unmanaged launcher already exists at $desktop."
    fi
    if exists "$backup"; then
        if owned_app "$app"; then
            discard_app "$backup"
        else
            mv -T -- "$backup" "$app"
        fi
    fi

    if [[ $action == --uninstall ]]; then
        if owned_desktop; then rm -- "$desktop"; fi
        if owned_app "$app"; then discard_app "$app"; fi
        printf 'Power Dozer removed. Game data retained at %s.\n' "$root/data"
        return
    fi

    [[ $(uname -m) == x86_64 ]] || die 'This installer requires an x86-64 system.'
    stage=$(make_scratch install)
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    local payload="$stage/portable.tar.gz"
    local icon="$stage/power-dozer.png"
    tail -c "+$((header_bytes + icon_length + 1))" -- "$0" > "$payload"
    check_digest "$payload_hash" "$payload" 'Portable archive'
    dd if="$0" of="$icon" iflag=skip_bytes,count_bytes bs=64K \
        "skip=$header_bytes" "count=$icon_length" status=none
    check_digest "$icon_hash" "$icon" 'Icon'
    tar --no-same-owner --no-same-permissions -xzf "$payload" -C "$stage"
    local new_app="$stage/$portable_root"
    mv -- "$icon" "$new_app/power-dozer.png"
    ln -s -- ../data "$new_app/data"
    printf '%s\n' "$owner_id" > "$new_app/.installer-owner"
    printf '%s\n' "$version" > "$new_app/INSTALLER_VERSION"
    cat > "$new_app/launch.sh" <<'LAUNCHER'
#!/usr/bin/env bash
set -euo pipefail
app=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=${app%/*}
exec {game_lock}<"$root"
flock -sn "$game_lock" || { printf 'Power Dozer setup is in progress. Try again shortly.\n' >&2; exit 1; }
exec "$app/Run Power Dozer.sh" --data-dir "$root/data" "$@"
LAUNCHER
    {
        printf '[Desktop Entry]\nType=Application\nName=Power Dozer\n'
        printf 'Exec=%s\n' "$(desktop_exec "$app/launch.sh")"
        printf 'Icon=%s\n' "$(desktop_string "$app/power-dozer.png")"
        printf 'Terminal=false\nCategories=Game;\n'
    } > "$new_app/$desktop_name"
    {
        printf '#!/usr/bin/env bash\n'
        printf 'export XDG_DATA_HOME=%q\n' "$data_home"
        printf 'set -- --uninstall "$@"\n'
        head -c "$header_bytes" -- "$0" | tail -n +2
    } > "$new_app/uninstall.sh"
    chmod +x -- "$new_app/launch.sh" "$new_app/uninstall.sh"

    mkdir -p -m 700 -- "$root/data"
    mkdir -p -- "${desktop%/*}"
    if owned_app "$app"; then mv -T -- "$app" "$backup"; fi
    swapped=true
    mv -T -- "$new_app" "$app"
    if ! owned_desktop; then
        registered=true
        ln -sT -- "$app/$desktop_name" "$desktop"
    fi
    completed=true
    if owned_app "$backup"; then discard_app "$backup"; fi
    printf 'Power Dozer runtime v%s installed. Open it from your applications menu or run:\n  %q\n' "$runtime_version" "$app/launch.sh"
}

main "$@"
exit 0
