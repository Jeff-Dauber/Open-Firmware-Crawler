# 178 — OFC Multi-Target Support: Architecture, Code Audit & Roadmap

**Date:** `2026-12-23`  
**Status:** **Architecture & Scoping Proposal** *(no runtime files modified)*  
**Audience:** Retro-Mac bench users managing `2+` New World PowerPC Macs simultaneously (e.g., `PowerMac11,2` G5 Quad + `PowerMac12,1` iMac G5 iSight + `PowerMac6,x` iMac G4).

---

## 1. Design Goal & Realistic Scope

Multi-target support is a **niche power-user feature**, so the architecture must be **small, zero-dependency, backward-compatible, and safety-first** — never a bloated cloud fleet manager.

### Explicit Non-Goals
- No cloud/SaaS dashboard, MQTT broker, database server, or multi-tenant auth.
- No breaking change to single-target workflows (with 0 or 1 configured targets, every script behaves identically to today).
- **Primary safety goal:** Make it **impossible to accidentally send a `PowerMac11,2` (`Q63`) SMU/SATN/NVRAM command to an `iMac G5` (`M33`) or vice versa.**

---

## 2. Audit: Exact Single-Target Assumptions in the Current Repo

Read-only inspection (`2026-12-23`) found these concrete single-target coupling points:

| File | Current Single-Target Assumption | Why It Breaks With 2+ Macs |
| :--- | :--- | :--- |
| [ofc_link.py](../mission-control/ofc_link.py) (`L44-L45`, `L116-L126`, `L473-L500`) | `DEFAULT_G5_IP = "192.168.10.200"`, `DEFAULT_UDP_PORT = 4242`, hardcoded `if host.startswith("192.168.10."): bind(("192.168.10.100", 0))`. | Two Macs on different subnets or same LAN collide or fail bind; `--host` must be passed manually on every command. |
| [ofc_headless_netboot.py](../mission-control/ofc_headless_netboot.py) (`L114-L115`, `L506-L507`, `L1350-L1351`) | Single `DEFAULT_SERVER_IP = "192.168.10.100"` / `DEFAULT_CLIENT_IP = "192.168.10.200"` DHCP/BSDP offer. | Booting two Macs on the same switch hands **both** machines `192.168.10.200` (ARP/IP collision). |
| [live_of_window.py](../mission-control/live_of_window.py) (`L111-L112`, `L282`, `L332`, `L1455`, `L2838`) | Single global `mission_control_status.json`, single `hud_pause.lock`, single `127.0.0.1:4249` instance, fallback `"192.168.10.200"` / `"192.168.10.100"`. | One target overwrites the other's HUD/telemetry; a lock taken for the G5 Quad pauses the iMac too. |
| `config/mission_control_modules.json` | Tool entries assume implicit single target (`L313`: *"from `192.168.10.200`"*). | Scripts launched from Mission Control don't receive a target ID or capability profile. |
| **Target-side lock (`/tmp/ofc_target_bench.lock`)** | Stored on the target Mac itself. | **Already naturally per-target!** No change needed. |
| **Existing building blocks we can reuse** | `ofc_auto_subnet.py` (non-colliding host subnet picker) & [OFCCompanion.m](../osx-10.8.5-ofc/OFCCompanion.m) (`127.0.0.1:4250/status.json`). | Already portable across PowerPC Macs; just needs optional target identity fields. |

---

## 3. Target Architecture (Minimal, Zero-Dependency)

```mermaid
flowchart TB
    subgraph CFG["Single Source of Truth"]
        REG["config/targets.json<br/>(MAC → slug, IP, model, serial, caps)"]
        RES["live_session/ofc_targets.py<br/>Resolver: --target &gt; OFC_TARGET &gt; default<br/>+ safety model/serial assertion"]
        REG --> RES
    end

    subgraph HOST["Host Services (Windows / Mac / Linux)"]
        NB["ofc_headless_netboot.py<br/>MAC-keyed DHCP/BSDP/TFTP leases<br/>(known MAC → fixed IP; unknown → pool)"]
        MC["Mission Control (127.0.0.1:4249)<br/>/targets • /targets/&lt;id&gt;/status<br/>Header Target Switcher Dropdown"]
        STATE["state/targets/&lt;id&gt;/<br/>status.json • hud_pause.lock<br/>captures/&lt;id&gt;/..."]
        RES --> NB
        RES --> MC
        MC <--> STATE
    end

    subgraph T1["Target A: quad-g5 (PowerMac11,2)"]
        T1_OF["OFC-BIOS v2.x<br/>OFC-Link UDP :4242"]
        T1_OS["10.8.5-OFC1 + SSH<br/>OFC-Companion :4250<br/>caps: smu, satn, lcs, spdif"]
    end

    subgraph T2["Target B: imac-g5-m33 (PowerMac12,1)"]
        T2_OF["OFC-BIOS v2.x<br/>OFC-Link UDP :4242"]
        T2_OS["OS X + SSH<br/>OFC-Companion :4250<br/>caps: smu, (no satn/lcs)"]
    end

    subgraph T3["Target C: imac-g4-20 (PowerMac6,x)"]
        T3_OF["OF / NetBoot<br/>(PMU bring-up)"]
        T3_OS["OS X + SSH<br/>caps: pmu (no smu/satn)"]
    end

    NB -->|"chaddr → .200"| T1_OF
    NB -->|"chaddr → .201"| T2_OF
    NB -->|"chaddr → .202"| T3_OF
    MC <-->|"UDP :4242 / SSH"| T1_OS
    MC <-->|"UDP :4242 / SSH"| T2_OS
    MC <-->|"UDP :4242 / SSH"| T3_OS
```

### 3.1 Proposed `config/targets.json` Schema
```json
{
  "schema_version": 1,
  "default_target": "quad-g5",
  "dynamic_pool": {
    "subnet": "192.168.10.0/24",
    "server_ip": "192.168.10.100",
    "start": "192.168.10.220",
    "end": "192.168.10.240"
  },
  "targets": {
    "quad-g5": {
      "label": "Power Mac G5 Quad",
      "model": "PowerMac11,2",
      "serial": "<REDACTED_QUAD_SERIAL>",
      "bootrom": "5.2.7f1",
      "mac": "00:00:00:00:00:00",
      "ip": "192.168.10.200",
      "udp_port": 4242,
      "ssh_user": "admin",
      "capabilities": { "controller": "smu", "satn": true, "lcs": true, "spdif_optical": true }
    },
    "imac-g5-m33": {
      "label": "iMac G5 20\" iSight",
      "model": "PowerMac12,1",
      "serial": "UNKNOWN",
      "bootrom": "UNKNOWN",
      "mac": "00:00:00:00:00:00",
      "ip": "192.168.10.201",
      "udp_port": 4242,
      "ssh_user": "admin",
      "capabilities": { "controller": "smu", "satn": false, "lcs": false, "spdif_optical": false }
    }
  }
}
```
*(Placeholder MACs/unknown fields above are examples only — populate with real values via live discovery/ARP when onboarding each Mac. Keep personal serials/MACs in a gitignored `config/targets.local.json` overlay!)*

### 3.2 Mandatory Safety Guardrails (Cross-Model Protection)
1. **Explicit target required for mutating ops when `len(targets) > 1`:** Any script performing `nvram`, `flash`, `smu 0xEE`, `reboot`, or `processor_exit` refuses to run without `--target <id>` (or `OFC_TARGET`).
2. **Pre-flight identity handshake:** Before any mutating op, read `sysctl hw.model` (OS X) or `dev / .properties` `compatible` (Open Firmware) and abort immediately if it disagrees with `targets[id].model`!
3. **Capability gating:** Scripts check `capabilities` before running model-specific probes (e.g., refuse `SATN` `0xB0`/`0xB2` probes when `satn: false`, refuse `SMU` doorbells on `PMU` Macs).
4. **Local secrets separation:** Commit only `config/targets.example.json`; store real user MACs, IPs, SSH key paths, and serials in gitignored `config/targets.local.json`.

---

## 4. Phased Implementation Roadmap (`~3.5–5` Dev Days Total)

| Phase | Effort | Deliverables | Acceptance Gate |
| :--- | :---: | :--- | :--- |
| **Phase 0 — Registry & Resolver** | `0.5 day` | `config/targets.example.json`, gitignored `config/targets.local.json`, `live_session/ofc_targets.py` (`load_targets`, `resolve_target`, `require_capability`, `assert_live_model`). | `--selftest` passes; single-target fallback preserves 100% existing CLI behavior with zero config file. |
| **Phase 1 — Transport & NetBoot Isolation** | `1 day` | Update `ofc_link.py` (drop hardcoded `192.168.10.100` bind → use `server_ip` / OS routing + `--target`), `ofc_headless_netboot.py` (MAC-keyed lease lookup + dynamic pool for unknown MACs + auto-register option). | Unit test simulates 2 simultaneous `DHCPDISCOVER` packets with distinct MACs → distinct non-colliding IPs (`.200` and `.201`) + zero collisions. |
| **Phase 2 — State, Locks & Safety** | `1 day` | Migrate to `state/targets/<id>/status.json`, `state/targets/<id>/hud_pause.lock`, and `captures/<id>/...` (mirror active target to legacy `mission_control_status.json` for compatibility). Wire `assert_live_model()` + `require_capability()` into rippers/flashers/SMU tools. | Holding lock on `quad-g5` does not block `imac-g5-m33`; running a `satn` probe against `imac-g5-m33` fails fast before sending a packet. |
| **Phase 3 — Mission Control UI & Companion** | `1–2 days` | Add `/targets`, `/targets/<id>/status`, `/targets/<id>/select` endpoints to Mission Control (`127.0.0.1:4249`), compact target-selector dropdown + online-dot list in the HUD header, and include `{model, serial, ofc_bios_version}` in `OFC-Companion` (`:4250/status.json`). | Live bench smoke test with **both `PowerMac11,2` (Quad G5) and `PowerMac12,1` (iMac G5) online simultaneously** on the same switch, switching cleanly between live HUDs with zero cross-talk. |

---

## 5. First Practical Step When Ready
Once the main thread finishes its current iMac work, start with **Phase 0** (`config/targets.example.json` + `live_session/ofc_targets.py`) — it touches **zero** existing runtime files (`live_of_window.py`, `ofc_link.py`, `ofc_headless_netboot.py`), gives immediate structure for onboarding the iMac G5 alongside the G5 Quad, and sets up the model/capability safety guards before any two-Mac live test runs.
