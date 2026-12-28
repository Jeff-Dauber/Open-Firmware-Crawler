# 99 — `OFC` Community Distribution: GitHub Mirror, DMG + `OFC-BIOS` Bundle, Patreon & Retro Forum Strategy

> **Related Docs:** [`82_OFC_Developer_SDK_Bundle_v2_1_3_Architecture_and_Guide.md`](82_OFC_Developer_SDK_Bundle_v2_1_3_Architecture_and_Guide.md) · [`90_OFC_Release_Strategy_WhiteSource_vs_Compiled_Private_Core_Analysis.md`](90_OFC_Release_Strategy_WhiteSource_vs_Compiled_Private_Core_Analysis.md) · [`94_PPC_Native_Kext_Development_KernelFramework_SDK_and_KPI_ABI_Guide.md`](94_PPC_Native_Kext_Development_KernelFramework_SDK_and_KPI_ABI_Guide.md) · `dist/OFC-Developer-Bundle-v2.1.3/README.md`  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs. All measurements are strictly read-only via `git ls-files`.

---

## Project-Goal Significance & High-Impact Takeaways

- **Do NOT `git push` Raw History to Public GitHub:** Empirical `git ls-files` audit shows **`2,688` tracked files (`364.49 MB`)**, of which **`94.4%` (`344.07 MB`)** lives in `Reference Material Archive/` (`202.99 MB`, including copyrighted books and Apple PDFs/schematics) and `captures/` (`141.08 MB`, including `1,319` tracked `.kext` files, `33` BootROM/Option ROM dumps, and `102` SMU/SATN dumps). Pushing raw history invites an immediate DMCA takedown.
- **The Clean `OFC` Core IP Is Tiny & Instantly Publishable:** `decompiled_rom/` (`5.95 MB`) + `live_session/` (`5.40 MB`) + `dist/` (`1.25 MB`) + root `.md` (`0.34 MB`) total just **`372` files / `12.94 MB` (`3.6%` of repo size)** — fast, clean, auditable, and legally safe for **`OFC-Public`** on GitHub!
- **Best Distribution Architecture (`Option 3` Hybrid + Clean Archive Split):** Publish **clean white-source `OFC-Public`** on GitHub (`MIT`/`Apache-2.0` + `APSL 2.0` notices) + standalone **`OFC-Developer-Bundle-v2.1.3.zip`** as a GitHub Release; distribute pre-built **`OFC-ML-PPC-10.8.5-OFC2.dmg`** (with opt-in `/ofc_bios/*.fth`, default `mac-boot` untouched, and tuned `PowerFox`) strictly through retro-community archives (`Macintosh Garden` / `Archive.org`) — **never paywalled**. Use Patreon / GitHub Sponsors / Ko-fi strictly for the **Hardware & GPU Acquisition Lab**, deep-dive RE writeups, supporter callouts, target voting, and optional Pro host automation.

---

## 1. Empirical Tracked Repository Audit (`git ls-files`, Read-Only)

Measured directly against the current repository index (`2,688` tracked files, **`364.49 MB`** total):

| Directory / Bucket | Tracked Files | Size (MB) | % of Tracked | Public GitHub Safe? |
| :--- | ---: | ---: | ---: | :--- |
| **`Reference Material Archive/`** | `140` | **`202.99`** | `55.7%` | **NO** — `56` PDFs (`97.18 MB`), Apple docs/schematics, copyrighted book (`24.72 MB`) |
| **`captures/`** | `2,032` | **`141.08`** | `38.7%` | **NO** — BootROMs, `.kext`s, SMU/SATN dumps, `.elf`, `.dmg` |
| **`decompiled_rom/`** | `196` | **`5.95`** | `1.6%` | **YES** (clean-room dossiers, after secret/path scrub) |
| **`v143_Unpacked/`** | `30` | `5.46` | `1.5%` | **Audit / Exclude** (third-party unpacked binary artifacts) |
| **`live_session/`** | `125` | **`5.40`** | `1.5%` | **YES** (original Python/Forth builders, verifiers, SDK tools) |
| **`OFCrawler/`** | `110` | `2.01` | `0.6%` | **Optional / Separate** |
| **`dist/`** | `41` | **`1.25`** | `0.3%` | **YES** (`OFC-Developer-Bundle-v2.1.3` release tree) |
| **Root `.md`** | `10` | **`0.34`** | `0.1%` | **YES** (curated README/roadmap docs) |
| `.agents/` + root (other) | `4` | `0.01` | `<0.1%` | Internal config — exclude |
| **Total Tracked** | **`2,688`** | **`364.49`** | `100.0%` | **Clean Core (`decompiled_rom`+`live_session`+`dist`+root `.md`) = `372` files / `12.94 MB`** |

### Flagged Third-Party / Copyrighted Binary Categories in Git History

| Category | Tracked Files | Size (MB) | Example Tracked Paths |
| :--- | ---: | ---: | :--- |
| **Apple schematics / PDFs (`Reference Material Archive/`)** | `61` | **`99.28`** | `Reference Material Archive/05_MacOSX_Darwin_Kexts_and_Bootloaders/Mac Os X Internals - A Systems Approach.pdf` (`24.72 MB`) |
| **Kext bundles/files (`.kext/`)** | `1,319` | **`51.84`** | Tracked Apple/system `.kext` payloads inside `captures/` |
| **BootROM / Option ROM dumps (`.bin`, `.rom`)** | `33` | **`22.97`** | `captures/g5_quad_11_2_*/quad_bootrom_1mb.bin`, `quad_bootrom_527f1_ofc_bank1*.bin`, `bootrom.bin` |
| **SMU / SATN binary dumps** | `102` | **`0.31`** | Firmware/sensor dump blobs inside `captures/` |
| **Large single files (`>= 10 MB`)** | `1` | `24.72` | Under GitHub's `100 MB` blob cap, **but fails copyright / DMCA policy immediately** |

*(Positive finding: `captures/ml_ppc_10_8_5_dissection/` only tracks **`4` JSON reports (`5.67 MB`)** in git — the large `extracted_bins/` tree is already untracked!)*

---

## 2. Comparison of Community Distribution Options

| Option | Legal / DMCA Risk | Community Trust | Maintenance Effort | Verdict |
| :--- | :---: | :---: | :---: | :--- |
| **Option 1A — Direct `git push` of raw repo to Public GitHub** | **CRITICAL (DMCA / Repo Ban)** | Low (bloated, messy history) | High (rewriting leaked history later) | **REJECT.** Ships `203 MB` PDFs/books + `23 MB` BootROMs + `52 MB` kexts in git history. |
| **Option 1B — Clean-Room Filtered Export (`OFC-Public` orphan branch / new repo)** | **Very Low** | **Maximum** | Low (`12.94 MB` clean core) | **RECOMMENDED foundation** for GitHub. |
| **Option 2 — Full Open-Source GitHub + Community Archive (`Macintosh Garden` / `Archive.org`)** | **Low** (proper venue split) | **High** | Low–Moderate | **Strong** if no Pro/private split is needed. |
| **Option 3 — Partial Source + `OFC-Developer-Bundle` + Pre-Built `OFC-ML-PPC-10.8.5-OFC2.dmg` + Patreon + Forum Launch** | **Low** *(provided DMG is never paywalled & private core holds only original IP)* | **Very High** (turnkey UX + open target code) | Balanced | **BEST OVERALL STRATEGY** (aligns with `90_` Model 3). |

---

## 3. Concrete `OFC-ML-PPC-10.8.5-OFC2.dmg` + `OFC-BIOS` Bundling Architecture

Ship **two cleanly separated release artifacts**:

1. **GitHub Release (`OFC-Public`):** `OFC-Developer-Bundle-v2.1.3.zip` (`~1.3 MB`, 100% original IP, zero Apple binaries) — firmware sources, `OFC-Link`, auditors, docs, inert `ofc_nvram_stage0_example.fth`, and patch-only builders.
2. **Community Archive (`Macintosh Garden` / `Archive.org`):** `OFC-ML-PPC-10.8.5-OFC2.dmg` (free, SHA-256 verified):
   - **`/ofc_bios/`** — staged `ofc_bios_v2.fth`, `ofc_net_mux.fth`, `ofc_bios_dtmap.fth`, `ofc_bios_3d.fth`, `ofc_u4_spd.fth`, `ofc_lsi_7104ep_probe.fth`, `nvme_disk.fth`, plus checksums.
   - **Opt-In 1-Command Stage-0 Installer** (`install_ofc_bios_optin.sh` / `.command`) — **leaves default `mac-boot` completely untouched** until the user explicitly opts in, verifies model (`PowerMac11,2`) and checksums before writing NVRAM, and prints exact rollback (`nvram -d boot-command` or `Cmd+Opt+P+R`).
   - **Pre-tuned `PowerFox`** (or clean patch-overlay launcher + profile defaults) with TLS/CA doctor (`ofc_ml_10_8_5_wifi_and_tls_doctor.py`).
   - **On-volume `/OFC_README.txt`** linking back to `OFC-Public` GitHub releases, checksum manifest, and hardware safety disclaimer.

---

## 4. Patreon / Sponsors / Ko-fi & Retro Forum Norms

Target communities: **`MacRumors` PowerPC Macs**, **`TinkerDifferent`**, **`68kMLA`**, and **`Macintosh Garden`**.

### Hard Red Lines (Never Cross)
- **Never paywall DMGs containing Apple OS X binaries** — both a legal lightning rod and an instant reputation killer on `MacRumors` / `68kMLA` / `TinkerDifferent`.
- **Never paywall brick-prevention, thermal/SMU safety, or recovery fixes** (e.g., `SATN`/`SMU` fan guards, `nvram` rescue scripts, `DDR2-400` safe timing).
- **Never drop opaque closed-source firmware** that writes to `NVRAM`, `SMU`, or `SCOM`.

### High-Goodwill Supporter Model (Patreon / GitHub Sponsors / Ko-fi)
Keep **all core firmware, SDK, and community DMG releases 100% free**, and offer clear, honest supporter perks:
- **Hardware & GPU Acquisition Lab:** Transparent funding goals (e.g., `PowerMac11,2` / `7,3` / `12,1` test rigs, modern PCIe GPUs, NVMe adapters, logic analyzers).
- **Early-Access Deep-Dive RE Writeups:** Engineering logs and post-mortems 7–14 days before public dossier release.
- **Supporter Callouts & Target Voting:** Optional credit in `OFC-BIOS` `[F7]` / 3D status screen and polls for next Mac/GPU target.
- **Optional Pro Host Pack:** Commercial/supporter convenience UI (automated Mission Control fleet tooling, local-LLM `ofc-local-agent` grading/orchestration — 100% original IP).

### Launch Checklist & Forum Post Template

**Pre-Launch Checklist:**
- [ ] Create fresh **`OFC-Public`** repo (orphan commit, zero raw history) containing only clean `decompiled_rom/`, `live_session/`, `dist/`, root docs, `LICENSE` (`MIT`/`Apache-2.0`), and `THIRD_PARTY_NOTICES.md` (`APSL 2.0` / `MPL 2.0` / `GPL`).
- [ ] Run automated secret/path/binary scan (`gitleaks` / regex for usernames, SSH keys, passwords, SSIDs, `.bin`/`.rom`/`.pdf`/`.kext`/`.dmg`).
- [ ] Publish `OFC-Developer-Bundle-v2.1.3.zip` with published SHA-256 checksum on GitHub Releases.
- [ ] Upload free `OFC-ML-PPC-10.8.5-OFC2.dmg` with SHA-256 checksum to `Macintosh Garden` / `Archive.org`.
- [ ] Post **one** clear, humble, technical launch thread per forum (screenshots of `OFC-BIOS v2.1.3`, exact supported hardware, explicit "default `mac-boot` untouched" safety note, rollback steps, free links first, optional Ko-fi/Patreon link lightly at bottom).

**Forum Post Structure (`MacRumors` / `TinkerDifferent` / `68kMLA`):**
1. **Title:** `[Release] OFC-BIOS v2.1.3 + OFC-Developer-Bundle + Opt-In 10.8.5-OFC2 for Power Mac G5 Quad (PowerMac11,2)`
2. **What It Is (3 bullets):** Plain-English summary + screenshot.
3. **Safety First:** Open-source Forth/Python, **never touches default `mac-boot` unless opted in**, 1-line rollback.
4. **Downloads & Checksums:** GitHub (`OFC-Public` + Developer SDK ZIP) · Community Archive (free DMG + SHA-256).
5. **Known Limits & How to Help:** Tested hardware matrix, how to file logs (`OFC-Link` / `audit_ofc_bios_v2_suite.py`), optional hardware-lab support link at the bottom.

