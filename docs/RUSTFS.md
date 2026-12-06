# Amazing + RustFS

Amazing uses Cloudflare D1 for searchable page/image metadata. RustFS is the
self-hosted object-storage service for AtDev-owned files and, when rights allow,
image copies. This replaces the planned R2 dependency; **there is no R2
integration or R2 requirement**.

## 1. Start RustFS

Requirements: Linux server, Docker Engine with Compose, persistent disk, and
administrator access. RustFS is self-hosted software, not free hosted storage:
the machine, disk, network connection, backups, and maintenance remain your
responsibility.

On the server:

```sh
cd deploy/rustfs
cp .env.example .env
# Edit .env and set unique, strong credentials.
docker compose up -d
docker compose ps
curl --fail http://127.0.0.1:9000/health
```

The Compose file binds the S3 API and Console to localhost only. Do not expose
port 9001 publicly. For a remote Worker, put port 9000 behind a reverse proxy
with HTTPS and a domain name, firewall the origin, and configure backups for
the persistent `rustfs-data` volume. Do not expose a plain HTTP endpoint to
the public Internet.

Open the Console locally at `http://127.0.0.1:9001`. Create a bucket named
`amazing-images` (or another name you choose). Do not enable anonymous write
access. If browser image previews will read objects directly, configure a
read-only public policy for that dedicated bucket only; never make the
administrative console or write operations public.

## 2. Connect the Amazing Worker

After the HTTPS S3 endpoint is reachable from Cloudflare Workers, configure
these Worker variables/secrets:

- `RUSTFS_ENDPOINT`: HTTPS base URL, e.g. `https://storage.example.org`
  (no bucket path and no trailing slash).
- `RUSTFS_BUCKET`: bucket name, e.g. `amazing-images`.
- `RUSTFS_ACCESS_KEY`: the application access key, not the administrator key.
- `RUSTFS_SECRET_KEY`: its secret counterpart.

Set non-secret values with Wrangler variables and credentials with secrets:

```sh
npx wrangler secret put RUSTFS_ACCESS_KEY
npx wrangler secret put RUSTFS_SECRET_KEY
```

Set `RUSTFS_ENDPOINT` and `RUSTFS_BUCKET` as Worker variables in the
Cloudflare dashboard or Wrangler configuration. Use a dedicated least-privilege
RustFS identity restricted to the Amazing bucket.

Amazing exposes `GET /api/storage/status`. It reports whether the endpoint is
configured and whether RustFS responds to its health check; it never returns
credentials. Until the HTTPS endpoint and credentials are configured, the
storage status will correctly report that storage is not configured.

## 3. Data and indexing policy

- D1 continues to store searchable page and image metadata.
- Image search results continue to reference the publisher's original image URL.
- Do not bulk-copy third-party images merely because they are publicly visible.
  Store image binaries only when AtDev owns them or the applicable licence or
  permission allows it.
- RustFS has no redundancy in its single-node, single-disk mode. Back up the
  data volume and test restores before treating it as production storage.

## 4. Important deployment boundary

The Amazing Worker runs on Cloudflare. RustFS must run on a separate machine or
hosting environment with persistent storage and a stable HTTPS endpoint. A local
`127.0.0.1` address is only for testing on the RustFS host and cannot be used
by the deployed Worker.
