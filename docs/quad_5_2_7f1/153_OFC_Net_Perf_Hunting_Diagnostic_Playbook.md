# 153 — `OFC-Net` Performance-Hunting Diagnostic Playbook (`WP-3H`)

- **Date:** 2026-12-22
- **Author:** Worker 3 (`e0549a52-6365-49ab-8bc5-659599394dbf`, Gemini Helium)
- **Target:** `PowerMac11,2` (`4× PPC970MP @ 2.50 GHz`, `5.0 GB` DDR2-533, `NV43`, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`)
- **Scope:** Strictly inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` active timers).

---

## Project-Goal Significance & High-Impact Takeaways
1. **Replaces blind symbol sampling with leak-free PPC32 call-stack flamegraphs:** Upgrading [`ofc_fast_mach_hist.py`](../../debug-suite/target/ofc_fast_mach_hist.py) with a Darwin PPC32 `vm_read_overwrite` `r1` back-chain unwinder (`8–12` frames deep) emits `ofc_fast_hist.folded` (`root;caller;leaf count`) ready for `speedscope` / `flamegraph.pl` with zero `/usr/bin/sample` `SIGBUS` risk.
2. **Documents the exact end-to-end hunting loop that drove Waves 1–6:** Captures the combined Mach + RDP + profiler workflow that killed `restGPRx`/`saveGPR` (`245 → 0`), dropped `mutex_wait` (`-27%`), cut peak thermals to `81.86 °C` (`-5.76 °C`), and lowered `th[0] hold_ms` to `2.251 ms`.
3. **Encodes repeatable static grep patterns for algorithmic cliffs:** Lists the exact patterns that uncovered the `:has()` `eRestyle_Subtree` / `O(N^2)` bomb (`nsCSSRuleUtils.cpp:1735-1825`) and `12×` by-value `nsCOMPtr` loops so every future wave finds root causes in minutes instead of guessing.

---

## 1. Core Diagnostic Toolchain

| Tool | Runs On | Primary Output | When to Use |
|---|---|---|---|
| [`live_session/ofc_fast_mach_hist.py`](../../debug-suite/target/ofc_fast_mach_hist.py) | Target (`Python 2.6.1`, `ctypes`) | `ofc_fast_hist.json` + **`ofc_fast_hist.folded`** | High-rate (`~20 Hz`) `(srr0, lr)` + **`r1` back-chain flamegraph** (`8–12` frames) with zero `SIGBUS` risk |
| [`live_session/ofc_mach_debugger.py`](../../debug-suite/host/ofc_mach_debugger.py) | Host + Target | Live register/dylib/exception state | Crash triage, confirming JIT execution (`EnterBaseline`), verifying loaded dylibs |
| `live_session/ofc_rdp_console_capture.py` | Host → SSH tunnel `16000 → 6000` | `summary.json` (console, errors, network) | Byte-0 JS/CSS/media errors, console spam, request timings (always attach on `about:blank` first!) |
| `live_session/ofc_powerfox_profiler.py` | Host + Target | `fast_sw_*/summary.json` | Steady-state CPU symbols, `mutex_wait`, `cvwait`, thermal throttle events, syslog health |

---

## 2. Standard 4-Step Hunting Workflow

1. **Launch & Attach Without Starving RDP:**
   ```powershell
   # Attach on about:blank FIRST (direct CNN launch pins th[0] at ~200% CPU
   # and causes a 10 s RDP hello timeout), then navigateTo https://www.cnn.com
   python live_session/ofc_rdp_console_capture.py --host 127.0.0.1 --port 16000 --url https://www.cnn.com --duration 30
   ```
2. **Capture Persistent Call-Stack Flamegraph on Target (`Python 2.6.1`):**
   ```sh
   python /usr/local/ofc/ofc_fast_mach_hist.py \
     --duration 60 --interval 0.05 --depth 10 \
     --out /private/var/tmp/ofc_fast_hist.json \
     --folded /private/var/tmp/ofc_fast_hist.folded
   ```
3. **Cross-Check System Daemons (Quartz / `mDNSResponder` Elimination):**
   - Check `WindowServer` CPU (e.g., verify `0.0%` CPU on idle / `AppleShowScrollBars=Always` vs overlay scrollbars; watch for `7–9 MB/frame` full-window blits or `_ws_sprobe` `stat64` storms).
   - Check `mDNSResponder` / DNS wait vs `network.dnsCacheExpiration` (`600 s`) to separate local CPU stalls from resolver timeouts.
   - Check `syslog_hal_errors` / `syslog_malloc_errors` (watch for `__ZNSt8ios_base4InitC1Ev.island` startup warnings).
4. **Verify Against Thermal & Scheduler Envelope:**
   - Compare `th[0] user_s`, `th[0] hold_ms`, `cow_faults`, `mutex_wait`, `throttle_event_count`, and `peak_throttle_c` against the Wave 6 baseline (`81.86 °C`, `2.251 ms`).

---

## 3. Darwin PPC32 `r1` Back-Chain Unwinder Configuration (`ofc_fast_mach_hist.py`)

Uses `lib.vm_read_overwrite` (never `vm_read`, which leaks Mach VM pages on high-frequency sampling):

| Step | ABI Offset / Guard | Rule |
|---|---|---|
| Seed frames | `st.srr0`, `st.lr` | Start with `(srr0, lr)` (dedup if `lr == srr0`) |
| Frame pointer guard | `sp = int(st.r1)` | Abort if `sp < 0x1000` or `(sp & 0xF) != 0` (16-byte alignment) |
| Read `next_sp` | `*(uint32_t *)(sp + 0)` | Abort if `kr != KERN_SUCCESS` or `out_sz != 4` |
| Monotonicity & jump cap | `next_sp` | Abort if `next_sp <= sp` or `(next_sp - sp) > 0x00400000` (`4 MB`) |
| Read caller `LR` | `*(uint32_t *)(next_sp + 8)` | Abort if `caller_lr < 0x1000`; append if distinct from previous frame |
| Flamegraph export | `reversed(chain)` | Join with `;` (`root;caller;leaf count`) and write to `--folded` |

---

## 4. Static Search Patterns for High-Leverage Algorithmic Cliffs

Run these read-only searches inside `OFC-Net/platform/` whenever a symbol sits near the top of `th[0]`:

```powershell
# 1. :has() O(N^2) subtree walks & eRestyle_Subtree amplification
Select-String -Path "-Net\platform\layout\style\*.cpp" `
  -Pattern "RelativeSelectorListMatches|hasSelectorDependency|eRestyle_Subtree|GetNextNode\("

# 2. By-value nsCOMPtr / nsRefPtr / nsString copies inside hot loops
Select-String -Path "-Net\platform\layout\style\*.cpp","-Net\platform\dom\base\*.cpp" `
  -Pattern "for\s*\(.*\b(nsCOMPtr|RefPtr|nsAutoString|nsString)\b"

# 3. Uncached DOM property-table hash lookups in styling paths
Select-String -Path "-Net\platform\layout\style\*.cpp" `
  -Pattern "GetProperty\(|SetProperty\("

# 4. Cache-line & spinlock false sharing on PPC970MP (128 B vs 64 B)
Select-String -Path "-Net\platform\memory\mozjemalloc\*.c" `
  -Pattern "CACHELINE_2POW|MALLOC_RTREE_NODESIZE|OSSpinLock"

# 5. PPC970/PowerISA 2.01 JIT branch/red-zone/endian traps
Select-String -Path "-Net\platform\js\src\jit\osxppc\*.cpp" `
  -Pattern "stwu\(|LikelyB|fcfid|TODO"
```

---

## 5. Known High-Impact Wins Validated by This Playbook

| Wave | Fix | Live Verified Impact |
|---|---|---|
| Wave 4 | `11_gcc12_rs6000_inline_gpr_savres.patch` + `19_` | `restGPRx: 140 → 0`, `saveGPR: 105 → 0`, `th[0] user_s -10.1%`, `hold_ms -37.5%`, `cow_faults -56.8%` |
| Wave 5 | `21_mozjemalloc_128b_and_jit_wave5.patch` | `mutex_wait: 37 → 27 (-27%)`, `throttle_event_count: 15 → 9 (-40%)` |
| Wave 6 | `25_alljs_dns_decode_flush_wave6.patch` + scrollbars | Peak thermal **`81.86 °C` (`-5.76 °C`)**, `th[0] hold_ms` **`2.251 ms`**, `WindowServer 0.0%` CPU |

Training cases tagged: 0 (playbook documentation; verified Wave 4–6 cases live in `151_OFC_Net_Wave4_to_6_PPC970_Compiler_and_Memory_Cases.md`).
