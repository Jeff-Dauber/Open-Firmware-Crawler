\ ofc_bios_readme.fth -- OFC-BIOS v2.2.0 [F8] Searchable README
\ Public: rm-init rm-draw rm-nav rm-key rm-top? rm-sq? rm-free
\ Edge helpers: rm-l? rm-r?
hex
0 value _rm_buf 0 value _rm_vs 0 value _rm_vn 0 value _rm_ms
0 value _rm_mn 0 value _rm_mi 0 value _rm_sq 0 value _rm_ql
0 value _rm_sm 0 value _rm_cur 0 value _rm_sc 0 value _rm_top
0 value _rm_dy 0 value _rm_dl 0 value _rm_idx 0 value _rm_id
0 value _rm_tmp 0 value _rm_ox 0 value _rm_by 0 value _rm_cw
0 value _rm_fb 0 value _rm_tx 0 value _rm_ty 0 value _rm_tw
0 value _rm_rx 0 value _rm_rw 0 value _rm_bg 0 value _rm_fg
0 value _rm_ex 0 value _rm_vc 0 value _rm_vr 0 value _rm_vsf
0 value _rm_vd 0 value _rm_vo 0 value _rm_vb 0 value _rm_vw
0 value _rm_vf 0 value _rm_ha 0 value _rm_hl 0 value _rm_fnd
: _rm_f $find if else 2drop 0 then ;
: _rm_xv ?dup if execute else 0 then ;
: _rm_bind
" _card" _rm_f to _rm_vc " _rect" _rm_f to _rm_vr
" _str" _rm_f to _rm_vsf " _sdec" _rm_f to _rm_vd
" _ob_ox" _rm_f to _rm_vo " _ob_by" _rm_f to _rm_vb
" _ob_cw" _rm_f to _rm_vw " _ob_fbok" _rm_f to _rm_vf ;
: _rm_card _rm_vc ?dup if execute else 2drop 2drop 2drop then ;
: _rm_rect _rm_vr ?dup if execute else 2drop 2drop drop then ;
: _rm_str _rm_vsf ?dup if execute else 2drop 2drop 2drop then ;
: _rm_dec _rm_vd ?dup if execute else drop 0 0 then ;
: _rm_geo _rm_vo _rm_xv to _rm_ox _rm_vb _rm_xv to _rm_by
_rm_vw _rm_xv to _rm_cw _rm_vf _rm_xv to _rm_fb
_rm_ox a + to _rm_tx _rm_by 2c + to _rm_ty 168 to _rm_tw
_rm_tx _rm_tw + a + to _rm_rx
_rm_cw _rm_tw - 1e - to _rm_rw ;
: _rm_exp@ ( id -- f ) _rm_buf + c@ ;
: _rm_exp! ( f id -- ) _rm_buf + c! ;
: _rm_vis@ ( r -- id ) _rm_buf 20 + + c@ ;
: _rm_vis! ( id r -- ) _rm_buf 20 + + c! ;
: _rm_mf@ ( id -- f ) _rm_buf 40 + + c@ ;
: _rm_mf! ( f id -- ) _rm_buf 40 + + c! ;
: _rm_ml@ ( i -- id ) _rm_buf 60 + + c@ ;
: _rm_ml! ( id i -- ) _rm_buf 60 + + c! ;
: _rm_qb _rm_buf 80 + ;
: rm-sq? ( -- f ) _rm_sm _rm_ql 0> or ;
: _rm_par ( id -- p ) case
0 of -1 endof
1 of 0 endof
2 of 0 endof
3 of -1 endof
4 of 3 endof
5 of 3 endof
6 of 3 endof
7 of -1 endof
8 of 7 endof
9 of 7 endof
a of 7 endof
b of -1 endof
c of b endof
d of b endof
e of -1 endof
f of e endof
10 of -1 endof
11 of 10 endof
12 of -1 endof
13 of 12 endof
14 of 12 endof
15 of -1 endof
16 of 15 endof
17 of 15 endof
18 of -1 endof
19 of 18 endof
1a of 18 endof
1b of 18 endof
1c of 18 endof
-1 swap endcase ;
: _rm_tlbl ( id -- a l ) case
0 of " 1. Overview & Safety" endof
1 of " Boot & Fail-Safe Design" endof
2 of " SMU vs GPU Topology" endof
3 of " 2. [F1] System & DT Map" endof
4 of " DT Inspector & 2-Node Draw" endof
5 of " SMU M16C & SATN View" endof
6 of " 3D Viewport (Parked)" endof
7 of " 3. [F2] Boot & Options" endof
8 of " OS X 10.5.8 / 10.8.5" endof
9 of " NVMe / NDRV / OF / Telnet" endof
a of " [A] Args & [T] Timeout" endof
b of " 4. [F3] Thermal & Cooling" endof
c of " 1.25 GHz SCOM Floor" endof
d of " Air Fans & LCS Pumps" endof
e of " 5. [F4] Memory & SPD" endof
f of " [M] U4 MC & I2C SPD" endof
10 of " 6. [F5] CPU/OC [LOCKED]" endof
11 of " Experimental OC Controls" endof
12 of " 7. [F6] PCIe / GPU / NVMe" endof
13 of " NV43 Probe & 2D Blit" endof
14 of " [N] NVMe Disk Loader" endof
15 of " 8. [F7] Net/Vault/Log" endof
16 of " UDP :4242/:4243 & Telnet" endof
17 of " SSH :22 / OFCV Vault" endof
18 of " 9. Controls & Known Limits" endof
19 of " Tab Bar, Arrows & Hotkeys" endof
1a of " [P] USB HID Mouse" endof
1b of " OF 5.2.7f1 70ms Hiccup" endof
1c of " Pending & Skipped Items" endof
drop " " 0 endcase ;
: _rm_title ( id -- a l ) case
0 of " OFC-BIOS v2.2.0 Overview" endof
1 of " Stage-0/1 Boot & Safe Reboot Gate" endof
2 of " SMU Bus Truth (Shasta, NOT GPU)" endof
3 of " [F1] System & Device-Tree Topology" endof
4 of " DT Node Inspector & Partial Redraw" endof
5 of " Node [7] SMU M16C/62 Inspector" endof
6 of " 3D Hardware Viewport (Parked)" endof
7 of " [F2] Bootpicker & Safe Scoped Keys" endof
8 of " [1] 10.5.8 & [2] 10.8.5 OFC2-RC1 Boot" endof
9 of " [3] NVMe [4] NDRV [6] OF [7] Telnet" endof
a of " [A] Boot Args & [T] Auto-Boot Timer" endof
b of " [F3] Thermal Telemetry & Cooling Guard" endof
c of " 1.25 GHz PowerTune SCOM Floor" endof
d of " Air Fans vs Untouched LCS Pumps" endof
e of " [F4] Memory Map, U4 Ranks & SPD" endof
f of " U4 MC & KeyWest I2C SPD Loader" endof
10 of " [F5] PPC970MP SPRs & OC Panel" endof
11 of " Experimental OC / Vcore / Clock" endof
12 of " [F6] PCIe, GeForce 6600 & NVMe" endof
13 of " GeForce 6600 (NV43) Probe & VRAM" endof
14 of " PCIe NVMe Driver (nvme_disk.fth)" endof
15 of " [F7] Net Mux & OFCV Vault" endof
16 of " OFC-Link UDP:4242/4243 & Telnet:23" endof
17 of " SSH Plugin & OFCV Vault (S/PDIF Parked)" endof
18 of " Controls, Search & Known Limits" endof
19 of " Keyboard Shortcuts & README Search" endof
1a of " Opt-In USB HID Mouse ([P])" endof
1b of " Known Limit: OF 5.2.7f1 70ms Pause" endof
1c of " Roadmap: Pending & Skipped Scope" endof
drop " " 0 endcase ;
: _rm_stxt ( id -- a l ) case
0 of " [TESTED]" endof
1 of " [TESTED]" endof
2 of " [TESTED]" endof
3 of " [TESTED]" endof
4 of " [TESTED]" endof
5 of " [TESTED]" endof
6 of " [PARKED]" endof
7 of " [PARTIAL]" endof
8 of " [PARTIAL]" endof
9 of " [PARTIAL]" endof
a of " [PARTIAL]" endof
b of " [TESTED]" endof
c of " [TESTED]" endof
d of " [TESTED]" endof
e of " [READ-ONLY]" endof
f of " [PARTIAL]" endof
10 of " [LOCKED]" endof
11 of " [UNTESTED]" endof
12 of " [PARTIAL]" endof
13 of " [READ-ONLY]" endof
14 of " [UNTESTED]" endof
15 of " [PARTIAL]" endof
16 of " [TESTED]" endof
17 of " [UNTESTED]" endof
18 of " [TESTED]" endof
19 of " [TESTED]" endof
1a of " [UNTESTED]" endof
1b of " [READ-ONLY]" endof
1c of " [UNTESTED]" endof
drop " " 0 endcase ;
: _rm_scol ( id -- col ) case
0 of e6 endof
1 of e6 endof
2 of e6 endof
3 of e6 endof
4 of e6 endof
5 of e6 endof
6 of ea endof
7 of e7 endof
8 of e7 endof
9 of e7 endof
a of e7 endof
b of e6 endof
c of e6 endof
d of e6 endof
e of e5 endof
f of e7 endof
10 of e8 endof
11 of e7 endof
12 of e7 endof
13 of e5 endof
14 of e7 endof
15 of e7 endof
16 of e6 endof
17 of e7 endof
18 of e6 endof
19 of e6 endof
1a of e7 endof
1b of e5 endof
1c of e7 endof
e9 swap endcase ;
: _rm_sdot ( id -- a l ) case
0 of " T" endof
1 of " T" endof
2 of " T" endof
3 of " T" endof
4 of " T" endof
5 of " T" endof
6 of " K" endof
7 of " P" endof
8 of " P" endof
9 of " P" endof
a of " P" endof
b of " T" endof
c of " T" endof
d of " T" endof
e of " R" endof
f of " P" endof
10 of " L" endof
11 of " U" endof
12 of " P" endof
13 of " R" endof
14 of " U" endof
15 of " P" endof
16 of " T" endof
17 of " U" endof
18 of " T" endof
19 of " T" endof
1a of " U" endof
1b of " R" endof
1c of " U" endof
drop " " 0 endcase ;
: _rm_kw ( id -- a l ) case
0 of " overview architecture safety thermal smu shasta" endof
1 of " boot stage0 nvramrc reboot thermal guard 1.25ghz" endof
2 of " smu gpu doorbell shasta mac-io gpio10 gpio05 pcie" endof
3 of " f1 system dtmap device tree topology inspector" endof
4 of " inspector partial redraw 6ms phandle compat" endof
5 of " smu m16c pump rpm fan door overtemp satn b0 b2" endof
6 of " 3d wireframe crystal terrain matrix parked 703fps" endof
7 of " f2 boot picker menu scoped keys enter auto" endof
8 of " osx 10.5.8 10.8.5 mac-boot hd3 hd4 ofc1 tbxi" endof
9 of " nvme ndrv dual display open firmware telnet 23" endof
a of " args verbose normal single user safe timeout tmo" endof
b of " f3 thermal cooling guard scom fans lcs pump" endof
c of " scom powertune 0x80035469 1.25ghz pcr 0x0aa001" endof
d of " fans fan-speed-cmd pumps 6 7 lcs delphi" endof
e of " f4 memory ram spd u4 dimm pci hole 6gb" endof
f of " mem_f2 u4_spd i2c 0xa0 0xae keywest retag" endof
10 of " f5 cpu oc overclock vcore pulsar2 satn locked" endof
11 of " experimental oc5-unlocked vcore 0x30 0x31 pulsar" endof
12 of " f6 pcie gpu nv43 geforce 6600 nvme bar0 bar1" endof
13 of " nv43 bar0 l@ endianness pcrtc0 raster vsync" endof
14 of " nvme disk fcode 512b 4096b m.2 loader" endof
15 of " f7 net mux udp 4242 4243 telnet 23 ssh vault" endof
16 of " udp 4242 4243 ofc1 telnet 23 arp mux" endof
17 of " ssh 22 ofcv vault panic spdif parked" endof
18 of " controls keyboard arrows mouse search limits" endof
19 of " hotkeys shortcuts space tab f1 f8 esc search /" endof
1a of " mouse hid usb [p] ofc_bios_mouse cursor click" endof
1b of " hiccup pause stutter 70ms interrupt usb alarm" endof
1c of " roadmap todo pending skipped usb manager" endof
drop " " 0 endcase ;
: _rm_revis ( -- ) 0 to _rm_vn
1d 0 do i _rm_par dup -1 = if drop
i _rm_vn _rm_vis! _rm_vn 1+ to _rm_vn
else _rm_exp@ if i _rm_vn _rm_vis! _rm_vn 1+ to _rm_vn then
then loop
_rm_vn 0> if _rm_cur _rm_vn 1- min to _rm_cur else 0 to _rm_cur
then ;
: _rm_rpos ( id -- r|-1 ) -1 swap _rm_vn 0 do
dup i _rm_vis@ = if swap drop i swap leave then loop drop ;
: _rm_selid ( -- id ) _rm_vn 0> if _rm_cur _rm_vis@ else 0 then ;
: _rm_sync _rm_cur _rm_top < if _rm_cur to _rm_top then
_rm_cur _rm_top 11 + > if _rm_cur 11 - to _rm_top then ;
: rm-top? ( -- f ) _rm_cur 0= ;
: rm-l? ( -- f ) _rm_selid dup _rm_par -1 = if _rm_exp@ 0= else
drop 0 then ;
: rm-r? ( -- f ) _rm_selid dup _rm_par -1 = if _rm_exp@ else
drop 1 then ;
: _rm_lc ( c -- c' ) dup 41 >= over 5a <= and if 20 + then ;
: _rm_eqi ( a1 a2 len -- f ) 0 ?do
over i + c@ _rm_lc over i + c@ _rm_lc <> if 2drop unloop 0 exit
then loop 2drop 1 ;
: _rm_sub ( hay-a hay-l -- f ) _rm_ql 0= if 2drop 0 exit then
dup _rm_ql < if 2drop 0 exit then
_rm_ql - 1+ 0 do dup i + _rm_qb _rm_ql _rm_eqi
if drop unloop 1 exit then loop drop 0 ;
: _rm_hit? ( id -- f ) 0 to _rm_fnd
dup _rm_title _rm_sub if 1 to _rm_fnd then
dup _rm_tlbl _rm_sub if 1 to _rm_fnd then
dup _rm_stxt _rm_sub if 1 to _rm_fnd then
_rm_kw _rm_sub if 1 to _rm_fnd then _rm_fnd ;
: _rm_runsrch ( -- ) 0 to _rm_mn _rm_buf 40 + 20 erase
_rm_ql 0= if _rm_revis exit then
_rm_buf 20 erase
1d 0 do i _rm_hit? if 1 i _rm_mf!
i _rm_mn _rm_ml! _rm_mn 1+ to _rm_mn
i _rm_par dup -1 <> if 1 swap _rm_exp! else drop then
then loop _rm_revis
_rm_mn 0> if 0 to _rm_mi 0 _rm_ml@ _rm_rpos dup -1 <> if
to _rm_cur 0 to _rm_sc _rm_sync else drop then then ;
: _rm_sec ( lbl-a l col -- ) _rm_dl _rm_sc >= _rm_dl _rm_sc - 13 <
and if _rm_dl _rm_sc - 14 * _rm_dy + to _rm_tmp
_rm_rx c + _rm_tmp 38 + rot ed _rm_str
else drop 2drop then _rm_dl 1+ to _rm_dl ;
: _rm_bl ( a l col -- ) _rm_dl _rm_sc >= _rm_dl _rm_sc - 13 <
and if _rm_dl _rm_sc - 14 * _rm_dy + to _rm_tmp
_rm_rx 14 + _rm_tmp 38 + rot ed _rm_str
else drop 2drop then _rm_dl 1+ to _rm_dl ;
: _rm_b0
" WHAT IT DOES:" e9 _rm_sec
" Open Firmware crawler BIOS shell for Power Mac G5" e9 _rm_bl
" Quad (PowerMac11,2) with live telemetry & net mux." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Use F1..F8 or arrows; [/] searches all 29 entries." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" 6/6+ clean warm reboots; UDP:4242, 1280x800 CLUT." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Multi-Mac (G4/iMac G5/12,1) untested on v2.2.0." e7 _rm_bl ;
: _rm_b1
" WHAT IT DOES:" e9 _rm_sec
" NVRAM Stage-0 loads /ofc_boot.fth from disk." e9 _rm_bl
" OS X guard holds 1.25 GHz if sensor temp=None." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" ofc_safe_reboot.py gates warm reset <= 62.0 C." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" 7/7 clean warm reboots with /tmp/ofc_lock_125ghz." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Cold AC recovery required if CHECKSTOP trips." e7 _rm_bl ;
: _rm_b2
" WHAT IT DOES:" e9 _rm_sec
" SMU (/smu@0, Renesas M16C/62) is NOT on the GPU." e9 _rm_bl
" Doorbell & IRQ are on Shasta mac-io/gpio@50:" e9 _rm_bl
"   smu-doorbell@12 (gpio10, MPIC IRQ 0x35)" e9 _rm_bl
"   smu-interrupt@d (gpio05, MPIC IRQ 0x30)" e9 _rm_bl
" GPU sits alone on U4 PCIe x16 (no GPU->SMU link)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Inspect node [7] in [F1] System for live state." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Verified live in PowerMac11,2 OF device tree." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" SMU DMA mailbox uses DRAM via U4/HT, not GPU." e7 _rm_bl ;
: _rm_b3
" WHAT IT DOES:" e9 _rm_sec
" Interactive 10-node PowerMac11,2 block diagram" e9 _rm_bl
" with live OF phandle/property/SMU/MC inspector." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Arrows move 2D; Up on CPUs [0]/[1] hits tab bar." ef _rm_bl
" Left/Right edges wrap cleanly to [F8] / [F2]." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" 54/54 live nav matrix PASS (depth=0 every call)." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" USB HID physical key feel after v2.2.0 unverified." e7 _rm_bl ;
: _rm_b4
" WHAT IT DOES:" e9 _rm_sec
" Full-height right panel shows name, type, compat," e9 _rm_bl
" RAM MB, SATN A0/B0 temps, and live [7]/[9] views." e9 _rm_bl
" Only old+new node redraws on move (~6 ms)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Select any node [0..9] using arrow keys." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Verified live on Quad; [9] shows MC / OFC-Link." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Non-Quad node paths (G4/iMac) fall back safely." e7 _rm_bl ;
: _rm_b5
" WHAT IT DOES:" e9 _rm_sec
" Shows Shasta gpio@50 DB/IRQ, Pump #6 RPM, air" e9 _rm_bl
" fans #2..#5/#8, door/OVT switches, SATN A0/B0." e9 _rm_bl
" Blocking I2C polling moved to [F3] 250ms RR loop." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Navigate to [7] in [F1]; refresh data on [F3]." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" 0 ms stall on [F1] (was 1,333 ms every 2.0 s)." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Does NOT poll Pump #7 on dual-pump unless on [F3]." e7 _rm_bl ;
: _rm_b6
" WHAT IT DOES:" e9 _rm_sec
" ofc_bios_3d.fth remains in repo but is NOT loaded," e9 _rm_bl
" drawn, or ticked in v2.2.0 per operator request." e9 _rm_bl
" Pure Forth blit hit 703.3 FPS (8-byte aligned)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Kept as parked module for future GPU/VSync work." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" 64/64 ForthVM parity, 0 OOB, 703.3 FPS measured." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Disabled in v2.2.0; [G] hotkey is now a no-op." e7 _rm_bl ;
: _rm_b7
" WHAT IT DOES:" e9 _rm_sec
" 2-column boot menu [1..7]. Number keys ONLY fire" e9 _rm_bl
" boot when [F2] is active (prevents stray boots)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Up/Down/Left/Right select card; Enter boots it." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" [1] mac-boot & 14/14 [F2] nav matrix PASS live." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Auto-boot ignores [2] if NVRAM targets hd:4." e7 _rm_bl ;
: _rm_b8
" WHAT IT DOES:" e9 _rm_sec
" [1] runs mac-boot (NVRAM boot-device)." e9 _rm_bl
" [2] scans hd:2..9 for ofc-release.json, sets" e9 _rm_bl
" AAPL,debug-scc + boot-args, then $boot." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [1] or [2] on [F2], or wait for timeout." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" [1] boots 10.5.8; [2] boots 10.8.5 OFC2-RC1." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" [2] path scan & 10.5.8 dual-boot untested v2.2.0." e7 _rm_bl ;
: _rm_b9
" WHAT IT DOES:" e9 _rm_sec
" [3] loads nvme_disk.fth + xnu_bridge (PCIe NVMe)." e9 _rm_bl
" [4] safe dual-display IOBootNDRV (0x97F00000)." e9 _rm_bl
" [6] exits cleanly to Open Firmware 0 > prompt." e9 _rm_bl
" [7] starts ROM Telnet using dynamic _ob_lip IP." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [3], [4], [6], or [7] while on [F2]." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Dynamic _b2_tstr verified: enet:telnet,.200." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" [3] needs M.2 hardware; [4] unverified on v2.2.0." e7 _rm_bl ;
: _rm_ba
" WHAT IT DOES:" e9 _rm_sec
" [A] cycles: Verbose (-v fn=1), Normal, Single (-s)," e9 _rm_bl
" and Safe Mode (-v -x fn=1)." e9 _rm_bl
" [T] cycles auto-boot countdown: 12s -> 30s -> OFF." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [A] or [T] while on [F2] Boot tab." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Offline unit tests verify -x fn=1 & OFF=0 guard." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Live boot test of Single/Safe modes pending." e7 _rm_bl ;
: _rm_bb
" WHAT IT DOES:" e9 _rm_sec
" Live fan RPMs, switches, and SATN A0/B0 diode" e9 _rm_bl
" temps/volts/current polled 1 item per 250 ms." e9 _rm_bl
" Air fans #0..#5/#8 set to MAX on PowerMac11,2." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Switch to [F3] to start live round-robin polling." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" 1.25 GHz SCOM + MAX air fans verified live." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Pump #6/#7 writes strictly forbidden by auditor." e7 _rm_bl ;
: _rm_bc
" WHAT IT DOES:" e9 _rm_sec
" Clamps PPC970MP PCR (SCOM 0x0AA001) to 1.25 GHz" e9 _rm_bl
" in Open Firmware to protect aging Delphi LCS." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Applied automatically at boot on PowerMac11,2." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Verified live (0x80035469) across 7+ reboots." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Card A still runs ~72-85 C spinning in OF loop." e7 _rm_bl ;
: _rm_bd
" WHAT IT DOES:" e9 _rm_sec
" Single allowlisted _b2_fsc wrapper boosts air" e9 _rm_bl
" fans #0..#5 and #8 only. Pumps #6/#7 untouched." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" View live RPMs on [F3] or [F1] node [7]." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Static auditor forbids fan IDs 6/7 in _b2_fset." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" No runtime fan curve editor in OFC-BIOS yet." e7 _rm_bl ;
: _rm_be
" WHAT IT DOES:" e9 _rm_sec
" Parses 12-byte /memory@0 reg entries (PCI hole" e9 _rm_bl
" aware) & /options ram-size; lazy-loads SPD tools." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [M] to load ofc_bios_mem_f2 + ofc_u4_spd." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Reports 6,144 MB (0x1800) accurately on Quad." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" RAM training for untrained slots not in OF yet." e7 _rm_bl ;
: _rm_bf
" WHAT IT DOES:" e9 _rm_sec
" Reads U4 memory controller regs 0xF8002200..2230" e9 _rm_bl
" and KeyWest I2C SPD EEPROMs (0xA0..0xAE)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [M] (loads mem_f2 + ofc_u4_spd, read-only)." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Audited PASS (0 errors, 0 collisions)." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Full interactive UI test on v2.2.0 still pending." e7 _rm_bl ;
: _rm_b10
" WHAT IT DOES:" e9 _rm_sec
" Shows read-only PVR, PIR, MSR, SCOM 0x0AA001 PCR." e9 _rm_bl
" Lazy-loads ofc_bios_oc_f5.fth (LOCKED by default)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [C] for extra read-only CPU info (cpu_f3)." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Read-only SPR display & default lock verified." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" OC/Vcore/Pulsar2/Fan writes UNTESTED & LOCKED." e7 _rm_bl ;
: _rm_b11
" WHAT IT DOES:" e9 _rm_sec
" UI stubs for PCR step, Pulsar2 clock, SATN Vcore" e9 _rm_bl
" (0x30/0x31), and SMU fan override. Default OFF." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" No writes run unless user explicitly unlocks." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Static safety auditor blocks live writes." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" WARNING: untested on real hardware; risk of trip." e7 _rm_bl ;
: _rm_b12
" WHAT IT DOES:" e9 _rm_sec
" Lists PCIe/GPU/HT/GbE status, IOBootNDRV dual" e9 _rm_bl
" display address, and NVMe driver loader." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [N] on [F6] to load nvme_disk.fth." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Redraw 46 ms; NV43 BAR0/BAR1 dumped read-only." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Physical M.2 NVMe & IOBootNDRV boot untested." e7 _rm_bl ;
: _rm_b13
" WHAT IT DOES:" e9 _rm_sec
" ofc_nv43_probe.fth reads NV_PMC_BOOT_0 (0x043100A4)," e9 _rm_bl
" ENABLE, PFIFO, and PCRTC0/1 RASTER 8 ms apart." e9 _rm_bl
" FirmWorks reads PCIe BAR0 LE32 via l@ (not rl@)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Load ofc_nv43_probe.fth from OF/UDP:4242." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Verified live on Quad (0 MMIO writes, ~60 Hz)." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" PCRTC0_START double-buffer flip not wired yet." e7 _rm_bl ;
: _rm_b14
" WHAT IT DOES:" e9 _rm_sec
" Pure-Forth NVMe 1.4 block driver + FCode binary" e9 _rm_bl
" (nvme_disk.fc) staged for PCIe M.2 adapters." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [N] on [F6] to load driver into OF dict." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Passes offline NVMe 1.4 sim (512 B & 4096 B)." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" No physical M.2 card tested; OS X kext needed." e7 _rm_bl ;
: _rm_b15
" WHAT IT DOES:" e9 _rm_sec
" Cooperative ARP + UDP:4242 OFC-Link + Telnet:23" e9 _rm_bl
" mux + UDP:4243 log TX + SSH slot + OFCV vault." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [V] for Vault. S/PDIF [O] PARKED in RC1." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" UDP:4242 RPC & UDP:4243 broadcast verified live." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Telnet:23 & SSH:22 live sessions pending v2.2.0." e7 _rm_bl ;
: _rm_b16
" WHAT IT DOES:" e9 _rm_sec
" OFC1 ops: 1=PING, 2=MEM, 3=EVAL, 5=RESET." e9 _rm_bl
" op=0x8600 broadcasts log ring events on UDP:4243." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Connect via Mission Control or Python UDP RPC." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Live Quad PING/EVAL & Windows :4243 RX verified." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Host NetBoot daemon still needs restart when used." e7 _rm_bl ;
: _rm_b17
" WHAT IT DOES:" e9 _rm_sec
" ofc_ssh_load.fth reserves _nm_ssh_vec hook." e9 _rm_bl
" ofc_vault.fth reads/writes OFCV-guarded dumps." e9 _rm_bl
" Optical S/PDIF [O] PARKED (no RX detector yet)." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [V] (Vault) on [F7]." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" All modules pass static audit & OFCV magic check." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Live [V]/SSH:22 not tested yet on v2.2.0." e7 _rm_bl ;
: _rm_b18
" WHAT IT DOES:" e9 _rm_sec
" Unified keyboard navigation across [F1]..[F8]." e9 _rm_bl
" Tab bar focus shows top cyan highlight bar." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" See child entries for hotkeys & known OF limits." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" F-key poll takes 20 us; blind sleep removed." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Press [F8] anytime to revisit this README." e7 _rm_bl ;
: _rm_b19
" WHAT IT DOES:" e9 _rm_sec
" F1..F8 / Tab / L+R at edges: switch tabs." e9 _rm_bl
" Space: pause/resume auto-boot countdown." e9 _rm_bl
" README: [/] search, n/N next/prev, Esc clear," e9 _rm_bl
" Enter/Space expand, [e]/[c] all, [u]/[d] scroll." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Global: [M]Mem [C]CPU [N]NVMe [V]Vault [P]Mouse." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" F1/F2 arrow routing verified 54/54 live." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" README keys to be live-tested after flash." e7 _rm_bl ;
: _rm_b1a
" WHAT IT DOES:" e9 _rm_sec
" ofc_bios_mouse.fth is NOT auto-loaded at boot;" e9 _rm_bl
" opt-in via [P] to avoid cold-boot USB stalls." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Press [P] after BIOS loads to init USB cursor." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Static stack balance & catch-drops audited PASS." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Live click/cursor testing pending on v2.2.0." e7 _rm_bl ;
: _rm_b1b
" WHAT IT DOES:" e9 _rm_sec
" Apple OF 5.2.7f1 causes ~60-70 ms pauses every" e9 _rm_bl
" 2.5-3 s even inside an empty get-msecs loop." e9 _rm_bl
" Confirmed NOT caused by net mux, SMU, or 3D." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" No user action needed; harmless background IRQ." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Proven live: empty 4.0s loop hit 70ms (5 spikes)." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Cannot remove without replacing ROM IRQ handler." e7 _rm_bl ;
: _rm_b1c
" WHAT IT DOES:" e9 _rm_sec
" Skipped per user: Bootable USB Disk Manager." e9 _rm_bl
" Parked per user: 3D hardware wireframe engine." e9 _rm_bl
" HOW TO USE:" ef _rm_sec
" Pending: physical M.2 NVMe, [F5] OC bench," ef _rm_bl
" Telnet:23/SSH:22 live, PCRTC0 page-flip." ef _rm_bl
" TESTED (LIVE / SIM):" e6 _rm_sec
" Safe thermal reboot & [F1] SMU fix ready." e6 _rm_bl
" UNTESTED / NOTES:" e7 _rm_sec
" Multi-target G4/iMac G5 testing queued next." e7 _rm_bl ;
: _rm_body ( id -- ) case
0 of _rm_b0 endof
1 of _rm_b1 endof
2 of _rm_b2 endof
3 of _rm_b3 endof
4 of _rm_b4 endof
5 of _rm_b5 endof
6 of _rm_b6 endof
7 of _rm_b7 endof
8 of _rm_b8 endof
9 of _rm_b9 endof
a of _rm_ba endof
b of _rm_bb endof
c of _rm_bc endof
d of _rm_bd endof
e of _rm_be endof
f of _rm_bf endof
10 of _rm_b10 endof
11 of _rm_b11 endof
12 of _rm_b12 endof
13 of _rm_b13 endof
14 of _rm_b14 endof
15 of _rm_b15 endof
16 of _rm_b16 endof
17 of _rm_b17 endof
18 of _rm_b18 endof
19 of _rm_b19 endof
1a of _rm_b1a endof
1b of _rm_b1b endof
1c of _rm_b1c endof
endcase ;
: _rm_draw_tree e4 ed _rm_tx _rm_ty _rm_tw 1c6 _rm_card
" SECTIONS / TREE" _rm_tx a + _rm_ty 8 + e5 ed _rm_str
e4 _rm_tx 6 + _rm_ty 1c + _rm_tw c - 1 _rm_rect
12 0 do _rm_top i + dup _rm_vn < if dup to _rm_tmp
_rm_vis@ to _rm_id _rm_ty 24 + i 16 * + to _rm_ex
_rm_tmp _rm_cur = if e3 else ed then to _rm_bg
_rm_tmp _rm_cur = if e5 _rm_tx 4 + _rm_ex _rm_tw 8 - 14
_rm_rect e3 _rm_tx 8 + _rm_ex _rm_tw 10 - 14 _rm_rect then
_rm_id _rm_mf@ if e7 else _rm_id _rm_par -1 = if e9 else
_rm_id _rm_scol then then to _rm_fg
_rm_id _rm_par -1 = if
_rm_id _rm_exp@ if " [-]" else " [+]" then
_rm_tx a + _rm_ex 4 + e5 _rm_bg _rm_str
_rm_id _rm_tlbl _rm_tx 26 + _rm_ex 4 + _rm_fg _rm_bg _rm_str
else " |-" _rm_tx 12 + _rm_ex 4 + ea _rm_bg _rm_str
_rm_id _rm_sdot _rm_tx 26 + _rm_ex 4 + _rm_id _rm_scol _rm_bg
_rm_str _rm_id _rm_tlbl _rm_tx 36 + _rm_ex 4 + _rm_fg _rm_bg
_rm_str then else drop then loop ;
: _rm_draw_det e4 ed _rm_rx _rm_ty _rm_rw 1c6 _rm_card
_rm_selid to _rm_id _rm_id _rm_title
_rm_rx c + _rm_ty a + e5 ed _rm_str
_rm_id _rm_stxt _rm_rx _rm_rw + 74 - _rm_ty a +
_rm_id _rm_scol ed _rm_str
e4 _rm_rx 6 + _rm_ty 20 + _rm_rw c - 1 _rm_rect
0 to _rm_dl _rm_ty to _rm_dy _rm_id _rm_body
_rm_dl 13 > if
" [u/d]Scroll" _rm_rx _rm_rw + 68 - _rm_ty 1b0 + ea ed _rm_str
then ;
: _rm_draw_bar e4 e1 _rm_tx _rm_ty 1d0 + _rm_cw 14 - 22 _rm_card
_rm_sm if
" SEARCH:" _rm_tx c + _rm_ty 1da + e5 e1 _rm_str
_rm_qb _rm_ql _rm_tx 52 + _rm_ty 1da + e9 e1 _rm_str
" _" _rm_tx 52 + _rm_ql 6 * + _rm_ty 1da + e7 e1 _rm_str
" [Enter]Find [Esc]Cancel" _rm_tx _rm_cw + e8 - _rm_ty 1da +
ea e1 _rm_str exit then
_rm_ql 0> if
" FIND:" _rm_tx c + _rm_ty 1da + e5 e1 _rm_str
_rm_qb _rm_ql _rm_tx 3e + _rm_ty 1da + e7 e1 _rm_str
_rm_mn 0> if
" HIT:" _rm_tx 118 + _rm_ty 1da + e6 e1 _rm_str
_rm_mi 1+ _rm_dec _rm_tx 144 + _rm_ty 1da + e6 e1 _rm_str
" /" _rm_tx 15c + _rm_ty 1da + ea e1 _rm_str
_rm_mn _rm_dec _rm_tx 16c + _rm_ty 1da + e6 e1 _rm_str
else " NO MATCH" _rm_tx 118 + _rm_ty 1da + e8 e1 _rm_str then
" [n/N]Next/Prev [/]New [Esc]Clr"
_rm_tx _rm_cw + 128 - _rm_ty 1da + ea e1 _rm_str exit then
" [/]Search [Ent/Spc]Open [e/c]All [u/d]Scroll [Arr]Nav"
_rm_tx c + _rm_ty 1da + ea e1 _rm_str ;
: rm-draw ( -- ) _rm_geo _rm_fb 0= if exit then
_rm_buf 0= if exit then _rm_draw_tree _rm_draw_det _rm_draw_bar ;
: _rm_toggle _rm_selid dup _rm_par -1 = if
dup _rm_exp@ 0= swap _rm_exp! _rm_revis else drop then ;
: _rm_jmp ( delta -- ) _rm_mn 0= if drop exit then
_rm_mi + _rm_mn + _rm_mn mod to _rm_mi
_rm_mi _rm_ml@ _rm_rpos dup -1 <> if to _rm_cur 0 to _rm_sc
_rm_sync else drop then ;
: rm-nav ( dir -- ) _rm_buf 0= if drop exit then case
0 of _rm_cur 0> if _rm_cur 1- to _rm_cur 0 to _rm_sc _rm_sync
then endof
1 of _rm_cur 1+ _rm_vn < if _rm_cur 1+ to _rm_cur 0 to _rm_sc
_rm_sync then endof
2 of _rm_selid dup _rm_par -1 = if 0 swap _rm_exp! _rm_revis
else _rm_par _rm_rpos dup -1 <> if to _rm_cur 0 to _rm_sc
_rm_sync else drop then then endof
3 of _rm_selid dup _rm_par -1 = if 1 swap _rm_exp! _rm_revis
else drop then endof endcase _rm_fb if rm-draw then ;
: _rm_setall ( f -- ) 0 to _rm_tmp
1d 0 do i _rm_par -1 = if dup i _rm_exp! then loop
drop _rm_revis 0 to _rm_cur 0 to _rm_top 0 to _rm_sc ;
: _rm_skey ( k -- 1 ) dup 1b = if drop 0 to _rm_sm 0 to _rm_ql
_rm_runsrch rm-draw 1 exit then
dup d = over a = or if drop 0 to _rm_sm _rm_runsrch rm-draw
1 exit then
dup 8 = over 7f = or if drop _rm_ql 0> if _rm_ql 1- to _rm_ql
_rm_runsrch then rm-draw 1 exit then
dup 20 >= over 7e <= and if _rm_ql 18 < if
_rm_qb _rm_ql + c! _rm_ql 1+ to _rm_ql _rm_runsrch
else drop then rm-draw 1 exit then drop 1 ;
: rm-key ( k -- f ) _rm_buf 0= if drop 0 exit then
_rm_sm if _rm_skey exit then case
2f of 1 to _rm_sm 0 to _rm_ql _rm_runsrch rm-draw 1 endof
d of _rm_toggle rm-draw 1 endof
a of _rm_toggle rm-draw 1 endof
20 of _rm_toggle rm-draw 1 endof
65 of 1 _rm_setall rm-draw 1 endof
45 of 1 _rm_setall rm-draw 1 endof
63 of 0 _rm_setall rm-draw 1 endof
43 of 0 _rm_setall rm-draw 1 endof
6e of 1 _rm_jmp rm-draw 1 endof
4e of -1 _rm_jmp rm-draw 1 endof
75 of _rm_sc 3 - 0 max to _rm_sc rm-draw 1 endof
55 of _rm_sc 3 - 0 max to _rm_sc rm-draw 1 endof
64 of _rm_sc 3 + 10 min to _rm_sc rm-draw 1 endof
44 of _rm_sc 3 + 10 min to _rm_sc rm-draw 1 endof
1b of _rm_ql 0> if 0 to _rm_ql _rm_runsrch rm-draw 1 else 0 then
endof 0 swap endcase ;
: rm-init ( -- ) _rm_buf 0= if c0 alloc-mem to _rm_buf then
_rm_buf c0 erase _rm_bind _rm_geo
0 to _rm_ql 0 to _rm_sm 0 to _rm_mn 0 to _rm_mi
0 to _rm_cur 0 to _rm_top 0 to _rm_sc _rm_revis ;
: rm-free ( -- ) _rm_buf ?dup if c0 free-mem 0 to _rm_buf then ;
