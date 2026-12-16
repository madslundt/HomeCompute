#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

readonly root=/etc/homecompute-openbot-vision
readonly unit=homecompute-openbot-vision.service
readonly unit_file="/etc/systemd/system/$unit"
readonly action=$1
shift

run_installed() (
  cd "$root/current"
  bash manage.sh "$1"
)

case "$action" in
  status)
    systemctl --quiet is-active "$unit"
    cmp -s "$root/current/$unit" "$unit_file"
    printf 'OpenBot vision guest revision %s\n' "$(basename "$(readlink -f "$root/current")")"
    run_installed status
    ;;
  rollback)
    exec 9>/run/lock/homecompute-openbot-vision.lock
    flock -n 9
    run_installed rollback
    systemctl disable --now "$unit"
    ;;
  prepare|apply)
    revision=$1
    [[ "$revision" =~ ^[0-9a-f]{40}$ && "$EUID" == 0 ]]
    source_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"
    exec 9>/run/lock/homecompute-openbot-vision.lock
    flock -n 9
    [[ ! -L "$root" && ! -L "$root/releases" ]]
    release="$root/releases/$revision"
    [[ ! -L "$release" ]]
    install -d -m 0755 "$release"
    stage_asset() {
      local source=$1 destination="$release/$2"
      if [[ -e "$destination" || -L "$destination" ]]; then
        [[ ! -L "$destination" ]] && cmp -s "$source_dir/$source" "$destination"
      else
        install -m 0644 "$source_dir/$source" "$destination"
      fi
    }
    stage_asset compose.vision.yaml compose.vision.yaml
    stage_asset vision-manage.sh manage.sh
    stage_asset vision-configure.py configure.py
    stage_asset "$unit" "$unit"
    (cd "$release" && bash manage.sh prepare)
    if [[ "$action" == prepare ]]; then exit 0; fi

    previous=
    if [[ -e "$root/current" || -L "$root/current" ]]; then
      previous="$(readlink -f "$root/current")"
      [[ "$previous" == "$root/releases/"* && "${previous##*/}" =~ ^[0-9a-f]{40}$ ]]
      cmp -s "$previous/$unit" "$unit_file"
    else
      [[ ! -e "$unit_file" && ! -L "$unit_file" ]]
    fi
    if [[ "$release" != "$previous" ]]; then
      systemctl stop "$unit" 2>/dev/null || [[ -z "$previous" ]]
      install -m 0644 "$release/$unit" "$unit_file"
      ln -sfnT -- "$release" "$root/current"
      systemctl daemon-reload
    fi
    if ! systemctl start "$unit" || ! run_installed apply || ! run_installed status; then
      if [[ -n "$previous" && "$previous" != "$release" ]]; then
        systemctl stop "$unit"
        ln -sfnT -- "$previous" "$root/current"
        install -m 0644 "$previous/$unit" "$unit_file"
        systemctl daemon-reload
        systemctl start "$unit"
      elif [[ -z "$previous" ]]; then
        run_installed rollback
        systemctl stop "$unit"
      fi
      exit 1
    fi
    systemctl enable "$unit"
    ;;
  *) exit 2 ;;
esac
