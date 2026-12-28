# 109 — Where We Are & Where We Are Going: Master Strategic Synthesis & 3-Horizon Go-Forward Roadmap (`Stream D`)

> **Date:** `2026-12-22`  
> **Scope:** Authoritative executive synthesis integrating live hardware/firmware telemetry, `OFC-BIOS v2.1.3`, `Mac OS X 10.8.5-OFC1`, `PowerFox 26.4.1`, `reroute64`, Track 2 `PPC` devtools/kext SDK, release/distribution strategy (`Model 3 Hybrid`), and the audited `208`-case training corpus.  
> **Companion Parallel Dossiers (Current Sprint):** `106_` (Mach/syscall/`MOZ_LOG` debugger) · `107_` (`WindowServer`/`CoreGraphics` `ws-surfprobe` disasm) · `108_` (`Safari`/`WebKit` `x86_64` vs native `ppc` `PowerFox`) — *live-run figures from those sibling streams are marked `[cross-ref: 106_/107_/108_]` rather than estimated here.*  
> **Hygiene:** Zero personal paths, usernames, SSH keys, passwords, tokens, or private SSIDs.

---

## Project-Goal Significance & High-Impact Takeaways

- **Core Strategic Verdict — Do NOT Abandon `PowerFox` Yet, AND Do NOT Spend Weeks Polishing Gecko 52:** Keep `PowerFox 26.4.1` (`fast_sw` winning profile, `uBlock0`/`lite` defaults) frozen as the **zero-friction native `ppc` baseline** for `10.8.5-OFC2`, while **immediately shifting primary engineering investment** into the high-leverage **Horizon 2 platform unlocks** (`reroute64` `SSE4.1`/`SSE4.2`/`POPCNT` + `10.9.5` Mavericks / `10.13.6` `/Volumes/HS1013_Lab` `chroot` evaluation) that unlock *newer bundled `Safari`/`WebKit`, `LibreSSL`, `OpenSSH 7.6p1`, and `Firefox 115 ESR`*.
- **Why Not Abandon `PowerFox` Outright Today?** `PowerFox` is already running live natively on `PPC970MP` with IonJIT/BaselineJIT, AltiVec `ffvpx`, zero steady-state `NVKernel` waits (`fast_sw`), and zero `HALDefaultDevice` spam (`CoreAudio` fixed system-wide). Newer `Safari`/`WebKit` on `10.9.5`–`10.13.6` runs over `x86_64` `reroute64` (still `0` syms, `SSE4=0`, `AVX=0`), so retiring `PowerFox` *before* `10.9.5`/`10.13.6` + `SSE4`/`POPCNT` pass live gates (`[cross-ref: 108_]`) would leave the G5 Quad without a native browser.
- **Publish Before Expanding Scope:** The clean `OFC` core IP is **just `372` files / `12.94 MB`** (`3.6%` of the `364.49 MB` working repo), while `94.4%` (`344.07 MB`) is non-redistributable archive PDFs/BootROMs/kexts. Freezing **`10.8.5-OFC2`** and launching clean **`OFC-Public`** (`Model 3 Hybrid`) locks in our proven wins while funding Horizon 2–3 hardware acquisition.

---

## 1. Executive Scorecard (Grounded Current State)

| Pillar | Key Verified Metrics & Milestones | Status |
| :--- | :--- | :---: |
| **Firmware & Hardware (`PowerMac11,2`, `5.2.7f1`)** | `4× PPC970MP DD1.1` (`PVR=0x00440101`, `2.50 GHz` core / `1.25 GHz` FSB), `4,608 MB` (`4.5 GiB`) DDR2-533 live cold+warm (`PRAM[12]=0x00`, `2×256 MB + 4×1 GB EDGE`, `64 KB` walking-1/0 PASS), `47` Entry 2 parcels unpacked, `8,182`-line Ghidra symbols, `SATN v0x0068` (`0x8731`/`0xEBB6`) & `SMU` `0x0D.A0`/`0x11.69` 100% disassembled. **Root-caused & cured Open Firmware 35–45s thermal hang** via `slew-low` (`1.25 GHz` Step 2) / `42 B` `nvramrc` `scom!` fix (`20+ min` continuous OF uptime). | **PROVEN** |
| **`OFC-BIOS v2.1.3` & `OFC-Link`** | `OFC-BIOS v2.1.3` (`42,590 B`, `743` lines, real `[F1..F7]` via `get-key-map`, O(1) redraw, inline `-v fn=1 wcte=1 debug=0x14e` `$boot`, 3D wireframe `ofc_bios_3d.fth` Q6 aligned, DT map `ofc_bios_dtmap.fth`, `PASS=10/10` auditor). Simultaneous `OFC-Link` UDP `:4242` (`~254–561 KB/s`, `0.7–1.1 ms` RTT) + Telnet `:23` mux. Standalone SDK **`OFC-Developer-Bundle-v2.1.3.zip`** (`356,524 B`, `41` entries, `0` hygiene leaks). | **READY** |
| **`Mac OS X 10.8.5-OFC1` (`12F45-OFC1`)** | Live bootable community DMG (`5,578,031,185 B`, `asr imagescan` `$9418CABF`, SHA-256 verified, git-ignored). Adaptive `78/63 °C` thermal guard (`45.3–48.0 °C` idle, `2.50 GHz` restored). **Global `CoreAudio` `HALDefaultDevice=0` bug cured** (`Apple03DBDMAAudio:i2s-a:0` for UIDs `0/92/501/502`, delta=`0`). **`BCM4318` `en2`** triple internet blocker cured (`54 Mbps` link, HTTPS `200 OK` on `example.com`/`letsencrypt.org`). **`PowerFox 26.4.1`** winning **`fast_sw`** profile live (`NVKernel` `hw_wait` `2.0×` lower vs `fast_gl`, `0` steady-state GL stalls, `mutex_wait` `-47%`). `ws-surfprobe` WindowServer discovery under active analysis `[cross-ref: 107_]`. | **LIVE** |
| **`reroute64` (`0xFEEDFACF`, Stripped)** | `1,017,088 B`, `LC_SYMTAB nsyms=0` (vs `reroute` PPC32 `7,054` syms; `86.1%` shared `__cstring` = `3,285/3,817`). Prologue carving recovered **`823` functions** and **`370` exact `__cstring` xrefs**, pinpointing `CPUID` feature emitter (`0x112b88`), master env parser (`0x108278`), `0F 38` (`0x150c7c` / file off `0x4fc7c`), `0F 3A` (`0x150c88` / file off `0x4fc88`), and `POPCNT` `0xB8` candidate (`0x119a2c` / file off `0x18a2c`). `SSE4=0`, `AVX=0` today. | **MAPPED** |
| **Track 2 Devtools & Kext SDK (`94_`/`97_`)** | Isolated `/Developer_PPC` + `MacOSX10.8.5-OFC1-Kext.sdk` recipe (`g++-4.0 -arch ppc -fapple-kext -mkernel -msoft-float -mlong-branch`), Darwin `12.5.0` KPIs verified locally (`System.kext/PlugIns/`), `_RESERVEDIOService6..63` (`58` free) & `_RESERVEDIOUserClient2..15` (`14` free). `stage_ppc_devtools_and_kext_sdk.py --selftest` blocks **`3/3` brick-trap packages** (`DevSDK.pkg`, `DeveloperToolsSystem.pkg`, `XcodeTools.mpkg`) on Darwin 12 `-target /`. Ready-to-compile `sdk/ppc_native_pack/` (`OFCProbeKext`, `mozglue_shim`, `ffmpeg_altivec`). | **STAGED** |
| **Release & Community Model (`90_`/`99_`)** | **Model 3 — Hybrid Open-Target / Private-Core.** Tracked repo audit (`git ls-files`): **`2,688` files / `364.49 MB`**, of which **`94.4%` (`344.07 MB`)** is unsafe for raw GitHub push (`Reference Material Archive/` `202.99 MB` + `captures/` `141.08 MB`). **Clean core IP = `372` files / `12.94 MB` (`3.6%`)** ready for orphan-history `OFC-Public` GitHub repo + free `Macintosh Garden`/`Archive.org` DMG + optional Patreon/Sponsors Hardware Lab. | **VERIFIED** |
| **Training Corpus (`105_`)** | Exhaustive accuracy audit across **`50` files / `208` `OFC_TRAIN_CASE` records** (`train=161, eval=47`, **`errors=0, warnings=0`**, `208/208` full 17-field schema, `0` compact, `0` rejected, `0` secrets) before this sprint's `901..905`. Automated gate: `live_session/audit_training_corpus_accuracy.py --selftest --strict`. | **CLEAN** |

---

## 2. Strategic Decision Gate Table

| Decision Question | Recommendation | Key Evidence & Tradeoffs | Companion Refs |
| :--- | :---: | :--- | :--- |
| **(a) Abandon `PowerFox 26.4.1` for newer bundled `Safari`/`WebKit` vs optional `Browservice` host-proxy?** | **HOLD `PowerFox` as `10.8.5` baseline — Do NOT abandon yet; add `Browservice` only as optional fallback** | `PowerFox` runs **natively** on `PPC970MP` (IonJIT, AltiVec `ffvpx`, `0` steady GL stalls under `fast_sw`). Its true ceilings are single-threaded pre-Stylo CSS, scalar `fiat_secp384r1_mul`, and `0`-AltiVec `libavcodec.61`. Newer `Safari`/`WebKit` (`10.9.5`–`10.13.6`) depends on stripped `reroute64` + missing `SSE4`/`POPCNT` (`[cross-ref: 108_]`). **`Browservice`** offloads heavy JS/DOM websites to a host PC today with zero PPC engine debt when native browsing hits modern-web walls. | `95_`, `96_`, `[cross-ref: 106_, 108_]` |
| **(b) Freeze `10.8.5-OFC2` vs keep chasing `10.8.5` browser micro-optimizations?** | **FREEZE `10.8.5-OFC2` NOW** | Diminishing returns have arrived on Gecko 52 micro-tuning (`fast_sw` already eliminated steady-state `NVKernel` waits & `CoreAudio` spam). Freeze `OFC2` with proven fixes (`CoreAudio`, `en0`/`en2` routing, `fast_sw`, `uBlock0`, `ws-surfprobe` mitigation if safe `[cross-ref: 107_]`), then redirect effort to higher-ROI platform unlocks. | `78_`, `96_`, `[cross-ref: 107_]` |
| **(c) `10.9.5` Mavericks (`launchd-842.92.1`) vs direct `10.13.6` High Sierra `chroot` lab?** | **HYBRID: `10.9.5` for open `PID 1` boot + `/Volumes/HS1013_Lab` `chroot` for `10.13.6`** | `89_` scores: `10.9.5` (`83` script / `74` specialist, last **open-source `launchd`**, `0` simultaneous cliffs) vs `10.13.6` (`62`/`52`, `~532` syscalls, closed `launchd` v2, `SkyLight`, `dyld 551.4`, `SSE4.1` cliff). Cold-booting `10.13.6` directly = **NO-GO**; running `10.13.6` CLI/crypto inside `chroot` on live `10.8.5` = **GO** (exposes real traps with zero boot risk!). | `75_`, `80_`, `89_` |
| **(d) Open-source `OFC-Public` launch readiness?** | **READY NOW (Model 3 Hybrid)** | Clean `372`-file / `12.94 MB` core IP verified; zero Apple binaries, zero secrets, `OFC-Developer-Bundle-v2.1.3.zip` SHA-256 verified. Must use a **fresh orphan-history repo** (never raw `git push`). | `82_`, `90_`, `99_` |
| **(e) Track 2 native kexts (`IONVMeFamily` / `IOFramebuffer`)?** | **DEFER build until Horizon 3; stage SDK in Horizon 2** | Extremely high long-term payoff (`NVMe` boot+root speed, modern PCIe GPUs beyond NV43), but `OFC2` freeze + `reroute64` `SSE4`/`POPCNT` unlocks more immediate daily usability across *all* apps. | `94_`, `97_` |

---

## 3. 3-Horizon Go-Forward Roadmap

### Horizon 1 — Immediate: Close, Freeze & Publish (`10.8.5-OFC2` + `OFC-Public`)
- **Deliverables:**
  1. Freeze **`OFC-ML-PPC-10.8.5-OFC2.dmg`** bundling `CoreAudio` UID `0/92/501/502` fix, `en0`/`en2` routing hygiene + Root CAs, `PowerFox` `fast_sw` + `uBlock0`/lite defaults, safe `ws-surfprobe` mitigation (`[cross-ref: 107_]`), opt-in `/ofc_bios/*.fth` (`mac-boot` untouched), and optional `Browservice` host-proxy helper.
  2. Publish clean orphan-history **`OFC-Public`** GitHub repo (`12.94 MB`, `MIT`/`Apache-2.0` + `APSL 2.0` notices) + **`OFC-Developer-Bundle-v2.1.3.zip`** release + free `Macintosh Garden`/`Archive.org` DMG + forum launch (`MacRumors`, `TinkerDifferent`, `68kMLA`).
- **Entry Criteria:** Current proven `10.8.5-OFC1` + `OFC-BIOS v2.1.3` state (`audit_training_corpus_accuracy.py --strict` green).
- **Exit Criteria:** `OFC2` DMG verified cold+warm boot (`asr imagescan` + SHA-256), `OFC-Public` live with `0` secret/binary leaks.
- **Dependencies / Risks / ROI:** Minimal risk (all fixes verified live); **highest immediate community trust & milestone closure ROI**.

### Horizon 2 — Platform Leap: `reroute64` ISA Upgrade & Modern OS Bring-Up
- **Deliverables:**
  1. **`WP-B` / `WP-C` `reroute64` `SSE4.1`/`SSE4.2`/`POPCNT` lowering** at verified hooks `0x150c7c` (`cmplwi r2, 0x38`, file off `0x4fc7c`), `0x150c88` (`cmplwi r2, 0x3a`, file off `0x4fc88`), and `0x119a2c` (`cmplwi r30, 0xB8`, file off `0x18a2c`, branchless 6-op SWAR fallback on `PPC970MP` DD1.1 before `popcntb`). Flip `CPUID.01H` `ECX` bits `19/20/23` at `0x112b88` *only after* lowering passes tests.
  2. **Hybrid `/Volumes/HS1013_Lab` `chroot` evaluation** (Gates 0–2 from `89_`: `echo`, `LibreSSL`, `OpenSSH 7.6p1` on live `10.8.5` kernel).
  3. **`10.9.5` Mavericks (`xnu-2422`, open `launchd-842.92.1`) bring-up** using `_RESERVEDIOService6..63` / `_RESERVEDIOUserClient2..15` headroom (`75_`).
- **Entry Criteria:** Horizon 1 `OFC2` frozen as untouched rollback beachhead; `ofc_kdp_debugger.py` (`debug=0x14e`) armed.
- **Exit Criteria:** `reroute64` passes `SSE4.1`/`SSE4.2`/`POPCNT` test suite; `10.13.6` CLI/crypto passes `chroot` Gates 1–2; `10.9.5` boots multi-user with native `PowerMac11,2` kexts.
- **Dependencies / Risks / ROI:** Stripped `reroute64` (`0` syms) makes debugging harder — mitigated by `370` recovered xrefs (`98_`) and isolated `chroot`. **Transformative ROI:** unlocks modern `Safari`/`WebKit`, `Firefox 115 ESR`, `LibreSSL`, `OpenSSH 7.6p1` (`[cross-ref: 108_]`).

### Horizon 3 — Hardware Sovereignty: Native PPC Devtools, Kexts & Media
- **Deliverables:**
  1. Stage isolated `/Developer_PPC` (`Xcode 3.1.4` + `MacOSX10.8.5-OFC1-Kext.sdk`) via `stage_ppc_devtools_and_kext_sdk.py` (`3/3` brick-trap packages blocked) and validate `OFCProbeKext` with `kextlibs` / `kextutil -n -t`.
  2. Ship **`libofc_mozglue_shim.dylib`** (`0x28xxxx` cross-zone free guard) and **AltiVec `libavcodec.61.dylib`** (`--arch=ppc --cpu=970 --enable-altivec --enable-shared`, `make -j2`).
  3. Build Track 2 native `ppc` kexts: **`IONVMeFamily`** (pairs with `OFC-BIOS` `nvme_disk.fth` for full NVMe boot+root speed) and **`IOFramebuffer` / universal modern PCIe GPU driver** (beyond `NV43` `GeForce 6600`), plus `CHUD`/`Shark` PMC profiling.
  4. **Physical maintenance pairing:** Re-paste/bleed CPU Card A Delphi LCS loop to eliminate `2.50 → 1.25 GHz` burst thermal drops (`45–48 °C` idle → cool sustained `2.50 GHz`).
- **Entry Criteria:** Horizon 1 published; Horizon 2 `chroot` ABI requirements confirmed.
- **Exit Criteria:** `OFCProbeKext` loads cleanly with `0` `kxld` errors; AltiVec `libavcodec.61` verified on HD decode; NVMe/GPU prototypes enumerated cleanly.
- **Dependencies / Risks / ROI:** Thermal wear during local builds mitigated by `nice -n 10 make -j2` + adaptive `78/63 °C` guard. **Long-term hardware sovereignty ROI**.

