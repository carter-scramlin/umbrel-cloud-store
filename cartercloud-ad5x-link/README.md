# AD5X Link — 0.1.0-beta.1

Prepare files and monitor a ZMod Flashforge AD5X from a phone-friendly React PWA. Python FastAPI stores projects, profile snapshots, artifacts and jobs in SQLite. A separate pinned headless Orca worker performs flat-layer slicing. The phone never holds printer credentials.

**Early beta.** See [beta testing instructions](docs/BETA_TESTING.md) for download and setup.

**Live printer connections default to read-only.** Real status, four-slot reports and camera snapshots were observed on the owner's printer. Print transactions are simulator/contract-tested; physical print and filament operations are not hardware-qualified. See [implementation evidence](docs/IMPLEMENTATION_STATUS.md) and the full [product brief](docs/PRODUCT_SPEC.md).

## Run locally

Set long random `AD5X_BOOTSTRAP_SECRET` and `AD5X_WORKER_SECRET` in a private environment file. Run:

```
docker compose --env-file /path/to/private.env -f deploy/development.yml up --build -d
```

Open http://127.0.0.1:8393 and sign in with the setup secret. The default adapter is a clearly labeled simulator. In Printer, configure an explicit private LAN printer IP such as `http://YOUR_PRINTER_IP:7125`; credentials and the connection persist in the app volume. The live adapter remains read-only. Environment-managed connections can use `AD5X_PRINTER_URL` and `AD5X_PRINTER_KEY` instead. Never commit environment files. The only published development port is loopback; the worker has no host port and an internal network.

STL/project 3MF files need slicing. Plain G-code and sliced 3MF use the prepared-plate path; archives are never renamed into G-code. The application preserves original inputs by hash. Import a resolved, reviewed AD5X profile snapshot in Printer; unresolved inheritance, host credentials and executable post-processing are rejected. `tools/export_profiles.py` resolves explicit machine/process/filament names using matching plain JSON catalogs. Binary OPC system caches require a matching plain JSON catalog or an explicit resolved export. Exports start unverified; mark `verified=true` only after reviewing a proven profile. No stock profile is silently promoted to the user's tuned profile.

Review mapping explicitly before each simulated/physical start. Mapping confirmation expires after two minutes and is invalidated by changed printer identity, nozzle or slot state. Upload-only never requests automatic start. Lost start responses become START_UNKNOWN, which blocks new starts until observation reconciles the expected job. Browser reconnects never actuate a printer. Live upload and control are deployment gates, disabled by default; do not enable them before supervised qualification. There is no automatic queue advancement.

## Umbrel package

The app ID is `cartercloud-ad5x-link`, port 8393, amd64 only. `docker-compose.yml` follows this store's app-proxy convention, mounts only this app's data directory and isolates the slicer. Umbrel generates the setup password shown in app credentials. `exports.sh` uses Umbrel's app-specific seed derivation for a stable internal worker credential before the app password is assigned. No Docker socket, privileged service, printer firmware change or host system mount is required. The Carter Cloud packaging version is `0.1.0-beta.1+umbrel.1`; the API/UI report the underlying `0.1.0-beta.1`. This packaging revision corrects the native export hook; use the store listing for Umbrel installation. It uses the publicly pullable, digest-pinned beta images that passed release qualification. Open Carter Cloud in Umbrel and install AD5X Link; a store refresh may be needed before the new listing appears. Native Umbrel installation/upgrade/rollback still needs device testing.

The application enforces its own revocable sessions/tokens even behind Umbrel proxy auth. Proxy forwarding headers are ignored. A browser-trusted HTTPS origin is required for remote PWA installation; ordinary local browser access works over HTTP. Existing Tailscale/NetBird may carry app traffic, but actual remote phone access is not yet verified. OctoEverywhere's printer tunnel does not expose this arbitrary Umbrel application. No port forwarding is required or configured. No APK or background notification claim is made.

## Development checks

```
pip install -r requirements.lock
PYTHONPATH=services/api pytest -q tests
npm --prefix apps/web ci
npm --prefix apps/web run build
python tools/validate_package.py
PYTHONPATH=services/api python tools/generate_contracts.py
python tools/package_desktop.py
```

A profile import records the engine default `filament_is_support=false` when that field is absent. All logical filaments map to the AD5X single nozzle in the slicer; physical IFS slot mapping remains a separate confirmed transaction.

The Python/TypeScript locks and container base digests are pinned. Schema/types live in `packages/contracts/openapi.json` and `apps/web/src/contracts.ts`. Keep one API process; do not scale Uvicorn workers. The SQLite operation record and application lock serialize starts; service startup recovers interrupted states without sending commands.

[Desktop integration](integrations/orca-plugin/README.md) · [Backup, upgrades and rollback](docs/OPERATIONS.md) · [Engine provenance and licenses](docs/THIRD_PARTY.md) · [Discovery](docs/DISCOVERY.md)
