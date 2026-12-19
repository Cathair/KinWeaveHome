#!/bin/sh
# Install or update the KinWeave HAOS bridge on an OpenWrt router.
#
# The bridge is loopback-only by default and is meant to be registered as a
# normal service behind kinweave-agent's single TLS :6443 entry.  This script
# does NOT register the service or touch kinweave-agent; it prints the exact
# one-time kinweavectl command at the end.
#
# Examples:
#   sh install-haos-bridge.sh \
#     --upstream http://<haos-lan-ip>:8098 \
#     --token-file /tmp/haos.token \
#     --binary /tmp/kinweave-haos-bridge-arm64-stripped
#
#   sh install-haos-bridge.sh --upstream http://<haos-lan-ip>:8098 --token '<token>'
#   sh install-haos-bridge.sh --binary /tmp/kinweave-haos-bridge-arm64-stripped --keep-config
#
set -eu

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)

say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

usage() {
	cat <<'EOF'
Usage: sh install-haos-bridge.sh [options]

Required for a fresh install:
  --upstream URL            HAOS add-on machine API, e.g. http://<haos-lan-ip>:8098
  --token TOKEN             add-on machine API token (WARNING: shell history)
  --token-file PATH         read the token from a file (preferred)

Options:
  --binary PATH             kinweave-haos-bridge binary to install
  --listen HOST:PORT        local bridge listen address (default 127.0.0.1:8097)
  --name NAME               service display name used in the hint (default HAOS)
  --readonly                allow only GET/HEAD/OPTIONS (default)
  --allow-control           allow POST service calls through the bridge
  --no-start                install but do not start/restart the service
  --keep-config             keep existing /etc/kinweave/haos.env and token; only
                            update the binary/init script (requires a prior install)
  --allow-nonloopback       needed only if --listen is not a loopback address
  -h, --help                show this help

The add-on token is stored in /etc/kinweave/haos.token (mode 0600). It is
injected by the bridge and never written to the env file or the command line
unless you pass --token.
EOF
}

BIN_SRC=""
HAOS_UPSTREAM=""
TOKEN=""
TOKEN_FILE_SRC=""
LISTEN="127.0.0.1:8097"
READONLY=1
ALLOW_NONLOOPBACK=0
START_AFTER=1
KEEP_CONFIG=0
SERVICE_NAME="HAOS"

while [ "$#" -gt 0 ]; do
	case "$1" in
		-h|--help)
			usage
			exit 0
			;;
		--upstream|--haos-url)
			[ "$#" -ge 2 ] || die "$1 requires a value"
			HAOS_UPSTREAM=$2
			shift 2
			;;
		--token)
			[ "$#" -ge 2 ] || die "$1 requires a value"
			TOKEN=$2
			shift 2
			;;
		--token-file)
			[ "$#" -ge 2 ] || die "$1 requires a value"
			TOKEN_FILE_SRC=$2
			shift 2
			;;
		--binary)
			[ "$#" -ge 2 ] || die "$1 requires a value"
			BIN_SRC=$2
			shift 2
			;;
		--listen)
			[ "$#" -ge 2 ] || die "$1 requires a value"
			LISTEN=$2
			shift 2
			;;
		--name)
			[ "$#" -ge 2 ] || die "$1 requires a value"
			SERVICE_NAME=$2
			shift 2
			;;
		--readonly)
			READONLY=1
			shift
			;;
		--allow-control)
			READONLY=0
			shift
			;;
		--allow-nonloopback)
			ALLOW_NONLOOPBACK=1
			shift
			;;
		--no-start)
			START_AFTER=0
			shift
			;;
		--keep-config)
			KEEP_CONFIG=1
			shift
			;;
		*)
			die "unknown option: $1 (use --help)"
			;;
	esac
done

[ "$(id -u)" = "0" ] || die "must be run as root on the OpenWrt router"
[ -n "$SERVICE_NAME" ] || die "--name must not be empty"

case "$LISTEN" in
	*:*) ;;
	*) die "--listen must be HOST:PORT" ;;
esac
case "$LISTEN" in
	*" "*|*"'"*|*"\\"*)
		die "--listen contains unsafe characters"
		;;
esac

LISTEN_HOST=${LISTEN%:*}
case "$LISTEN_HOST" in
	""|0.0.0.0|"::"|"[::]")
		if [ "$ALLOW_NONLOOPBACK" != "1" ]; then
			die "--listen $LISTEN is not loopback; add --allow-nonloopback explicitly"
		fi
		;;
	127.*|localhost|"[::1]")
		;;
	*)
		if [ "$ALLOW_NONLOOPBACK" != "1" ]; then
			die "--listen $LISTEN is not loopback; add --allow-nonloopback explicitly"
		fi
		;;
esac

if [ "$KEEP_CONFIG" = "1" ]; then
	[ -f /etc/kinweave/haos.env ] || die "--keep-config: /etc/kinweave/haos.env not found"
	# Reuse the existing values only for the final hint messages.
	. /etc/kinweave/haos.env
	HAOS_UPSTREAM=${KINWEAVE_HAOS_UPSTREAM:-}
	[ -n "$HAOS_UPSTREAM" ] || die "--keep-config: KINWEAVE_HAOS_UPSTREAM is not set"
	TOKEN_FILE=${KINWEAVE_HAOS_TOKEN_FILE:-/etc/kinweave/haos.token}
	[ -s "$TOKEN_FILE" ] || die "--keep-config: token file missing or empty: $TOKEN_FILE"
	LISTEN=${KINWEAVE_HAOS_BRIDGE_LISTEN:-$LISTEN}
	READONLY=${KINWEAVE_HAOS_READONLY:-$READONLY}
else
	[ -n "$HAOS_UPSTREAM" ] || die "--upstream is required"
	case "$HAOS_UPSTREAM" in
		http://*|https://*) ;;
		*) die "--upstream must start with http:// or https://" ;;
	esac
	case "$HAOS_UPSTREAM" in
		*" "*|*"'"*|*"\\"*)
			die "--upstream contains unsafe characters"
			;;
	esac
	if [ -z "$TOKEN" ] && [ -z "$TOKEN_FILE_SRC" ]; then
		die "one of --token or --token-file is required"
	fi
	if [ -n "$TOKEN" ] && [ -n "$TOKEN_FILE_SRC" ]; then
		die "use only one of --token or --token-file"
	fi
	if [ -n "$TOKEN_FILE_SRC" ]; then
		[ -f "$TOKEN_FILE_SRC" ] || die "token file not found: $TOKEN_FILE_SRC"
		TOKEN=$(sed -n '1p' "$TOKEN_FILE_SRC" | tr -d '\r')
	fi
	[ -n "$TOKEN" ] || die "token is empty"
	case "$TOKEN" in
		*[[:space:]]*)
			die "token contains whitespace"
			;;
	esac
fi

# ---------------- service user / files --------------------------------------

if [ -z "$BIN_SRC" ]; then
	if [ ! -x /usr/bin/kinweave-haos-bridge ]; then
		if [ -f "$SCRIPT_DIR/kinweave-haos-bridge" ]; then
			BIN_SRC="$SCRIPT_DIR/kinweave-haos-bridge"
		else
			ARCH=$(uname -m)
			case "$ARCH" in
				aarch64|arm64) ARCH=arm64 ;;
				x86_64|amd64) ARCH=amd64 ;;
				*) ARCH="" ;;
			esac
			if [ -n "$ARCH" ]; then
				for CANDIDATE in \
					"$SCRIPT_DIR/kinweave-haos-bridge-${ARCH}-stripped" \
					"$SCRIPT_DIR/kinweave-haos-bridge-${ARCH}" \
					"$SCRIPT_DIR/bin/kinweave-haos-bridge-${ARCH}-stripped" \
					"$SCRIPT_DIR/bin/kinweave-haos-bridge-${ARCH}" \
					"$SCRIPT_DIR/../../bin/kinweave-haos-bridge-${ARCH}-stripped" \
					"$SCRIPT_DIR/../../bin/kinweave-haos-bridge-${ARCH}"; do
					if [ -f "$CANDIDATE" ]; then
						BIN_SRC=$CANDIDATE
						break
					fi
				done
			fi
		fi
		[ -n "$BIN_SRC" ] || die "bridge binary not installed and no local binary found; use --binary PATH or scp it to /tmp"
	fi
fi

# Stop only after all inputs have been validated; we are about to replace
# files under /usr/bin and/or /etc/init.d.
if [ -x /etc/init.d/kinweave-haos-bridge ]; then
	/etc/init.d/kinweave-haos-bridge stop 2>/dev/null || true
fi

if [ -n "$BIN_SRC" ]; then
	[ -f "$BIN_SRC" ] || die "binary not found: $BIN_SRC"
	mkdir -p /usr/bin
	cp "$BIN_SRC" /usr/bin/kinweave-haos-bridge.new
	chmod 0755 /usr/bin/kinweave-haos-bridge.new
	mv /usr/bin/kinweave-haos-bridge.new /usr/bin/kinweave-haos-bridge
fi

mkdir -p /etc/kinweave
chmod 0700 /etc/kinweave 2>/dev/null || true

if [ "$KEEP_CONFIG" != "1" ]; then
	TOKEN_FILE=/etc/kinweave/haos.token
	TOKEN_TMP=/etc/kinweave/haos.token.$$
	(
		umask 077
		printf '%s\n' "$TOKEN" > "$TOKEN_TMP"
	)
	chmod 0600 "$TOKEN_TMP"
	mv "$TOKEN_TMP" "$TOKEN_FILE"

	ENV_TMP=/etc/kinweave/haos.env.$$
	(
		umask 077
		{
			printf '%s\n' "# Generated by install-haos-bridge.sh; edit and restart the service."
			printf "KINWEAVE_HAOS_UPSTREAM='%s'\n" "$HAOS_UPSTREAM"
			printf "KINWEAVE_HAOS_TOKEN_FILE='%s'\n" "$TOKEN_FILE"
			printf "KINWEAVE_HAOS_BRIDGE_LISTEN='%s'\n" "$LISTEN"
			printf "KINWEAVE_HAOS_READONLY='%s'\n" "$READONLY"
			printf "KINWEAVE_HAOS_ALLOW_NONLOOPBACK='%s'\n" "$ALLOW_NONLOOPBACK"
		} > "$ENV_TMP"
	)
	chmod 0600 "$ENV_TMP"
	mv "$ENV_TMP" /etc/kinweave/haos.env
fi

INIT_SRC="$SCRIPT_DIR/files/etc/init.d/kinweave-haos-bridge"
INIT_TMP=/etc/init.d/kinweave-haos-bridge.new
mkdir -p /etc/init.d
if [ -f "$INIT_SRC" ]; then
	cp "$INIT_SRC" "$INIT_TMP"
else
	cat > "$INIT_TMP" <<'INIT'
#!/bin/sh /etc/rc.common
# procd init for kinweave-haos-bridge. See /etc/kinweave/haos.env.
START=98
STOP=10
USE_PROCD=1

start_service() {
	local listen upstream token_file ro_mode allow_nonloopback

	[ -f /etc/kinweave/haos.env ] && . /etc/kinweave/haos.env

	listen="${KINWEAVE_HAOS_BRIDGE_LISTEN:-127.0.0.1:8097}"
	upstream="${KINWEAVE_HAOS_UPSTREAM:-}"
	token_file="${KINWEAVE_HAOS_TOKEN_FILE:-/etc/kinweave/haos.token}"
	ro_mode="${KINWEAVE_HAOS_READONLY:-0}"
	allow_nonloopback="${KINWEAVE_HAOS_ALLOW_NONLOOPBACK:-0}"

	if [ -z "$upstream" ]; then
		logger -t kinweave-haos-bridge "KINWEAVE_HAOS_UPSTREAM is not set"
		return 1
	fi
	if [ ! -s "$token_file" ]; then
		logger -t kinweave-haos-bridge "token file missing or empty: $token_file"
		return 1
	fi

	procd_open_instance
	set -- /usr/bin/kinweave-haos-bridge \
		--listen "$listen" \
		--upstream "$upstream" \
		--token-file "$token_file"

	[ "$ro_mode" = "1" ] && set -- "$@" --readonly
	[ "$allow_nonloopback" = "1" ] && set -- "$@" --allow-nonloopback

	procd_set_param command "$@"
	procd_set_param respawn 3600 5 0
	procd_set_param stdout 1
	procd_set_param stderr 1
	procd_set_param pidfile /var/run/kinweave-haos-bridge.pid
	procd_close_instance
}
INIT
fi
chmod 0755 "$INIT_TMP"
mv "$INIT_TMP" /etc/init.d/kinweave-haos-bridge

/etc/init.d/kinweave-haos-bridge enable

if [ "$START_AFTER" = "1" ]; then
	/etc/init.d/kinweave-haos-bridge start || die "bridge failed to start; check: logread -e kinweave-haos-bridge"
fi

# ---------------- final values / health --------------------------------------

. /etc/kinweave/haos.env
LISTEN=${KINWEAVE_HAOS_BRIDGE_LISTEN:-$LISTEN}
READONLY=${KINWEAVE_HAOS_READONLY:-$READONLY}
BRIDGE_PORT=${LISTEN##*:}
BRIDGE_HOST=${LISTEN%:*}
PROBE_HOST=$BRIDGE_HOST
case "$PROBE_HOST" in
	""|0.0.0.0|"::"|"[::]") PROBE_HOST=127.0.0.1 ;;
	localhost) PROBE_HOST=127.0.0.1 ;;
esac
PROBE_ADDR="$PROBE_HOST:$BRIDGE_PORT"

if [ "$START_AFTER" = "1" ]; then
	if command -v wget >/dev/null 2>&1; then
		i=0
		while [ "$i" -lt 10 ]; do
			if wget -q -T 3 -O /dev/null "http://$PROBE_ADDR/healthz" 2>/dev/null; then
				break
			fi
			i=$((i + 1))
			sleep 1
		done
		if [ "$i" -ge 10 ]; then
			die "bridge health check failed at http://$PROBE_ADDR/healthz"
		fi
		if wget -q -T 5 -O /dev/null "http://$PROBE_ADDR/health" 2>/dev/null; then
			if wget -q -T 15 -O /dev/null "http://$PROBE_ADDR/api/v1/model" 2>/dev/null; then
				say "OK: bridge is up, add-on /health answered, and authenticated /api/v1/model succeeded."
			else
				say "WARN: bridge and add-on /health are reachable, but GET /api/v1/model failed."
				say "      Check /etc/kinweave/haos.token (it must match the add-on machine API token)."
			fi
		else
			say "WARN: bridge is up, but http://$PROBE_ADDR/health (add-on) failed."
			say "      Check KINWEAVE_HAOS_UPSTREAM and that the HAOS add-on is running."
		fi
	else
		say "wget not found; skipped the local health check."
	fi
fi

REG_HOST=$BRIDGE_HOST
case "$REG_HOST" in
	""|0.0.0.0|"::"|"[::]"|localhost) REG_HOST=127.0.0.1 ;;
esac

AGENT_STATE=""
if [ -x /usr/bin/kinweave-agent ] && [ -f /var/lib/kinweave/bootstrap-state.json ]; then
	AGENT_STATE=$(/usr/bin/kinweave-agent bootstrap-state inspect \
		--state /var/lib/kinweave/bootstrap-state.json --field status 2>/dev/null || true)
fi

if [ -n "$AGENT_STATE" ] && [ "$AGENT_STATE" != "BOOTSTRAP_COMPLETE" ]; then
	say "WARN: kinweave-agent admission state is '$AGENT_STATE'."
	say "      The bridge is installed, but kinweavectl phone service add will not"
	say "      work until the router completes admission."
	say "      Check: /usr/bin/kinweave-agent bootstrap-state inspect \\"
	say "        --state /var/lib/kinweave/bootstrap-state.json --field status"
	say ""
fi

say ""
say "Installed: /usr/bin/kinweave-haos-bridge + /etc/init.d/kinweave-haos-bridge"
say "Bridge listen: $LISTEN  (read-only: $READONLY)"
say "Upstream (from router): $HAOS_UPSTREAM"
say ""
say "This script did not register the service with kinweave-agent."
say "Expose it through the standard PFNet single entry (:6443) from an admin device:"
say ""
say "  kinweavectl phone service add --profile <profile> --router-id <router-id> \\"
say "    --name \"$SERVICE_NAME\" --backend-host $REG_HOST --backend-port $BRIDGE_PORT \\"
say "    --path-mode strip_prefix --access-profile admin-only --wait"
say ""
say "The base path is the slug of the display name; with the default name it is /haos:"
say "  https://<router-name>:6443/haos/api/v1/model"
say ""
if [ "$READONLY" = "1" ]; then
	say "Read-only bridge: POST /api/v1/services/... is blocked."
	say "After the remote service auth design is finalised, set KINWEAVE_HAOS_READONLY='0'"
	say "in /etc/kinweave/haos.env and run: /etc/init.d/kinweave-haos-bridge restart"
else
	say "Control is ENABLED at the bridge. The add-on API token is still required"
	say "from the router bridge; keep /etc/kinweave/haos.token at mode 0600."
fi
