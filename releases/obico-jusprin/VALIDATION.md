# Validation of Obico local slicing 0.1.0-beta.3

This is a development prerelease for Linux amd64. The printer was simulated on loopback. No commands, files or prints were sent to physical hardware. No existing Umbrel installation was touched.

| Area | Evidence | Limits |
| --- | --- | --- |
| Obico compatibility | 254 Django app and API tests passed against a temporary SQLite database and Redis. Includes user isolation, CSRF enforcement, authentication and cancellation routes. | No regression run against live agents or mobile clients. |
| Engine | Eight tests passed with the SHA-verified JusPrin v2.1.4 AppImage, including in the worker build under UID 10001. A single-color box produced nonzero extrusion. The multi-tool 3MF round trip preserved tool IDs, colors and exact directional flushing volumes of 280 and 310 mm³, with a nonzero prime tower. All 12 quality and material combinations sliced on the textured PEI profile. ABS and ASA sliced together, the engine rejected the tested PLA and PETG pairing, and separated parts supported sequential printing. Additional host tests produced three- and four-color slices with 40 and 60 changes. The STEP box measured 15 × 12 × 4 mm. | Synthetic models only. No guarantees for arbitrary CAD assemblies or third-party 3MF extensions. |
| Worker recovery | A simulated interrupted running job finished when resumed. A pre-cancelled job did not slice. Invalid archives, out-of-bounds geometry and unsupported machine commands were rejected. | No long-duration stress or thermal tests. |
| Browser | Production Vue assets, local Daphne, Chromium and a real slicer. An STL showed 50 layers and 0.71 g. A JusPrin two-color project produced 50 layers, 50 tool changes and a total estimate of 4.15 g including 1.47 g and 1.31 g of tower material. | Desktop and 390-pixel touch viewport. No Android device or native APK test. |
| Stock LAN adapter | Four Node tests passed including in a read-only offline container. They covered dynamic slot IDs, empty and incompatible materials, manual override, stale review rejection, a captured upload-only multipart request with decoded mappings, disabled actions, token checks, simulated errors, offline handling, telemetry and split JPEGs. | No actual serial discovery, LAN code, file acceptance, leveling, control or print. |
| End to end with simulated AD5X | A mock reported four slots, including empty and PETG slots. The browser review paired T0 and T1 to 3 and 1, then a manual override swapped the assignment. Both browser layouts showed color substitution warnings and no start or upload control. Obico cached temperatures and accepted a synthetic JPEG after reconnect. | The simulator was pre-paired and its camera was routed to a free loopback port. Physical IFS selection and real camera/AI operation remain unverified. |
| Packaging | A clean upstream checkout plus the generated patch matched the server Git tree. Bundle import produced the same tree. Offline backup of a temporary Obico database passed extraction, signing key comparison and SQLite integrity checks. | No live update, restore or Tailscale test. |

The [CI runs](https://github.com/carter-scramlin/umbrel-cloud-store/actions?query=branch%3Afeature%2Fobico-jusprin) separately show which image revisions passed the fresh Compose and restart checks. These runs use an isolated data directory and a placeholder for the Umbrel proxy. They do not establish installation inside umbrelOS.

## Hardware acceptance remains open

1. Use a separate Umbrel test environment and both action flags off. Check first login, site domain, the official app and the local and VPN connections. Verify the offline backup before any production update.
2. Check the actual model, firmware, nozzle, serial and loaded, active and empty slots. Compare physical filament names, colors and slot numbers to the printer screen. Observe reconnect after the printer is offline. Confirm snapshots and existing monitoring on a known-safe job separately.
3. Review single- and multicolor files and confirm assignments without transferring them. Confirm empty or changed slots prevent a stale transfer. Obtain explicit authorization before any physical test. A successful supervised multicolor print and independent color comparison are required for IFS acceptance.

The native Android fork, sharing intents, closed-app push notifications for slices, automatic spool backup, dedicated runout behavior, brush painting and direct catalog search/import are unavailable. External model links open the source sites.

## Additional end-to-end transfer check

A second loopback-only test enabled the upload-only option on the simulator. In the 390-pixel Chromium viewport, Upload only stayed disabled until the color substitution warning was acknowledged. After manual remapping, the mock received 1,009,362 G-code bytes matching the entire output file and its SHA-256. Decoded mappings assigned T0 to slot 1 and T1 to slot 3. The request specified two tools, useMatlStation true, printNow false and levelingBeforePrint false. No physical LAN endpoint was used.

The first [Compose and publication run](https://github.com/carter-scramlin/umbrel-cloud-store/actions/runs/51869104059) passed. The [beta 3 workflow](https://github.com/carter-scramlin/umbrel-cloud-store/actions/runs/51870177641) records validation for the color confirmation and textured PEI update.
