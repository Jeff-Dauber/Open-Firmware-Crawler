# 112 — `CoreGraphics` `_ws_sprobe` Atomic Patcher & `10.8.5-OFC2` `WindowServer` Prep

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Tool:** `patch_coregraphics_ws_sprobe.py` (`--selftest` `6/6 PASS`, pure Python 3 stdlib, strictly offline)  
**Primary Analysis:** [107_MLPPC_WindowServer_CoreGraphics_ws_surfprobe_Disassembly_and_Blit_Audit.md](107_MLPPC_WindowServer_CoreGraphics_ws_surfprobe_Disassembly_and_Blit_Audit.md)  
**Hygiene:** Zero SSH executed, zero edits to `State.md`/`README.md`, zero personal paths, zero secrets or private keys.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Turns the `107_` Disassembly Into a Safe, Guarded, Zero-Compile `OFC2` Patch:**  
   `patch_coregraphics_ws_sprobe.py` enforces four strict pre-patch guards (`0xFEEDFACE`, `cputype=0x00000012`, `_ws_sprobe` prologue `0x7c0802a6`, and `bl _stat$INODE64$stub` at `0x003ed624 == 0x480fe921`) before writing a single byte, refuses in-place overwrites, generates a SHA-256 JSON sidecar, and supports bit-exact `--restore`.
2. **Eliminates `100%` of the Uncached `~80x/s` `stat64("/var/tmp/ws-surfprobe")` Storm:**  
   Returning immediately with `blr` (`0x4e800020`) at `_ws_sprobe` (`0x003ed5d4`) silences all **9 hot-path call sites** across `_CGXAddSurface`, `_CGXBindSurface`, `_CGXOrderSurface`, `_CGXFlushSurface` (x3), `_CGXShapeSurface`, and `_CGXNextSurface` (x2) with zero branch-offset shifts or caller changes.
3. **Honest Scope — Keeps `fast_sw` Separate From Telemetry Noise:**  
   Removing `_ws_sprobe` eliminates ~80 redundant VFS `stat$INODE64` traps/second, but **`fast_sw` software rasterization/blits remain the primary CPU driver** (`WindowServer` `34.5%–36.4%` when `PowerFox` `layers.acceleration` is disabled).

---

## 1. Verified Binary Guard Bytes (`CoreGraphics`, `10,838,484 B`)

| Field / Offset | Expected Value | Meaning |
| :--- | :--- | :--- |
| Offset `0x00000000` | `0xFEEDFACE` | Big-endian 32-bit Mach-O magic (`MH_MAGIC`) |
| Offset `0x00000004` | `0x00000012` | `CPU_TYPE_POWERPC` (`PPC32`) |
| **Offset `0x003ED5D4`** | **`0x7C0802A6`** | `_ws_sprobe` prologue (`mflr r0`) -> patched to **`0x4E800020`** (`blr`) |
| Offset `0x003ED624` | `0x480FE921` | `bl 0x004ebf44` (`_stat$INODE64$stub`) — secondary identity guard |

---

## 2. Why Atomic `cp -p` + Patch + `mv -f` Is Mandatory on Mach/XNU

Never modify a live `WindowServer`-mapped dylib in place (`open("r+b")`):

- **Live text-page corruption & `SIGBUS`:** Darwin/XNU demand-pages `__TEXT` directly from the backing vnode. Mutating bytes in place modifies pages under running processes (`WindowServer`, apps linking `CoreGraphics`), risking `SIGBUS`, illegal instructions, or partial-page inconsistency.
- **Code-signing invalidation (`CS_INVALIDATED`):** On signed binaries, in-place writes invalidate page hashes for running tasks immediately.
- **Atomic-inode replacement (`--emit-deploy-sh`):**
  1. `cp -p "$TARGET" "$BACKUP"` (one-time immutable `.orig` backup).
  2. Patch offline copy into `$TARGET.ofc2` and verify SHA-256 JSON sidecar.
  3. `chown root:wheel "$STAGE" && chmod 755 "$STAGE"`.
  4. **`mv -f "$STAGE" "$TARGET"`** — swaps the directory entry atomically to a fresh inode. Running `WindowServer` finishes cleanly on the old unlinked inode; the patched inode loads cleanly on the next login session or reboot.

### Rollback Recipe
```sh
cp -p "$TARGET.orig" "$TARGET.rollback"
chown root:wheel "$TARGET.rollback" && chmod 755 "$TARGET.rollback"
mv -f "$TARGET.rollback" "$TARGET"
```

