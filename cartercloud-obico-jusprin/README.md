# Obico + JusPrin for Carter Cloud

Install **Obico + JusPrin** from Carter Cloud on a 64-bit Intel or AMD
Umbrel. Open http://umbrel.local:8399 or the same port on the Umbrel LAN
or Tailscale address. Keep this port private. The app uses Obico sign-in
directly to support its clients. Check for any Umbrel authentication override
if you see a second login prompt.

This is a separate app from [Obico](../cartercloud-obico/README.md) on port
8398. Both can be installed. Each has its own database, signing key, Redis,
CPU AI service and login cookies. They do not share printer links or history.
They also use separate app passwords. Avoid linking the same physical printer
to two active controllers.

## First use

1. Sign in with `root@example.com` and the password shown for **Obico +
   JusPrin**. Change the Obico account password under **Django admin → Users**.
   Preserve the original Umbrel app password for recovery of encrypted pairing
   data.
2. Choose **Slice** or **G-Codes → Slice a model**. Import an STL, STEP or
   editable 3MF file. This beta targets the AD5X with a 0.4 mm nozzle and a
   textured PEI plate. Review print settings, colors and flushing volumes
   before slicing. The default purge is 280 mm³ per change.
3. Inspect the layers, estimates and materials. Use **Save 3MF** for a local
   project copy. The slicer runs on CPU without network access and processes
   one job at a time by default.
4. For read-only AD5X testing, open **LAN connection** as the administrator.
   Discovery may be limited by Docker networking. Enter the printer's LAN
   address and code manually if needed. Compare all reported slots with the
   actual IFS. Review each color substitution before trusting the mapping.

Physical uploads, starts and controls are disabled by default. Stock LAN
behavior and physical multicolor prints still need hardware validation.
The mobile layout was tested in a browser. No native APK is included.

## Updates and troubleshooting

Back up the entire stopped app's data directory before updating. Include
hidden files, the SQLite database, media, saved slices and encrypted AD5X
configuration. Restore only to this edition. Never copy a running database
or mount the standard Obico data directory into this app.

Startup prepares static assets and applies migrations. If the dashboard
is unavailable, check http://umbrel.local:8399/accounts/login/ and the server and Redis
logs in Umbrel. Check the ML service separately before relying on failure
detection. If slicing stalls, check free disk space and the slicing worker.
Check the flashforge service and network reachability for LAN pairing issues.
Do not share credentials or tokens in logs.

[Source, checksums and validation results](https://github.com/carter-scramlin/umbrel-cloud-store/releases/tag/obico-jusprin-v0.1.0-beta.3)
are available in the beta release. Use the current Carter Cloud listing for
installation. The earlier release package used the standard Obico app ID.
