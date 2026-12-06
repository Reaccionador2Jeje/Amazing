# Optional: Amazing + RustFS

RustFS remains an optional self-hosted experiment for AtDev. It is not the
default storage provider; Amazing's hosted object-storage integration uses
Tigris (see TIGRIS.md). Do not leave the ThinkPad running just to keep
Amazing's storage online.

RustFS is self-hosted software, not hosted free storage. It requires a Linux
machine, Docker Engine with Compose, persistent disk, network access, backups
and maintenance.

## Start a local test instance

Run these commands from the repository:

    cd deploy/rustfs
    cp .env.example .env
    # Edit .env and set unique, strong credentials.
    docker compose up -d
    docker compose ps
    curl --fail http://127.0.0.1:9000/health

The Compose file binds the S3 API and Console to localhost only. Do not expose
port 9001 publicly. The console is available locally at
http://127.0.0.1:9001.

This local setup is for development and experiments. The deployed Amazing
Worker is configured for Tigris and does not use this RustFS instance.
