# WSL2 `powerpc-apple-darwin10` Cross-Compilation Toolkit for `OFC-Net`

Reproducible cross-compilation toolchain and `mozconfig` template for building 32-bit PowerPC (`PowerMac11,2` / `PPC970MP`) `OFC-Net` (`basilisk/branding/ofc-net`) on the **32-core / 31.7 GB RAM Windows host via WSL2 Ubuntu**, instead of compiling natively on the Power Mac G5 Quad (whose liquid cooling loop hits **89–91°C even at `-j2`** during multi-hour C++ builds).

---

## Inventory (`tools/cross_ppc_wsl/`)

| File | Purpose |
| :--- | :--- |
| [01_setup_wsl_prereqs.sh](01_setup_wsl_prereqs.sh) | Installs all Ubuntu build dependencies (`build-essential`, `clang`, `autoconf2.13`, `cmake`, `python3`, `ccache`, `distcc`, GMP/MPFR/MPC, OpenSSL/UUID/XML2) and creates `$HOME/ofc_ppc_*` directories. |
| [02_pull_target_sysroot.sh](02_pull_target_sysroot.sh) | Pulls `/Developer_PPC/SDKs/MacOSX10.5.sdk` and minimal MacPorts runtime libraries/headers (`libffi`, `libatomic`) from `root@192.168.10.200` into `$HOME/ofc_ppc_sysroot/` and generates a sysroot-relocated `libffi.pc`. |
| [03_build_cctools_and_gcc.sh](03_build_cctools_and_gcc.sh) | Builds `tpoechtrager/cctools-port` (`ld64`, `as`, `ar`, `ranlib`, `nm`, `otool`, `strip`, `lipo`) and a `powerpc-apple-darwin10` cross-GCC (`GCC_VER=12.4.0` default, or `10.5.0`) into `$HOME/ofc_ppc_cross/`, then runs a C/C++/Mach-O smoke test. |
| [mozconfig-ofc-net-wsl-cross](mozconfig-ofc-net-wsl-cross) | `OFC-Net v2.28.2+` `.mozconfig` template targeting `powerpc-apple-darwin10.8.0` with `MacOSX10.5.sdk`, `-O3 -mcpu=G5 -mtune=G5 -mno-powerpc64 -maltivec -m32 -mmfcrf -mpowerpc-gpopt -mpowerpc-gfxopt -static-libgcc -static-libstdc++`, store-mode `omni.ja`, and `MOZ_MAKE_FLAGS="-j$(nproc)"`. |

---

## Important Prerequisites & WSL2 Tips

1. **Keep source & build trees inside WSL2 `ext4` (`$HOME`), not `/mnt/c/`:**
   - Compiling tens of thousands of `OFC-Net` C++ files over 9P (`/mnt/c/...`) is dramatically slower and breaks POSIX file permissions/case assumptions. Clone or `rsync` `OFC-Net` into `~/OFC-Net` inside WSL2.
2. **SSH keys and secrets hygiene:**
   - Never copy private keys into the git repo or hardcode them in scripts.
   - Store your Quad SSH key inside WSL2 at `~/.ssh/<key_name>` with `chmod 600 ~/.ssh/<key_name>`. (Keys left on `/mnt/c/` often appear as `0777`, which OpenSSH rejects.)
3. **Line endings:**
   - All `.sh` scripts and `mozconfig-ofc-net-wsl-cross` are stored with Unix `LF` (`\n`) line endings. If Windows `git` autocrlf converts them on checkout, fix inside WSL2 with `sed -i 's/\r$//' *.sh mozconfig-ofc-net-wsl-cross && chmod +x *.sh`.
4. **Why `GCC_VER=12.4.0` is default (with `10.5.0` available):**
   - Native MacPorts `gcc10-bootstrap` (`10.5.0`) exhibits a `TARGET_POWERPC64` codegen bug under `-mcpu=970` at `-O2`/`-O3` that emits `li r4,0` for stack addresses (documented in dossier `123`).
   - `03_build_cctools_and_gcc.sh` defaults to `GCC_VER=12.4.0` so we can evaluate whether GCC 12.x resolves that bug, while keeping `-O2 -mcpu=7450 -mtune=970 -maltivec` as the proven crash-free 32-bit `PPC970MP` baseline (`-mcpu=7450` enforces 32-bit GPR addressing; `-mtune=970` keeps G5 instruction scheduling; `-maltivec` keeps AltiVec SIMD).
   - To reproduce the exact `10.5.0` compiler version on WSL2: `GCC_VER=10.5.0 ./03_build_cctools_and_gcc.sh`.

---

## Path A: Full WSL2 Cross-Compile Workflow (Recommended)

### Step 1 — Install WSL2 Ubuntu Build Prerequisites
From WSL2 Ubuntu:
```bash
cd "/mnt/c/Gemini Projects/OFC/tools/cross_ppc_wsl"
./01_setup_wsl_prereqs.sh
```

### Step 2 — Pull Target SDK & Minimal MacPorts Sysroot from G5 Quad
Ensure your SSH key is at `~/.ssh/<quad_key>` (`chmod 600`), then pull `MacOSX10.5.sdk`, `libffi`, and `libatomic` from `192.168.10.200`:
```bash
./02_pull_target_sysroot.sh ~/.ssh/<quad_key>
```
This populates:
- `$HOME/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk/`
- `$HOME/ofc_ppc_sysroot/opt/local/include/ffi*` and `.../lib/libffi*`
- `$HOME/ofc_ppc_sysroot/opt/local/libexec/gcc10-bootstrap/lib/libatomic*`
- `$HOME/ofc_ppc_sysroot/pkgconfig/libffi.pc` (relocated for `PKG_CONFIG_LIBDIR`)

### Step 3 — Build `cctools-port` (`ld64`) + Cross-GCC & Run Smoke Test
```bash
./03_build_cctools_and_gcc.sh
```
This builds:
- `tpoechtrager/cctools-port` (`powerpc-apple-darwin10-{ld,as,ar,ranlib,nm,otool,strip,lipo}`)
- Cross-GCC (`12.4.0` by default; `c,c++,objc,obj-c++`, `libgcc`, `libstdc++-v3`, `libatomic`, `libobjc`)
- Smoke test compiling and linking `hello_c` and `hello_cpp` (with `std::atomic<uint64_t>` + `-latomic`) against `MacOSX10.5.sdk` with `-O2 -mcpu=7450 -mtune=970 -maltivec`, verifying Mach-O `PPC` headers via `file` and `powerpc-apple-darwin10-otool -hv`.

### Step 4 — Configure & Build `OFC-Net` on 32 Cores
Copy the Windows repo into WSL2 `ext4` (or pull via `git`) and apply `mozconfig-ofc-net-wsl-cross`:
```bash
rsync -a --exclude='obj-*' "/mnt/c/Gemini Projects/OFC-Net/" ~/OFC-Net/
cp "/mnt/c/Gemini Projects/OFC/tools/cross_ppc_wsl/mozconfig-ofc-net-wsl-cross" ~/OFC-Net/.mozconfig

cd ~/OFC-Net
./mach build
./mach package
```

> **Note on `--with-toolchain-prefix=powerpc-apple-darwin10-`:**
> In `OFC-Net`'s `platform/build/moz.configure/toolchain.configure`, `TOOLCHAIN_PREFIX` is only forwarded into `old-configure.in` when `--with-toolchain-prefix` is explicitly passed. `mozconfig-ofc-net-wsl-cross` sets both `--with-toolchain-prefix=powerpc-apple-darwin10-` and explicit `AR`/`RANLIB`/`STRIP`/`OTOOL`/`LIPO` exports so `old-configure.in` never falls back to host Linux `ar`/`strip`.

### Step 5 — Verify & Deploy `.app` to the G5 Quad
1. **Verify Mach-O architecture and dylib install names in WSL2 before copying:**
   ```bash
   APP_BIN=~/OFC-Net/obj-ofc-net-ppc970-wsl/dist/OFC-Net.app/Contents/MacOS
   ~/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool -hv "$APP_BIN/ofc-net"
   ~/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool -L "$APP_BIN/ofc-net" "$APP_BIN/XUL"
   ```
   Confirm `PPC` (32-bit `MH_MAGIC 0xfeedface`) and check whether `libstdc++.6.dylib`, `libgcc_s.1.dylib`, `libatomic.1.dylib`, or `libffi.*.dylib` resolve to paths present on the Quad (or bundle any cross-GCC runtime dylibs into `Contents/MacOS/` if `GCC 12.4.0` bumps `libstdc++` symbol versions relative to `10.5.0`).
2. **Deploy packaged `.dmg` or `.app` bundle to the Quad (`192.168.10.200`):**
   ```bash
   # Either copy the packaged .dmg / tarball:
   scp -i ~/.ssh/<quad_key> \
       ~/OFC-Net/obj-ofc-net-ppc970-wsl/dist/ofc-net-*.dmg \
       root@192.168.10.200:/tmp/

   # Or sync the .app directly into /Applications/ (preserving Mach-O perms & symlinks):
   rsync -az --delete -e "ssh -i ~/.ssh/<quad_key>" \
       ~/OFC-Net/obj-ofc-net-ppc970-wsl/dist/OFC-Net.app/ \
       root@192.168.10.200:/Applications/OFC-Net.app/
   ```

---

## Path B: Optional Hybrid `distcc` Fallback (WSL Compiles `.o`, Quad Runs `configure` + `ld64`)

If a specific `OFC-Net` build step hits a cross-`configure` check or Cocoa/Mach-O packaging edge case that is easier to run natively on `10.8.5-OFC1`, you can keep `configure`, preprocessing, and `ld64` linking on the Quad while offloading 95%+ of the heavy C/C++ compilation (`-c`) to the 32-core WSL2 host.

### 1. Start `distccd` in WSL2
Create symlinks or wrapper scripts matching the exact compiler name the Quad invokes (for example `powerpc-apple-darwin10-gcc` / `powerpc-apple-darwin10-g++` in `$HOME/ofc_ppc_cross/bin`):
```bash
PATH="$HOME/ofc_ppc_cross/bin:$PATH" \
distccd --daemon \
    --allow 192.168.10.0/24 \
    --listen 0.0.0.0 \
    --port 3632 \
    --jobs "$(nproc)" \
    --log-file "$HOME/ofc_ppc_build/distccd.log"
```
> **WSL2 Networking Note:** By default WSL2 sits behind a NAT virtual switch, so the Quad (`192.168.10.200`) cannot reach port `3632` inside WSL2 unless you either enable `networkingMode=mirrored` in `%UserProfile%\.wslconfig` (plus Windows Firewall allow rule for TCP `3632` on the `192.168.10.0/24` subnet) or forward TCP `3632` via `netsh interface portproxy`.

### 2. Configure `distcc` on the G5 Quad (`192.168.10.200`)
On the Quad, install/use MacPorts `distcc` and point `DISTCC_HOSTS` at the Windows host's `192.168.10.x` LAN IP (standard non-pump mode, so the Quad preprocesses locally with its own headers and sends `.i`/`.ii` translation units to WSL2):
```sh
# Example on G5 Quad (keep Quad local slots low, e.g. localhost/1 or 0):
export DISTCC_HOSTS="<WINDOWS_LAN_IP>/24,lzo localhost/1"
export CC="distcc /opt/local/libexec/gcc10-bootstrap/bin/powerpc-apple-darwin10-gcc -B/opt/local/libexec/darwin-xtools/bin -isysroot /Developer_PPC/SDKs/MacOSX10.5.sdk -mmacosx-version-min=10.5"
export CXX="distcc /opt/local/libexec/gcc10-bootstrap/bin/powerpc-apple-darwin10-g++ -B/opt/local/libexec/darwin-xtools/bin -isysroot /Developer_PPC/SDKs/MacOSX10.5.sdk -mmacosx-version-min=10.5"
```
*(Ensure the basename of the compiler after `distcc` matches an executable on WSL2 `distccd`'s `PATH`, e.g., `powerpc-apple-darwin10-gcc` and `powerpc-apple-darwin10-g++`, and verify `GCC_VER` matches between Quad and WSL2 if mixing ABI/headers across `libstdc++`.)*
With `MOZ_MAKE_FLAGS="-j24"` on the Quad when using `distcc`, compilation runs on the 32-core Windows host while the Quad only handles light preprocessing and final `ld64` linking—keeping Quad LCS temperatures well below the 89–91°C throttle zone.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Eliminates the `89–91°C` Power Mac G5 Quad (`PowerMac11,2`) Thermal Bottleneck:**
   - Native `-j2` `OFC-Net` builds push the Quad's dual-pump LCS loops to `89–91°C` for hours. Offloading compilation to the 32-core / 31.7 GB RAM WSL2 host cuts build wall-time by an order of magnitude while eliminating thermal wear on irreplaceable G5 Quad hardware.
2. **Accelerates Modern Internet & Crypto Relevance (`OFC-Net` on `10.5.8` / `10.8.5-OFC1`):**
   - Fast host cross-builds make rapid iteration on `OFC-Net` TLS/NSS, JavaScript JIT/baseline, and Cocoa UI fixes practical, directly advancing `OFC`'s post-`10.8.5` internet-relevance track.
3. **Controlled Testbed for the `GCC 10.5.0` `-mcpu=970` `TARGET_POWERPC64` Codegen Bug:**
   - Parameterizing `GCC_VER` (defaulting to `12.4.0` with `10.5.0` selectable) gives `OFC` a reproducible, zero-risk harness to test whether newer GCC resolves the `li r4,0` stack-address miscompilation under `-mcpu=970` while preserving `-mcpu=7450 -mtune=970 -maltivec` as the safe production ABI.
4. **Reusable `powerpc-apple-darwin10` Cross-Toolchain Foundation:**
   - Beyond `OFC-Net`, this `cctools-port` + `MacOSX10.5.sdk` + cross-GCC environment provides the host build foundation needed for cross-compiling PowerPC Mach-O utilities, kexts, and `10.6.8` / `XNU` userland/kernel bring-up components without taxing the target G5.

---

Training cases tagged: 0 (setup/tooling documentation; GCC 10 bug tagged in dossier 132)
