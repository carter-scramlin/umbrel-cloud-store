# Trident Studio for Umbrel

Install **Trident Studio** from the Carter Cloud community app store on an
Intel/AMD (x86-64) Umbrel. Open it through Umbrel on port **8392**. Umbrel
protects access through its app proxy; the Trident container does not publish
a separate port. For access away from home, use your private VPN rather than
forwarding the app port. Trident's first-run setup also offers its own accounts.

## Z-Mod AD5X

Import your working Orca printer, filament, and process presets. Save the
printer with its LAN Moonraker address (usually `http://PRINTER_IP:7125`) and
add a Moonraker API key if your configuration requires one. Send the sliced
G-code without starting it. In Fluidd's Z-Mod AFC panel, open the file, map its
colors to your physical IFS slots, and start it. OctoApp can still monitor the
job. Test a small two-color job locally before relying on a new slicer profile.

## Updates and storage

The hourly **Trident Studio updates** workflow checks stable upstream
releases. It waits for the matching versioned Linux amd64 image, pins its
digest, and tests the package before committing the new app version to the
store. Once Umbrel refreshes the store, use its **Update** button. Updates
are not installed automatically. Back up the app's `data/` directory to retain
uploaded models, sliced jobs, printer settings, and Orca profiles.
