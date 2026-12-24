# Running your own

Everything lifepete.com runs, on a machine of yours: MongoDB, the API, and an nginx that
serves the web app, on one port. The images come from GitHub's registry, so nothing is
built. Nothing in it calls home.

## What it needs

- **Docker with Compose v2**, on amd64 or arm64.
- **A processor MongoDB 9 runs on** ([its list](https://www.mongodb.com/docs/manual/administration/production-notes/)):
  on amd64 one with AVX, which some small Celerons and virtual machines lack; on arm64
  ARMv8.2-A or later, which a Raspberry Pi 4 is not.
- **https and a host name**, or `localhost`. People sign in with a passkey, and a browser
  makes none on a plain http page or for an IP address. On the computer that runs it,
  `localhost` is enough; for a phone or a second computer it is not.

## Start it

```bash
mkdir lifepete && cd lifepete
curl -fLO https://github.com/lanterno/beats/releases/latest/download/compose.yml
curl -fLO https://github.com/lanterno/beats/releases/latest/download/setup.sh
sh setup.sh
docker compose up -d
```

Open <http://localhost:6008> and create your account there. `setup.sh` writes a `.env` with
the secrets, and only ever adds what one lacks.

## With a host name

Give the script the address people will open, and put something that speaks https in
front of port 6008:

```bash
sh setup.sh https://time.example.com
```

With [Caddy](https://caddyserver.com), which fetches the certificate itself, that is a
`Caddyfile` of three lines:

```
time.example.com {
	reverse_proxy localhost:6008
}
```

The name has to reach the machine, or the certificate can't be had; inside a home, a name
from [Tailscale](https://tailscale.com/kb/1153/enabling-https) works too. **Choose it for
good**: a passkey belongs to the name it was made at, and works at no other.

Docker opens a published port past the host's firewall. With the proxy on the same machine,
`BEATS_LISTEN=127.0.0.1:6008` in `.env` keeps the port to that machine. The API then sees
one address for all visitors, so they share the limits on signing in, which a household
doesn't notice.

## Settings

All of them are in `.env`, and `docker compose up -d` applies a change.

| Setting | What it is |
|---|---|
| `JWT_SECRET` | Signs the sessions. A new one signs everybody out and unpairs every device |
| `BEATS_DB_PASSWORD` | The database's password, fixed when it first starts |
| `BEATS_ORIGIN`, `BEATS_RP_ID` | The address people open, and its host name |
| `BEATS_LISTEN` | Another port (`8080`), or address and port (`127.0.0.1:6008`) |
| `BEATS_VERSION` | A version to stay on, such as `0.11.0`; without it, the latest |

Mail, signing in through a provider, the AI coach and the rest are optional, and explained
in [api/.env.example](../api/.env.example). The addresses it gives for `localhost:8080`
are your own address here.

Pair the daemon with `beatsd pair <code> --server https://time.example.com`
([daemon/README.md](../daemon/README.md#configuration)). An assistant such as Claude Code
signs in where the address is https or `localhost`, and takes a token from Settings
elsewhere ([mcp.md](mcp.md#connecting-an-assistant)).

## Update

```bash
docker compose pull && docker compose up -d
```

Back up first: a new version may change what is stored, and the old one can't undo it. The
[releases](https://github.com/lanterno/beats/releases) say what a server has to know.

## Back up and restore

```bash
docker compose exec -T db sh -c 'mongodump -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --db beats --archive --gzip' > beats.archive.gz
```

Keep a copy of `.env` with it, since the archive has none of the keys. Restoring replaces
what is there:

```bash
docker compose exec -T db sh -c 'mongorestore -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --drop --archive --gzip' < beats.archive.gz
```

## If you ran it before v0.11.0

It was built from a checkout, with the API's settings in `api/.env` and three variables in
the shell. The database stays where it is, a volume named `beats-mongo-data`. In the
checkout:

```bash
git pull
cp api/.env .env
BEATS_DB_PASSWORD=<the one you used> sh selfhost/setup.sh <the address you open>
just pull && just up-detached
```

A server that kept the example's `JWT_SECRET` no longer starts at any address but
`localhost`: the secret is public, so anybody could sign in as anybody. The script puts a
new one in its place, after which everybody signs in again and every device pairs again.

## From a checkout

`compose.selfhost.yml` is the file a release carries as `compose.yml`, and `selfhost/setup.sh`
the script. The `justfile` wraps them: `just pull`, `up-detached`, `health`, `logs`, `down`,
`backup <dir>` and `restore <archive>`. `just build` builds the two images from the checkout
(`compose.build.yml`) under the names `up-detached` starts. A release's are built and pushed by
[release-images.yml](../.github/workflows/release-images.yml), which then starts them with no
account at GitHub before the release gets its two files.
