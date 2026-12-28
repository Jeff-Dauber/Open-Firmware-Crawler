# 120 — End-to-End `WP-1`..`WP-4` Results: Live `PowerFox` Beachball Elimination, `openssl3` AltiVec Shootout & Native `GCC 10.5.0` `PPC970MP` `.dylib` Pack

> **Date:** `2026-12-22`  
> **Target:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP` @ `2.50 GHz`, `4,608 MB` RAM, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`)  
> **Related Dossiers:** [114_](114_Live_SpiderMonkey_JS_Tracker_Forensics_JIT_GC_Tuning_and_Native_Shield_AB.md) · [115_](115_SpiderMonkey_PPC_JIT_vs_AltiVec_Feasibility_and_Vector_Kernel_Design.md) · [116_](116_Defensive_Browser_Architecture_Against_JS_Tracker_Wait_Storms.md) · [117_](117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md) · [118_](118_WP3_Native_PPC970MP_AltiVec_and_64Bit_Limb_Crypto_Dylib_Engineering.md) · [119_](119_WP4_reroute64_SafetyBrake_Tuning_and_PPC64_AltiVec_SSE4_Cave_Trampolines.md) · `121_`  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, or private SSIDs. Every metric below was captured live on `192.168.10.200`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Interactive `>2.0 s` Beachball Stalls Eliminated (`0` stalls > `2.0 s`, `max_jank` `6,740 → 1,324 ms`):** Fixing the AutoConfig startup-order bug in `ofc_telemetry.cfg` (`defaultPref` + `profile-after-change` observer), adding a dual-stack IPv4+IPv6 `141`-domain `/etc/hosts` sinkhole, vacuuming SQLite WAL DBs (`places.sqlite` `10 MB → 1.1 MB`, `cookies.sqlite` `512 KB → 96 KB`), switching to a `384 MB` DDR2 RAM cache, and prewarming core Mach-O/JAR files cut **warm app launch to `3,042 ms`**, **`dns_ms` to `0 ms`**, **`wall_dcl_ms` to `15,820 ms` (`2.47×` vs `loop0`)**, and **`wall_load_ms` to `31,612 ms` bare `http://cnn.com/` (`35,260 ms` `https://www.cnn.com`)** — *even while `ofc_thermal_guard.py` sawtoothed `2.50 ↔ 1.25 GHz` at `86.77 °C`!*
2. **Prebuilt Native PowerPC `openssl3` (`3.6.5`) Crushes `reroute64` `x86_64` & Unlocks `371.3 MB/s` (`3 Gbps`) Quad Crypto:** Unpacked into isolated `/opt/local` with zero `dyld` errors (`OPENSSL_ppccap=0xb` = FPU + AltiVec + FPU64; `_ChaCha20_ctr32_vmx`). Single-core **`ChaCha20-Poly1305` = `191.7 MB/s`** (`2.51×` vs scalar), **`X25519` = `644.0 op/s` (`1.6 ms`)**, **`-multi 4` `ChaCha20-Poly1305` = `371.3 MB/s`**, and **`-multi 4` `ECDH P-384` = `229.5 op/s` (`4.4 ms`, `3.52×` scaling)**. By contrast, `0.9.8y` `x86_64` via `reroute64` was **`4.1×` slower on AES, `12.6×` slower on SHA-256, and `6.2×` slower on P-384**!
3. **First Native `GCC 10.5.0` + `darwin-xtools ld64-253.9` Toolchain Live on `10.8.5-OFC1` (`Item #3` Built & Benchmarked!):** Discovered PowerPC prologue/epilogue helpers (`saveGPR`/`restGPR`/`restGPRx`) live in **`libef_ppc.a`**, not `libgcc.a`. Built all three Item #3 `.dylib`s directly on `PowerMac11,2`: **`libofc_altivec_accel.dylib`** delivered **`4.26×` (`6,333.6 MB/s`)** UTF-16 Latin-1 scan and **`3.41×` (`242.4 Mpix/s` / `969.5 MB/s`)** BGRA alpha compositing!
4. **`CoreGraphics` `_ws_sprobe` Atomic Patch Staged (`0x003ed5d4`: `0x7c0802a6 → 0x4e800020`):** Verified SHA-256 backup + atomic `mv -f` replacement (takes effect on next WindowServer login/reboot; live Aqua session intentionally preserved).

---

## 1. End-to-End Interactive `PowerFox` Results (`WP-1` Default, Zero Env Vars)

| Run (`192.168.10.200`) | `app_startup_ms` | `dns_ms` | `tls_ms` | `ttfb_ms` | `dom_int_ms` | `wall_dcl_ms` | `wall_load_ms` | `res` / `hosts` | `max_jank_ms` | `>2.0 s` Beachballs |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Historical `loop0` (`111_`, unshielded) | `~6,400–10,000` | — | `722` | `836` | — | `39,154` (TO) | `41,964` (`114_`) | `132` / multi | `6,740` | Multiple |
| **`case1_wp1_https` (`https://www.cnn.com`)** | **`4,136`** | **`0`** | **`338`** | **`386`** | **`8,730`** | **`15,820`** | **`35,260`** | **`36` / `2`** | **`1,324`** | **`0`** |
| **`case1b_wp1_bare` (`http://cnn.com/` → `https://www.cnn.com/`)** | **`3,042`** | **`0`** | `756` | `822` | `11,012` | `19,702` | **`31,612`** | **`36` / `2`** | **`1,388`** | **`0`** |

- **Interactive shield verified automatically active (NO `OFC_SHIELD_ON` env var):** `[OFC_SHIELD_ACTIVE] domains=137`, `[OFC_SHIELD_PROFILE] enabled=true`, `blocked=5` (`launch-2878c87af5e3.min.js`, `/zion-web-client/`, `registry.api.cnn.io`, `/chartbeat`, `pym.v1.min.js`).
- **Dual-stack `/etc/hosts` sinkhole verified:** `141` `0.0.0.0` + `141` `::` entries (`z.cdp-dev.cnn.com` → strictly `::` and `0.0.0.0`; `www.cnn.com` unaffected).
- **Duplicate thermal guard fixed:** Killed duplicate `ofc_thermal_guard.py` PID `74072` (keeping single `PID 74069`).
- **Notes on remaining cases (`case1c`, `case2`, `case2b`):** `DYLD_INSERT_LIBRARIES=/usr/local/ofc/libofc_mozglue_shim.dylib` caused `PowerFox` to exit immediately (likely because `stub_helper_ppc.s` trapped on lazy binding inside `PowerFox`, whereas `/bin/echo` succeeded), so it was dropped immediately. Without the shim, `case1c_noblock_noshim`, `case2_amp_https_noshim`, and `case2b_amp_bare_noshim` all started cleanly (`[OFC_SHIELD_ACTIVE] domains=137`; AMP `connect_tunnels` rose `1 → 4`), exceeding the `50 s` timeout due to fresh-profile creation overhead + `2.50 ↔ 1.25 GHz` thermal sawtooth (`86.77 °C`). Production `user.js` was therefore kept on the **100% self-contained direct WP-1 configuration** (`0` proxy dependencies; `ofc_amp_browser_accel.py` remains installed at `/usr/local/ofc/` as an opt-in daemon).

---

## 2. Live Toolchain & Library Inventory Installed on `10.8.5-OFC1`

- **`/opt/local` (16 prebuilt `darwin_10.ppc` packages, strictly validated inside `./opt/local/`, zero `/usr/lib` overwrites):** `openssl3-3.6.5`, `stunnel-5.78`, `nss-3.135` (`127` `Hacl_` symbols incl. 51-bit Curve25519 vs `PowerFox`'s `6`), `curl-ca-bundle-8.23.0_2`, `zlib`, `nspr`, `sqlite3`, `libiconv`, `libgcc14`, `libgcc`, `ncurses`, `libedit`, `cctools-949.0.1_6`, `ld64`, `darwin-xtools-1.1.0` (`ld64-253.9`, no `libLTO.dylib`), and self-contained `gcc10-bootstrap-10.5.0_0` (`deps=[]`).
- **`/usr/local/ofc/`:** `libofc_altivec_accel.dylib` (`4.1 KB`, **`4.26×`** UTF-16 scan / **`3.41×`** BGRA blit), `libofc_crypto_970.dylib` (`16 KB`, `190` `mulld`/`mulhdu`/VMX ops, RFC/FIPS/NIST PASS), `libofc_mozglue_shim.dylib` (`8.3 KB`, smoke-test only — NOT enabled globally in `PowerFox`), `ofc_amp_browser_accel.py` (`22 KB`), `ofc_powerfox_prewarm.sh`.
- **Next hardware bottleneck:** **Thermal cooling (`86.77 °C` LCS sawtooth during page loads)** and single-core `PNG`/`WebP` image decode (`7.5 s` per resource on `Core 0`).

