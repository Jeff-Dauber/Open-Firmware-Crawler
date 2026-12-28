# 73 — `OFC` Verified Hardware Training Corpus (`SFT` / `DPO` / `Eval`) & Pure-Stdlib Harvester

**Harvester Script:** `live_session/ofc_train_case_harvester.py` (zero third-party deps; `--selftest` exit `0`)  
**Exported JSONL Dataset:** `captures/training_corpus/ofc_sft_dpo_dataset.jsonl`  
**Corpus Summary JSON:** `captures/training_corpus/ofc_sft_dpo_dataset.summary.json`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Turns Real `OFC` Silicon Debugging History Into a Zero-Secret `SFT` / `DPO` / `Eval` Corpus:**  
   `ofc_train_case_harvester.py` deterministically parses `OFC_TRAIN_CASE` HTML-delimited YAML blocks across `decompiled_rom/**/*.md` with zero external dependencies (`no PyYAML`), enforces `secret_scrubbed: true`, scans for leaked tokens/keys (`glpat-`, `BEGIN ... PRIVATE KEY`), rejects duplicate IDs, verifies `grounded_refs` paths against the repo, and exports clean JSONL ready for future local-model QLoRA SFT + DPO fine-tuning.
2. **4 High-Signal Full-Schema Cases Curated Directly From Verified Hardware Proofs (`3 train` + `1 eval`):**  
   Captures four of the most consequential root-cause discoveries in the repository: `(1)` the `42-byte` SCOM `0x0AA001` `1.25 GHz` Open Firmware `CHECKSTOP` hang cure (`08_`), `(2)` `U4` (`CPC945`) `4,608 MB` `2..4 GB` PCI hole mapping & dynamic `/options/ram-size = 0x1a000000` (`65_`), `(3)` `xnu-ml-ppc-kt` `_RESERVEDIOService5` vtable slot exhaustion catch (`67_`, **`eval` holdout**), and `(4)` `OFC-BIOS v2.1.3` physical `[F1..F7]` `get-key-map` bitmap polling fix (`68_`).

---

## 1. Harvested Corpus Summary

| Metric | Value |
| :--- | :--- |
| **Files with `OFC_TRAIN_CASE` blocks** | `5` (incl. `71_`, `72_`, `73_`, plus peer dossiers) |
| **Total Exported Cases** | **`12`** (`4` full-schema in `73_` + `8` compact) |
| **Total Rejected / Secrets Detected** | **`0` / `0`** |
| **Splits** | `train = 11`, `eval = 1` (`OFC-TC-20261221-003`) |
| **Categories** | `forth` (`1`), `hardware_bringup` (`1`), `pcie_fibre_channel_hba` (`1`), `ppc970` (`1`), `u4_cpc945_ddr2_memory` (`1`), `xnu_kext` (`1`), `uncategorized` (`6`) |









---

## 3. Empirical Local-LLM (`qwen3:8b`) Blind-Test DPO Failures (`2C`, `3A`, `3B`)






