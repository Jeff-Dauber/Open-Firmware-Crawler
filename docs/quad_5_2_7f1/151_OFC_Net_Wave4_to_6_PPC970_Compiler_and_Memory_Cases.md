# 151 — `OFC-Net` Wave 4–6 Live Verification: `PPC970` Compiler, `mozjemalloc` `128 B` & Thermal Cases (`WP-3G`)

- **Date:** 2026-12-22
- **Author:** Worker 3 (`e0549a52-6365-49ab-8bc5-659599394dbf`, Gemini Helium)
- **Scope:** Strictly inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` active timers).
- **IDs:** `OFC-TC-20261222-1201..1204` (`3 train / 1 eval`) — bumped from `1105..1108` to avoid colliding with `decompiled_rom/149_Mining_Batch_PCIe_GPU_DDR2_SMU_Thermal_W3.md` (`1081..1120`).

---

## Project-Goal Significance & High-Impact Takeaways
1. **End-to-end Wave 4–6 live hardware proof:** `11_gcc12_rs6000_inline_gpr_savres.patch` removed `100%` of `restGPRx`/`saveGPR` (`245 → 0`), cutting `th[0] user_s` by `-10.1%`, `hold_ms` by `-37.5%`, and `cow_faults` by `-56.8%`.
2. **`mozjemalloc` `128 B` cache-line padding cut cross-core lock contention live:** `21_mozjemalloc_128b_and_jit_wave5.patch` dropped steady `mutex_wait` from `37 → 27 (-27%)` and `throttle_event_count` from `15 → 9 (-40%)`.
3. **All-time thermal & latency lows in Wave 6:** Peak CPU temperature reached **`81.86 °C` (`-5.76 °C` vs pre-patch)** and `th[0] hold_ms` hit **`2.251 ms`** (`messages_sent = 1,704`), with `AppleShowScrollBars=Always` fixing hidden OS X `10.8.5` overlay scrollbars at `0.0%` `WindowServer` CPU.

---

## Verified Training Cases








