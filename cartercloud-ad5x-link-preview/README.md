# AD5X Link Preview — unpublished development package

- App ID: `cartercloud-ad5x-link-preview`
- Display name: **AD5X Link Preview**
- Version: `0.1.0-dev.2`
- Proposed Umbrel port: **8394**, checked against all other store manifests
- Runtime source: [carter-scramlin/ad5x-link](https://github.com/carter-scramlin/ad5x-link)
- Image namespace: `ghcr.io/carter-scramlin/ad5x-link-preview`

This is a new, isolated app. The existing `cartercloud-ad5x-link` beta, its
port 8393, source, exports, workflows and data are not modified or migrated.
This directory contains packaging only: no bundled source, Dockerfile or worker.

**Not installable yet.** The manifest is disabled and Compose requires a verified
preview image reference. The parent is publishing the image; no actual digest
has been supplied to this package. Never substitute the original beta image.
Published preview tags include the full source commit SHA; the installable
reference must pin the independently read-back `sha256` digest as well.

## Configuration after qualification

Open from Umbrel, retaining Umbrel login protection. Copy the generated app
password from Umbrel's credentials dialog into the web administrator token
field. `deterministicPassword: true` exposes the stable, app-specific generated
credential; there is no application username. Keep this administrator bearer
private and use scoped pairing credentials for clients.

App Settings expose labeled mock/live mode and the operator-verified Moonraker
origin. Defaults are mock mode and an empty printer URL. Live mode requires an
explicit origin; no printer address is guessed. Physical printer upload, start,
control and filament actions remain disabled.

The server runs as `10001:10001` on internal port 8080. Its private data mounts at
`/data`; a networkless init helper owns only that directory root. Slicing uses
the existing `cartercloud-pancakeslicer` dependency at
`http://cartercloud-pancakeslicer_server_1:6868`, without a duplicate engine or
shared writable volumes. No host ports or Docker socket are exposed by services.

## Checks from the store root

```sh
python scripts/test-ad5x-link-preview-packaging.py -v
python cartercloud-ad5x-link-preview/tools/validate_package.py
git diff --exit-code origin/main -- cartercloud-ad5x-link .github
```

See [packaging details and release gates](docs/DEVELOPMENT_PACKAGING.md).
Static validation does not establish image publication or native Umbrel
installation, authentication, persistence or slicing qualification.
