# AD5X Link 0.1.0-beta.1

Early beta for **Intel/AMD (amd64)**. Download `ad5x-link-0.1.0-beta.1.zip` for a standalone test or `ad5x-link-umbrel-0.1.0-beta.1.tar.gz` for the native Umbrel app package. Both use the same digest-pinned API/worker images. `SHA256SUMS` covers the downloads; `release-manifest.json` records source commits, images and qualification. The desktop plugin/companion is a separate ZIP.

## Install on Umbrel from Carter Cloud

Open **App Store → Carter Cloud → AD5X Link** and install version **0.1.0-beta.1+umbrel.1** on an Intel/AMD Umbrel. If Carter Cloud is not added yet, add `https://github.com/carter-scramlin/umbrel-cloud-store` through Community App Stores. Allow the catalog to refresh if the listing has not appeared yet; do not add the store twice. Open the installed app and sign in using the generated password in Umbrel's app credentials. Start with the simulator, then optionally configure the existing printer's private Moonraker IP for read-only monitoring.

Native Umbrel installation, upgrades and rollback remain unqualified on the owner's device. The user requested publication of this early beta for testing. The GitHub release assets capture the earlier pre-store-publication checkpoint; these current store instructions describe the native install path. A GitHub release download does not install an app automatically.


## Quick test with Docker Compose

Requires Docker with Compose v2 and Python 3 on an amd64 machine. No Python packages or source build are required to start the downloaded bundle. The same Compose deployment can run on an Umbrel host through its authenticated terminal; this path does not use the Umbrel app proxy or app lifecycle manager.

1. Extract `ad5x-link-0.1.0-beta.1.zip` and open a terminal in its `ad5x-link-0.1.0-beta.1` folder.
2. Run `python3 tools/beta_setup.py`. It creates private `.beta.env` credentials and preserves that file if already present.
3. Run `docker compose --env-file .beta.env -f deploy/beta.yml up -d --pull always`.
4. Open `http://127.0.0.1:8393`. Open `.beta.env` locally and use the value of `AD5X_BOOTSTRAP_SECRET` as the setup password. Keep that file private.

For a phone on the same trusted LAN, generate the environment with `python3 tools/beta_setup.py --bind YOUR_HOST_LAN_IP` instead, then open `http://YOUR_HOST_LAN_IP:8393`. The IP must belong to the machine running Docker. If `.beta.env` already exists, edit only its `AD5X_BIND_ADDRESS` value locally and recreate the containers; do not replace your credentials. LAN HTTP is for local browser testing. Remote PWA installation needs a trusted HTTPS origin and remains untested. Do not forward this port to the internet.

The default is a clearly labeled **simulator**. Nothing starts on a physical printer. Port 8393 must be free; stop a previous local AD5X Link preview first if necessary. The beta uses its own Compose project and named volumes.

## First test

1. In Print, import the included `fixtures/simulator-only.gcode`. It is a real engine-generated 10 mm cube with 50 layers, supplied only for simulator testing. It is not qualified for physical printing.
2. Inspect the layer preview and tool color. Run preflight and explicitly map logical tool 1 to simulator slot 1.
3. Confirm the simulated print, then try pause, resume and cancel. Check Printer status and Library history.
4. Restart the API with `docker compose --env-file .beta.env -f deploy/beta.yml restart api`. The saved library/history should remain and reopening must not start a job.
5. Optionally configure your existing printer's private Moonraker IP in Printer for **read-only** status, four numbered slots and camera. Leave live upload/control disabled.

For real server slicing, import a resolved, reviewed AD5X profile snapshot as described in README. The included STL is geometry, not a tuned printer profile. Stock engine fixtures do not qualify your custom tuning.

## What was verified

- All 20 API/desktop contract tests and the web production build.
- Real API-to-worker slicing in restricted containers, a 50-layer preview, and persistent artifacts/history across an API restart.
- Simulated start, duplicate-start handling, pause, resume and cancel.
- Earlier read-only observations from the owner's AD5X: status, nozzle, four explicit slot reports and camera JPEG. These were not physical actuation tests.

**Not yet qualified:** Umbrel installation/upgrade/rollback, physical upload/printing, load/unload, the Orca plugin in its real GUI, the desktop companion through Umbrel proxy auth, remote Android/PWA installation and user-tuned profile compatibility. No APK, native share target or background notifications are included. This is an early beta with incomplete product-brief milestones.

Existing printer software, firmware, profiles, purge extensions and display mode are preserved. Live actuation is disabled by default. Do not enable `AD5X_LIVE_UPLOAD` or `AD5X_ENABLE_CONTROL` during initial beta testing.

## Stop and retain data

`docker compose --env-file .beta.env -f deploy/beta.yml stop` stops only this beta. Keep `.beta.env` and both named volumes. Do not use `down -v` on data you want to retain. Back up the complete data and blobs volumes while stopped before upgrading. See `docs/OPERATIONS.md` for backup and recovery limits.

Report issues at https://github.com/carter-scramlin/umbrel-cloud-store/issues with the beta version, browser/device, steps, expected/actual behavior and whether the simulator or read-only live mode was used. Redact secrets, tokens, private printer addresses and project files you do not want to share.
