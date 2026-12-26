# Obico for Umbrel

Install **Obico** from Carter Cloud. Open its dashboard at
`http://umbrel.local:8398` or your Umbrel LAN/Tailscale address on port 8398.
Allow a few minutes for the first startup, including loading the local AI
model and running database migrations.

## First login

- Email: `root@example.com`
- Password: the per-app password displayed in Umbrel.

The startup command replaces Obico's known upstream default password before
the HTTP server starts. Change it in **Django admin → Users**, reachable under
`/admin/`; the startup command does not overwrite a custom password. Obico's
own authentication is required because the printer agent and phone app cannot
use Umbrel's login cookie. Keep the service on your trusted LAN/Tailscale; do
not expose its plain HTTP port directly to the internet.

## Choose an edition

This app uses official Obico images and connects to existing OctoPrint or
Moonraker agents. For a stock AD5X and experimental local slicing, install
[Obico + JusPrin](../cartercloud-obico-jusprin/README.md) on port 8399
separately. Printer links, histories and passwords are independent.

If externally generated links use the wrong host, configure the site's
domain at `/admin/sites/site/` using the address and port that your clients
can actually reach, with no scheme. The package registers Umbrel's default
hostname on startup.

## Storage and updates

The app mounts `data/` for its SQLite database, media, Django signing key
and Celery beat schedule. Back it up with the application stopped; do not
delete the signing key. Redis and generated static assets are rebuildable.
The web server and AI worker use the same official upstream release,
pinned by manifest digest. The CPU AI engine avoids requiring a GPU.
Release and Redis images were checked for Linux amd64 and arm64 manifests.
Do not manually upgrade only part of the stack; use future store updates.

## Dashboard unavailable

1. Back up the stopped app and use **Update** in Carter Cloud. Reinstalling
   can delete the database. The packaging revision keeps the same Obico
   image version, app identifier, data path and port.
2. Allow a few minutes for migrations and preparation of static files. Try
   http://umbrel.local:8398/accounts/login/ or the Umbrel IP with the same port and path.
   If it responds, retry the dashboard and check the address used by your
   browser or reverse proxy.
3. Inspect the app logs in Umbrel if it keeps restarting. The server needs
   writable storage and its own Redis service. An ML service failure can
   interrupt detection even when the dashboard is available. Check the
   ML logs before relying on monitoring.
4. Check Umbrel's per-app authentication override if the mobile client is
   redirected to the Umbrel sign-in page. Obico requires its own login.
   Never post app passwords, tokens or the signing key with diagnostic logs.
