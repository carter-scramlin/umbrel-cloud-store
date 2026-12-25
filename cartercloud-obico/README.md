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

## FlashForge AD5X

The server supports linked Klipper/Moonraker agents rather than the stock
AD5X LAN protocol. With Z-Mod enabled, verify Moonraker is reachable from a
trusted device at the printer address (for example `10.0.0.42:7125`). Follow
the [Obico Klipper setup guide](https://www.obico.io/docs/user-guides/klipper-setup/)
to link an Obico agent to your own server. Use your Umbrel LAN IP and port
8398 as the server URL if the printer cannot resolve `umbrel.local`.
If you run the agent separately from the printer, see the
[upstream container guide](https://github.com/TheSpaghettiDetective/moonraker-obico/blob/master/run_as_container.md)
and set its Moonraker host to the printer's LAN IP. This package does not
install or modify software on your printer and does not include a pre-linked
agent. AD5X-specific camera, control and IFS support need live testing.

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

This is the self-hosted Obico Server, not an Obico Cloud subscription. No
cloud online-slicer or AD5X IFS integration is promised. Keep PancakeSlicer
or OrcaSlicer for slicing and multicolor prints.

## Verification

Manifest structure, Compose YAML, app ID, unique store port, upstream startup
commands and image registry manifests were checked. A Docker engine and the
live Umbrel were not available for a runtime smoke test.
