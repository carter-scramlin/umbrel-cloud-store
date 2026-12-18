# FlashForge WebUI

- App ID: `cartercloud-flashforge-webui`
- Image: `ghcr.io/parallel-7/flashforge-webui:1.2.0`
- Upstream: [Parallel-7/FlashForgeWebUI](https://gitlab.com/parallel-7/FlashForgeWebUI)

This package runs the upstream FlashForge WebUI container with persistent settings and printer pairing data under Umbrel app data at `data`. The upstream Docker image is based on Debian Bookworm and runs as UID/GID 1000.

The WebUI listens on port 3000. Umbrel routes browser access through its app proxy. The upstream recommends host networking for UDP printer discovery and direct camera WebRTC; this package publishes port 3000 and uses Docker bridge networking, so add printers by IP if broadcast discovery is unavailable. Camera operation may be limited by the network topology.

FlashForge WebUI includes printer control, print upload, and optional SSH tools. Use Umbrel authentication and configure a strong private WebUI password during initial setup. Keep the service on a trusted network and verify printer pairing before enabling controls.

The upstream project moved to GitLab. GitHub image `ghcr.io/parallel-7/flashforge-webui` is frozen at v1.2.0; check upstream for current versions before updating the package.
