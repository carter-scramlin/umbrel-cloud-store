# Layerdock for FlashForge AD5X

Layerdock 0.6.0 is a preview for stock firmware. It requires [PancakeSlicer](../cartercloud-pancakeslicer) from Carter Cloud on the same Umbrel. Layerdock stores its own settings, models, jobs and timelapses. Only one app should control a given printer at a time.

![Layerdock Home with simulated printer data and four IFS slots](monitor.png)

## Start a print

On the web or Android, choose **Slice**, pick a file or recent model, tap a loaded color and choose **Draft**, **Standard** or **Fine**. Adjust supports or open **Advanced settings** if needed. Use **Slice plate**, then review the result in **Jobs**. **Send to printer** opens a separate confirmation with filament mapping and print options. Slicing alone never starts the printer.

**Home** shows temperatures, filament and your next action. **Models** has catalog search and saved files. Open **Filament** for spools and the gear for **Settings**.

## Update an existing installation

Wait until printing, slicing and timelapse encoding have finished. Back up important data. Install or start **Carter Cloud → PancakeSlicer** first. Install the Android update from the dashboard after updating Layerdock. In Umbrel open **App Store → Updates**, find **Layerdock** and choose **Update**. You can also open its page in **Carter Cloud**. If the old version is still listed, allow time for Umbrel to sync the community store and reopen the App Store.

Keep the existing installation. Uninstalling can remove your data. The update keeps the same app ID, port, data locations and app password. Allow several minutes with internet access for startup. Reopen Layerdock and sign in again if prompted. Verify that **Slice** shows **PancakeSlicer on Umbrel**. If you previously applied the private runtime update, your changed password still works.

## Slicing on Umbrel

Both the web and Android apps use the same PancakeSlicer installation. Its web interface remains on port 8389 behind Umbrel login. Layerdock uses the internal API on port 6868. Leave the default allowed host names in PancakeSlicer, including `umbrel.local`. You do not need to enter a LAN address or enable MCP.

Layerdock uploads model geometry and slicing settings, retrieves the G-code and checks the AD5X profile, material and tool colors. It does not send the printer password or issue print commands through PancakeSlicer. PancakeSlicer retains its own uploads and jobs. If you enabled API authentication there, set Layerdock’s optional `PANCAKE_TOKEN` to a PancakeSlicer API token with slice access. Keep the token private.

If slicing fails, check that PancakeSlicer is running. Check its jobs before retrying after an interruption. Layerdock can still monitor the printer while the slicer is unavailable.

## First run

1. In **App Store → Carter Cloud**, install **PancakeSlicer** first and then **Layerdock**. Allow several minutes for the first startup. It needs access to Docker Hub and PyPI. No terminal or local image build is required.
2. Open Layerdock from Umbrel and enter the **default password** from the app's credentials in Umbrel. The web port is 8400. Use a trusted network.
3. Try **Slice this model** on the sample planter. Sample jobs are for testing and cannot be sent to your printer.
4. Enable LAN mode on your AD5X. Choose **Connect AD5X**, then enter the printer's private IPv4 address, serial number and LAN access code. Layerdock reads the IFS through the printer. Check temperatures, materials and all four slots against the printer display.
5. In **Filament**, assign your spools and enter the remaining grams. In **Slice**, assign a slot to each separate part. Use the stock 0.4 mm nozzle and one compatible material across colors. Review the sliced file before printing. Painted faces and overlapping parts are unsupported.

For monitoring, add a LAN JPEG or MJPEG camera in **Settings**. Confirmed completed prints can produce MP4 timelapses. **Models → Discover models** searches 2,293 distinct STL files from Gridfinity, NASA, BCN3D and Voron. Preview or save a file directly. Check its source license and units. Model import also works with accessible direct public links. For protected or dynamic downloads, get the file from the original site and upload it in **Models**.

## Prepare a print on Android

Open **Slice** and choose a model. Layerdock centers it on the plate. Tap a loaded color and a quality preset, then **Slice plate**. Find X and Y under **Edit part** and detailed controls under **Advanced settings**. The phone saves your draft. **Clear** keeps the models in your library. The preview shows part footprints only. Verify purge tower clearance and toolpaths before starting a print.

## Android and sign-in

1. In the updated dashboard choose **Settings → Download APK** on your phone. Android 8 or newer is required. Install 0.6.0 over your previous signed app to keep your existing pairing. If the development APK is installed, remove that phone app first because the release certificate changed. This removes its local pairing.
2. On another screen open **Settings → Pair phone**. Enter a trusted private HTTPS address or your Umbrel Tailscale IPv4 address such as `http://100.80.10.20:8400`. For HTTP, connect the phone to the same tailnet first. Verify the host and restrict access to your devices.
3. In the Android app tap **Scan pairing QR** and confirm the address. Codes work once for two minutes. Keep them private.
4. **Settings → Change password** replaces the initial password. This signs out all devices and revokes phone keys, guest links and push registration. Pair the phone again after changing it.

The [signed APK](hooks/runtime/Layerdock.apk) has SHA-256 `5d07461a52412c0e67bdc16804789be9b87ae5ef57296ee1bda5d42883d376fb`.

## Send a print

1. Start Carter Cloud PancakeSlicer. Layerdock connects automatically on Umbrel and retries while the engine starts. Check **Slice → PancakeSlicer on Umbrel**. Use **Review & retry** on an old failed job to reload its parts and settings, then slice again. Hiding failed jobs in the web queue keeps them in History.
2. For a supervised print, enable **Settings → Enable supervised printer controls** and set **ENABLE_DISPATCH** to **1** in Layerdock’s Umbrel app settings. Keep dispatch off until you have checked the profile, toolpaths and safety precautions. Review the G-code outside Layerdock before starting.
3. Open a ready job and choose **Send to printer**. Pick one loaded IFS color per tool. Only compatible materials are selectable. For a single tool, you can turn off IFS if an external spool of the right material is fitted and the IFS is unloaded. Check leveling and printer timelapse options. Printer timelapse depends on firmware and is separate from Layerdock camera capture.
4. **Upload** saves the file on the AD5X. **Upload and Print** asks for confirmation, uploads, checks the stored tool table and rechecks printer state before requesting a start. If verification fails, check the printer and the stored file. Never retry a start until you have confirmed the machine state.

With supervised controls enabled, use **Load** on a populated slot or **Unload** on the active slot while the printer is idle. Preheat the nozzle for that material at the printer before unloading. Watch the station report for confirmation. After a print finishes or is canceled, remove the part and clear the bed before using **Clear printer screen**. This only dismisses the finished or canceled dialog. Printer faults require attention at the machine.

## Safety

This build has not been qualified on a physical AD5X. Keep printer firmware protections enabled, supervise prints and verify G-code against a known good profile. A network pause can fail or leave heaters on. The optional local vision classifier is experimental and cannot reliably detect collisions or thermal faults.

Printer controls start disabled in **Settings**. Umbrel app settings also gate dispatch and automation separately. Leave both at 0 until you have validated the printer and profiles. Setting **ENABLE_DISPATCH** to 1 allows supervised upload and start with controls enabled. Setting **ENABLE_AUTOMATION** to 1 allows individual automatic actions to be enabled in Layerdock. Check the printer directly after any connection loss or cooldown.

## Privacy and access

- The stock HTTP interface uses port 8898 and transmits credentials over the local network. Keep the printer isolated from the internet. See [Parallel-7's AD5X reference](https://gitlab.com/parallel-7/flashforge-api-docs/-/wikis/AD5X).
- Keep Umbrel login enabled. The Android API accepts paired credentials without an Umbrel browser session. Phone credentials grant printer access. Keep them private. No remote tunnel is enabled automatically.
- Read-only progress links expire and still require access through the Umbrel gateway. Never share your Umbrel credentials or expose ports on your router.
- Stop the app before backing up its data. Protect the backup because the studio database, keys, media and models live together under `data/studio`. Back up PancakeSlicer separately. The old Layerdock `data/slicer` scratch folder is left untouched and no longer used.

## Host requirements

Use a 64-bit ARM or x86-64 Umbrel host with SSD storage and at least 10 GB free to start. Layerdock defaults to 720 MiB for its server, one slice submission at a time and one inference thread. PancakeSlicer controls its own CPU, memory and job limits. On a 4 GB host, avoid running other slicing jobs at the same time. Large plates can run out of memory. On a Pi 400 use simple geometry and leave vision off until camera performance is stable. The 16 GB Acer is preferable for complex plates. No GPU is required.

The server runs the read-only code under `hooks/runtime` with a pinned Python base. It verifies wheel hashes and caches the dependencies by architecture and lockfile digest for offline restarts. A dependency update requires internet access again. See [third-party notices](hooks/runtime/NOTICE) for model and library attribution.
