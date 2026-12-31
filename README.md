# Carter Cloud — Umbrel Community App Store

A community app store containing **Pydio Cells**, **OpenCloud**, **Filestash**, **T3 Code**, **Umbrel Drive**, **PancakeSlicer**, **Trident Studio**, **OctoEverywhere**, **AD5X Link (beta)**, **Forge Bridge**, **Layerdock**, **Obico**, and **Obico + JusPrin** for umbrelOS.
No Portainer or separate database installation is required.

## Install in Umbrel

1. Open **App Store → menu → Community App Stores** (wording may vary).
2. Add `https://github.com/carter-scramlin/umbrel-cloud-store`.
3. Open **Carter Cloud** and install an app.

This repository contains the app store definitions at its root. No separate
Portainer installation is required.

## Layerdock

Install **Layerdock** for a stock FlashForge AD5X. Open it with the app
password shown in Umbrel, try the sample model or connect your printer.
Layerdock requires the **PancakeSlicer** app from Carter Cloud. Start it
before updating Layerdock. Controls and automatic actions start disabled.

Existing installations can use **App Store → Updates → Layerdock**. Wait for print jobs to finish before updating. The signed Android app is available in Layerdock Settings.

[Setup, updates, hardware requirements and safety](cartercloud-layerdock/README.md)

## Forge Bridge

Install **Forge Bridge** alongside Carter Cloud PancakeSlicer to connect Forge
for Android 2.1 to a LAN-only FlashForge AD5X. Open Forge Bridge in Umbrel,
enter the optional Tailscale address and create a temporary pairing QR.
Existing credentials continue to work. Physical starts are disabled by default.

[Pairing, Tailscale and printer controls](cartercloud-forge-bridge/README.md)

## Pydio Cells

Open the app from Umbrel (`http://umbrel.local:8384` by default). Wait a few
minutes for its database to initialize. Complete the Cells setup wizard:

| Setting | Value |
|---|---|
| Database host | `database` |
| Database port | `3306` |
| Database name | `cells` |
| Database user | `pydio` |
| Database password | The app password shown in Umbrel |

Create your own Cells administrator account in the wizard. The displayed app
password is the **database password**, not a pre-created Cells login.
Persistent configuration, files, and database reside under the app's `data/`.
Cells runs HTTP behind Umbrel's app proxy on the LAN. For access over the
internet, use a HTTPS reverse proxy and update `CELLS_SITE_EXTERNAL` to your
HTTPS URL. Umbrel login protection is disabled for this app to allow native
app authentication and sharing; Cells supplies its own authentication.

This package does not expose the additional gRPC port needed for some desktop
Cells Sync configurations. Configure that separately following the Pydio guide.

## OpenCloud

Opening the app from Umbrel (`http://umbrel.local:8385`) redirects you to
**https://umbrel.local:9443** by default. Accept the self-signed certificate for
your own server, then sign in with `admin` and the app password shown in Umbrel.
Initialization runs once and creates persistent secrets; restarting preserves
existing configuration. Change the admin password after signing in.

Use this exact configured HTTPS hostname, including port, for login. Using the
IP address instead can cause authentication redirects to fail. If your device
cannot resolve `umbrel.local`, choose a hostname that resolves on every client
and on Umbrel. Replace the hostname in **both** `OC_URL` and
`OPENCLOUD_PUBLIC_URL` in OpenCloud's `docker-compose.yml`, commit to GitHub,
and install. These default to Umbrel's `DEVICE_DOMAIN_NAME`, or `umbrel.local`.
Reserve the server's LAN address if you use an IP as the canonical address.

OpenCloud needs HTTPS for browser login. Its HTTPS listener bypasses the
Umbrel login proxy and uses OpenCloud authentication. `OC_INSECURE=true` allows
its internal requests to work with the local self-signed certificate.
For a public domain, set both URL values to `https://cloud.example.com`, place
a trusted HTTPS reverse proxy in front of the server, and configure upstream
TLS accordingly. If terminating TLS and forwarding HTTP, change `PROXY_TLS`
to `false` and the upstream target to HTTP on the exposed port. Do not expose
that HTTP backend directly to the internet.

Files and configuration persist under `data/storage` and `data/config`.
The permissions helper owns only those two directory roots as UID/GID 1000.
Office editing, Collabora, SMTP, and external storage integrations are not
bundled. Both apps can be installed together.

## Filestash

Install **Filestash** from Carter Cloud and open it from Umbrel
(`http://umbrel.local:8386`, or the HTTPS address offered by Umbrel).
Requires umbrelOS 2.0 or newer. Collabora Online is included in the package;
there is no separate Office app, database, or Portainer dependency.

1. Create your Filestash administrator password in the browser.
2. In the admin console, enable **Local** storage. Set its path to `/files/`
   to restrict the connection to the files folder. Use your administrator
   password when connecting, or configure Filestash's own user authentication.
3. Click the Filestash logo to return to the login page and connect.
4. To manage existing files, use **Umbrel → Filestash → App Settings → Files**
   to select a Home folder, external drive, or network share. The selected
   folder replaces the default `/files` mount; existing files are not copied.
5. Enable other storage backends and enter their connection credentials in
   Filestash. OAuth providers also require the provider's application setup.

The default `/files` folder is stored in `data/files`. Configuration, database,
credentials, share links, and installed plugins persist in `data/state`.
Umbrel's **Move app data** setting can relocate these app-owned directories.
A separately selected Files folder stays in its original location and needs
its own backup. Selected folders must allow UID/GID `1000:1000` the intended
read/write access; this package does not recursively change their ownership.

The official image includes its standard storage backends, text/image/PDF
viewers, search, file transfer/management, sharing, and Office integration.
Collabora edits supported documents, spreadsheets, and presentations through
the same origin as Filestash, including WebSockets and authenticated WOPI
callbacks. Office HTTP port 9980 is internal and is not published to the LAN.
Large transfers are streamed without a gateway upload-size limit; any outer
proxy or storage provider may apply its own limits. CODE is the community
Office edition intended for home use and small teams.

Umbrel login protection stays enabled by default. Sharing works for users
who can log in to Umbrel. To allow recipients or WebDAV clients without an
Umbrel login, first configure Filestash authentication and share restrictions,
then turn off **Require Umbrel login** in that app's Umbrel settings. This
removes Umbrel protection for the whole app; Filestash supplies authentication.
Public access needs your own reachable URL and trusted HTTPS. Set Filestash's
public host in its admin settings if you need a fixed canonical URL; leave it
unset for access using multiple LAN hostnames/IPs. External connectors require
your accounts and provider permissions. Optional paid plugins are not licensed
by this community package.

Filestash reports version `v0.6.20261022` in the pinned image. Its current
upstream release channel publishes `latest` without matching stable version
tags, so this package pins its immutable multi-platform digest. Office uses
the version from Filestash's official Compose example, also pinned by digest.
Collabora's `MKNOD` capability is used for its document-process sandbox, as in
upstream container deployments. No privileged mode or Docker socket is used.
All runtime gateway configuration is in Compose so Umbrel updates carry it.

### Filestash verification

On 2026-10-22, the official Umbrel linter passed with image checks and zero
errors. Both Linux amd64 and arm64 image manifests were verified. Intentional
warnings: the pinned Filestash `latest` tag and Collabora's `MKNOD` capability.
Runtime testing used an isolated Docker amd64 stack with Umbrel-style container
names and the packaged gateway. It verified first-run admin creation/login,
local storage login, folder creation, upload/download, rename/list, deletion, search, share-link
creation and anonymous download, Office discovery, and browser Office editing
with saved changes confirmed in persistent storage. HTTP/HTTPS forwarding
emits the matching ws/wss URL. Credentials, files, shares, and saved Office edits
survived recreation of all containers. See `cartercloud-filestash/TESTING.md` for details.

The package has not yet been installed through a live Umbrel lifecycle.
Umbrel login/HTTPS termination, folder selection, and moving app data still
need verification on the target device. ARM runtime, remote services requiring
user credentials, and optional commercial plugins were not exercised.

## T3 Code

Install **T3 Code** from Carter Cloud and open it from Umbrel. Requires umbrelOS
2.0 or newer. The launcher uses **HTTPS on port 8387**, because browser pairing
uses secure-context browser APIs. Use Umbrel's trusted HTTPS address.

The launcher creates a short-lived, one-use pairing link for the browser after
Umbrel login. There is no separate default T3 username or password. Keep
**Require Umbrel login** enabled: the launcher grants full T3 access to anyone
who can reach it. Coding agents can execute commands in their container and
modify the selected projects folder. No host Docker socket, host networking,
privileged mode, or host-wide filesystem access is granted.

1. Finish the T3 onboarding screens. Connect a provider in **Settings →
   Providers**; Codex offers **Continue with ChatGPT**, and other providers
   have their own install/login flow. Provider accounts, subscriptions, and
   API charges are separate. No account credentials are bundled.
2. Add a project under `/projects`, or create a repository there from the UI.
3. To use an existing folder, choose **Umbrel → T3 Code → App Settings →
   Projects**. The selected folder replaces `/projects`; files are not copied.
   It must permit UID/GID `1000:1000` to read and write. Back it up separately.

The official T3 Code `0.1.5` Linux release is downloaded on first startup and
checked against a fixed SHA-256 for amd64 or arm64. The Node `24.22.2` Debian
image is pinned by its multi-platform digest and includes Git, SSH, npm, and
build tools. First startup needs access to GitHub and may take several minutes;
later starts reuse the cached release. Provider installation and login may
also need outbound network access. Upgrades should be made in this store,
rather than through `t3 update` inside the container.

The entire container home persists in `data/home`, including T3's database,
secrets, provider runtimes, npm installs, and credentials. Default projects
persist in `data/projects`. The `t3` command is on the app terminal's PATH.
Projects created elsewhere in the container filesystem do not persist. Back
up both directories before upgrades; uninstalling the app can delete its data.
The launcher template is rendered by Umbrel and is included in its update
mechanism. It preserves native T3 authentication and HTTP/WebSocket traffic.

Optional T3 browser automation/HTML rendering is not preconfigured: the
minimal server environment may need browser libraries and a working Chrome
sandbox. Ordinary coding tasks, terminals, Git, and the T3 browser UI do not
require that feature. Mobile pairing/T3 Connect, external provider login,
agent execution with a paid account, and ARM runtime were not exercised.

### T3 Code verification

On 2026-10-29, the official Umbrel package linter passed with public image
checks and **zero errors or warnings**. The pinned image has Linux amd64 and
arm64 manifests. An isolated amd64 Docker test exercised the actual first-run
release download/checksum, automatic browser pairing, onboarding, provider
setup screen, and adding a Git project. Recreating the container retained
the project, database, and authenticated browser session, without another
release download. A provider account is still needed to run an agent.

This is Docker and browser verification, not a completed live Umbrel lifecycle
test. Umbrel HTTPS termination, community-store refresh, folder selection,
and moving app data still need verification on the target device.

## Umbrel Drive

The Nextcloud-based edition (`cartercloud-drive`, HTTPS port **8390**) includes
native Linux and Android clients, an Umbrel-inspired theme, multi-user accounts,
Team folders, versions, trash, protected sharing, and upload-only Linux backups.
Read the [setup guide and feature limits](cartercloud-drive/README.md) and get
[client downloads](https://github.com/carter-scramlin/umbrel-cloud-store/releases/tag/umbrel-drive-v1.2.0-rc.2).
The 1.2 release candidate adds complete mobile navigation, chunked browser uploads,
and an optional read-only connection to official mobile photo backups. It retains
shared-network sign-in fixes and connects a folder through Umbrel’s native **Storage → Umbrel Files**
picker. Drive and Files use the same ordinary files, with automatic change indexing
and owner-only access until explicitly shared. See the [integration verification](docs/umbrel-drive-1.1-verification.md) and
[browser fix verification](docs/umbrel-drive-1.1.1-browser-fix.md).
It installs separately from the preview so existing preview data stays intact.

### Umbrel Drive Preview (legacy)

A community preview with a web file browser, expiring share links, version
history, Trash, a Linux sync and backup agent, and an installable Android web
client. Requires umbrelOS 2.0 and trusted HTTPS. See the
[Umbrel Drive setup guide](cartercloud-umbrel-drive/README.md).

## PancakeSlicer

Install **PancakeSlicer** from Carter Cloud and open it from Umbrel on port
**8389**. Requires umbrelOS 2.0 or newer. Projects, printer profiles, settings,
and jobs persist in the app data directory. Keep Umbrel login protection on.
See the [package guide](cartercloud-pancakeslicer/README.md) for printer access,
storage, verification, and update behavior.

The **PancakeSlicer updates** GitHub Actions workflow checks stable releases
hourly. It verifies both image architectures and runs Docker startup and data
persistence checks before updating the store's version and pinned image.
Umbrel offers the new version through its normal Update interface after its
next community-store refresh; installation remains your choice.

## Trident Studio

Install **Trident Studio** from Carter Cloud on port **8392** (Intel/AMD hosts).
It runs the OrcaSlicer engine in a phone-friendly web UI and uploads to
Moonraker. See the [package guide](cartercloud-trident/README.md) for Z-Mod
AD5X setup and the hourly release tracker.

## AD5X Link (beta)

Install **AD5X Link** from Carter Cloud on port **8393** (Intel/AMD hosts).
Version **0.1.0-beta.1+umbrel.1** includes the web app, persistent library, real isolated
slicer and a labeled printer simulator. Sign in with the app password shown in
Umbrel, then begin in simulator mode. An existing AD5X can be connected by its
private Moonraker IP for read-only status, four-slot reports and camera.

Physical upload/printing, filament controls, Umbrel lifecycle behavior and remote
Android access remain unqualified. Live upload/control are disabled by default.
Existing printer firmware, display mode, presets and other apps are preserved.
See the [setup and limits](cartercloud-ad5x-link/README.md),
[beta test guide](cartercloud-ad5x-link/docs/BETA_TESTING.md), and
[GitHub beta downloads](https://github.com/carter-scramlin/umbrel-cloud-store/releases/tag/ad5x-link-v0.1.0-beta.1).

## OctoEverywhere

Install **OctoEverywhere** from Carter Cloud on port **8391**. Open the app, enter your Klipper/Moonraker printer's LAN IPv4 address and follow the account pairing link in the logs. Supports the ZMOD-enabled AD5X through Moonraker. See the [setup and limitations](cartercloud-octoeverywhere/README.md).

## Obico

Choose either edition in Carter Cloud or install both. Each has its own
app password, printer links, sessions, history and storage. Back up the
stopped app before any update. Keep both ports on a trusted network.

- [Obico](cartercloud-obico/README.md) on port **8398** uses the official
  server and CPU AI images. Update this listing in place to keep an existing
  installation.
- [Obico + JusPrin](cartercloud-obico-jusprin/README.md) on port **8399**
  adds local CPU slicing and an experimental stock AD5X LAN adapter on amd64.
  It starts with physical transfers and printer controls disabled.

Use `root@example.com` with the password shown for the chosen app on first
login. Both installations run their own AI service, so budget extra RAM if
running them together.

## Ports

| App | Umbrel launcher | Other host port |
|---|---:|---:|
| Pydio Cells | 8384 | None |
| OpenCloud | 8385 | 9443 (HTTPS) |
| Filestash | 8386 | None |
| T3 Code | 8387 (HTTPS) | None |
| PancakeSlicer | 8389 | None |
| Trident Studio | 8392 | None |
| AD5X Link (beta) | 8393 | None |
| OctoEverywhere | 8391 | None |
| Obico | 8398 | None |
| Obico + JusPrin | 8399 | None |
| Umbrel Drive | 8390 (HTTPS) | None |
| Umbrel Drive Preview | 8388 (HTTPS) | None |

Check these are unused on your server before installing.

## Pydio Cells and OpenCloud verification and limitations

Docker images are pinned by multi-platform manifest digest and their registry
manifests were checked for Linux amd64 and arm64 support. YAML and app IDs were
validated locally. **The stack has not been run on a live Umbrel or Docker
engine in the build environment.** Treat this as an initial community package
until you verify login, upload, download, restart persistence, and sharing on
your Umbrel. No live-server compatibility claim is made.

For upgrades, back up the app data first and update tags and digests deliberately.
Do not use the Cells in-app binary updater inside an immutable container.
Stop both app services before a filesystem backup; include the database and
all configuration/secrets. Umbrel uninstall may delete app data.

## Troubleshooting

- Empty Cells screen: wait for MariaDB health, then check the server/database logs.
- Cells database connection: use `database`, not localhost or your Umbrel IP.
- OpenCloud login loop: check that the browser URL matches `OC_URL` exactly.
- OpenCloud TLS error: accept the certificate by opening its HTTPS URL directly.
- OpenCloud permissions: inspect the `permissions` service's exit status.
- Port already allocated: choose unused ports and update the manifests and URLs.

## Upstream references

- https://github.com/getumbrel/umbrel-community-app-store
- https://docs.pydio.com/latest/admin-guide/quick-start/cells-installation/docker/
- https://docs.opencloud.eu/docs/admin/getting-started/container/docker/
- https://github.com/opencloud-eu/opencloud-compose
- https://www.filestash.app/docs/install-and-upgrade/
- https://downloads.filestash.app/latest/docker-compose.yml
- https://github.com/mickael-kerjean/filestash
- https://github.com/pingdotgg/t3code
- https://github.com/pingdotgg/t3code/blob/v0.1.5/docs/user/install.md

Unofficial community packaging; no affiliation with Umbrel, Pydio, OpenCloud, Filestash, Collabora, or T3 Tools.
Application software retains its upstream licenses. Packaging is MIT licensed.

Umbrel Drive: [Android integration, performance findings, and feature roadmap](docs/umbrel-drive-roadmap.md).

Umbrel Drive 1.1.3: [measured browser speed improvements and verification](docs/umbrel-drive-1.1.3-speed.md).
