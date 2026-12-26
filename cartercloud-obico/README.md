# Obico for Umbrel with local JusPrin slicing

**Experimental amd64 package, 0.1.0-beta.3.** Test in a separate Umbrel instance. This branch keeps the existing app ID, port 8398, SQLite path, media, site configuration, signing key and background workers. Do not install this alongside another copy with the same ID. No hardware or live Umbrel installation is certified.

## Before installation

Use the feature/obico-jusprin branch of the existing Carter Cloud store. The main store does not include the beta. Confirm Umbrel can pull the exact obico-web, obico-jusprin and obico-flashforge tags in docker-compose.yml. If images are unavailable, follow the [build instructions](../scripts/obico-jusprin/README.md) on a separate test host. Wait for accessible images before installing through the store. The package also needs the upstream CPU ML image, Redis and BusyBox. The slicing worker has no network and defaults to one job at a time.

## First use

1. Install Obico from the test store. Wait for the ML engine and migrations to finish. Open http://umbrel.local:8398 or use your reachable LAN or Tailscale address.
2. Sign in with root@example.com and the Umbrel app password. Change the Obico account password in **Django admin → Users**. Keep the original deterministic Umbrel password available for the encrypted agent configuration. The app uses Obico authentication so printer agents and the official app can connect. Keep it private. Never expose this HTTP port to the public internet.
3. Use **Slice** or **G-Codes → Slice a model**. Import a small STL, inspect the plate, select a profile, slice, check layers and save the 3MF. Confirm results survive restart. Sign in to the same server from the official app. Use a browser if its WebView cannot open the page. Android app compatibility is pending.
4. With the stock AD5X in LAN mode, an administrator can open **LAN connection** and use Discover or enter 10.0.0.42 and the LAN code. Compare the reported printer, temperatures, slot numbers, loaded status, colors and materials with the physical display. Check the camera and Monitor printers page. No firmware changes are required by the adapter.
5. For a two-color dry run, select the correct plate, verify assignments, review the 280 mm³ default purge or imported volumes, inspect toolpaths and select **Check printer and mapping**. Compare the auto-match and a manual override with the actual IFS. Leave upload and physical actions disabled. The adapter requires one distinct loaded compatible slot per used tool. Neither physical color fidelity nor successful printing has been established.

For remote access use a trusted VPN. Use a hostname reachable from every client for site links, set in /admin/sites/site/ without a scheme. Do not forward printer ports. The LAN agent must be on a network that can reach the printer. Automatic discovery may fail across Docker bridges. Manual IP is available. Keep existing OctoPrint and Moonraker links intact.

## Backup, update and rollback

Stop Obico from Umbrel before every update. Back up the entire data directory, including hidden files, the Celery schedule, media, slices and encrypted AD5X pairing. Save the current app manifest and exact image digests separately. Keep the deterministic app password secure. Run as an account that can read all the files and query Docker. Replace both paths with actual directories.

```sh
bash scripts/obico-jusprin/backup.sh /path/to/cartercloud-obico/data /path/to/private-backups
```

The script checks for running app containers, creates a dated private archive, verifies its checksum and compares the extracted signing key and SQLite integrity. Keep a copy off the server. Restore into a separate empty directory and test the prior version there before upgrading. Apply all image updates together through the store. Check login, saved models, camera, history, agent connectivity and AI status before accepting the upgrade.

For rollback stop the app, retain a separate copy of the new data, verify SHA256SUMS with sha256sum --check and extract data.tar.gz into a fresh empty data directory as root preserving numeric ownership. Restore the previous app manifest, images and original app password. Start the previous version and verify the login and history. Never point older code at an upgraded database.

## Operations and limits

Check Docker health for server, redis, ml_api, slicing and flashforge. Inspect their logs and the tasks service if startup fails. Low disk space, insufficient RAM, unavailable images, incorrect volume ownership and a changed app password can block startup. Keep the same private storage layout. Use local storage with Unix sockets and flock. Persisted jobs accumulate on disk. Archive data before any offline cleanup.

SLICE_CONCURRENCY accepts 1–8 and should stay at 1 on small servers. ENABLE_UPLOAD_ONLY and ENABLE_PRINTER_ACTIONS default to false. The latter allows physical starts and Obico control commands, including automation. Leave both off pending separate hardware approval. The initial scope covers one administrator and one 0.4 mm AD5X with a textured PEI plate. Automatic spool backup, painting, dedicated runout interpretation, external catalog import, native Android sharing and an APK are unavailable. See docs/local-slicing.md in the reconstructed source for details.
