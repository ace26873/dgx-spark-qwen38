#!/usr/bin/env bash
# Install the DeepSeek V4.1 Flash 1214 lane, IN BETA: DeepSeek's V4.1-Flash-1214 in the hVQ pack of ds4-dfm-rs
# (Baekpica/DeepSeek-V4.1-Flash-1214-VQ-GGUF, MIT: its routed experts vector-quantized to about 1.6 bits a weight, the
# model 105.8 GiB resident in memory, and DeepSeek's own two Engram tables, 203 GB, which the engine reads from the disk
# row by row as the tokens need them), served by ds4-dfm-rs's own server from the image its project publishes, on the
# text lanes' port behind the proxy and its key, with a window of 524,288 tokens (THE WINDOW, below), one request at a
# time, its images read too. Idempotent, and safe to run alone.
#
#   ./lanes/install-deepseek-v41.sh                 first install, or update in place
#   ./lanes/install-deepseek-v41.sh --no-smoke      skip the proof at the end
#   ./lanes/install-deepseek-v41.sh --uninstall     remove the unit (the pack's files kept, said)
#   ./lanes/install-deepseek-v41.sh --units-only    the unit alone: no image, no file (install.sh, on demand)
#   ./lanes/install-deepseek-v41.sh --prepare       its image and its files, the model assembled, with no sudo: the
#                                              cockpit's first Load runs it (./lanes/prepare-lane.sh deepseek-v41)
#   ./lanes/install-deepseek-v41.sh --fetch         its files, what is missing of them, the model assembled, with no
#                                              sudo: switch-model.sh deepseek-v41 runs it before --stage
#   ./lanes/install-deepseek-v41.sh --stage FILE    the unit for the files on the disk, written to FILE with no sudo:
#                                              switch-model.sh deepseek-v41 installs FILE
#
# IN BETA. Never a default: install.sh puts its unit in like any lane's and never switches to it, nor boots it, by itself.
# Its numbers (docs/deepseek-v41-lane.md) were measured on the reference box with the pinned image and files.
#
# THE FILES (317.6 GB to download), pinned in lanes/deepseek-v41-files.txt by their sha256 and size, all in one folder,
# DEEPSEEK_V41_DIR (~/.local/share/qwen38-deepseek-v41 by default, the home's disk): the model, which the pack ships as
# 40 byte ranges, assembled there in their order and checked against its own sha256 (each range deleted once appended,
# as the pack's own instructions do, so the assembly asks one range of disk more, not the model twice); its vision tower;
# and deepseek-engram/, the two Engram tables. Fetched with gguf-fetch.py into a cache of their own in that folder, then
# moved into place (the same disk: a rename). A file already there, or a link to one elsewhere (a box that holds the pack
# on another disk), is checked against its pin once (its sha256, recorded with its size and date) and used where it
# lies, the model's window written in it there, a link's file too (THE WINDOW).
#
# THE ENGRAM ON A FAST DISK. The engine reads Engram rows for every token, prefill and decode alike: from a USB disk, its
# prefill of 128,885 tokens ran at 157 tokens/s, from the box's internal NVMe disk at 1,687 (2026-12-16).
# The tables on a USB or a rotating disk are refused (DEEPSEEK_V41_SLOW_DISK=1 serves from it anyway); the model itself
# is read once, at the start, and may be on any disk.
#
# THE SECCOMP PROFILE. The engine reads those rows with io_uring, which Docker's default profile refuses: it then read
# them one by one, a prefill ten times slower again (51 tokens/s, 2026-12-16). The lane's container runs under Docker's
# own default profile with the three io_uring calls allowed: this writes it to ~/.config/qwen38/seccomp-deepseek-v41.json
# from Docker's file at a pinned commit, checked against its sha256, the three calls added, nothing else changed.
#
# THE WINDOW: 524,288 tokens, one request at a time, the engine's serial lane for V4.1. ds4-dfm-rs reads V4.1's window
# from the model's header alone (deepseek4.context_length, 1,048,576 as the pack publishes it) and refuses --ctx for it,
# and before each request it asks the box twice the prefill's peak of available memory, of which the window's KV is 904
# bytes a token: at the pack's window, a conversation of 64,000 tokens with one image asked 7.4 GiB (its refusal,
# 2026-12-17), about all the box has beside the model once the lane has served (7.0 to 8.1 GiB between its requests).
# So the lane sets the window in the header to the 524,288 tokens its clients are given, in place (gguf-window.py, 8
# bytes; the model's size does not change), and pins the file as it serves it by its own sha256: each request then asks
# 904 MiB less (6.5 GiB for that conversation). That key bounds the engine's context and sizes what it allocates, and
# nothing it computes reads it (its RoPE reads the model's original context, a constant of 65,536). --uninstall, and
# uninstall.sh, write 1,048,576 back, the model as the pack publishes it, when they keep the files.
#
# THE BOX ITS OWN. The lane leaves the box about 4 GiB at its lowest: nothing runs beside it. Its unit conflicts with
# every other engine unit, as each engine unit does, and the lanes beside every lane (embeddings, Clipstral, OvisOCR3)
# and the speech lane refuse to start beside it or while it is the boot lane (their units' heads, the speech lane's
# launcher); its Load from the cockpit stops them first.
# A 64 GB DGX Spark refuses it.
# NO_COLOR set (no-color.org: any value but empty): plain text for a screen reader or a log, no color, no drawn mark,
# and no progress drawn again in place (docker pull --quiet on a terminal, Hugging Face's bars off). The same block in
# every script, which uses some of its colors only:
# shellcheck disable=SC2034
if [ -n "${NO_COLOR:-}" ]; then C_OFF='' C_STEP='' C_FAIL='' C_ERR='' C_DONE='' C_OK='' C_WARN='' C_MARK='' C_ARROW='' C_CHECK='' C_PULL=''
  export HF_HUB_DISABLE_PROGRESS_BARS=1
  if [ -t 1 ]; then C_PULL=1; fi   # docker draws its progress again in place on a terminal only
else C_OFF=$'\033[0m' C_STEP=$'\033[1;36m' C_FAIL=$'\033[0;31m' C_ERR=$'\033[1;31m' C_DONE=$'\033[1;32m' C_OK=$'\033[0;32m' C_WARN=$'\033[1;33m' C_MARK='── ' C_ARROW='▶ ' C_CHECK='✅ ' C_PULL=; fi
set -euo pipefail
# One spelling of the home, without a trailing slash, as install.sh says why: the cockpit's
# exact-argv sudoers is rendered from it and has to match the cockpit's own calls (2026-10-22).
while [ -n "${HOME:-}" ] && [ "$HOME" != / ] && [ "${HOME%/}" != "$HOME" ]; do HOME="${HOME%/}"; done; export HOME
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT=qwen38-deepseek-v41.service
# where systemd reads the units, the one variable lanes.sh and llamacpp-lane.sh read the other units by
INSTALLED="${LANES_UNIT_DIR:-/etc/systemd/system}/$UNIT"
CONTAINER=qwen38-deepseek-v41
die(){ printf '\n'"${C_ERR-}"'ERROR:'"${C_OFF-}"' %s\n' "$*" >&2; exit 1; }
step(){ printf '\n'"${C_STEP-}${C_MARK-}"'%s'"${C_OFF-}"'\n' "$*"; }

# Under sudo every path below moves to /root: the cache, the config and the key the unit
# reads. install.sh refuses the same way, for the same reason.
if [ "$(id -u)" = "0" ] && [ "${ALLOW_ROOT:-0}" != "1" ]; then
  die "run this as the user who will use the box, not as root (everything it installs is addressed from \$HOME)."
fi

SMOKE=1; ACTION=install; MODE=full
for a in "$@"; do case "$a" in
  --no-smoke) SMOKE=0 ;;
  --uninstall) ACTION=uninstall ;;
  # The two halves of a lane installed on demand, as for the other lanes: --units-only puts in what needs root (the
  # unit, its start scripts) and nothing heavy, and --prepare fetches the rest as the user, with no sudo, when the
  # cockpit first loads the lane.
  --units-only) [ "$MODE" = full ] || die "--units-only and --prepare are the two halves of an install: one at a time"; MODE=units ;;
  --prepare) [ "$MODE" = full ] || die "--units-only and --prepare are the two halves of an install: one at a time"; MODE=prepare ;;
  --fetch) [ "$MODE" = full ] || die "--fetch is a mode of its own"; MODE=fetch ;;
  --stage) [ "$MODE" = full ] || die "--stage is a mode of its own"; MODE=stage ;;
  -h|--help) awk 'NR > 1 && !/^#/ { exit } NR > 1' "$0"; exit 0 ;;
  *) if [ "$MODE" = stage ] && [ -z "${STAGE_OUT:-}" ]; then STAGE_OUT="$a"; else die "unknown option: $a"; fi ;;
esac; done
if [ "$MODE" = stage ] && [ -z "${STAGE_OUT:-}" ]; then die "--stage takes the file to write the unit to"; fi

CONFIG_DIR="$HOME/.config/qwen38"
# the text lane the box comes back to, one record shared with switch-model.sh (lanes.sh)
# shellcheck source=lanes/lanes.sh
. "$HERE/lanes/lanes.sh"
# A 64 GB DGX Spark cannot hold this lane (boxmem.py): refused there before anything is fetched,
# and --uninstall still takes away what an older release put there.
[ "$ACTION" = uninstall ] || [ "$(box_mem_class)" != 64 ] || lane_fits deepseek-v41 || die "The DeepSeek V4.1 Flash 1214 lane needs a 128 GB DGX Spark, and this box is a 64 GB one. Its model alone holds 105.8 GiB."
# A terminal opened before the account joined the docker group: the run goes on with it (lanes.sh).
docker_session bash "$HERE/lanes/${BASH_SOURCE[0]##*/}" "$@"
# what the llama.cpp lanes' installers share and this one uses too: the fetch of pinned files with Python's standard
# library (gguf-fetch.py), the check of the files at the unit's start (llamacpp-files.sh), and vllm-lane.sh's engine
# cache and port, uninstall, service, preflight, room and proof
# shellcheck source=lanes/llamacpp-lane.sh
. "$HERE/lanes/llamacpp-lane.sh"
VLANE=deepseek-v41; VLANE_SHORT="DeepSeek V4.1 Flash 1214"

# The pins, at column 0 like install.sh's. switch-model.sh, check-pins.sh and the cockpit read them here.
# The pack at its revision of 2026-12-15 (its files listed in lanes/deepseek-v41-files.txt).
DEEPSEEK_V41_REPO="Baekpica/DeepSeek-V4.1-Flash-1214-VQ-GGUF"
DEEPSEEK_V41_REV="bf762e520282a34c64be67432441b00fc9a6ed16"
# ds4-dfm-rs's server image for arm64 (CUDA 13.5.1, built for the GB10), as its project publishes it, by its digest,
# read in the registry on 2026-12-16 (created 2026-12-16 05:04 UTC). It ran on the reference box's driver of the 580
# branch (CUDA 13.0) for every measure of docs/deepseek-v41-lane.md.
DEEPSEEK_V41_IMAGE="cr.hf.co/baekpica/ds4-dfm-rs@sha256:ef6b67294b9dfe832a5e0778bb99fe9a705a43667b68b882236a6eebb5ce7e35"
# Docker's own default seccomp profile, as Docker 29.6.2 builds it in (moby, tag docker-v29.6.2, its vendored
# github.com/moby/profiles/seccomp), at that tag's commit, by its sha256 (read 2026-12-16)
DEEPSEEK_V41_SECCOMP_URL="https://raw.githubusercontent.com/moby/moby/3d80467678f6e36325fa9ae3dd486fe91e5652e3/vendor/github.com/moby/profiles/seccomp/default.json"
DEEPSEEK_V41_SECCOMP_SHA="536529b665dd0972c37bfb569f5d4ac8a53592e7b00752bc39ff063ca9864c74"
# the files at this revision, 317.6 GB, rounded up: the room their fetch asks
DEEPSEEK_V41_GB="318"
# The window the lane serves, written in the model's header (THE WINDOW, above), and the model's sha256 once it is: the
# pack's assembled model with that one value changed, computed on the reference box on 2026-12-17.
DEEPSEEK_V41_WINDOW="524288"
DEEPSEEK_V41_SERVED_SHA="0f92182bac3cee7db101571f0d91397578e838f5e932b5108fd4b8ba187efdb4"
# The memory the unit's start asks before it loads the model, in GiB available (its memory gate): measured on the
# reference box, the lane takes 107.6 to 109.2 GiB of it once ready (twelve starts, 2026-12-16 and 2026-12-17), and a
# start from 116.0 GiB served a 515,543-token prompt (2026-12-16). Lower it at your own risk: under it the engine refuses
# every request, or worse, holds the box at its memory's edge. Given (DEEPSEEK_V41_MEM_GATE_GIB), it is kept for the
# runs after, as the folder is (keep_choices, below): a Load from the cockpit renders the unit with none of the user's
# environment, and put the gate back at 116 (found in review, 2026-12-17).
GATE_CHOICE="$CONFIG_DIR/deepseek-v41-mem-gate"
GATE_GIVEN=""
if [ -n "${DEEPSEEK_V41_MEM_GATE_GIB:-}" ]; then
  MEM_GATE_GIB="$DEEPSEEK_V41_MEM_GATE_GIB"; GATE_GIVEN=1
elif [ -s "$GATE_CHOICE" ]; then
  MEM_GATE_GIB="$(head -1 "$GATE_CHOICE")"
else
  MEM_GATE_GIB=116
fi
# checked here, before keep_choices can write it down for the runs after; an --uninstall never stops on it
if [ "$ACTION" != uninstall ]; then
  case "$MEM_GATE_GIB" in
    ''|*[!0-9]*)
      [ -n "$GATE_GIVEN" ] && die "DEEPSEEK_V41_MEM_GATE_GIB is a number of GiB, got: $MEM_GATE_GIB"
      die "$GATE_CHOICE holds no number of GiB (it holds: $MEM_GATE_GIB): delete it, or give DEEPSEEK_V41_MEM_GATE_GIB" ;;
  esac
fi
# DEEPSEEK_V41_SLOW_DISK=1 (THE ENGRAM ON A FAST DISK) the same way: its Load ran --fetch with none of the user's
# environment, and refused the tables on that disk again (found in review, 2026-12-17).
SLOW_CHOICE="$CONFIG_DIR/deepseek-v41-slow-disk"
SLOW_GIVEN=""
if [ -n "${DEEPSEEK_V41_SLOW_DISK:-}" ]; then
  SLOW_GIVEN=1
  # forgotten at once when given as anything but 1, before a refusal can stop the run: the refusal is the safe side (kept
  # only by a run that went through, keep_choices)
  [ "$DEEPSEEK_V41_SLOW_DISK" = 1 ] || rm -f "$SLOW_CHOICE"
elif [ -s "$SLOW_CHOICE" ]; then
  DEEPSEEK_V41_SLOW_DISK="$(head -1 "$SLOW_CHOICE")"
fi
MODEL="$DEEPSEEK_V41_REPO"; MODEL_REV="$DEEPSEEK_V41_REV"
LOCAL_IMAGE="$DEEPSEEK_V41_IMAGE"
# The pull at its peak: 3.7 GB of image, unpacked beside its layers: estimated, not measured.
IMAGE_GB=8

# The pinned files (lanes/deepseek-v41-files.txt): the 40 ranges, the vision tower, the two Engram tables, the model.
FILES_LIST="$HERE/lanes/deepseek-v41-files.txt"
PARTS=(); VISION=""; ENGRAM=(); ASSEMBLED=""
while read -r kind spec; do
  case "$kind" in
    part) PARTS+=("$spec") ;;
    vision) VISION="$spec" ;;
    engram) ENGRAM+=("$spec") ;;
    assembled) ASSEMBLED="$spec" ;;
    ''|'#'*) ;;
    *) die "lanes/deepseek-v41-files.txt: unknown line kind $kind (repo bug: please open an issue)" ;;
  esac
done < "$FILES_LIST"
{ [ "${#PARTS[@]}" -eq 40 ] && [ -n "$VISION" ] && [ "${#ENGRAM[@]}" -eq 2 ] && [ -n "$ASSEMBLED" ]; } \
  || die "lanes/deepseek-v41-files.txt does not list 40 parts, the vision tower, two Engram tables and the model (repo bug)"
spec_sha(){ local r="${1##*=}"; printf '%s\n' "${r%%:*}"; }
spec_size(){ printf '%s\n' "${1##*:}"; }
spec_name(){ printf '%s\n' "${1%%=*}"; }
# the model as the lane serves it: the same file, its window set in its header (THE WINDOW), pinned by its own sha256
SERVED="$(spec_name "$ASSEMBLED")=$DEEPSEEK_V41_SERVED_SHA:$(spec_size "$ASSEMBLED")"

# The text lanes' cache and port: this lane is one of them for the proxy (vllm-lane.sh).
vlane_engine_env "${DEEPSEEK_V41_PORT:-}"

# DEEPSEEK_V41_DIR (above): given, kept for the runs after in a file of its own (a Load from the cockpit stages the unit
# with none of the user's environment); else the folder kept before, or the default.
DIR_CHOICE="$CONFIG_DIR/deepseek-v41-dir"
DIR_GIVEN=""
if [ -n "${DEEPSEEK_V41_DIR:-}" ]; then
  DS_DIR="${DEEPSEEK_V41_DIR%/}"; DIR_GIVEN=1
elif [ -s "$DIR_CHOICE" ]; then
  DS_DIR="$(head -1 "$DIR_CHOICE")"
else
  DS_DIR="$HOME/.local/share/qwen38-deepseek-v41"
fi
case "$DS_DIR" in /*) ;; *) die "DEEPSEEK_V41_DIR must be an absolute path, got: $DS_DIR" ;; esac
# a mount names its source in a comma-separated list, and the unit is rendered with sed on |
case "$DS_DIR" in *[[:space:],\|]*) die "DEEPSEEK_V41_DIR may hold no space, comma or |: $DS_DIR" ;; esac
KV_DIR="$DS_DIR/kv"
FETCH_HF="$DS_DIR/.fetch"
CHECKED="$DS_DIR/.checked"
# THE PINS' MARK: a file named by what this version pins (the files list, and the model as the lane serves it, its window
# with it), made once every file the unit mounts is found checked against those pins, and named by the unit's start,
# which does not start without it. A version that moves a pin names another mark: its unit then reads what the box
# lacks, lanes.sh's unit_needs says so, and an update leaves it waiting for the lane's Load, which fetches and checks the
# files. The pack's files keep their names whatever the pins, so a moved pin went unseen, and an update fetched 113.6 GB
# or hashed it in the update itself (found in review, 2026-12-17). Taken away before a run changes a file.
PINS_MARK="$CHECKED/pins-$({ cat "$FILES_LIST"; printf '%s %s\n' "$DEEPSEEK_V41_SERVED_SHA" "$DEEPSEEK_V41_WINDOW"; } | sha256sum | cut -c1-16)"
drop_pins(){ rm -f -- "$CHECKED"/pins-*; }
SECCOMP="$CONFIG_DIR/seccomp-deepseek-v41.json"
BASE_NAME="$(spec_name "$ASSEMBLED")"; VISION_NAME="$(spec_name "$VISION")"
keep_choices(){
  [ -n "$DIR_GIVEN$GATE_GIVEN$SLOW_GIVEN" ] || return 0
  mkdir -p "$CONFIG_DIR"
  if [ -n "$DIR_GIVEN" ]; then
    if [ "$DS_DIR" = "$HOME/.local/share/qwen38-deepseek-v41" ]; then rm -f "$DIR_CHOICE"; else echo "$DS_DIR" > "$DIR_CHOICE"; fi
  fi
  if [ -n "$GATE_GIVEN" ]; then
    if [ "$MEM_GATE_GIB" = 116 ]; then rm -f "$GATE_CHOICE"; else echo "$MEM_GATE_GIB" > "$GATE_CHOICE"; fi
  fi
  if [ -n "$SLOW_GIVEN" ] && [ "$DEEPSEEK_V41_SLOW_DISK" = 1 ]; then echo 1 > "$SLOW_CHOICE"; fi
}

if [ "$ACTION" = uninstall ]; then
  step "Removing the DeepSeek V4.1 Flash 1214 lane (beta)"
  vlane_uninstall_unit
  vlane_uninstall_clients
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  pin_untag "$VLANE"
  echo "the image ${LOCAL_IMAGE:0:40}... stays until a docker image prune (docker rmi it yourself if nothing else uses it)"
  other="$(grep -lsF 'llamacpp-files.sh' "$LANES_UNIT_DIR"/qwen38-*.service 2>/dev/null | grep -vxF "$INSTALLED" | head -1 || true)"
  [ -n "$other" ] || rm -f "$CONFIG_DIR/llamacpp-files.sh"
  rm -f "$SECCOMP"
  # the model kept as the pack publishes it: its window written back (THE WINDOW, above)
  model="$(readlink -m -- "$DS_DIR/$BASE_NAME")"
  if [ -f "$model" ] && [ -w "$model" ]; then
    python3 -I "$HERE/lanes/gguf-window.py" "$model" "$DEEPSEEK_V41_WINDOW" 1048576 || true
    rm -f "$CHECKED/$(printf '%s' "$BASE_NAME" | tr '/' '_')"
    drop_pins
  fi
  if [ -d "$DS_DIR" ] && [ "$DS_DIR" = "$HOME/.local/share/qwen38-deepseek-v41" ]; then
    echo "the pack's files are kept in $DS_DIR (about 317 GB): delete them yourself for the space: rm -rf $DS_DIR"
  elif [ -d "$DS_DIR" ]; then
    # a folder of the user's choosing may hold more than the lane's files (a disk's own mount point): the command names
    # the lane's own alone (found in review, 2026-12-17); a link to another disk goes, never its file
    own=""
    for f in "$BASE_NAME" "$BASE_NAME.assembling" "$VISION_NAME" deepseek-engram kv .fetch .checked; do
      if [ -e "$DS_DIR/$f" ] || [ -L "$DS_DIR/$f" ]; then own="$own $(printf '%q' "$DS_DIR/$f")"; fi
    done
    # none of them there (a folder named for a run that fetched nothing, --units-only): no command, where it printed
    # rm -rf and nothing after (found in review, 2026-12-17)
    [ -z "$own" ] || echo "the pack's files are kept in $DS_DIR (about 317 GB): delete them yourself for the space: rm -rf$own"
  fi
  # The pack is kept, and with it the records of its folder and of the settings given for it (keep_choices), which a next
  # install reads: uninstall.sh takes them with the config. Taken away here, a reinstall fetched the 318 GB again into
  # the default folder (found in review, 2026-12-17).
  kept=""
  for f in "$DIR_CHOICE" "$GATE_CHOICE" "$SLOW_CHOICE"; do
    if [ -f "$f" ]; then kept="$kept $f"; fi
  done
  [ -z "$kept" ] || echo "the lane's settings are kept for a next install:$kept (rm -f them to forget them)"
  exit 0
fi

# Where a pinned file lives in the folder (the Engram tables in deepseek-engram/, as the pack names them), and the file
# that place resolves to (a link to another disk followed).
place(){ printf '%s\n' "$DS_DIR/$(spec_name "$1")"; }
resolved(){ readlink -m -- "$(place "$1")"; }
# Whole: its place resolves to a regular file of the pinned size.
whole(){ local r; r="$(resolved "$1")"; [ -f "$r" ] && [ "$(stat -c %s -- "$r")" = "$(spec_size "$1")" ]; }
# Checked: its sha256 was found equal to the pin, for the file as it is now (its size and date recorded with it).
check_record(){ local r; r="$(resolved "$1")"; printf '%s %s %s %s\n' "$(spec_sha "$1")" "$(spec_size "$1")" "$(stat -c %Y -- "$r")" "$r"; }
check_file(){ printf '%s\n' "$CHECKED/$(spec_name "$1" | tr '/' '_')"; }
checked(){ whole "$1" && [ "$(cat "$(check_file "$1")" 2>/dev/null)" = "$(check_record "$1")" ]; }
note_checked(){ mkdir -p "$CHECKED"; check_record "$1" > "$(check_file "$1").tmp" && mv -f "$(check_file "$1").tmp" "$(check_file "$1")"; }
check_sha(){
  local got
  checked "$1" && return 0
  # its size to a tenth of a GB: the vision tower's 0.97 GB read "0 GB" in whole ones (2026-12-17)
  echo "checking $(spec_name "$1") against its pin, once (sha256 of $(awk -v b="$(spec_size "$1")" 'BEGIN { printf "%.1f", b / 1e9 }') GB)"
  got="$(sha256sum -- "$(resolved "$1")" | cut -d' ' -f1)"
  [ "$got" = "$(spec_sha "$1")" ] \
    || die "$(spec_name "$1") ($(resolved "$1")) is not the pinned file: sha256 $got where the pin says $(spec_sha "$1"). Nothing is served from it: remove it, and the next run fetches it again."
  note_checked "$1"
}
# The pins' mark (above): made when the records say every file the unit mounts checked against these pins; nothing is
# hashed for it. The marks of other pins stay: the unit in place names one, and an update renders the new unit before
# anything says it replaces that one (taken away there, the unit in place read as lacking its files, an update put the
# new unit in its place without waiting, its image there or not, and the unit in place no longer started; found in
# review, 2026-12-17). drop_pins (above, which --uninstall runs too) takes every mark away, before a file changes, so
# that a mark left says what it says.
note_pins(){
  if checked "$SERVED" && checked "$VISION" && checked "${ENGRAM[0]}" && checked "${ENGRAM[1]}"; then
    : > "$PINS_MARK"
  fi
}
# Moved: the file there is the one a run checked against another pin, as its record says (another sha, with the size,
# date and place of the file as it is now). A version that moves a pin at the same size had its file taken for whole by
# its size alone, then hashed and refused at the Load, to be removed by hand (found in review, 2026-12-17): it is fetched
# again, as a file of another size is, unless its place is a link (linked_away, below). The model's record holds the sha
# it was checked at, as the pack publishes it or as the lane serves it, and either of this version's is no move; a
# version that changes the window changes the latter at the same size, and its model is then fetched again from its
# ranges (113.6 GB), unless that version says otherwise.
moved(){
  local rec now
  rec="$(cat "$(check_file "$1")" 2>/dev/null)" || return 1
  now="$(check_record "$1")"
  [ -n "$rec" ] && [ "${rec#* }" = "${now#* }" ] && [ "${rec%% *}" != "$(spec_sha "$1")" ] || return 1
  [ "$1" != "$ASSEMBLED" ] || [ "${rec%% *}" != "$DEEPSEEK_V41_SERVED_SHA" ]
}
# Changed: the file there is not the one its record says was checked (its size, its date or its place another, or no
# record): a copy cut short, a disk's error, a file put there by hand. The unit in place would start on it (its check
# sees a file that is not empty), so the marks go before anything is fetched (fetch_files): kept through the download, a
# crash of its engine or a reboot started it on a table cut short (found in review, 2026-12-17). A file its record says,
# moved or not, keeps them: the unit in place was checked with it.
changed(){
  local r rec
  r="$(resolved "$1")"
  [ -e "$r" ] || return 1
  rec="$(cat "$(check_file "$1")" 2>/dev/null)"
  # the size, date and place recorded when its sha was found equal to its pin's, against the file's own (the pin's size,
  # moved since, says nothing of the file)
  [ "${rec#* }" != "$(stat -c '%s %Y' -- "$r") $r" ]
}

# The disk a file is on, when it is a slow one for rows read at random: usb, rotational, or nothing (a fast disk, or one
# this cannot tell).
slow_disk(){
  local src dev pk n=0 tran rota
  src="$(findmnt -n -o SOURCE --target "$1" 2>/dev/null | head -1)"; src="${src%%\[*}"
  case "$src" in /dev/*) ;; *) return 0 ;; esac
  dev="$(readlink -f -- "$src")"
  while [ "$n" -lt 6 ] && pk="$(lsblk -no PKNAME "$dev" 2>/dev/null | head -1 | tr -d ' ')" && [ -n "$pk" ]; do dev="/dev/$pk"; n=$((n + 1)); done
  tran="$(lsblk -dno TRAN "$dev" 2>/dev/null | head -1 | tr -d ' ')"
  rota="$(lsblk -dno ROTA "$dev" 2>/dev/null | head -1 | tr -d ' ')"
  if [ "$tran" = usb ]; then echo usb; elif [ "$rota" = 1 ]; then echo rotational; fi
}
# The tables where they are, or, before they come, the disk they will be written to.
engram_fast(){
  local spec kind where
  for spec in "${ENGRAM[@]}"; do
    where="$(existing "$(resolved "$spec")")"
    kind="$(slow_disk "$where")"
    [ -z "$kind" ] || [ "${DEEPSEEK_V41_SLOW_DISK:-0}" = 1 ] \
      || die "the Engram tables are (or would be written) on a $kind disk ($where): the engine reads their rows for every token, and from a USB disk its prefill ran ten times slower (157 tokens/s against 1,687 from the box's internal NVMe disk, a prompt of 128,885 tokens, 2026-12-16). Put them on an internal disk (DEEPSEEK_V41_DIR, or a link at $DS_DIR/deepseek-engram to a folder on one), or set DEEPSEEK_V41_SLOW_DISK=1 to serve from this one anyway."
  done
}

# The model being assembled (assemble, below) and how many of the ranges, from the first, it already holds whole: the most
# whose sizes add up to no more than its own. A range is deleted only once appended, so a run cut short resumes there
# with nothing fetched again, the end of a range cut short in its append dropped first.
ASSEMBLING="$DS_DIR/$BASE_NAME.assembling"
assembled_upto(){
  local size sum=0 next i k=0
  [ -f "$ASSEMBLING" ] || { echo 0; return 0; }
  size="$(stat -c %s -- "$ASSEMBLING")"
  for ((i = 0; i < ${#PARTS[@]}; i++)); do
    next=$(( sum + $(spec_size "${PARTS[$i]}") ))
    [ "$next" -le "$size" ] || break
    sum="$next"; k=$((i + 1))
  done
  echo "$k"
}
# What is still to download: the ranges the model being assembled does not hold yet, unless the model is whole; the
# vision tower and the tables unless whole where they belong; and a file whose pin moved (moved, above).
in_place(){ whole "$1" && ! moved "$1"; }
missing_specs(){
  local spec
  in_place "$ASSEMBLED" || printf '%s\n' "${PARTS[@]:$(assembled_upto)}"
  in_place "$VISION" || printf '%s\n' "$VISION"
  for spec in "${ENGRAM[@]}"; do in_place "$spec" || printf '%s\n' "$spec"; done
}
# A file to fetch whose place is a link (a box that keeps the pack on another disk): the new file would take the link's
# place in this folder, its old one left on the other disk, and Engram tables linked from a fast disk would land on this
# folder's, the run refused at its end for a slow disk once they had come (found in review, 2026-12-17). Refused before
# anything is fetched, with what to do: the file of this version's pin put there, or the link removed.
linked_away(){
  local spec
  for spec in "$ASSEMBLED" "$VISION" "${ENGRAM[@]}"; do
    [ -L "$(place "$spec")" ] || continue
    in_place "$spec" && continue
    die "$(spec_name "$spec") is a link to $(resolved "$spec"), which does not hold this version's file there (sha256 $(spec_sha "$spec"), $(spec_size "$spec") bytes): put that file there yourself, or remove the link ($(place "$spec")) and run this again, which fetches it into $DS_DIR"
  done
}
fetch_blob(){ printf '%s\n' "$FETCH_HF/hub/models--${MODEL//\//--}/blobs/$(spec_sha "$1")"; }
fetch_link(){ printf '%s\n' "$FETCH_HF/hub/models--${MODEL//\//--}/snapshots/$MODEL_REV/$(spec_name "$1")"; }
room_for_files(){
  local spec bytes=0 free_gib need_gib blob
  while IFS= read -r spec; do
    [ -n "$spec" ] || continue
    blob="$(fetch_blob "$spec")"
    # a file the cache of the folder already holds whole costs nothing more
    [ -f "$blob" ] && [ "$(stat -c %s -- "$blob")" = "$(spec_size "$spec")" ] && continue
    bytes=$(( bytes + $(spec_size "$spec") ))
  done < <(missing_specs)
  [ "$bytes" -gt 0 ] || return 0
  mkdir -p "$DS_DIR"
  # and one range more, which the assembly holds beside the model as it grows, and the KV checkpoints its engine writes in
  # kv/ as it serves, 16 GiB at most (the unit's --kv-disk-space), which nothing counted (found in review, 2026-12-17)
  need_gib=$(( (bytes + 3000000000 + 1073741823) / 1073741824 + 16 )); free_gib="$(free_gb_at "$DS_DIR")"
  [ "${free_gib:-0}" -ge "$need_gib" ] \
    || die "${free_gib:-?} GiB free under $DS_DIR, the pack's files and the 16 GiB of KV checkpoints its engine keeps there need about $need_gib GiB more. Free some space, or set DEEPSEEK_V41_DIR to a folder on a disk with the room: nothing was downloaded."
}

# The model, from its 40 ranges in their order, into one file checked against its sha256 before it takes its name; each
# range deleted once appended (gguf-fetch.py checked each against its own sha256 as it came), the pack's own way, so the
# assembly needs one range of disk more, not the model twice. Resumed where a run cut short left it (assembled_upto).
assemble(){
  local k sum=0 i spec blob got
  k="$(assembled_upto)"
  for ((i = 0; i < k; i++)); do sum=$(( sum + $(spec_size "${PARTS[$i]}") )); done
  if [ "$k" -gt 0 ]; then
    echo "resuming the assembly of the model after its range $k of 40"
    truncate -s "$sum" -- "$ASSEMBLING" || die "could not resume the assembly in $ASSEMBLING"
    # the last range appended before the run stopped, when it stopped before deleting it
    rm -f -- "$(fetch_blob "${PARTS[$((k - 1))]}")" "$(fetch_link "${PARTS[$((k - 1))]}")"
  else
    echo "assembling the model from its 40 ranges (one range of disk more at a time)"
    : > "$ASSEMBLING"
  fi
  for ((i = k; i < ${#PARTS[@]}; i++)); do
    spec="${PARTS[$i]}"; blob="$(fetch_blob "$spec")"
    [ -f "$blob" ] && [ "$(stat -c %s -- "$blob")" = "$(spec_size "$spec")" ] \
      || die "the range $(spec_name "$spec") is not whole in $FETCH_HF: run this again, it fetches what is missing"
    cat -- "$blob" >> "$ASSEMBLING" || die "writing $ASSEMBLING failed (the disk full?): run this again once there is room, it resumes"
    rm -f -- "$blob" "$(fetch_link "$spec")"
  done
  echo "checking the assembled model against its pin (sha256 of 113.6 GB)"
  got="$(sha256sum -- "$ASSEMBLING" | cut -d' ' -f1)"
  if [ "$got" != "$(spec_sha "$ASSEMBLED")" ] || [ "$(stat -c %s -- "$ASSEMBLING")" != "$(spec_size "$ASSEMBLED")" ]; then
    rm -f -- "$ASSEMBLING"
    die "the assembled model is not the pinned one (sha256 $got): it was removed; run this again to fetch its ranges again, and open an issue if it happens twice"
  fi
  drop_pins
  mv -f -- "$ASSEMBLING" "$DS_DIR/$BASE_NAME"
  note_checked "$ASSEMBLED"
}

fetch_files(){
  local want=() spec
  # a file in place no longer the one it was checked as takes the marks away first, whatever stops this run after it (a
  # link's file cut short, refused by linked_away; found in review, 2026-12-17)
  for spec in "$ASSEMBLED" "$VISION" "${ENGRAM[@]}"; do changed "$spec" && { drop_pins; break; }; done
  # refused before 203 GB are written to a disk the lane could not serve from at its speed
  engram_fast
  # and before a link's file is fetched to take its place, an assembly resumed whole included
  linked_away
  mapfile -t want < <(missing_specs)
  if [ "${#want[@]}" -gt 0 ]; then
    room_for_files
    mkdir -p "$DS_DIR"
    # into the folder's own cache, by gguf-fetch.py (resumed, each file checked against its sha256 as it comes); the
    # marks stay while nothing in place changes, so the unit in place still starts during a long fetch and after a
    # failed one, as its files are still the ones it was checked with (found in review, 2026-12-17: they were taken away
    # before the download, and a crash of its engine, or a reboot with it as the boot lane, left it refused for want of
    # a mark)
    HF_CACHE="$FETCH_HF" llane_fetch "$MODEL" "$MODEL_REV" "${want[@]}"
    for spec in "$VISION" "${ENGRAM[@]}"; do
      in_place "$spec" && continue
      mkdir -p "$(dirname "$(place "$spec")")"
      drop_pins
      mv -f -- "$(fetch_blob "$spec")" "$(place "$spec")"
      rm -f -- "$(fetch_link "$spec")"
      note_checked "$spec"
    done
  else
    echo "the pack's files: all downloaded"
  fi
  # the model, from its ranges, or what is left of its assembly
  in_place "$ASSEMBLED" || assemble
  # a file found there, or a link to one, is checked against its pin once; the model as the pack publishes it or as the
  # lane serves it, and set to serve then
  for spec in "$VISION" "${ENGRAM[@]}"; do check_sha "$spec"; done
  serve_window
  engram_fast
}

# THE WINDOW (above): the model checked once, as the pack publishes it or as the lane serves it (a box that served it
# before), and in the first case its window written in its header and the file checked again against the lane's pin.
serve_window(){
  local model got
  checked "$SERVED" && return 0
  model="$(resolved "$ASSEMBLED")"
  if ! checked "$ASSEMBLED"; then
    echo "checking $(spec_name "$ASSEMBLED") against its pin, once (sha256 of 113.6 GB)"
    got="$(sha256sum -- "$model" | cut -d' ' -f1)"
    if [ "$got" = "$DEEPSEEK_V41_SERVED_SHA" ]; then note_checked "$SERVED"; return 0; fi
    [ "$got" = "$(spec_sha "$ASSEMBLED")" ] \
      || die "$(spec_name "$ASSEMBLED") ($model) is not the pinned file: sha256 $got where the pin says $(spec_sha "$ASSEMBLED") (as the pack publishes it) or $DEEPSEEK_V41_SERVED_SHA (as the lane serves it). Nothing is served from it: remove it, and the next run fetches it again."
    note_checked "$ASSEMBLED"
  fi
  [ -w "$model" ] || die "the lane writes the model's window in its header (8 bytes, THE WINDOW in this installer), and $model is not writable by $(id -un): make it so, or put the pack in a folder of yours (DEEPSEEK_V41_DIR)"
  # its place a link (to another disk): said, its window written in the file it leads to; a folder reached through a link
  # is no link of the model's (found in review, 2026-12-17: the resolved path was compared with the one as written)
  [ ! -L "$(place "$ASSEMBLED")" ] \
    || echo "the model is a link to $model: its window is written there (8 bytes of its header; --uninstall writes them back)"
  drop_pins
  python3 -I "$HERE/lanes/gguf-window.py" "$model" 1048576 "$DEEPSEEK_V41_WINDOW" \
    || die "the model's window could not be written in its header ($model): nothing is served from it as it is"
  echo "checking the model as the lane serves it against its pin (sha256 of 113.6 GB)"
  got="$(sha256sum -- "$model" | cut -d' ' -f1)"
  if [ "$got" != "$DEEPSEEK_V41_SERVED_SHA" ]; then
    python3 -I "$HERE/lanes/gguf-window.py" "$model" "$DEEPSEEK_V41_WINDOW" 1048576 >/dev/null 2>&1 || true
    die "the model with its window written is not the lane's pin (sha256 $got where it says $DEEPSEEK_V41_SERVED_SHA): its window was written back, and nothing is served from it (repo bug: please open an issue)"
  fi
  note_checked "$SERVED"
}

# Docker's default profile with io_uring allowed (THE SECCOMP PROFILE, above). Kept when it is there with the three
# calls allowed; written again otherwise, from the pinned file.
seccomp_ok(){
  python3 -I - "$SECCOMP" <<'PY' 2>/dev/null
import json, sys
p = json.load(open(sys.argv[1]))
names = {n for s in p.get("syscalls", []) if s.get("action") == "SCMP_ACT_ALLOW" for n in s.get("names", [])}
sys.exit(0 if p.get("defaultAction") == "SCMP_ACT_ERRNO" and {"io_uring_setup", "io_uring_enter", "io_uring_register"} <= names else 1)
PY
}
seccomp_write(){
  local src got
  [ -s "$SECCOMP" ] && seccomp_ok && return 0
  mkdir -p "$CONFIG_DIR"
  src="$(mktemp)"
  curl -fsSL --retry 3 -m 60 -o "$src" "$DEEPSEEK_V41_SECCOMP_URL" \
    || { rm -f "$src"; die "Docker's seccomp profile could not be downloaded from GitHub ($DEEPSEEK_V41_SECCOMP_URL): no internet? Run this again."; }
  got="$(sha256sum "$src" | cut -d' ' -f1)"
  [ "$got" = "$DEEPSEEK_V41_SECCOMP_SHA" ] \
    || { rm -f "$src"; die "Docker's seccomp profile came with sha256 $got where the pin says $DEEPSEEK_V41_SECCOMP_SHA: not used."; }
  python3 -I - "$src" "$SECCOMP.tmp" <<'PY' || { rm -f "$src" "$SECCOMP.tmp"; die "the seccomp profile could not be written"; }
import json, sys
p = json.load(open(sys.argv[1]))
p["syscalls"].append({"names": ["io_uring_setup", "io_uring_enter", "io_uring_register"], "action": "SCMP_ACT_ALLOW",
                      "comment": "ds4-dfm-rs reads the Engram rows of DeepSeek V4.1 with io_uring (the Alzeo DeepSeek lane)"})
json.dump(p, open(sys.argv[2], "w"), indent=1)
PY
  rm -f "$src"
  mv -f "$SECCOMP.tmp" "$SECCOMP"
  seccomp_ok || die "the seccomp profile written at $SECCOMP does not allow io_uring (repo bug: please open an issue)"
  echo "seccomp profile: Docker's default with io_uring allowed, at $SECCOMP"
}

# The unit, rendered for this box: written to $1. Its start checks the files the engine reads (llamacpp-files.sh): the
# model, the vision tower, the two Engram tables and the seccomp profile, each where it resolves.
render_unit(){
  local files="" f
  local base vision e47 e48
  base="$(resolved "$ASSEMBLED")"; vision="$(resolved "$VISION")"; e47="$(resolved "${ENGRAM[0]}")"; e48="$(resolved "${ENGRAM[1]}")"
  for f in "$base" "$vision" "$e47" "$e48"; do
    case "$f" in *[[:space:],\|]*) die "a file of the pack resolves to a path with a space, a comma or a |, which a mount cannot name: $f" ;; esac
  done
  case "${e47##*/} ${e48##*/}" in "model-00047-of-00048.safetensors model-00048-of-00048.safetensors") ;;
    *) die "the Engram tables resolve to $e47 and $e48: the engine reads them by their names, model-00047-of-00048.safetensors and model-00048-of-00048.safetensors" ;;
  esac
  files="$base $vision $e47 $e48 $SECCOMP"
  # the pins' mark, when the records allow it (THE PINS' MARK, above): the unit's start asks for it
  note_pins
  # the folder of the KV checkpoints the unit mounts (a mount whose source is missing fails the start), made once the
  # model is there: a box that never fetched the lane holds no folder of it (found in review, 2026-12-17: every update
  # made an empty one, which uninstall.sh then listed as the lane's weights)
  [ ! -e "$base" ] || mkdir -p "$KV_DIR"
  # the engine's user in its container, as every docker run of this repo that passes a --user asks it (lanes.sh's
  # ckpt_fetch_user: root inside under rootless Docker, which is this user, its own ids otherwise)
  local run_as
  run_as="$(ckpt_fetch_user)"
  # ds4-dfm-rs reads no key: the proxy in front of it asks the box's, so it listens on the loopback alone, whatever bind
  # the other lanes' engines take (theirs ask the key themselves, and one opened to the network stays guarded)
  case "$ENGINE_BIND" in
    127.0.0.1|::1) ;;
    *) echo "NOTE: the DeepSeek V4.1 Flash 1214 lane's engine has no key of its own: it listens on 127.0.0.1, not on $ENGINE_BIND (the proxy on :${PROXY_PORT:-30001} is the way in)"
       ENGINE_BIND=127.0.0.1 ;;
  esac
  sed -e "s|__USER__|$(id -un)|g" -e "s|__GROUP__|$(id -gn "$(id -un)")|g" -e "s|__HOME__|$HOME|g" \
      -e "s|__CKPT_USER__|$run_as|g" \
      -e "s|__IMAGE__|$LOCAL_IMAGE|g" -e "s|__FILES__|$files|g" -e "s|__SECCOMP__|$SECCOMP|g" \
      -e "s|__PINS_MARK__|$PINS_MARK|g" \
      -e "s|__BASE__|$base|g" -e "s|__BASE_NAME__|$BASE_NAME|g" \
      -e "s|__VISION__|$vision|g" -e "s|__VISION_NAME__|$VISION_NAME|g" \
      -e "s|__ENGRAM47__|$e47|g" -e "s|__ENGRAM48__|$e48|g" -e "s|__KV__|$KV_DIR|g" \
      -e "s|__ENGINE_BIND__|$ENGINE_BIND|g" -e "s|__PORT__|$PORT|g" -e "s|__TARGET__|deepseek-v41|g" \
      -e "s|__MEM_GATE_GIB__|$MEM_GATE_GIB|g" \
      "$HERE/systemd/$UNIT.template" > "$1"
  keep_choices
}

# Step 4, the one part that needs root: the unit and its start scripts. A function, since a lane
# installed on demand (--units-only) takes it straight after the preflight.
install_service(){
  step "4/5 Service"
  llane_service_files
  RENDER="$(mktemp)"; trap 'rm -f "$RENDER"' EXIT
  render_unit "$RENDER"
  vlane_put_unit "$RENDER" "$SECCOMP"
  # Installed, not switched to: the lane this box serves stays the lane it serves.
  echo "installed as a lane of its own, in beta. Switch to it like any lane (it takes the box alone):"
  echo "  the cockpit: Load on DeepSeek V4.1 Flash 1214 in the Lanes view"
  echo "  a terminal : ./switch-model.sh deepseek-v41, then the commands it prints"
}

pull_image(){
  docker image inspect "$LOCAL_IMAGE" >/dev/null 2>&1 && { echo "ds4-dfm-rs's image: already here"; return 0; }
  local root free
  root="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || echo /var/lib/docker)"; free="$(free_gb_at "$root")"
  [ "${free:-0}" -ge "$IMAGE_GB" ] || die "${free:-?} GiB free under $root, ds4-dfm-rs's image needs about $IMAGE_GB GiB. Free some space first."
  docker pull ${C_PULL:+--quiet} "$LOCAL_IMAGE" \
    || die "docker pull of $LOCAL_IMAGE failed. Causes: no internet, the Hugging Face registry throttling (retry in a few minutes), or the digest removed upstream."
}

# --fetch: the files, what is missing of them, the model assembled, for switch-model.sh, with no sudo, the room checked
# first; and the seccomp profile the unit names.
if [ "$MODE" = fetch ]; then
  fetch_files
  seccomp_write
  keep_choices
  exit 0
fi

# --stage: the unit for the files on the disk, for switch-model.sh, with no sudo. This lane's own files only, as the other
# lanes' switches touch nothing but their unit: the start scripts every lane runs are ./install.sh's to put in, but for the
# check of this lane's files when it is missing.
if [ "$MODE" = stage ]; then
  [ -f "$CONFIG_DIR/llamacpp-files.sh" ] || install -m 755 "$HERE/lanes/llamacpp-files.sh" "$CONFIG_DIR/llamacpp-files.sh"
  render_unit "$STAGE_OUT"
  grep -q '__[A-Z][A-Z0-9_]*__' "$STAGE_OUT" && die "the unit template still holds an unsubstituted placeholder"
  exit 0
fi

step "1/5 Preflight (DeepSeek V4.1 Flash 1214, beta: $MODEL @ ${MODEL_REV:0:12}, files in $DS_DIR)"
vlane_preflight lanes/engine-preflight.sh lanes/llamacpp-files.sh lanes/gguf-fetch.py lanes/deepseek-v41-files.txt lanes/gguf-window.py
if [ "$MODE" = units ]; then
  echo "OK: $(uname -m), key present; the image and the pack's files come with the lane's first Load"
  install_service
  step "Done: the DeepSeek V4.1 Flash 1214 lane (beta) is installed; its first Load prepares it"
  echo "  the cockpit: Load on DeepSeek V4.1 Flash 1214 in the Lanes view pulls its image (about 3.7 GB),"
  echo "               fetches its files (about $DEEPSEEK_V41_GB GB) and assembles its model, then starts it alone"
  echo "  a terminal : ./lanes/install-deepseek-v41.sh --prepare, then ./switch-model.sh deepseek-v41 and the commands it prints"
  exit 0
fi

step "2/5 Image (${DEEPSEEK_V41_IMAGE:0:40}...)"
pull_image
# its local tag, so that a docker image prune leaves it alone, and the tags of the images it was pinned to before go
# (lanes.sh)
pin_tag deepseek-v41 "$DEEPSEEK_V41_IMAGE"
unpin_stale deepseek-v41 "$DEEPSEEK_V41_IMAGE" || true

step "3/5 Files ($MODEL @ ${MODEL_REV:0:12}, resumable, into $DS_DIR) and the seccomp profile"
fetch_files
seccomp_write

if [ "$MODE" = prepare ]; then
  # its Load renders the unit, with the folder chosen here
  keep_choices
  step "Done: the DeepSeek V4.1 Flash 1214 lane (beta) is prepared; its Load starts it alone"
  exit 0
fi

install_service

if [ "$SMOKE" -eq 0 ]; then step "Done (proof skipped)"; exit 0; fi

step "5/5 Proving it serves (a reply and a tool call, its reasoning on, then the box goes back to the lane it was serving)"
# It takes the box alone: a lane beside every lane that runs keeps its memory, and the proof would start this lane beside
# it with less than it was measured with. Said, and nothing is stopped here: those lanes are the operator's to stop.
BESIDE_UP=""
for u in qwen38-embed.service qwen38-clipstral.service qwen38-ocr.service qwen38-speech.service; do
  systemctl is-active --quiet "$u" 2>/dev/null && BESIDE_UP="$BESIDE_UP $u"
done
[ -z "$BESIDE_UP" ] || die "this lane takes the box alone, and$BESIDE_UP still run: stop them first (sudo systemctl stop$BESIDE_UP), then run this again, or pass --no-smoke. The unit is installed."
# The model reasons before it answers, and its proof asks it to, at high: V4.1 reasons only when asked, and ds4-dfm-rs
# reads the level at the request's top alone (VLANE_TOP); a reply of 4,096 tokens at most, a tool call of 8,192, and 15
# min for each. ds4-server has no /health: /v1/models says it listens.
VLANE_SERVED=deepseek-v4.1-flash; VLANE_KWARGS='{}'; VLANE_TOP=',"reasoning_effort":"high"'
VLANE_REPLY_TOKENS=4096; VLANE_TOOL_TOKENS=8192
VLANE_ASK_S=900; VLANE_READY_PATH=/v1/models
VLANE_PARSERS="ds4-server's DeepSeek tool-call parser is"; VLANE_BOOT="about 3 min, the model read whole first"; VLANE_WAIT_MIN=20
vlane_prove

step "Done: the DeepSeek V4.1 Flash 1214 lane (beta) is installed and proved it serves on $ENGINE_BIND:$PORT"
echo "  switch to it : Load on DeepSeek V4.1 Flash 1214 in the cockpit, or ./switch-model.sh deepseek-v41 (it takes the box alone)"
echo "  clients      : the proxy on :30001 with the box's key, model deepseek-v4.1-flash (OpenAI and Anthropic APIs)"
