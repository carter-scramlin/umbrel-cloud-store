# Installation, backup and recovery

## Install from the community store

AD5X Link 0.1.0-beta.1+umbrel.1 is published in the Carter Cloud community store with the tested, publicly pullable API/worker images pinned by immutable digest. In Umbrel, open App Store → Carter Cloud and find AD5X Link. If the store is not already added, use `https://github.com/carter-scramlin/umbrel-cloud-store`. Allow Umbrel to refresh its community-store catalog before expecting the new listing. Do not add a duplicate copy of the same store. Native installation/upgrade/rollback still needs testing on the target Umbrel.

Install **AD5X Link**, then open it from Umbrel (port 8393). Sign in using the generated app password shown in Umbrel's app credentials. In Printer, save the existing printer's private Moonraker IP and API key if needed. This makes read-only requests; it does not install software on the printer. Import reviewed resolved profiles explicitly. The simulator is the initial default and is labeled throughout the interface.

The existing Trident, PancakeSlicer, OctoApp, OctoEverywhere, profiles, purge extensions, firmware and display configuration are not modified. Troubleshooting links open the existing printer web UI.

## Persistent data and backup

`data/link.sqlite3` contains migrations, projects, profiles, settings, hashed client tokens, jobs and start intents. `data/blobs/` contains original/derived models and sliced artifacts by SHA-256. Printer keys are server-side records; protect the entire directory as private data. The worker receives read-only access to blobs, not the database path through its API. Its mount contains only the blobs directory, read-only; the process must not receive printer credentials in its environment.

Back up the complete `data/` directory while this app is stopped and no preparation/start operation is in flight. Stopping this integration does not stop an already-running printer, but do not interrupt an upload/start transaction. Never uninstall the app as a recovery step: Umbrel uninstall can delete app data. For development Compose, use `docker compose -f deploy/development.yml stop`; preserve both named `data` and `blobs` volumes. Never use `down -v` on wanted data.

For a live consistent database-only copy, use SQLite's backup API, then separately copy immutable blobs. A database copy without its blobs is incomplete. Test migrations on the copy first. Migration version 1 is currently additive; future releases must add explicit migrations. Do not downgrade an upgraded database in place.

## Upgrade and rollback

Before choosing Update in Umbrel, inspect all app jobs: none may be SLICING, UPLOADING, STARTING or START_UNKNOWN. Resolve ambiguous printer state first. Avoid upgrading this integration during a physical print. A universal Umbrel pre-update veto was not verified, so this is an operator precheck, not a claimed platform-enforced guarantee.

Keep the previous version's manifest, image digests and a complete pre-upgrade backup. For rollback, stop only AD5X Link, restore the backup to a separate directory first, verify its contents, then restore the previous package/images and the matching data snapshot. Leave the printer and other applications running. Reopening the service never automatically resumes or starts a print. Startup marks an interrupted upload/slice as INTERRUPTED and an in-flight start as START_UNKNOWN.

A START_UNKNOWN record reconciles only when the observed printer filename matches this app's unique destination and a supported state is seen. It never retries a start. If an ambiguous start never becomes observable, retain the record and inspect the machine in person; manual operator resolution is a future feature. Do not delete the database or create a second instance to bypass that block.

## Development teardown

`docker compose --env-file /path/to/private.env -f deploy/development.yml stop` stops the local preview while retaining its named data volume. No Umbrel app or printer configuration is touched. Revoke desktop tokens in the authenticated server API (`GET /api/v1/clients`, `DELETE /api/v1/clients/{id}`) before deleting companion configuration. Account/client management UI beyond owner pairing is pending.

## Release workflow

`AD5X Link checks and preview images` runs API tests, TypeScript/build and package checks. Fork PRs build without registry credentials. Pushes to the development branch publish SHA-tagged amd64 preview images using the repository-scoped GITHUB_TOKEN. Image digests are uploaded as workflow artifacts. The integration job then pulls the published SHA images, performs a real API→worker slice and simulated transaction, and verifies restart persistence. Tags prefixed `ad5x-link-v` use the same build checks. The separate `AD5X Link beta release` workflow responds only to an explicit beta release-metadata change on the development branch. It validates the pinned standalone deployment, packages downloads/checksums and uses a repository-scoped contents-write token only in its final publishing job. It creates a prerelease after simulator/container qualification; physical qualification remains separately pending. A published release is never overwritten by this workflow. Store metadata updates remain a separate reviewed change and must point at actual digests. GHCR packages must permit public pulls before Umbrel can install them.

No Watchtower or unattended application/printer upgrade is installed. Automated upstream dependency checks and a separate least-privilege store-update PR workflow remain pending; upstream changes must be reviewed and requalified rather than applied to the printer automatically.

For an HTTPS reverse proxy, explicitly configure `AD5X_PUBLIC_ORIGIN` to the trusted public application origin. The API ignores forwarded headers, accepts only its request origin and that configured origin for browser mutations, and uses secure cookies for configured HTTPS access. Do not weaken certificate validation. This remote path still needs an actual phone test.

## Early beta downloads

See [beta testing instructions](BETA_TESTING.md). GitHub prereleases do not update Umbrel automatically, and an arbitrary GitHub branch URL is not a supported community-store URL. The native package is available in Carter Cloud. The standalone Compose bundle remains an alternative for testing outside the Umbrel app manager. Its separate `ad5x-link-beta` project retains its own data/blobs volumes. The first setup creates private credentials with exclusive creation; an existing environment file is preserved.
