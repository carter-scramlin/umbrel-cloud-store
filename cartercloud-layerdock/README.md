# Layerdock for FlashForge AD5X

Layerdock 0.4.0 is a preview for stock firmware. It includes a local Orca-based slicer and stores its own settings, models, jobs and timelapses. You can install it alongside Carter Cloud PancakeSlicer, AD5X Link and Forge Bridge. Only one app should control a given printer at a time.

![Layerdock monitor with the sample Helix planter and four IFS slots](monitor.png)

## Update an existing installation

Wait until printing, slicing and timelapse encoding have finished. Back up important data before updating. In Umbrel open **App Store → Updates**, find **Layerdock** and choose **Update**. You can also open its page in **Carter Cloud**. If the old version is still listed, allow time for Umbrel to sync the community store and reopen the App Store.

Keep the existing installation. Uninstalling can remove your data. The update keeps the same app ID, port, data locations and app password. Allow several minutes with internet access for startup. Reopen Layerdock and sign in again if prompted. Verify the update by looking for **Settings → Download APK · 0.4.0**. If you previously applied the private runtime update, your changed password still works.

## First run

1. In **App Store → Carter Cloud**, choose **Layerdock → Install**. Allow several minutes for the first startup. It needs access to Docker Hub and PyPI. No terminal or local image build is required.
2. Open Layerdock from Umbrel and enter the **default password** from the app's credentials in Umbrel. The web port is 8400. Use a trusted network.
3. Try **Slice this model** on the sample planter. Sample jobs are for testing and cannot be sent to your printer.
4. Enable LAN mode on your AD5X. Choose **Connect printer**, then enter the printer's private IPv4 address, serial number and LAN access code. Layerdock reads the IFS through the printer. Check temperatures, materials and all four slots against the printer display.
5. In **Filament**, assign your spools and enter the remaining grams. In **Prepare**, assign a slot to each separate part. Use the stock 0.4 mm nozzle and one compatible material across colors. Review the sliced file before printing. Painted faces and overlapping parts are unsupported.

For monitoring, add a LAN JPEG or MJPEG camera in **Settings**. Confirmed completed prints can produce MP4 timelapses. **Library → Discover models** searches 2,293 distinct STL files from Gridfinity, NASA, BCN3D and Voron. Preview or save a file directly. Check its source license and units. Model import also works with accessible direct public links. For protected or dynamic downloads, get the file from the original site and upload it in **Library**.

## Prepare a print on Android

Open **Slice** and choose a model. Layerdock centers it on the plate. Tap a loaded color and a quality preset, then **Slice plate**. Find X and Y under **Edit part** and detailed controls under **Advanced settings**. The phone saves your draft. **Clear** keeps the models in your library. The preview shows part footprints only. Verify purge tower clearance and toolpaths before starting a print.

## Android and sign-in

1. In the updated dashboard choose **Settings → Download APK** on your phone. Android 8 or newer is required. Install 0.4.0 over your signed 0.3.x app to keep your existing pairing. If the development APK is installed, remove that phone app first because the release certificate changed. This removes its local pairing.
2. On another screen open **Settings → Pair phone**. Enter a trusted private HTTPS address or your Umbrel Tailscale IPv4 address such as `http://100.80.10.20:8400`. For HTTP, connect the phone to the same tailnet first. Verify the host and restrict access to your devices.
3. In the Android app tap **Scan pairing QR** and confirm the address. Codes work once for two minutes. Keep them private.
4. **Settings → Change password** replaces the initial password. This signs out all devices and revokes phone keys, guest links and push registration. Pair the phone again after changing it.

The [signed APK](hooks/runtime/Layerdock.apk) has SHA-256 `6071983e30ff63bf7c8b63c0540cd962b1b4e99870904b6f8a2226017cbaffd9`.

## Safety

This build has not been qualified on a physical AD5X. Keep printer firmware protections enabled, supervise prints and verify G-code against a known good profile. A network pause can fail or leave heaters on. The optional local vision classifier is experimental and cannot reliably detect collisions or thermal faults.

Printer controls start disabled in **Settings**. Umbrel app settings also gate dispatch and automation separately. Leave both at 0 until you have validated the printer and profiles. Setting **ENABLE_DISPATCH** to 1 allows supervised upload and start with controls enabled. Setting **ENABLE_AUTOMATION** to 1 allows individual automatic actions to be enabled in Layerdock. Check the printer directly after any connection loss or cooldown.

## Privacy and access

- The stock HTTP interface uses port 8898 and transmits credentials over the local network. Keep the printer isolated from the internet. See [Parallel-7's AD5X reference](https://gitlab.com/parallel-7/flashforge-api-docs/-/wikis/AD5X).
- Keep Umbrel login enabled. The Android API accepts paired credentials without an Umbrel browser session. Phone credentials grant printer access. Keep them private. No remote tunnel is enabled automatically.
- Read-only progress links expire and still require access through the Umbrel gateway. Never share your Umbrel credentials or expose ports on your router.
- Stop the app before backing up its data. Protect the backup because the studio database, keys, media and models live together under `data/studio`. The bundled slicer has separate scratch storage in `data/slicer`.

## Host requirements

Use a 64-bit ARM or x86-64 Umbrel host with SSD storage and at least 10 GB free to start. The default limits target a 4 GB host with 720 MiB for the server, 1200 MiB for the slicer, one slice at a time and one inference thread. Large plates can run out of memory. On a Pi 400 use simple geometry and leave vision off until camera performance is stable. The 16 GB Acer is preferable for complex plates. No GPU is required.

The server runs the read-only code under `hooks/runtime` with a pinned Python base. It verifies wheel hashes and caches the dependencies by architecture and lockfile digest for offline restarts. A dependency update requires internet access again. The included [PancakeSlicer](https://github.com/ZimengXiong/PancakeSlicer) runs on a private Docker network with printer discovery disabled. See [third-party notices](hooks/runtime/NOTICE) for model and library attribution.
