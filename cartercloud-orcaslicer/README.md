# OrcaSlicer

- App ID: `cartercloud-orcaslicer`
- Image: `lscr.io/linuxserver/orcaslicer:2.5.4-ls58`
- Upstream: [linuxserver/docker-orcaslicer](https://github.com/linuxserver/docker-orcaslicer)

This package runs the upstream LinuxServer.io web-accessible OrcaSlicer desktop. It stores configuration and user files under Umbrel app data at `data`. The upstream image supports amd64 and arm64.

The image exposes its web desktop on ports 3001 (HTTP) and 3002 (HTTPS). Umbrel's app proxy uses HTTP on port 3001. This is a desktop application delivered in a browser, not a headless slicing service.

Keep the app behind Umbrel's login and access it only through trusted local network paths. Printer discovery and direct LAN printer access are subject to the upstream container's network configuration.
