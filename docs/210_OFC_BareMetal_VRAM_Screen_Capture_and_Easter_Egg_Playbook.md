# Dossier 210 — Bare-Metal Open Firmware VRAM Screen Capture & `5.2.7f1` Easter-Egg Playbook

**Status:** Verified on `PowerMac11,2` (Open Firmware `5.2.7f1`, GeForce 6600 `1280×800×8bpp`)  
**Tool:** [`tools/capture_ofc_vram_screens.py`](../debug-suite/host/capture_ofc_vram_screens.py) *(exported in public tree as `debug-suite/host/capture_ofc_vram_screens.py`)*  
**Primary Captures:**
- [`13_ofc_quad_527f1_bootrom_kudos_vram.png`](../assets/screenshots/13_ofc_quad_527f1_bootrom_kudos_vram.png) (`10,747` B, `1280×800×8bpp` indexed PNG)
- [`14_ofc_quad_527f1_hidden_easter_eggs_vram.png`](../assets/screenshots/14_ofc_quad_527f1_hidden_easter_eggs_vram.png) (`12,241` B, `1280×800×8bpp` indexed PNG)

---

## 1. Architecture: Lossless Bare-Metal VRAM Capture Over `OFC-Link` UDP `:4242`

OFC captures screenshots directly from target GPU scanout RAM inside Open Firmware — **zero HDMI capture cards, zero camera moiré, zero compression artifacts** — using the cooperative `OFC-Link` Gigabit UDP daemon (`ofc-serve` on port `:4242`):

1. **Socket Lock Coordination (`AGENTS.md` Rule #7):** Create `live_session/hud_pause.lock` before opening UDP `:4242` and remove it in a `finally:` block so `OFC Mission Control` does not contend on the socket.
2. **Dynamic Geometry Discovery:** Never hardcode a single model's framebuffer address or resolution:
   - `hex frame-buffer-adr .` -> physical/mapped base (`0x90020000` on `PowerMac11,2` GeForce 6600; `0x98008000` on `PowerMac12,1` Radeon X600).
   - `hex screen-width .` -> **hardware row stride (pitch) in bytes**, NOT visible width!
   - `hex _ob_w .` / `hex _ob_h .` (or `" dimensions" stdout @ $call-method . .` on stock OF targets) -> visible pixel dimensions.
3. **Chunked `OP_READ_MEM` Streaming:** `OFCLinkClient.read_range()` streams `1,024`-byte UDP packets at `~463–561 KB/s` (`~2.6–3.3 s` for a full `1280×800` frame).
4. **Pure-Stdlib 8bpp Indexed PNG Encoder:** Slices exactly `width` bytes out of each `stride`-byte scanline, embeds the 256-entry RGB `PLTE` matching the hardware CLUT, and writes a lossless `IHDR`/`PLTE`/`IDAT`/`IEND` PNG using only Python stdlib `struct` + `zlib`.

For **OS X `10.8.5` desktop captures** (after boot), capture directly over OpenSSH `:22` using macOS's native silent framebuffer tool:

```bash
ssh <user>@<target-ip> "screencapture -x /tmp/ofc_osx_cap.png"
scp <user>@<target-ip>:/tmp/ofc_osx_cap.png ./captures/
```

---

## 2. Four Non-Obvious Bare-Metal VRAM Gotchas (`PowerMac11,2` `5.2.7f1`)

Every single issue below bit live captures before being codified in `tools/capture_ofc_vram_screens.py`:

1. **`_ob_fbok` Drawing Gate (`ofc_bios_v2.fth:102`):**
   - `OFC-BIOS v2.2.0` gates `_rect`, `_str` (`:117`), and `_str2x` (`:131`) behind `_ob_fbok`. Setting `0 to _ob_fbok` silently turns every drawing word into a no-op!
   - **Correct pause sequence:** `1 to _ob_pause 1 to _ob_fbok` — stops the BIOS event loop from overwriting your canvas while keeping graphics primitives enabled.
   - **Correct restore sequence (in `finally:`):** `_ob_draw_bg _ob_draw_hdr _b2_draw_right _ob_draw_ftr <prev_pause> to _ob_pause`.

2. **FirmWorks Interactive String-Literal Space Rule (`-13` `undefined word`):**
   - In interactive FirmWorks Open Firmware, `"` is a **space-delimited word** (`" Hello"` succeeds; `"Hello"` throws `-13`, and `."` is compile-only).
   - `eval_forth()` encodes payloads as ASCII, so smart quotes or em-dashes (`—`) fail or corrupt output. `sanitize_forth_str()` enforces leading space, strict 7-bit printable ASCII, and replaces nested `"` with `'`.

3. **Hardware Row Pitch vs. Visible Width (`0x600` vs. `0x500`):**
   - On `PowerMac11,2` GeForce 6600 (`1280×800`), `frame-buffer-adr` = `0x90020000`, `_ob_w × _ob_h` = `0x500 × 0x320` (`1280×800`), but `screen-width` = **`0x600` (`1,536` bytes/row = `256` padding bytes per scanline)**.
   - Treating `1280` as the row pitch causes diagonal shearing across the entire capture. Always slice `fb[y * stride : y * stride + width]`.

4. **Exact 8bpp Hardware CLUT (`ofc_bios_v2.fth:96-100`):**
   - Without an embedded `PLTE` matching `" color!" stdout @ $call-method`, 8bpp captures render as unreadable grayscale noise.
   - Exact firmware `_ob_p0/_ob_p1/_ob_p2` palette indices (`0xE0..0xEF`) plus Apple OF console defaults (`0x00`, `0x0F`):

| Index | Hex RGB | Role in `OFC-BIOS v2.2.0` |
| :---: | :---: | :--- |
| `0x00` | `#000000` | Apple OF console black |
| `0x0F` | `#E8E8E8` | Apple OF console white |
| `0xE0` | `#090D16` | Background / shadow |
| `0xE1` | `#111827` | Card fill |
| `0xE2` | `#1B263B` | Header / alt panel |
| `0xE3` | `#0E3A5D` | Active highlight |
| `0xE4` | `#2A3B54` | Card border |
| `0xE5` | `#00E5FF` | Cyan accent |
| `0xE6` | `#10E878` | Green OK |
| `0xE7` | `#FFB020` | Amber section / warning |
| `0xE8` | `#FF3860` | Red alert |
| `0xE9` | `#F1F5F9` | Crisp white body text |
| `0xEA` | `#8B9BB4` | Muted footer / subtitle text |
| `0xEB` | `#1E293B` | Progress bar track |
| `0xEC` | `#A855F7` | Purple accent |
| `0xED` | `#0B1220` | Deep dark slate |
| `0xEE` | `#1E3A5F` | Steel blue border |
| `0xEF` | `#38BDF8` | Sky blue accent |

*(Note: During the original one-off capture of `13_` and `14_`, the temporary CLUT assigned bright white/gold to `0xEE`/`0xEF`/`0xED`; `tools/capture_ofc_vram_screens.py` uses the canonical live `_ob_p0/_ob_p1/_ob_p2` indices above so the live LCD monitor and saved PNG match 100% identically.)*

---

## 3. Repeatable Commands

Run offline verification (no target required):

```bash
python tools/capture_ofc_vram_screens.py --selftest
```

Capture while the target Mac is waiting inside `OFC-BIOS v2.2.0` (`ofc-serve` on UDP `:4242`):

```bash
# Capture whatever is currently displayed (e.g. an active OFC-BIOS tab)
python tools/capture_ofc_vram_screens.py --host 192.168.10.200 --mode raw --out-dir captures/release_screenshots

# Render and capture : kudos (0xFF9BC4E8)
python tools/capture_ofc_vram_screens.py --host 192.168.10.200 --mode kudos

# Render and capture live (see) decompilations of hidden 5.2.7f1 words
python tools/capture_ofc_vram_screens.py --host 192.168.10.200 --mode easter-eggs

# Capture both kudos and easter-eggs in one session and restore OFC-BIOS UI
python tools/capture_ofc_vram_screens.py --host 192.168.10.200 --mode all
```

---

## 4. Captured `PowerMac11,2` `5.2.7f1` Easter-Egg Catalog

| Word / Hook | Address / Location | What It Reveals Live |
| :--- | :--- | :--- |
| `kudos` | `0xFF9BC4E8` | Full 14-engineer Apple BootROM credits (*Hardware Init*, *Open Firmware*, *Diagnostics*), incl. **Ron Hochsprung** and **Al Kossow**. |
| `about` | `0xFF8985A0` | Internal Apple build reference (`about\serverside.of`). |
| `smu-reduce-power` | `0xFF99DFF8` | Orphaned `1.25 GHz` Step-2 power-reduction word gated behind an unimplemented `ferror` stub — explains why stock OF cooks aging G5 Quads until the `42-byte` `nvramrc` SCOM cure runs. |
| `nt-hack?` | `0xFF855438` | Legacy Windows NT / ARC compatibility toggle retained in Apple's `5.2.7f1` dictionary. |
| `check-calibration` | `0xFF9A08E8` | Reads `ignore-calibration-check` from NVRAM — enables ASD-free fan recovery after swapping a G5 CPU card. |
| `"### Dumpster ###"` | `0xFFF0B668` | Bare-metal POST diagnostic monitor (`57,600 8N2`) with hidden commands in Bank 0/1 Flash. |
| `JC150` | Board ROM override bus | AirPort-slot BootROM override header enabling solderless firmware recovery/bring-up. |
| `Ctrl+Cmd+Opt+O+F` | `0xFF860CC0` | Classic Open Firmware USB HID entry chord decoded straight from the BootROM dictionary. |
