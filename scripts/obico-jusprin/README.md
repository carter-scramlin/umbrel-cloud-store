# Obico local slicing · 0.1.0-beta.3

These are experimental source and build assets. Check the [Umbrel notes](../../cartercloud-obico/README.md) before using them. Confirm all three images are available or build them locally. Do not deploy over existing data for the first test.

## Corresponding source

The generated obico.patch is the complete change against [Obico Server 2026.12.22](https://github.com/TheSpaghettiDetective/obico-server/tree/3c9c9d331dce33638d64bd024de84fb7119f0a1d), licensed under [AGPL-3.0](https://github.com/TheSpaghettiDetective/obico-server/blob/2026.12.22/LICENSE). It includes a separate MIT notice for the adapted Carter Cloud LAN code. [JusPrin 2.1.4 source, build instructions and license](https://github.com/TheSpaghettiDetective/JusPrin/tree/6b44b9dc4263dbde47d0411dfb1d5f9dfd59e454) correspond to the unmodified slicer executable. Its AppImage is verified by SHA-256 during build. No slicer binary is stored in this repository.

From the store root on Linux with Bash, Git and Docker BuildKit, use a new destination.

```sh
bash scripts/obico-jusprin/build.sh ../obico-source --source-only
cat ../obico-source/docs/local-slicing.md
```

To build the three matching amd64 images and run the offline tests, omit --source-only and choose a fresh output path. The script verifies the upstream commit and resulting Git tree. The Docker builds need internet access for dependencies. Slicing at runtime has no network. Base images, the CLI, and primary packages are pinned. Debian packages can change, so builds are not byte-identical.

```sh
bash scripts/obico-jusprin/build.sh ../obico-build
bash scripts/obico-jusprin/qualify.sh
```

Run the second command only on a disposable Docker test host with space for all images. It exercises the Compose services on a new isolated volume path with a stand-in proxy definition. It does not install Umbrel or reach a physical printer. It leaves the temporary host data in place for debugging. No hardware connection is configured. A successful CI run is required before publishing the three images. Verify public read access on each package separately.

The repository-wide MIT license covers the packaging scripts. The server patch remains under the upstream AGPL. Maintain the feature commits in the server source tree and regenerate the patch and server.tree together. Do not edit the generated patch by hand.
