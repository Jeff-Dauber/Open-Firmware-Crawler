# 78 — Live `BCM4318` Wi-Fi Internet Fix, Shasta `k2-sata` `ENXIO` Cure & Community `OFC-ML-PPC-10.8.5-OFC1.dmg` Verification

**Date:** 2026-12-21  
**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP`, `4,608 MB` `DDR2-533`, `BCM4318` AirPort Extreme `en2`, Shasta `k2-sata` SATA-III SSD `disk0`)  
**Community Image (Local Only, Git-Ignored):** `OFC-ML-PPC-10.8.5-OFC1.dmg`  
**Manifest:** `captures/ml_ppc_ofc1_build/community_dmg_manifest.json`  
**Verified Evidence:**
- `captures/ml_ppc_ofc1_build/live_10_8_5_wifi_internet_and_tls_verified.txt`
- `captures/ml_ppc_ofc1_build/live_10_8_5_ui_waitchain_and_ssl_capture.txt`
- `live_session/build_ofc_ml_10_8_5_community_dmg.py`
- `live_session/boot_quad_ml_10_8_5_ofc1.py`

---

## Project-Goal Significance & High-Impact Takeaways

1. **First Live Modern HTTPS Over `BCM4318` Wi-Fi on `Mac OS X 10.8.5-OFC1` (`PowerMac11,2`):**
   - Solved the **triple root cause** preventing internet access even after `IO80211Family.kext` (`216.1`) + `AppleAirPortBrcm4311.kext` associated with the Wi-Fi router:
     1. **Lab `en0` Default-Route Hijack:** `en0` (`Ethernet 1` direct cable to Windows host `192.168.10.100`) owned `default -> 192.168.10.100 UGSc`, demoting `en2` Wi-Fi (`192.168.1.1`). Fixed by configuring `Ethernet 1` subnet-only (`networksetup -setmanual "Ethernet 1" 192.168.10.200 255.255.255.0`, empty DNS, `route -n delete default 192.168.10.100`, ordering `"Wi-Fi"` first).
     2. **Empty Primary DNS (`resolver #1`):** Suppressed by gatewayless/DNS-less primary `en0`. Restored immediately to `resolver #1: nameserver[0] = 192.168.1.1 (en2) Reachable`.
     3. **Expired 2013 Root CAs & TLS 1.0:** Exported and installed `5` modern Root CAs (`ISRG Root X1`, `USERTrust RSA Certification Authority`, `DigiCert Global Root G2`, `DigiCert Global Root G3`, `GTS Root R1`) into `/Library/Keychains/System.keychain` and `/etc/ssl/cert.pem`.
   - **Live Verification (`en0` lab SSH `192.168.10.200` + `en2` Wi-Fi `192.168.1.199` simultaneously active):**
     - `default -> 192.168.1.1 UGSc en2`
     - `curl -I https://example.com` -> **`HTTP/1.1 200 OK`** (`cloudflare`)
     - `curl -I https://letsencrypt.org` -> **`HTTP/1.1 200 OK`** (`Netlify Edge`, `ISRG Root X1` path!)
     - *(Note: `curl -I` without `-v` does not print the negotiated TLS version or issuer CN directly — noted cleanly in `WP6-EVAL-006`.)*

2. **Root-Caused & Cured Shasta `k2-sata` SATA-III `ENXIO` Link Drops Under Multi-GB Disk I/O:**
   - During the first `10.5.8` `hdiutil convert -format UDZO -shadow` attempt (`task-7804`), `disk0` did **not** overheat or panic — instead, sustained multi-GB simultaneous read+write I/O dropped the SATA-III SSD's PHY link (`ENXIO: Device not configured`, leaving `/Volumes/burn` on `disk1` alive!).
   - Decompiling `k2-sata-root@c:open` (`0xFF9B7FE0` in `06_client_services_multiboot_tdm_sata_usb.fth`) proved that defining `: disable-sata-spreading ;` in Open Firmware RAM triggers `do-disable-sata-spreading` (`0xFF9B7E30`) across all 4 Shasta SATA ports with **zero NVRAM writes**.
   - Combined with a **`512 MB` RAM-disk shadow** (`ram://1048576`), **`pmset -a reduce 1`** (`1.25 GHz` gentle I/O on `10.5.8`), and **detached `nohup` polling**, the entire `5.58 GB` `UDZO` build + `asr imagescan` succeeded cleanly on the first full pass!

3. **Delivered Verified, Clean, Community-Shareable `OFC-ML-PPC-10.8.5-OFC1.dmg` (Local Only, Git-Ignored):**
   - **Filename:** `OFC-ML-PPC-10.8.5-OFC1.dmg` (base: `ML-PPC-alpha-r3c.dmg`, `5,559,524,227 B`)
   - **Size:** **`5,578,031,185` bytes (`5.19 GiB`)**
   - **Format:** `UDZO` (`zlib-level=1`, CRC32 checksummed, `asr imagescan` `$9418CABF`)
   - **DDM CRC32:** `$A6B190EF` | **APM CRC32:** `$B65D667F` | **Apple_HFS CRC32:** `$9418CABF`
   - **MD5:** `17e5459347af0f279976105fe547c13b`
   - **SHA-256:** `9dc1052fea5f8d70b58cec132f4bafcf9137755a7a436f3fd725572339a8c9e0`
   - **Included Fixes:** `mach_kernel` `sAutounloadEnabled=0` (`0x546BFC`) & `sUnloadEnabled=0` (`0x546CA8`), preserved untouched fat `14,314,052 B` `Startup/Extensions.mkext` (`IO80211Family` `216.1` + `AppleAirPortBrcm4311`), `AirPort.menu`, bundled `5` modern Root CAs + `/usr/local/ofc/install_modern_roots.sh`, adaptive `78.0 °C / 63.0 °C` `IOKit` thermal guard (`/etc/ofc_lock_125ghz` override), `4` quarantined first-boot CPU-storm LaunchDaemons + `/.metadata_never_index`, `reroute` `128 B` cache-line hardening, clean DHCP `ssh.plist` (**zero lab IPs, zero baked SSH keys, zero optical beacons**), and `bless` without `--setBoot`.

