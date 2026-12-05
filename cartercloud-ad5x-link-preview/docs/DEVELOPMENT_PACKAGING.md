# AD5X Link Preview packaging

## Isolation

New app `cartercloud-ad5x-link-preview`, display name **AD5X Link Preview**,
version `0.1.0-dev.2`, proposed port **8394**. A scan of all store manifests found
no collision before this port was selected. This does not establish device-wide
port availability. The existing AD5X beta remains on 8393, unchanged.

The preview directory contains only manifest, Compose, icon, README, a standalone
static validator and these notes. There is no source copy, worker, exports hook,
build workflow or Dockerfile. Parent owns runtime source and image publication
in the separate `carter-scramlin/ad5x-link` repository. The original beta's
validator, schemas, source, tests, exports and workflows are not reused here.
The copied SVG is served through its already published original commit URL.

The existing beta's tracked files were restored byte-for-byte to `origin/main`
after copying needed candidate materials. New tests check both preservation and
the preview's restricted file inventory. No shared writable app/engine volumes
are mounted; `${APP_DATA_DIR}/data` is private to the new app ID. Never copy the
beta database into this directory or treat the preview as an in-place upgrade.

## Credentials and settings

Umbrel derives `APP_PASSWORD` via HMAC-SHA256 using its private installation seed
and identifier `app-<id>-seed-APP_PASSWORD`. The new ID therefore gets a different
stable app-specific credential than the beta. Compose requires that generated
value and maps it to `AD5X_ADMIN_TOKEN`. `deterministicPassword: true` makes Umbrel
display it in app credentials. `defaultUsername` and `defaultPassword` are empty;
the UI accepts an administrator bearer token, not username/password. No token,
installation seed or private environment file is committed.

Application authentication is unchanged, and Umbrel proxy authentication stays
enabled. Do not disable either to compensate for a client connection issue.
The administrator token stays private; clients should use scoped paired tokens.
Persist the Umbrel seed in a secured device backup: restoring only preview data
onto a different installation does not preserve the derived administrator token.

The manifest `environment` settings use authoritative `name`, `services`,
`default`, `options` and `note` fields. Only `AD5X_MODE` and `AD5X_PRINTER_URL` are
exposed. Manifest defaults are UI placeholders; Compose supplies actual runtime
defaults. Mock is the default, visibly labeled by the upstream UI. Live mode
requires the operator's verified Moonraker origin and fails with an empty origin.
No historical printer address is preconfigured or contacted. Physical upload,
start, printer control and filament operations remain disabled.

Authoritative references inspected and used:

- [Umbrel AppManifestSchema and environment schema](https://github.com/getumbrel/umbrel/blob/master/packages/umbreld/source/modules/apps/schema.ts)
- [APP_PASSWORD generation and lifecycle](https://github.com/getumbrel/umbrel/blob/master/packages/umbreld/source/modules/apps/legacy-compat/app-script)
- [App credential derivation](https://github.com/getumbrel/umbrel/blob/master/packages/umbreld/source/modules/apps/app.ts)
- [Official packaging guide](https://github.com/getumbrel/umbrel-apps/blob/master/.agents/skills/umbrel-package-app/SKILL.md)
- [Current Nextcloud manifest](https://github.com/getumbrel/umbrel-apps/blob/master/nextcloud/umbrel-app.yml)
- [Current Nextcloud APP_PASSWORD mapping](https://github.com/getumbrel/umbrel-apps/blob/master/nextcloud/docker-compose.yml)

## Runtime contract

Server UI/API listens on internal port 8080 as `10001:10001`, with
`AD5X_DATA_DIR=/data`. A networkless BusyBox init helper changes only the private
data directory root to `10001:10001`, mode 0700, before the server starts. No
recursive ownership changes are used. Server root filesystem is read-only, all
capabilities are dropped, and no host port/socket or privileged mode is used.

Dependency: `cartercloud-pancakeslicer`. Engine origin:
`http://cartercloud-pancakeslicer_server_1:6868`. Cross-app routing uses Umbrel's
standard network; no invented external network or duplicate engine is added.
No existing slicer settings, data or services are modified. The dependency does
not establish API readiness or native interoperability with installed 0.5.8.

## Local validation

```sh
python scripts/test-ad5x-link-preview-packaging.py -v
python cartercloud-ad5x-link-preview/tools/validate_package.py
git diff --exit-code origin/main -- cartercloud-ad5x-link .github
git diff --check
```

Packaging contracts cover new ID/name/port, generated credentials, settings,
proxy defaults, dependency, nonroot persistence/ownership, release gate, SVG,
packaging-only inventory and preservation of the original beta/workflows.
Observed failing tests before conversion, then passing after conversion.

Actual authoritative Umbrel TypeScript AppManifestSchema is executed using Node
and Zod 3, normalizing YAML numeric `manifestVersion: 2.0` to `2.0.0` as Umbrel's
loader does. Raw/rendered Compose documents are checked against current
compose-spec JSON schema. Actual Docker Compose v5.8.1 `config` validation uses a
temporary proxy image fixture (normally injected by Umbrel), a deliberately
nonpullable `validation-only.invalid` preview image and a public dummy password.
Missing preview image and missing private password are each tested to fail
closed. These are syntax fixtures, not fabricated digests or deploy evidence.

Scratch validation tooling and isolated locked-requirement test venv live at
`/opt/data/profiles/ada/cache/scratch/ad5x-packaging-reference`. The packaging
sandbox has no Docker daemon. No image pull/run or native Umbrel lifecycle check
is claimed by this subtask. Parent-reported isolated runtime startup/auth/restart
success is separate evidence and does not establish native preview installation.

## Remaining release gates

1. Verify the actual published, anonymously pullable image, provenance, digest
   and architecture support for
   `ghcr.io/carter-scramlin/ad5x-link-preview:0.1.0-dev.2`.
2. Replace the entire required-image interpolation with that exact image plus
   its actual `@sha256:` digest. The current `AD5X_LINK_PREVIEW_IMAGE` required
   interpolation is an obvious local gate, not an App Setting or supported
   deployment override. Never use an invented digest or tag-only reference.
3. Keep `disabled: true` until the real image is verified. Publication and native
   installation still require explicit parent approval and lifecycle checks.
4. Verify native Umbrel proxy/token login, settings, data ownership/persistence,
   existing-engine isolation and read-only live monitoring. Hardware gates stay
   disabled regardless of packaging or software-slicing success.

No additional GitHub permission scope was requested, and no original image
package ownership changes were attempted. No commit, push, merge, installation,
existing app restart or printer operation was performed by this subtask.
