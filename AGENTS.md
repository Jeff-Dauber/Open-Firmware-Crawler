# AGENTS.md — OFC Platform & Hardware SDK (`v2.4`)

This repository IS a hardware-in-the-loop **SDK** (`OFC Platform & Hardware SDK v2.4`) for New World PowerPC Macs (`PowerMac11,2` G5 Quad, `PowerMac12,1` iMac G5, and compatible G5 hardware running `Mac OS X 10.8.5 OFC v2 RC1` / `12F45-OFC2-RC1`).

- **Machine-consumable SDK specification:** [sdk/OFC_AI_AGENT_SDK_REFERENCE.md](sdk/OFC_AI_AGENT_SDK_REFERENCE.md) (or `docs/` copy inside repo)
- **Step-by-step Dev / Debug / RE playbook:** [docs/OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md](docs/OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md)
- **Human quick start:** [OFC_QUICKSTART_GUIDE.md](OFC_QUICKSTART_GUIDE.md)
- **Feature overview:** [FEATURES_AND_HIGHLIGHTS.md](FEATURES_AND_HIGHLIGHTS.md)

## Quick Port & Endpoint Map

| Port / Plane | Host or Target | Protocol | Key Endpoints / Commands |
| :--- | :--- | :--- | :--- |
| `UDP :4242` / `:4243` | Target (in Open Firmware) | `OFC1` binary (16 B BE header) | `OP_PING (0x01)`, `OP_READ_MEM (0x02)`, `OP_EVAL (0x03)`, `OP_REBOOT (0x05)` |
| `TCP :23` | Target (in Open Firmware) | Apple OF Telnet | **Single-client only!** Never auto-probe; on-demand via MC |
| `TCP :22` | Target (in OS X) | OpenSSH | Primary OS X automation plane |
| `HTTP :4249` | Host PC | JSON (`live_of_window.py`) | Mission Control control plane |
| `HTTP :4250` | Host PC (`ofc_supervisor.py`) / Target (`OFC-Companion`) | JSON | `GET /status` (`?mc_host=<ip>` on target Companion) |
| `HTTP :4255` | Target (`ofc_yt_bridge.py`) | JSON (`127.0.0.1`) | `GET /health`, `GET /status`, `GET /prepare`, `GET /stop` |
| `HTTP :4256` | Target (`OFC-Net`) | JSON (`127.0.0.1`) | `GET /status`, `GET /media_stats` (`/stats`), `POST /navigate` |
| `TCP :41140` | Host PC (`ofc_kdp_debugger.py`) | GDB RSP | Kernel debugging bridge over XNU KDP |
| `UDP :67 / :69` | Host PC (`ofc_headless_netboot.py`) | BOOTP/BSDP + TFTP | Single-cable NetBoot image server |

## Mandatory Safety Invariants (Never Violate)

1. **Pump `#6` / `#7` LCS Protection (`PowerMac11,2` / `PowerMac7,3`):** Fan-control loops must NEVER write `IOHWControl` nodes containing `"PUMP"` in `location` or `control-id` `6`/`7` on LCS towers. (Diagnostic channel-#7-only test lives in `tools/ofc_pump_b_sweep.py`.)
2. **Preserve `PowerMac11,2` `42-byte` `1.25 GHz` SCOM `nvramrc` Cure:** `hex 0 0 aa001 scom! 80035469 0 aa001 scom!` must remain intact on BOTH BIOS install AND stock boot restore (`tools/ofc_bios_nvram_helper.py` enforces this).
3. **Native PPC32 Python on OS X 10.8.5:** Always invoke system Python via `/usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python` (or `/usr/local/bin/python3` for Python 3.12). Never run `ppc64` Python under `reroute64`.
4. **DWARF-2 for `gdb-967`:** Always pass `-gdwarf-2` when building debug binaries on target (`gcc 10.5.0`).
5. **Additive Root CAs Only:** Never remove legacy certificates from `/Library/Keychains/System.keychain` (`ofc_keychain_certs.py --apply` enforces `removed_count == 0`).
6. **Public Hygiene:** Never commit or export `.dmg`, `.bin`, `.rom`, `.dylib`, `.tar.gz`, `.zip`, `.dat`, SSH keys, PATs, or personal emails. Use `tools/export_public_github.py --dry-run` to verify.
7. **Coordinate Open Firmware Access:** Before scripting `OFC-Link` UDP `:4242`, create `live_session/hud_pause.lock` and remove it in a `finally:` block so Mission Control does not contend on the socket.
