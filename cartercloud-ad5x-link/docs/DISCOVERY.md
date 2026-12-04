# Discovery — 2026-12-04

Repository: https://github.com/carter-scramlin/umbrel-cloud-store at 9a2ecb6b01b02042c8924eed79e60e151b48cd4c. Development branch: codex/ad5x-link-dev. No AGENTS.md in this repository. Existing applications carry their own source under their app directory; AD5X Link follows that convention in cartercloud-ad5x-link. The supplied brief is scope data adopted by the user's implementation request, not an independent grant to actuate hardware.

## Observed environment

- Umbrel MCP: Acer Aspire TC-895, Intel i3-10100 (8 threads), 16.65 GB RAM, ~3.97 GB available at discovery, ~74 GB storage available. umbrelOS 2.1.0-beta.2. amd64.
- Umbrel addresses discovered through MCP: [Umbrel LAN IP] and Tailscale [Umbrel private VPN IP]. SSH and web reachable; no SSH identity loaded. MCP exposes files and application lifecycle, but no shell/build endpoint.
- Trident Studio 0.9.0 installed, no imported profiles in its data directory. Image mugenoesis/trident:0.9.0@sha256:64c17bd5161ed425a6f3c07fb0beb83913131ca4d8efa8efc3f899a050dec764. Proxy auth enabled. Source tag v0.9.0 = 780c84bc23e861bdb9dc339e765dddf922f33e6b.
- PancakeSlicer 0.5.8 installed, image ghcr.io/zimengxiong/pancakeslicer:0.5.8@sha256:921e695bfe97bb680fa188c43d6271d30ec5ef4f46fcbcff8c97c46f51918e11. Source tag v0.5.8 = 6b565e20d5d3edd76d657907d56d4903fb0d9c0f. Its engine is a separate nonplanar_slice_tool rather than the conventional Orca CLI. No dedicated IFS transaction is assumed.
- OctoEverywhere 1.0.0 is stopped; left untouched. Tailscale v1.102.5 and NetBird 0.77.1 running. Arcane 2.17.1 running, Portainer stopped. Existing app ports are app-proxy gated. Unauthenticated requests to Arcane redirect to Umbrel login.
- Local Docker works. Orca Flatpak stable 2.5.3 and master 2.5.0-alpha installed. User profiles and orca_plugins directory present. Local Orca configuration unchanged.

## Real printer: read-only discovery

Address [printer LAN IP] was read from the existing Orca AD5X 0.4 profile, not guessed. Moonraker LAN requests succeed without credentials on the current trusted LAN. No authorization policy changed.

- ZMod 1.7.7-29, source ghzserg/z_ad5x commit 0d30a02129e74cd2de5324c295d0f7d089b9845f.
- Klipper 13.761-8, ghzserg/zmod_klipper commit 081b94e21905ed8e14dbeb6e9fa71cd2f27dcdf1.
- Moonraker fork 0.10.1-19, ghzserg/zmod_moonraker commit 7625fb557ef221117c44e338e0278b562360d82b. API 1.5.0. Advertises zmod.features=[print_start_tools]. Its start handler accepts filename, plateindex and tools; the installed source is inspected before enabling actuation.
- Printer ready, print_stats standby, heaters near room temperature, targets zero. Configured nozzle 0.400 mm; configured X maximum 225 mm (do not derive bed volume from travel limits alone).
- zmod_color reports slots with explicit ID 1..4 and hasFilament=true. Green #067749, gray #898989, light blue #75D9F3, white #FFFFFF, all PLA. These are printer-reported values, not visually checked against spools.
- lane_data contains lane1..lane4; their lane fields are strings 0..3. These namespaces are converted explicitly, not by array order.
- zmod_color.ifs=false, display=true; save_variables.afc=0 and display_off=0. AFC panel disabled, native display active. No SAVE_ZMOD_DATA, display switch, restart or macro executed. Sensor reliability in this mode remains unverified; do not claim loaded physical IFS solely from saved metadata.
- Camera video /webcam/?action=snapshot returns image/jpeg. Screen camera also configured; no assumption of a physical camera is needed because the video endpoint responded.

## Design decision

React/TypeScript PWA + FastAPI + SQLite. Separate restricted worker; one slice at a time. Prefer Trident's pinned headless Orca CLI for server slicing after smoke validation; Pancake evaluated but its different tool protocol adds complexity. Keep the integration adapter separate from either upstream UI. Local installed Orca can provide a real development slice, separately labeled from a container engine qualification. Retain original files and immutable profile snapshots. Live mode defaults read-only. All simulated actions are labeled. No automatic print or queue advancement.

## Access and remaining verification

The user selected community-store packaging instead of direct Umbrel development deployment; SSH has no loaded key and the file/lifecycle MCP has no build/exec tool. Continue local container development while resolving this. Tailscale address is reachable from this workstation, which does not prove remote Android access. Hardware upload-only and all actuating tests require separate recorded acceptance. Existing profiles, firmware, display, purge configuration and apps are preserved.

Primary references: https://wiki.zmod.link/AD5X/ ; https://wiki.zmod.link/Global/ ; https://github.com/ghzserg/zmod_moonraker/tree/7625fb557ef221117c44e338e0278b562360d82b ; https://github.com/OrcaSlicer/OrcaSlicer/wiki/plugin_development ; https://moonraker.readthedocs.io/en/latest/external_api/printer/ ; https://moonraker.readthedocs.io/en/latest/external_api/file_manager/ ; https://github.com/mugenoesis/Trident/tree/v0.9.0 ; https://github.com/ZimengXiong/PancakeSlicer/tree/v0.5.8 .
