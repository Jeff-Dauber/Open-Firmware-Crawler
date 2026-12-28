\ ofc_nv43_probe.fth -- Read-Only GeForce 6600 (NV43) BAR0/PCRTC/PFIFO Probe
\ Target: PowerMac11,2 Open Firmware 5.2.7f1 (ZERO MMIO writes; l@ ONLY!)
\ Purpose: Verify BAR0/BAR1, NV_PMC_BOOT_0, NV_PMC_ENABLE, PFIFO state, and
\          live 60 Hz scanline counter (NV_PCRTC_RASTER) for tear-free flip.

hex

0 value _nv_b0 0 value _nv_b1 0 value _nv_ph 0 value _nv_va
0 value _nv_r0 0 value _nv_r1 0 value _nv_h0 0 value _nv_h1

: _nv_find ( -- ok? )
  " /pci@0,f0000000/NVDA,Parent@0" find-package if to _nv_ph 1 exit then
  " /pci@0,f0000000/display@0" find-package if to _nv_ph 1 exit then
  0 ;

: _nv_bars ( -- )
  0 to _nv_b0 0 to _nv_b1 _nv_ph 0= if exit then
  " assigned-addresses" _nv_ph get-package-property 0= if
    begin dup 14 >= while
      over l@ ff and dup 10 = if
        drop over 8 + l@ to _nv_b0
      else 14 = if
        over 8 + l@ to _nv_b1
      then then
      14 /string
    repeat 2drop
  then ;

: _nv_map ( phys -- va )
  f5e00000 4000 28 do-map f5e00000 ;

: _nv_unmap ( -- )
  f5e00000 4000 do-unmap ;

: _nv_rd ( off -- val )
  _nv_va + l@ ;

: _nv_pr ( a l val -- )
  -rot type " =0x" type u. cr ;

: ofc-nv43-probe ( -- )
  _nv_find 0= if " [NV43] node not found" type cr exit then
  _nv_bars
  _nv_b0 0= if " [NV43] BAR0=0 (abort)" type cr exit then
  " [NV43] BAR0" _nv_b0 _nv_pr
  " [NV43] BAR1" _nv_b1 _nv_pr
  \ Page 0: PMC + PFIFO (BAR0 + 0x000000, read-only)
  _nv_b0 _nv_map to _nv_va
  0000 _nv_rd dup " NV_PMC_BOOT_0" rot _nv_pr
  " NV_PMC_ENABLE"    0200 _nv_rd _nv_pr
  " NV_PFIFO_CACHES"  2000 _nv_rd _nv_pr
  " NV_PFIFO_MODE"    2504 _nv_rd _nv_pr
  _nv_unmap
  14 rshift ff and 43 <> if
    " [NV43] Not NV43 chip ID; skipping PCRTC map." type cr exit
  then
  \ Page 1: PCRTC0 + PCRTC1 (BAR0 + 0x600000, read-only)
  _nv_b0 600000 + _nv_map to _nv_va
  " PCRTC0_START"     0800 _nv_rd _nv_pr
  " PCRTC0_CONFIG"    0804 _nv_rd _nv_pr
  0808 _nv_rd to _nv_r0 8 ms 0808 _nv_rd to _nv_r1
  " PCRTC0_RASTER_T0" _nv_r0 _nv_pr
  " PCRTC0_RASTER_T1" _nv_r1 _nv_pr
  " PCRTC1_START"     2800 _nv_rd _nv_pr
  " PCRTC1_CONFIG"    2804 _nv_rd _nv_pr
  2808 _nv_rd to _nv_h0 8 ms 2808 _nv_rd to _nv_h1
  " PCRTC1_RASTER_T0" _nv_h0 _nv_pr
  " PCRTC1_RASTER_T1" _nv_h1 _nv_pr
  _nv_unmap
  " [NV43] READ-ONLY probe complete (0 writes)." type cr ;
