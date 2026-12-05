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

## Published image gate

The parent verified successful run
[47559617768](https://github.com/carter-scramlin/ad5x-link/actions/runs/47559617768)
at source commit `40c5a9afdd36b63c99bf416feda754f9d4a5a595`. It built and
exercised the actual image before publication, including an authenticated STL
import and exact metadata/original-byte/hash readback after restart and after
container recreation against the same owned volume. Missing and wrong tokens
were rejected at each stage; no printer or slicer was contacted by this gate.

Compose is now pinned to the commit-specific tag and independently read-back
manifest digest `sha256:e262ea43ee57bcc5dd1846346c40949ffd7e02d42243329364e0e83ff6faef98`.
Anonymous registry manifest/config reads verified that digest, source/revision
labels, nonroot user and `linux/amd64` configuration. The manifest is enabled
for the approved fresh preview installation. ARM support is not established.
The old beta image/package access settings were not changed.

Local full source tests: 530 passed, 2 opt-in skipped, 36 subtests. Web tests:
160 passed, production build and four responsive widths passed. Production-only
npm audit returned zero findings; developer dependencies retain one moderate
and two critical affected package records requiring a controlled Vitest upgrade.
No Node dependencies or test workers are copied into the final runtime stage.

## Native qualification

The initial native installation passed protected proxy/app authentication and
real model discovery/import, with metadata/provenance and the generated password
stable across a preview-only restart. Independently installed Pancake 0.5.11
then required newly qualified provenance and typed JSON job submission. This
package update adds that exact compatibility while retaining pinned 0.5.8.
Both real software-engine integration tests passed; the updated native browser
workflow still must be exercised after deployment. The image tag retains its
original development-build prefix; the complete commit SHA and digest identify
the exact runtime, independently of this package's version 0.1.0-dev.3.

Image execution is not native Umbrel installation. Verify Umbrel readiness,
proxy/token login, displayed settings, persistent model data and existing-engine
connectivity after installation. Read-only live monitoring is optional and must
use an operator-verified origin; it is not necessary for software slicing.
Physical printer gates stay disabled regardless of installation or slicing
success. No original app restart, data migration or printer operation is needed.
