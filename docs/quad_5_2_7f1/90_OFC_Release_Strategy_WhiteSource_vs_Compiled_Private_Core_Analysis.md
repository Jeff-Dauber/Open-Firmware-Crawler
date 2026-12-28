# 90 — `OFC` Release Strategy: 100% White-Source vs. Compiled/Closed-Binary vs. Hybrid Open-Target / Private-Core Analysis

> **Related Docs:** [`82_OFC_Developer_SDK_Bundle_v2_1_3_Architecture_and_Guide.md`](82_OFC_Developer_SDK_Bundle_v2_1_3_Architecture_and_Guide.md) · [`84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md`](84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md) · [`86_Master_Post10_8_OSX_Feature_Roadmap_Candidate_Verdict_and_Execution_Plan.md`](86_Master_Post10_8_OSX_Feature_Roadmap_Candidate_Verdict_and_Execution_Plan.md) · `dist/OFC-Developer-Bundle-v2.1.3/README.md`  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs.

---

## Project-Goal Significance & High-Impact Takeaways

- **Core Conclusion — Hybrid Open-Target / Private-Core (`Model 3`) Strictly Dominates:** Releasing `OFC-BIOS v2.1.3`, `OFC-Link`, `OFC-Developer-Bundle`, and patch-based `10.8.5-OFC1` tooling as **white-source** maximizes community trust, multi-Mac porting (`PowerMac7,x/9,x/11,2/12,1`, `RackMac3,1`), and hardware safety auditability (no user will flash or execute closed firmware code that touches `SMU`, `SATN`, `SCOM`, or `NVRAM`!). Meanwhile, keeping proprietary **AI training datasets, fine-tuned weights, `ofc-local-agent` orchestration, and optional Pro automation** private (or source-available) protects the real engineering moat without hurting adoption.
- **Compiled/Closed Firmware & Python Bytecode Are a False Moat:** Open Firmware Forth/FCode is trivially inspected via `see` and `of_fcode_tool.py`, and Python `.pyc`/`PyInstaller` bundles decompile in seconds. Trying to hide the target-side stack creates high support burden and destroys trust while offering near-zero reverse-engineering resistance.
- **Legal Clarity:** Stock Apple BootROMs, kexts, DMGs, and closed frameworks **cannot be redistributed**; `OFC` must ship **patches, manifests, and clean-room builders** that transform user-supplied legal Apple media locally.

---

## 1. Licensing & Legal Boundaries by Layer

| Layer / Component | Upstream License / Legal Regime | Redistribution Rule |
| :--- | :--- | :--- |
| **Apple BootROM dumps (`5.2.7f1`, `5.2.6f1`), stock kexts, DMGs, closed frameworks (`CoreGraphics`, `SkyLight`, `launchd 10.10+`)** | Apple Copyright / EULA (proprietary) | **DO NOT redistribute stock binaries.** Ship clean-room scripts, binary diffs/patches, and manifest checks that operate on a user's own hardware/legal media. |
| **Darwin / `xnu` / `launchd` (`<= 10.9.5`) / `Libc` / `IOGraphics` / `IOStorageFamily` derivatives** | **`APSL 2.0`** (copyleft on modified/deployed Apple source) | Source modifications **must** remain available under `APSL 2.0` if distributed; notice & source-availability obligations apply. |
| **Third-party browsers / toolchains / ports (e.g., Firefox/WebKit/GNU)** | **`MPL 2.0`**, **`GPLv2/v3`**, `LGPL` | File-level (`MPL 2.0`) or strong (`GPL`) copyleft — ship exact corresponding source or build recipes when redistributing binaries. |
| **Clean-room `OFC` Target Stack (`OFC-BIOS v2.1.3` Forth/FCode, `OFC-Link` UDP/Telnet, `ofc_u4_spd.fth`, `ofc_vault.fth`, `nvme_disk.fth`, `ofc_lsi_7104ep_probe.fth`)** | **100% `OFC` Original IP** | Flexible (`MIT` / `Apache-2.0` / `BSD-3-Clause` recommended for maximum community adoption & auditability). |
| **Host SDK & Provisioning Scripts (`ofc_link.py`, `stage_and_verify_ofc_bios_v2.py`, `audit_ofc_bios_v2_suite.py`, `ofc_ml_10_8_5_ofc1_provisioner.py`, `ofc_coredump_browser.py`, `ofc_kdp_debugger.py`)** | **100% `OFC` Original IP** | Flexible (`MIT` / `Apache-2.0`). Clean white-source Python 2.5/2.7+3.x keeps verification trivial across Windows, macOS, and Linux. |
| **Local-LLM Pipeline, Curated `OFC_TRAIN_CASE` Corpus, Eval Harness & Fine-Tuned Weights (`ofc-local-agent`, QLoRA adapters)** | **100% `OFC` Original IP** *(subject to base-model license, e.g., Apache-2.0 for Qwen3)* | Can remain **private**, commercial, or source-available independently of the open firmware/SDK stack. |

---

## 2. Practical Reversibility Audit by Implementation Layer

| Implementation Layer | Reversing Effort | Why / Tooling | Community Auditability |
| :--- | :---: | :--- | :---: |
| **Open Firmware Forth (`.fth`) & FCode (`.fc`)** | **Trivial (seconds)** | Built-in `see` command, plain-text source, and `of_fcode_tool.py` detokenizer. | **Excellent** — essential for `SMU`/`SATN`/`SCOM`/`NVRAM` safety trust. |
| **Python `.py` / `.pyc` / `PyInstaller` bundles** | **Trivial (seconds)** | Bytecode disassembles cleanly (`dis`, `uncompyle6`/`pycdc`) and `PyInstaller` extracts straight to `.pyc`. | High for `.py`; **poor DX** for `PyInstaller` (false-positive AV flags, OS bloat). |
| **`Nuitka` / `Cython` / `Rust` native host binaries** | **Moderate (hours–days)** | Compiles Python/Rust to native x86-64/ARM64 machine code; strips source structure, raises casual copy barrier. | Low — harder for users to inspect, patch, or cross-build on PPC/legacy macOS. |
| **Stripped `PPC32` / `PPC64` native binaries (e.g., `reroute64`: `0xFEEDFACF`, `0` syms)** | **High (days–weeks)** | No `LC_SYMTAB` symbols; requires Ghidra/IDA + PowerPC ABI fluency (see Dossier `84_`). | Very low — slows debugging, bug reports, and community ports dramatically. |

**Key takeaway:** Obfuscating Forth/FCode or shipping `PyInstaller` wrappers delivers **virtually zero IP protection** while imposing real friction (AV warnings, broken trust, lost contributor PRs). Real technical moats live in **accumulated verified silicon knowledge, curated `SFT`/`DPO` training corpora, automated eval harnesses, and integrated Pro workflows**.

---

## 3. Comprehensive 3-Model Comparison Matrix

| Criterion | Model 1: 100% White-Source | Model 2: Compiled / Closed-Binary | Model 3: **Hybrid Open-Target / Private-Core** |
| :--- | :--- | :--- | :--- |
| **Community Adoption** | **Highest** — instant trust, PRs, multi-Mac ports | **Lowest** — users distrust closed `SMU`/`NVRAM` tools | **High** — target stack is fully open & auditable |
| **Security & Safety Trust** | **Maximum** — anyone can audit `setfanspeedbyid` / `SCOM` / `bless` | **Poor** — black-box writes to `NVRAM`/`SATN`/disks | **Maximum** on target hardware; clear boundary on host Pro/AI |
| **Support Burden** | Low–Moderate (community self-debugs & sends patches) | **Very High** (every bug report requires maintainer triage) | **Low** (firmware/SDK debugged openly; Pro features centrally supported) |
| **Competitive Moat** | Weak (full corpus + AI pipeline immediately cloneable) | Moderate on host binaries, **weak** on Forth/Python | **Strong** — curated `OFC_TRAIN_CASE` corpus, adapters, eval & Pro orchestration stay private |
| **Maintenance Cost** | Low (no per-OS signing/notarization/packaging matrix) | **High** (Win/macOS/Linux builds, code signing, AV whitelisting) | **Balanced** (lightweight pure-Python/Forth public releases; focused private core) |
| **Licensing Compliance** | Clean (`MIT`/`Apache-2.0` + `APSL 2.0` overlays; no Apple binaries) | High risk if mixing `APSL 2.0` / `MPL 2.0` / `GPL` inside closed builds | **Cleanest** — strict legal separation between open overlays and private IP |

---

## 4. Concrete Recommendation & Bucket Assignment

Adopt **Model 3 — Hybrid Open-Target / Private-Core**:

| Bucket | License / Visibility | Exact Components |
| :--- | :--- | :--- |
| **Public Repo & Open Release** | `MIT` / `Apache-2.0` *(+ `APSL 2.0` for Darwin overlays)* | `OFC-BIOS v2.1.3` (`.fth`/`.fc`), `OFC-Link` protocol & client (`ofc_link.py`), `ofc_net_mux.fth`, `ofc_bios_dtmap.fth`, `ofc_bios_3d.fth`, `ofc_u4_spd.fth`, `ofc_lsi_7104ep_probe.fth`, `nvme_disk.fth`, `audit_ofc_bios_v2_suite.py`, `stage_and_verify_ofc_bios_v2.py`, `ofc_ml_10_8_5_ofc1_provisioner.py` *(patch-only, no Apple DMG/kexts)*, `ofc_ml_10_8_5_wifi_and_tls_doctor.py`, public technical dossiers. |
| **Developer SDK Bundle (`dist/OFC-Developer-Bundle-v2.1.3/`)** | Versioned release artifact (clean scrubbed snapshot) | Self-contained `firmware/ofc_bios_v2/`, `firmware/ref/`, `host_tools/`, `docs/01_..04_`, `docs/screenshots/`, inert `ofc_nvram_stage0_example.fth` (zero personal paths, zero secrets, zero Apple binaries). |
| **Private Vault / Optional Commercial Pro** | Private / Source-Available | Full curated `OFC_TRAIN_CASE` `SFT`/`DPO`/`eval` JSONL corpus, fine-tuned QLoRA weights/adapters, `ofc-local-agent` automation & multi-model grading harness, automated fleet/Mission Control Pro UI, and any future compiled (`Nuitka`/`Rust`) premium host utilities. |

### Pre-Release Binary & Repo Hygiene Checklist
- [ ] **Zero Apple copyrighted binaries** (`quad_bootrom_1mb.bin`, `mach_kernel`, `ML-PPC-alpha-r3c.dmg`, stock `.kext` blobs) in public releases or SDK bundles.
- [ ] **Zero credentials / secrets:** scan for SSH private keys, API tokens, sudo passwords, and private Wi-Fi SSIDs/PSKs.
- [ ] **Zero personal paths:** scan for host usernames and home-directory paths across all markdown, scripts, and JSON summaries.
- [ ] **License compliance:** include `LICENSE` (`MIT`/`Apache-2.0`), `APSL-2.0` attribution for any derived Darwin code, and `THIRD_PARTY_NOTICES.md` for `MPL 2.0`/`GPL` references.
- [ ] **Safety gate clean:** confirm `audit_ofc_bios_v2_suite.py --selftest` passes `10/10` (`0` errors, `0` collisions) and all Python 2.5/2.7+3.x scripts pass `ast.parse`.

