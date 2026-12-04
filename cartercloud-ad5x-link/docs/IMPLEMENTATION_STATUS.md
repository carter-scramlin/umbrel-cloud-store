# Implementation evidence — 0.1.0-beta.1

This is a runnable early beta, not a completed product. The supplied product brief remains the full acceptance contract. The user chose community-store packaging instead of providing SSH access for a direct Umbrel deployment.

| Milestone | Working evidence | Remaining acceptance |
|---|---|---|
| M0 | Development branch; complete supplied brief; bounded discovery; React UI, FastAPI and SQLite; deterministic mock adapter | Complete |
| M1 | Real read-only printer status, nozzle, four explicit slots and camera JPEG; owner login, approved expiring scoped pairing; responsive browser checks at 360/390/430 and desktop | Umbrel installation/restart and actual remote phone tests pending; local containers used for deployment QA |
| M2 | Content classification; original hash storage; separate sliced-archive extraction and plate selection; immutable resolved profile snapshots/export; real pinned Orca engine single- and sparse-two-tool slices; XY G-code layer/tool preview; object tool assignment; scale, rotate, copies and arrangement; persistent jobs/library; upload-only adapter and stale mapping checks | Real API→worker slices passed for STL and a two-object 3MF retaining T0/T2 assignments. A selected-settings/layer-count comparison with installed desktop Orca passed for a generated standard-profile cube. User-tuned profile qualification, free XY placement, thumbnails and physical upload-only round trip remain pending. Imported custom user profiles are not yet qualified for server output |
| M3 | Explicit state machine; durable idempotency; mapping confirmation expiry; printer identity/revision checks; upload-before-start and rechecks; ambiguous start reconciliation; typed pause/resume/cancel | Simulated and mocked contract tests only. All live actuation disabled by default. Load/unload, advanced controls and supervised physical tests pending |
| M4 | Installable Python script plugin source-qualified against Orca 2.5.3; scoped companion uploader; shared project/job links; plugin shim tests | GUI installation/runtime untested. Plugin sends a current project copy; exact desktop-sliced artifacts use the companion. Material sync and in-Orca mapping UI pending |
| M5 | Versioned local API/worker images; Umbrel manifest/Compose; private worker network; image CI; install/backup/rollback instructions | Final API and worker images are publicly pullable and pinned by OCI digest in the store Compose. GitHub checks, both image builds and pulled-image integration/restart tests passed for source fdb6048fbaeb65ed7a16bbb0a67c168b309ccbab. Upgrade/rollback on Umbrel and secure remote Android PWA acceptance remain pending. No APK/share-intent/background notification implementation |

## Automated verification

20 tests currently cover explicit lane namespaces and sparse tools; archive traversal/binary/XXE errors; source/assignment preservation; foreign printer/nozzle/temperature rejection; stale mapping, missing/unknown material and sensors; duplicate/concurrent starts; upload loss/state change; ambiguous start outcomes; token scopes/revocation, approved one-time pairing and origin checks; restart state recovery; plugin registration and companion upload-only behavior; omitted-leading-zero extrusion and startup purge preview handling. This count is updated when the release checks finish.

Real hardware evidence is read-only API observation only: Moonraker state, slot reports, configured nozzle, and camera JPEG retrieval. Spool presence/colors have not been visually compared at the machine. No print, upload, macro, heater/motion command, firmware update, display-mode change or Klipper restart was sent.

The pinned Trident 0.9.0 engine produced a ~150 KB single-color G-code artifact and a ~1.1 MB sparse T0/T2 artifact from generated 10 mm cubes in a read-only, nonroot, network-disabled 2 CPU / 2 GB container. This qualifies engine execution, not print quality or compatibility with the user's proven custom tuning. Profile snapshots preserve custom G-code as data and reject executable post-processing. Engine logs/progress are bounded; numeric progress is not invented. Container API→worker slicing, preview (50 layers), simulated start/deduplication/pause/resume/cancel, and restart persistence also passed. Startup returned the simulator to idle without emitting a start or resume. Real printer actuation remains untested.

## Next steps

Validate an Umbrel installation from the reviewed development package without changing the production store until approved. Then qualify exported user profiles with representative single/multicolor projects and compare desktop semantics. Schedule supervised hardware categories separately before enabling live upload or physical controls. Remote PWA/Android-native features remain explicitly pending.

Desktop transport through Umbrel app-proxy authentication has not been verified. Scoped tokens protect the application API, but a proxy login can additionally block a companion request. Exported-file import through the authenticated browser is the available fallback; no proxy whitelist or authentication override was guessed.

## Delivery checkpoint

Draft PR: https://github.com/carter-scramlin/umbrel-cloud-store/pull/1 . Source build: fdb6048fbaeb65ed7a16bbb0a67c168b309ccbab . Successful published-image CI: https://github.com/carter-scramlin/umbrel-cloud-store/actions/runs/47424138625 . API digest: sha256:16431e932b3eb780f5bf69126317c210029ceaeafc97fdc16d32147ddf227136 . Worker digest: sha256:3f8e76ab4b5ebc7f96c7b15561c58d8cbb8674a21f9dd71a3816028d461ee26d . At that pre-publication checkpoint, production main remained unchanged.

## Beta 1 packaging

The owner requested a GitHub beta release. Both 0.1.0-beta.1 images were built from `6ee7611716c0586df0be25cd98fed27828e27c4a` and verified publicly pullable. The release workflow qualifies the digest-pinned standalone Compose deployment with 20 contract tests, the web build, a real 50-layer slice, simulated controls and restart persistence before publishing any assets. It records the release commit, source commit and exact images in `release-manifest.json`, and distributes checksums plus a simulator-only G-code fixture. This limited beta qualification does not complete the pending hardware, Umbrel or Android acceptance work above. That beta-release checkpoint kept the production store PR unmerged.

## Carter Cloud publication

The owner subsequently requested adding the Umbrel package to Carter Cloud. The store now lists 0.1.0-beta.1+umbrel.1 using the same digest-pinned images that passed the beta release checks. This authorizes store publication and does not qualify installation or printer actuation. Native Umbrel lifecycle tests remain pending; no app installation, printer upload, control command or configuration change is performed as part of publishing the listing.

The store publication adds a lifecycle regression check for Umbrel exports: the worker secret uses the platform seed derivation directly because `exports.sh` is sourced before `APP_PASSWORD` is assigned. The suite now has 21 tests; the published beta image qualification above retains its historical 20-test count. Container runtime code/images are unchanged.

The `+umbrel.1` build suffix distinguishes this corrected native packaging from the original GitHub beta archive. The API and UI continue to report 0.1.0-beta.1 because their tested runtime images are unchanged. Install the Carter Cloud listing for the corrected Umbrel export hook.
