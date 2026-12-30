# PancakeSlicer for Umbrel

Install **PancakeSlicer** from Carter Cloud, then open it from Umbrel on port
**8389**. Requires umbrelOS 2.0 or newer. Keep **Require Umbrel login** enabled.
The upstream web UI and slicing engine run together as UID/GID 65532. Projects,
profiles, printer credentials, preferences, and jobs persist in `data/`.
The first-run helper changes ownership of that directory root only.

LAN printer connections are allowed. Enter the printer IP manually if discovery
does not work across Docker's bridge network. No printer is configured by this
package. Two simultaneous slicing jobs and an 8 GiB container memory ceiling
match upstream defaults; the ceiling does not reserve 8 GiB of RAM.

## Opening the app by hostname

The default Umbrel names (`umbrel`, `umbrel.local`) and IP addresses,
including Tailscale IPs, are accepted. If you use a custom Umbrel name or a
Tailscale DNS name, add its exact hostname to the app’s environment settings
under `ORCA_WEB_ALLOWED_HOSTS`, keeping the existing comma-separated entries.
Do not use a wildcard. Keep Umbrel’s login protection enabled.

## Updates

The repository's **PancakeSlicer updates** GitHub Actions workflow checks the
latest stable upstream GitHub release hourly, around minute 23 (GitHub may delay
scheduled runs). It can also be run manually from Actions. It skips drafts,
prereleases, existing versions, and older releases. A new version must have a
published official image for both Linux amd64 and arm64. The checker pins the
multi-platform image digest and updates the manifest version and release link
together. It runs startup, engine qualification, asset, and data persistence
checks on an isolated amd64 Docker stack before committing to `main`.
Failed checks leave the published store unchanged and retry on the next run.

After Umbrel refreshes this community store, an installed older version is
eligible for Umbrel's normal **Update** interface. This is not an immediate
push notification or a forced upgrade. Click Update in Umbrel when ready;
back up app data first. The checker does not access your Umbrel device.
GitHub Actions must stay enabled and allow this workflow to write to `main`.
If branch protection is enabled later, adjust the publication step accordingly.

## Verification

Packaging checks include the official Umbrel linter with image verification,
plus updater regression tests. The runtime test checks the qualified engine,
web UI, accepted Umbrel and Tailscale host headers, rejection of unlisted host
names on 0.5.14+, printer profile assets, and preferences after container recreation. Both image architectures are checked; runtime testing
uses amd64. Live Umbrel installation, app proxy/HTTPS, update UI, ARM runtime,
printer connections, and physical printing require verification on the device.

The permission helper intentionally uses `restart: no` because it is a one-shot
dependency. The server's `no-new-privileges` and dropped capabilities follow the
upstream Compose package. Neither service uses privileged mode or the Docker
socket. The server publishes no direct host port; Umbrel's app proxy provides
authenticated access.

Upstream: [PancakeSlicer](https://github.com/ZimengXiong/PancakeSlicer),
[official deployment](https://github.com/ZimengXiong/PancakeSlicer/tree/main/deploy).
Unofficial community packaging. Application software retains its upstream license.

## MCP for Hermes Agent on Umbrel

In PancakeSlicer's Umbrel environment settings, set `PANCAKE_MCP_TOKEN` to a
random token (for example, generate one with `openssl rand -hex 32`). The
app must restart to pick up the setting. Add this entry to the Hermes
configuration for the agent that should control the printer.

```yaml
mcp_servers:
  pancakeslicer:
    url: "http://cartercloud-pancakeslicer-mcp:6868/mcp"
    headers:
      Authorization: "Bearer REPLACE_WITH_YOUR_TOKEN"
    timeout: 90
```

Hermes and PancakeSlicer need a shared Docker network. The hostname above is
PancakeSlicer's network alias in the CarterCloud package. Keep the URL internal.
The token is separate from your Umbrel login and FlashForge check code.

Add your AD5X in PancakeSlicer's web UI as a FlashForge LAN printer with the
serial number and LAN check code. Use `list_printers` and `profile_search` to
find the exact AD5X profile and saved printer name, then `slice_model` and
`get_job`. For larger models, POST the raw file to `/mcp/models` using the
same bearer header and `Content-Type: application/octet-stream`, then pass the
returned SHA-256 and the original filename to `slice_model`. For small models
you can pass Base64 directly.

`send_job` requires confirmation and defaults to upload only. Set
`start: true` to print. Bed leveling defaults on when starting a print. You
can let IFS match automatically or map zero-based slicer tools to physical
slots 1–4, for example `ifs_slots: {"0": 2}`. Poll `get_transfer` to see
whether the printer accepted the upload.

PancakeSlicer v0.6.0 and later include the AD5X LAN/IFS and bed-leveling
features from [PR #190](https://github.com/ZimengXiong/PancakeSlicer/pull/190).
Carter Cloud pulls stable releases directly from the official PancakeSlicer
repository; the old AD5X overlay is no longer applied. New builds target v0.6.7 or newer
for compatibility with the upstream native MCP API. CarterCloud only adds its
separate local HTTP MCP adapter during packaging. Releases are
published only after the MCP smoke check passes. If an upstream update changes
the integration points, the existing store image stays available while the build
is repaired.
