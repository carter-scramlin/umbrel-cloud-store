# Forge Bridge

Install **Forge Bridge** from Carter Cloud on umbrelOS 2.0 or newer. The first launch downloads locked Node packages with install scripts disabled. There is no terminal setup.

## Pair your phone

1. In Carter Cloud PancakeSlicer, save one Flashforge LAN connection for your AD5X using its private IPv4 address, serial number and LAN access code. If you already have one, leave it in place.
2. Install Forge Bridge. Open its Umbrel tile to check that it found the saved credentials. Copy the **Forge Bridge app password** from Umbrel's credentials panel. Keep it private.
3. In Forge for Android **0.2.0 or newer**, open Settings. At home use the address shown on the tile, typically `https://umbrel.local:8396`. For access anywhere, sign in to Tailscale on both devices. Use Umbrel's Tailscale IPv4 or full MagicDNS name in the same format, such as `https://umbrel.example.ts.net:8396`.
4. Paste the app password and tap **Verify and connect**. Check the printer and loaded slots. The Android app checks the bridge identity before sending credentials. A normal browser will not trust the phone endpoint. Open the Umbrel tile for help.

The bridge reads PancakeSlicer's printer connection directory through a read-only mount. It needs access to the saved pairing file. Restart Forge Bridge after changing the printer connection. The built-in app gateway serves only the setup page on port 8395. The separate HTTPS API uses port 8396 and accepts private LAN and Tailscale IPv4 clients. Keep it private. Do not forward either port. No changes to Tailscale Serve, router settings or firmware are required.

## Physical controls

Monitoring, camera snapshots and slicing are available by default. Slicing creates a PancakeSlicer job. Printer writes are locked. After confirming the printer, materials and machine profile, set **ENABLE_PRINTER_ACTIONS** to **yes** in the Umbrel settings for this app to allow real starts and job controls. All paired phones share this permission. Set it back to **no** to disable physical actions. Never distribute the app password.

Review single-plate STL or 3MF jobs before sending. The bridge verifies the G-code digest and rechecks the tool mapping against the loaded spools. Profiles that pause for manual filament changes cannot start automatic multi-material prints. No ZMod or AD5X Link installation is needed.

## Maintenance

The app uses Umbrel's shared Docker network and the Carter Cloud PancakeSlicer alias on port 6868. Only the printer subdirectory is mounted from the dependency. App data contains an npm cache. Removing Forge Bridge does not remove the printer connection or slicer library.

Each start creates an ephemeral TLS key with a certificate bound to Umbrel's app password using HMAC-SHA256 over the public key. A separate HMAC authenticates API calls. The app password is never sent to the API. The Android client must support this pairing protocol. The bridge uses [@ghosttypes/ff-api](https://gitlab.com/GhostTypes/ff-5mp-api-ts) for the stock FlashForge LAN protocol.

Run `cd app && npm ci --ignore-scripts && npm test` to exercise the fixtures. Tests use loopback endpoints and do not contact hardware.
