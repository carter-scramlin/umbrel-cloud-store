# Proposed upstream changes

Draft for maintainer review. No pull requests have been submitted.

## Obico Server · Optional local slicing worker and project API

Add private per-user slicing projects and jobs backed by the released JusPrin CLI. A shared local directory lets a CPU worker run without network access or database credentials. Slicing is opt-in via SLICE_ROOT. Existing installations keep the current navigation. The backend stores jobs outside public media and checks session ownership for both HTTP and WebSocket access.

Separate the printer-specific dispatch routes from the project endpoints before submission. Ask maintainers about the supported profile set, storage retention and acceptable resource limits for self-hosted deployments. Include the engine tests, ownership/CSRF tests, version pins and an isolated Compose example.

## Obico Server · Plate editor and toolpath review

Reuse the existing Vue page layout, session authentication, model library and G-Codes navigation. Provide a responsive plate with orbit controls, mesh transforms, tool assignment, job status, estimated material usage, layer review and project export.

Submit after agreeing on the job API. Keep the LAN dialog optional. Include the desktop and touch viewport screenshots with the simulated printer clearly identified. Confirm the official mobile WebView and add translation keys before asking for merge.

## Stock FlashForge support

Keep the LAN adapter isolated until verified on hardware. Record firmware, nozzle, serial discovery behavior, camera transport, slot semantics, file acceptance, command acknowledgements and device-side status transitions. Redact LAN access codes and printer tokens. Attach the loopback HTTP fixture and independent comparison of physical color changes to the reviewed mapping. Seek explicit approval for physical prints.

## JusPrin CLI · Prime tower behavior

Provide a two-object project with distinct logical tools, two colors and otherwise identical PLA preset names. Slice it, save the 3MF and reimport with the tower enabled. Compare the generated enable_prime_tower setting and per-filament tower weights with a run using distinct preset names. This integration uses distinct names and checks the generated settings. Confirm reproducibility on the current development branch before filing an upstream issue.
