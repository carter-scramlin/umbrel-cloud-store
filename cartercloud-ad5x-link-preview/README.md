# AD5X Link Preview

- App ID: `cartercloud-ad5x-link-preview`
- Version: `0.1.0-dev.3`; Umbrel port **8394**
- Runtime source: [carter-scramlin/ad5x-link](https://github.com/carter-scramlin/ad5x-link)
- Source commit: `40c5a9afdd36b63c99bf416feda754f9d4a5a595`
- Image namespace: `ghcr.io/carter-scramlin/ad5x-link-preview`
- Pinned digest: `sha256:e262ea43ee57bcc5dd1846346c40949ffd7e02d42243329364e0e83ff6faef98`
- Platform verified: `linux/amd64` only; do not assume ARM support.

This is a new, isolated development-preview app. The existing `cartercloud-ad5x-link` beta, port 8393, source, workflows and data are not replaced or migrated. This directory contains packaging only, not a bundled worker or Dockerfile.

## Opening the app

Retain Umbrel login protection. Copy the generated app password from Umbrel's credentials dialog into the web administrator-token field. There is no application username. Keep this administrator bearer private and use scoped pairing credentials for clients.

App Settings expose labeled mock/live mode and the operator-verified Moonraker origin. Defaults are mock mode and an empty printer URL. Live mode requires an explicit verified origin. Physical upload, start, printer control and filament actions remain disabled.

Discover models from Printables and MakerWorld, select filament and slicing settings, and use the existing Pancake engine for software slicing. MakerWorld downloads requiring login use an external-browser handoff. No hardware compatibility or physical-print qualification is claimed.

The server runs as `10001:10001` on internal port 8080 with private persistent `/data`. A networkless init helper owns only that directory root. Slicing uses `cartercloud-pancakeslicer` at `http://cartercloud-pancakeslicer_server_1:6868`, without a duplicate engine or shared writable volume.

## Evidence and checks

[Actual image run 47559617768](https://github.com/carter-scramlin/ad5x-link/actions/runs/47559617768) built, exercised and published this image. It imported an identifiable harmless STL, verified metadata/original bytes/hash after restart and container recreation against the same volume, and rejected missing/invalid tokens at each stage. Registry manifest digest, amd64 configuration, source labels and anonymous metadata access were independently read back. Native Umbrel lifecycle verification is separate from these image checks.

```sh
python scripts/test-ad5x-link-preview-packaging.py -v
python cartercloud-ad5x-link-preview/tools/validate_package.py
git diff --exit-code origin/main -- cartercloud-ad5x-link .github
```

See [packaging details and remaining qualification](docs/DEVELOPMENT_PACKAGING.md).
