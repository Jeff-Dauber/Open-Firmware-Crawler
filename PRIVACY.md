# Open Firmware Crawler (OFC) — Privacy & Diagnostic Policy

> **Status (`10.8.5 OFC v2 RC1` / `12F45-OFC2-RC1`):** RC1 runs offline/LAN-only by default. External backend endpoints (Bug Report, ROM Upload, and `OFC-Store`) remain stubbed/parked in `config/community_endpoints.json` for RC2; optional community support lives separately on [Patreon](https://www.patreon.com/c/OpenFirmwareCrawler). Use of all OFC tools is governed by [EULA.md](EULA.md) (zero guarantees; use at your own risk).

## Local LAN Operation
- `OFC-Companion`, `OFC-Link`, and `Mission Control` communicate only over local RFC1918 LAN addresses (`:4242`, `:4243`, `:4249`, `:4250`, `:8443`). RC1 sends no background telemetry to external servers.

## Bug Reports & PII Scrubbing (Best-Effort Only)
- Diagnostic and bug-report bundles are **opt-in** and saved locally first so you can inspect them before sharing.
- **Best-effort scrubbing (zero guarantees):** Automated redaction attempts to strip common sensitive values (Wi-Fi secrets, SSH private keys, usernames, and serial numbers), **but OFC makes zero guarantee that all PII or machine identifiers will be caught**. Review generated files at your own risk before sharing or uploading.

## Full ROM Dump Uploads (RC2 Opt-In)
- Raw BootROM, NVRAM, and Device Tree dumps naturally contain hardware identifiers (board serial, Ethernet MAC, VPD bytes).
- ROM dump tools never upload automatically and require explicit opt-in acknowledgment under [EULA.md](EULA.md).

## Patreon & Funding Separation Firewall
- Voluntary community support ([Patreon](https://www.patreon.com/c/OpenFirmwareCrawler)) is strictly separated from OFC software distribution: zero telemetry, zero license checks, zero paywalled or gated builds, zero DMG/ROM links on Patreon, and zero Patreon URLs inside modified Apple binaries.

## Third-Party Software & Assets
- The public [Open-Firmware-Crawler on GitHub](https://github.com/Jeff-Dauber/Open-Firmware-Crawler) source repository does not redistribute Apple BootROM images, Mac OS X install media, proprietary Apple kexts, or commercial game assets.
- Designated copyright / DMCA contact: **`DMCA@epicyclelabs.com`**.
