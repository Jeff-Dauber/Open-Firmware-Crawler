# Third-Party Component Notices

First-party Open Firmware Crawler (OFC) code is covered by the permissive license in [LICENSE](LICENSE). Verbatim upstream license texts are bundled under [`LICENSES/`](LICENSES/) in the public repository.

## Browser & Web Stack
- **OFC-Net (`platform` / UXP / Goanna patches):** Mozilla Public License 2.0 ([`LICENSES/MPL-2.0.txt`](LICENSES/MPL-2.0.txt)). Derived from PowerFox (`26.4.1`, <https://github.com/wicknix/PowerFox>) and UXP (<https://repo.palemoon.org/MoonchildProductions/UXP>). OFC patches and build recipes are published under `ofc-net/patches/` and `build-system/wsl-cross/`.

## Native PowerPC Toolchain & Utilities
- **GCC `10.5.0` (target) & GCC `12.4.0` (WSL2 cross):** GNU General Public License v3.0 with GCC Runtime Library Exception 3.1 ([`LICENSES/GPL-3.0.txt`](LICENSES/GPL-3.0.txt), [`LICENSES/GCC-Runtime-Exception-3.1.txt`](LICENSES/GCC-Runtime-Exception-3.1.txt)). Upstream: <https://ftp.gnu.org/gnu/gcc/gcc-10.5.0/> and <https://ftp.gnu.org/gnu/gcc/gcc-12.4.0/>.
- **Apple `gdb-967`:** GNU General Public License v2.0+ ([`LICENSES/GPL-2.0.txt`](LICENSES/GPL-2.0.txt)). Upstream tag: `gdb-967` (<https://opensource.apple.com/tarballs/gdb/>).
- **radare2 `5.9.8`:** GNU Lesser General Public License v3.0 ([`LICENSES/LGPL-3.0.txt`](LICENSES/LGPL-3.0.txt)). Upstream tag: `5.9.8` (<https://github.com/radareorg/radare2/releases/tag/5.9.8>).
- **FFmpeg `6.1.2` (`libavcodec`, `libavformat`, `libavutil`):** Pure **`LGPL-2.1-or-later`** ([`LICENSES/LGPL-2.1.txt`](LICENSES/LGPL-2.1.txt)) — verified compiled **without** `--enable-gpl` and **without** `--enable-version3`. Upstream tag: `n6.1.2` (<https://git.ffmpeg.org/gitweb/ffmpeg.git/shortlog/refs/tags/n6.1.2>).
- **CMake `3.31.3`:** BSD 3-Clause ([`LICENSES/BSD-3-Clause.txt`](LICENSES/BSD-3-Clause.txt)). Upstream tag: `v3.31.3` (<https://gitlab.kitware.com/cmake/cmake/-/tags/v3.31.3>).
- **Ninja `1.12.1`:** Apache License 2.0 ([`LICENSES/Apache-2.0.txt`](LICENSES/Apache-2.0.txt)). Upstream tag: `v1.12.1` (<https://github.com/ninja-build/ninja/releases/tag/v1.12.1>).
- **OpenSSL `3.6.5`:** Apache License 2.0 ([`LICENSES/Apache-2.0.txt`](LICENSES/Apache-2.0.txt)). Upstream: <https://www.openssl.org/source/>.
- **curl `8.11.1`:** curl (MIT-style) license. Upstream tag: `curl-8_11_1` (<https://github.com/curl/curl/releases/tag/curl-8_11_1>).
- **UnRAR (optional archive utility):** UnRAR License ([`LICENSES/UnRAR.txt`](LICENSES/UnRAR.txt)). Upstream: <https://www.rarlab.com/rar_add.htm>.
- **cctools / `ld64-253.9`, `xnu` headers/overlays & Darwin userland references:** Apple Public Source License 2.0 ([`LICENSES/APSL-2.0.txt`](LICENSES/APSL-2.0.txt)). Upstream: <https://opensource.apple.com/> (`cctools-port` <https://github.com/tpoechtrager/cctools-port>).

## Copyleft Source Offer & Public Repository Policy
- The public [Open-Firmware-Crawler on GitHub](https://github.com/Jeff-Dauber/Open-Firmware-Crawler) repository distributes **source code, Forth scripts, patches, build recipes, and documentation only** — zero Apple BootROM images, Mac OS X install media, proprietary Apple kexts, or prebuilt `.dmg` images.
- For any corresponding copyleft binaries distributed in community media, source availability, exact upstream tags, OFC patchsets, and a 3-year written source offer are documented in the companion media's `THIRD_PARTY_NOTICES.md`.
- Designated DMCA / copyright contact: **`DMCA@epicyclelabs.com`**.
