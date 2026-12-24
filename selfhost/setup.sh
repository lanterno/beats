#!/bin/sh
# Writes the .env a self-hosted LifePete starts from, beside its compose file:
#
#   sh setup.sh                             for this computer alone
#   sh setup.sh https://time.example.com    for a host name with https in front
#
# It makes the secrets, prints none of them, and only adds what an .env that is there
# lacks, so running it twice is safe. docs/self-hosting.md has the rest.
set -eu
umask 077

EXAMPLE_SECRET=local-dev-secret-change-in-production
VOLUME=beats-mongo-data

say() { printf '%s\n' "$*"; }
fail() { printf 'setup: %s\n' "$*" >&2; exit 1; }
has() { [ -f .env ] && grep -q "^$1=." .env; }
value() { sed -n "s/^$1=//p" .env | tail -n 1; }
add() { printf '%s=%s\n' "$1" "$2" >> .env; }
secret() { head -c 48 /dev/urandom | od -An -v -tx1 | tr -d ' \n'; }

origin=${1:-}
if [ -z "$origin" ]; then
	if has BEATS_ORIGIN; then origin=$(value BEATS_ORIGIN); else origin=http://localhost:6008; fi
fi
origin=$(printf '%s' "${origin%/}" | tr '[:upper:]' '[:lower:]')

case $origin in
	https://* | http://localhost | http://localhost:*) ;;
	http://*) fail "a browser makes no passkey over plain http, but for localhost: use https://" ;;
	*) fail "'$origin' is not an address such as https://time.example.com" ;;
esac
host=${origin#*://}
case $host in
	*/* | *[!a-z0-9.:-]*) fail "'$origin' must be a scheme and a host name, with no path" ;;
esac
host=${host%%:*}
case $host in
	'' | *[!0-9.]*) [ -n "$host" ] || fail "'$origin' names no host" ;;
	*) fail "a browser makes no passkey for an IP address: give it a host name" ;;
esac

if has BEATS_ORIGIN && [ "$(value BEATS_ORIGIN)" != "$origin" ]; then
	fail ".env already says $(value BEATS_ORIGIN). Passkeys belong to the name they were made at, so changing it is yours to do: edit BEATS_ORIGIN and BEATS_RP_ID in .env"
fi

# The database keeps the password it was first started with.
if ! has BEATS_DB_PASSWORD && [ -z "${BEATS_DB_PASSWORD:-}" ] &&
	command -v docker > /dev/null 2>&1 && docker volume inspect "$VOLUME" > /dev/null 2>&1; then
	fail "there is a database already (volume $VOLUME). Run this again with the password it has: BEATS_DB_PASSWORD=... sh setup.sh"
fi

if [ ! -f .env ]; then
	cat > .env << 'HEADER'
# LifePete, self-hosted. Keep a copy: a backup of the database has none of this.
# Mail, sign-in through a provider, the AI coach (ANTHROPIC_API_KEY) and the rest are
# optional: https://github.com/lanterno/beats/blob/main/api/.env.example
HEADER
elif [ -n "$(tail -c 1 .env)" ]; then
	say "" >> .env
fi
chmod 600 .env

if has JWT_SECRET && [ "$(value JWT_SECRET)" = "$EXAMPLE_SECRET" ]; then
	new=$(secret)
	sed "s/^JWT_SECRET=.*/JWT_SECRET=$new/" .env > .env.new
	mv .env.new .env
	say "JWT_SECRET was the public one of the example, and is a new one now: everybody signs in again, and devices pair again."
fi
has JWT_SECRET || add JWT_SECRET "$(secret)"
has BEATS_DB_PASSWORD || add BEATS_DB_PASSWORD "${BEATS_DB_PASSWORD:-$(secret)}"
has BEATS_RP_ID || add BEATS_RP_ID "$host"
has BEATS_ORIGIN || add BEATS_ORIGIN "$origin"

say "Written to .env. Start it with: docker compose up -d"
say "Then open $origin"
