# Server on TrueNAS SCALE + Cloudflare Tunnel

```
AnkiMiner ──https──▶ ankiminer.brunosadam.com.br ──tunnel──▶ tunnel ─▶ api ─▶ db
                       (Cloudflare)                           ("ankiminer" app on TrueNAS)
                                                               backup: daily pg_dump
```

No port is opened on the router: the `tunnel` container connects from the inside out.

## 1. Publish the image

```bash
git tag server-v0.1.0
git push origin server-v0.1.0
```

GitHub Actions runs the tests and publishes `ghcr.io/bruno-fernands/ankiminer-server:0.1.0`
(follow it under *Actions* on GitHub). The first time, make the image public so TrueNAS can
pull it without logging in: GitHub → your profile → *Packages* → `ankiminer-server` →
*Package settings* → *Change visibility* → *Public*. It holds no secrets (the code is already public).

## 2. Dataset

Under *Datasets*, select `Armazenamento/configs` → *Add Dataset* → name `ankiminer`,
preset **Generic**. Then, in *System → Shell*:

```bash
mkdir /mnt/Armazenamento/configs/ankiminer/postgres /mnt/Armazenamento/configs/ankiminer/backups
```

## 3. Secrets

Generate two values (on your PC or in the TrueNAS Shell) and keep them in a password manager:

```bash
openssl rand -hex 24      # CHANGE_ME_DB_PASSWORD (hex: needs no escaping inside the URL)
openssl rand -hex 32      # CHANGE_ME_SECRET_KEY (signs logins; changing it logs everyone out)
```

## 4. Cloudflare tunnel

1. [one.dash.cloudflare.com](https://one.dash.cloudflare.com) → *Networks* → *Tunnels* → *Create a tunnel* → *Cloudflared*.
2. Name: `ankiminer`. On the install screen, copy the token: the long text after `--token`
   in any of the commands shown. It is the `CHANGE_ME_TUNNEL_TOKEN`.
3. Under *Published application* (formerly *Public hostname*): subdomain `ankiminer`, domain
   `brunosadam.com.br`, type **HTTP**, URL **`api:8000`**.

## 5. TrueNAS app

*Apps* → *Discover Apps* → ⋮ menu → **Install via YAML**. Name: `ankiminer`. Paste the contents of
`truenas.yaml` with the three `CHANGE_ME` values replaced (the database password appears in three places).

Once it is up, `https://ankiminer.brunosadam.com.br/health` should answer `{"status":"ok"}`.

## 6. First invite

In the TrueNAS *Shell*:

```bash
sudo docker ps --format '{{.Names}}' | grep ankiminer           # the api container's name
sudo docker exec -it ix-ankiminer-api-1 ankiminer-admin invite   # use the name shown above
```

In AnkiMiner: *Configurações → Conta → Tenho um convite* (Settings → Account → I have an invite),
server `https://ankiminer.brunosadam.com.br`.

Other commands: `ankiminer-admin users`, `ankiminer-admin reset-password <username>`.

## 7. Snapshots

*Data Protection* → *Periodic Snapshot Tasks* → *Add*: dataset
`Armazenamento/configs/ankiminer`, daily, keep 2 weeks. The `pg_dump` files in `backups/` are the
copy that is guaranteed consistent; the snapshots protect against deleting the folder by mistake.

## Updating

1. `git tag server-v0.2.0 && git push origin server-v0.2.0` and wait for Actions to finish.
2. *Apps* → `ankiminer` → *Edit* → change the version in `image:` → *Save*.

Database changes (Alembic) run on their own when the api starts. If something goes wrong, go back
to the old `image:` version: this only works if the new one did not change the database; otherwise
restore a backup.

## Restoring a backup

```bash
sudo docker exec -it ix-ankiminer-backup-1 sh -c \
  'pg_restore --clean --if-exists -d ankiminer /backups/ankiminer-YYYY-MM-DD.dump'
```

The apps notice on their own that the server "went back in time" and send what they have again.

## Troubleshooting

- **db does not start, "permission denied"**: on the dataset, *Edit Permissions* and give the
  `postgres` folder to the user with UID **999** (the Postgres user inside the container).
- **`/health` returns error 502 or 1033**: the tunnel cannot find the api. Check that the URL in
  Cloudflare is `api:8000` (the service name from the YAML, no `https`).
- **Logs**: *Apps* → `ankiminer` → *Workloads* → the logs icon of each container.
