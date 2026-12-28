# On-Target Native PPC32 Build & Debug Toolchain (`10.8.5 OFC v2 RC1`)

The `10.8.5 OFC v2 RC1` community `.dmg` ships the full on-target PowerPC 32-bit development and debugging suite pre-installed and on `PATH` via `/etc/paths.d/ofc_devtools` (`/usr/local/bin`, `/opt/ofc_ports/bin`, `/opt/local/bin`).

## Included Binaries

| Location | Contents |
| :--- | :--- |
| `/opt/local/` | `gcc` / `g++` `10.5.0` (`gcc10-bootstrap`), `ld64-253.9` (`darwin-xtools`), `ar`, `nm`, `ranlib`, `strip`, `python3.12`, `openssl-3`, `pkg-config`, `sqlite3` |
| `/opt/ofc_ports/bin/` | `gdb` (`gdb-967` native Mach/PPC32), `radare2` (`5.9.8` + `rabin2`/`rasm2`/`rafind2`/`radiff2`/`rahash2`/`ragg2`/`rarun2`/`rax2`), `cmake` (`3.31.3` static), `ninja`, `ffmpeg`/`ffprobe` (`6.1.2`), `curl` (`8.11.1`), `git`, `iperf3`, `socat`, `zstd`, `flac`, `unrar`, `ssh`/`scp`/`sftp` |
| `/usr/local/bin/` | Convenience symlinks and wrappers (`gcc`, `g++`, `ld`, `as`, `curl`, `gdb`, `r2`, `cmake`, `ninja`, `python3`, `yt-dlp`) |
| `/usr/local/ofc/` | Live OFC daemons, shims, `ofc_fast_mach_hist.py` (200 Hz Mach sampler), `ofc_optical_loopback`, `ofc_pump_b_sweep.py`, `ofc_bios_nvram_helper.py` |

## Critical On-Target Rules

1. **Always compile debug symbols with `-gdwarf-2` for `gdb-967`:** GCC 10 defaults to DWARF-4, which Apple's legacy `gdb-967` cannot parse cleanly.
2. **Always run system Python as native PPC32:**
   ```sh
   /usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python script.py
   ```
   Or use `/usr/local/bin/python3` (`Python 3.12` native PPC32).
3. **Avoid `-mcpu=970` on native `gcc 10.5.0` at `-O2`/`-O3`:** Use `-mcpu=7450 -mtune=970 -maltivec` natively (to avoid GCC 10's `TARGET_POWERPC64` `li r4,0` bug), or cross-compile on WSL2 GCC `12.4.0` with `-mcpu=G5 -mtune=G5 -mno-powerpc64 -maltivec -m32`.
4. **Static `cmake` & non-LTO `ld64`:** Build scripts and verification checks are in `verify_target_toolchain.sh`.
5. **Kext SDK Pack:** See `sdk/ppc_native_pack/` (`OFCProbeKext`, `mozglue_shim`, `crypto_970`, `altivec_accel`, `ffmpeg_altivec`) and `stage_ppc_devtools_and_kext_sdk.py`.

## Verify Toolchain Health on Target

```sh
sh verify_target_toolchain.sh
```
