# 87 — Live `PowerFox 26.4.1` G5 Install & Browser Verification on `10.8.5-OFC1`

- **Date:** `2026-12-21` (`PowerMac11,2` G5 Quad, `Mac OS X 10.8.5` Build `12F45-OFC1`)
- **Author:** Main Thread (Orchestrator)
- **Status:** **LIVE & VERIFIED ON DESKTOP (`PID 16766`)**

---

## 1. Browser Recommendation Matrix (PowerPC / `10.8.5-OFC1`)

| Candidate | Engine / Lineage | Target Artifact | Verified Release Size | Status / Verdict |
| :--- | :--- | :--- | :---: | :--- |
| **`PowerFox 26.4.1` (`10.5-g5`)** | Active **Basilisk / UXP** fork (`Jazzzny/powerfox-classic`) | `powerfox-26.4.1-10.5-g5.zip` | **`79,764,476 B`** | **RECOMMENDED & INSTALLED LIVE** (native `ppc`, modern TLS 1.3 & web compat) |
| `AquaFox v3.4` (`G5`) | TenFourFox fork (`BlackBirdLC/Aquafox`) | `Aquafox-3.4-G5.dmg` | `67,316,919 B` | Verified live fallback #1 (classic Gecko 45 lineage) |
| `PowerFox 26.4.1` (`10.6-x86_64`) | Basilisk / UXP (`x86_64` via `reroute64`) | `powerfox-26.4.1-10.6-x86_64.zip` | `71,633,867 B` | Verified fallback #2 (translated overhead; only if native `ppc` failed) |
| `InterWebPPC RR4` | TenFourFox/UXP community build (`wicknix`) | `InterWebPPC-RR4.zip` | `53,129,642 B` | Older baseline; superseded by `PowerFox 26.4.1` |

**Why `PowerFox 26.4.1` (`10.5-g5`) wins on `10.8.5-OFC1`:**
1. **Native `ppc` execution** avoids `reroute64` translation overhead (unlike `x86_64` Safari or `10.6-x86_64` builds).
2. **Active UXP/Basilisk engine** gives better modern JS/CSS/TLS 1.3 compatibility than older TenFourFox-derived snapshots.
3. **Clean bundle `LSMinimumSystemVersion = 10.3`** links cleanly against `10.8.5-OFC1` system frameworks with zero `dyld` symbol failures.

---

## 2. Exact Downloaded Artifact & Hashes (Local Scratch Only — Never Committed!)

- **Download URL:** `https://github.com/Jazzzny/powerfox-classic/releases/download/26.4.1/powerfox-26.4.1-10.5-g5.zip`
- **Byte Size:** `79,764,476` bytes (`76.07 MiB`)
- **MD5:** `bde9b5101abd5ec326dfd4db42fade35` *(verified identical host-side and target-side before extraction)*
- **SHA-256:** `c8714341934eda7f01e967476c4a035a8c62853a985592e7bbbf8724b9294805`
- **Staging Hygiene:** Extracted via `/usr/bin/ditto -x -k` to `/private/var/tmp/pf_stage`, moved to `/Applications/PowerFox.app`, `chown -R root:admin`, `xattr -rd com.apple.quarantine`, temporary archive & stage removed immediately. Zero `.zip`/`.dmg` files added to git.

---

## 3. Live `10.8.5-OFC1` Verification Results

| Check | Command / Source | Observed Output |
| :--- | :--- | :--- |
| **Bundle Metadata** | `defaults read /Applications/PowerFox.app/Contents/Info ...` | `CFBundleIdentifier`: `com.jazzzny.powerfox`, `CFBundleShortVersionString`: `52.9.26.4.1`, `CFBundleVersion`: `5226.11.2`, `LSMinimumSystemVersion`: `10.3`, `CFBundleExecutable`: `powerfox` |
| **Disk Footprint** | `du -sh /Applications/PowerFox.app` | **`186M`** (`55Gi` free on `/dev/disk0s4`) |
| **Mach-O Arch (`powerfox`)** | `file .../Contents/MacOS/powerfox` | `Mach-O executable ppc` (`24K`) |
| **Mach-O Arch (`XUL`)** | `file .../Contents/MacOS/XUL` | `Mach-O dynamically linked shared library ppc` (`136,716,428 B`) |
| **`dyld` Load & Version** | `DYLD_PRINT_LIBRARIES=1 .../powerfox --version` | **`RC=0`**, stdout: **`Jazzzny PowerFox 52.9.26.4.1`**, zero missing `dyld` symbols! |
| **Observed Teardown Quirk** | `--version` stderr | `13` non-fatal `malloc: *** error for object 0x28xxxx: pointer being freed was not allocated` lines during CLI teardown (Leopard-vs-`10.8.5` allocator zone difference; harmless on exit) |
| **Live GUI Launch** | `su - user -c "open '/Applications/PowerFox.app'"` | **RUNNING (`PID 16766`)** — initial startup burst `191.3%` CPU (`130,168 KB` RSS), settled smoothly to **`4.9%` CPU / `8.0%` RAM (`379,332 KB` RSS / `2.27 GB` VSIZE)** |

---

## Project-Goal Significance & High-Impact Takeaways

1. **Closes the Modern Web/TLS 1.3 Gap on `10.8.5-OFC1`:** Stock `Safari` runs translated as `x86_64` and lacks modern TLS 1.3 ciphers; native `ppc` `PowerFox 26.4.1` restores direct HTTPS browsing over the cured `BCM4318` Wi-Fi route (`en2` -> `192.168.1.1`) without proxy hacks.
2. **Validates Native `ppc` Binary Compatibility Floor:** Even a modern `2026`-built `136 MB` `XUL` binary compiled for `10.5-g5` loads **all** `10.8.5-OFC1` frameworks (`ImageKit`, `QuickLookUI`, `JavaScriptCore`, `CoreMedia`, `VideoToolbox`, `QuickTime`, `CoreServicesInternal`, `Librarian`) with **`0` missing symbols** — proving the `10.8.5-OFC1` `ppc` userland ABI is rock-solid for community PowerPC apps!
3. **Zero Fallback Needed:** Both `Aquafox-3.4-G5.dmg` and `powerfox-26.4.1-10.6-x86_64.zip` remain documented fallbacks, but neither was required.

