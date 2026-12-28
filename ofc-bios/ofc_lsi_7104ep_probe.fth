\ ofc_lsi_7104ep_probe.fth -- LSI7104EP-LC (pci1000,646) Slot 3 Probe
\ Public: lsi-find lsi-rom-info lsi-rom-dump lsi-mpt-regs lsi-probe
\ Safe & cable-free: restores CMD/ROM BAR; ZERO flash writes.
hex
0 value _lsi_ht 0 value _lsi_cfg 0 value _lsi_ven 0 value _lsi_dev
0 value _lsi_bar0 0 value _lsi_bar1 0 value _lsi_bar2 0 value _lsi_bar3
0 value _lsi_bar4 0 value _lsi_bar5 0 value _lsi_orom 0 value _lsi_ocmd
0 value _lsi_va 0 value _lsi_off 0 value _lsi_pcir 0 value _lsi_len
0 value _lsi_img 0 value _lsi_ct 0 value _lsi_last 0 value _lsi_rpa
0 value _lsi_dst 0 value _lsi_cnt
: _lsi_open _lsi_ht if exit then
" /ht@0,f2000000" ['] open-dev catch if 2drop 0 then dup 0= if
drop " /ht@0" ['] open-dev catch if 2drop 0 then then to _lsi_ht ;
: _lsi_c@ ( off -- val )
_lsi_ht 0= if drop ffffffff exit then
_lsi_cfg + " config-l@" _lsi_ht $call-method ;
: _lsi_c! ( val off -- )
_lsi_ht 0= if 2drop exit then
_lsi_cfg + " config-l!" _lsi_ht $call-method ;
: _lsi_match? ( devid -- flag )
dup 646 = over 640 = or over 642 = or over 626 = or swap 622 = or ;
: _lsi_bars
10 _lsi_c@ to _lsi_bar0 14 _lsi_c@ to _lsi_bar1
18 _lsi_c@ to _lsi_bar2 1c _lsi_c@ to _lsi_bar3
20 _lsi_c@ to _lsi_bar4 24 _lsi_c@ to _lsi_bar5
cr " [LSI] FOUND cfg=0x" type _lsi_cfg u. " ven=0x" type _lsi_ven u.
" dev=0x" type _lsi_dev u. cr
"   BAR0=" type _lsi_bar0 u. " BAR1=" type _lsi_bar1 u.
" BAR2=" type _lsi_bar2 u. cr
"   BAR3=" type _lsi_bar3 u. " BAR4=" type _lsi_bar4 u.
" BAR5=" type _lsi_bar5 u. cr
"   LSTS(+0x60)=" type 60 _lsi_c@ u. " (+0x88)=" type 88 _lsi_c@ u. cr
;
\ Probe HT2100 PCIe buses 0x06..0x0C dev 0 fn 0 (incl. Slot 3 x8)
: lsi-find ( -- found? )
_lsi_open 0 to _lsi_cfg 0 to _lsi_ven 0 to _lsi_dev
_lsi_ht 0= if " [LSI] No /ht@0 handle" type cr false exit then
d 6 do
  i 10 lshift to _lsi_cfg
  0 _lsi_c@ dup ffff and to _lsi_ven 10 rshift to _lsi_dev
  _lsi_ven 1000 = _lsi_dev _lsi_match? and if
    _lsi_bars true unloop exit
  then
loop
" [LSI] No pci1000,0646/0640/0642/0626/0622 in buses 6..C" type cr
0 to _lsi_cfg false ;
\ Safe 64KB MMIO map/unmap helpers (do-map mode 0x28 = CI+G)
: _lsi_map ( pa size -- va ok? )
over swap 28 do-map dup cpeek if drop true else drop 0 false then ;
: _lsi_unmap ( va size -- ) over if unmap else 2drop then ;
\ Inspect Expansion ROM BAR (+0x30) and walk 0x55AA / PCIR multi-images
: _lsi_rom_en ( -- ok? )
30 _lsi_c@ to _lsi_orom 4 _lsi_c@ to _lsi_ocmd
_lsi_orom fffff800 and to _lsi_rpa
_lsi_rpa 0= if " [LSI-ROM] ROM BAR=0 (unassigned)" type cr false exit
then
_lsi_rpa 1 or 30 _lsi_c! _lsi_ocmd 2 or 4 _lsi_c! true ;
: _lsi_rom_rest ( -- )
_lsi_orom 30 _lsi_c! _lsi_ocmd 4 _lsi_c! ;
: lsi-rom-info ( -- )
_lsi_cfg 0= if lsi-find 0= if exit then then
_lsi_rom_en 0= if exit then
_lsi_rpa 20000 _lsi_map 0= if
  " [LSI-ROM] cpeek failed on ROM BAR" type cr _lsi_rom_rest exit
then
to _lsi_va 0 to _lsi_off 0 to _lsi_img
begin _lsi_off 20000 < while
  _lsi_va _lsi_off + 2c@-le 55aa = if
    _lsi_va _lsi_off + 18 + 2c@-le to _lsi_pcir
    _lsi_va _lsi_off + _lsi_pcir + 4c@-be 50434952 = if
      _lsi_va _lsi_off + _lsi_pcir + 10 + 2c@-le 9 lshift to _lsi_len
      _lsi_va _lsi_off + _lsi_pcir + 14 + c@ to _lsi_ct
      _lsi_va _lsi_off + _lsi_pcir + 15 + c@ 80 and to _lsi_last
      " [LSI-ROM] img#" type _lsi_img u. " off=0x" type _lsi_off u.
      " len=0x" type _lsi_len u. " code_type=0x" type _lsi_ct u.
      _lsi_ct 1 = if " [FCODE!]" type then
      _lsi_ct 0 = if " [x86]" type then
      " last=" type _lsi_last 0<> u. cr
      _lsi_img 1+ to _lsi_img
      _lsi_last if _lsi_va 20000 _lsi_unmap _lsi_rom_rest exit then
      _lsi_len 0= if _lsi_va 20000 _lsi_unmap _lsi_rom_rest exit then
      _lsi_off _lsi_len + to _lsi_off
    else
      " [LSI-ROM] Bad PCIR sig @ off=0x" type _lsi_off u. cr
      _lsi_va 20000 _lsi_unmap _lsi_rom_rest exit
    then
  else
    _lsi_img 0= if " [LSI-ROM] No 0x55AA sig" type cr then
    _lsi_va 20000 _lsi_unmap _lsi_rom_rest exit
  then
repeat
_lsi_va 20000 _lsi_unmap _lsi_rom_rest ;
\ Copy N bytes of Expansion ROM into caller RW RAM buffer (safe/RO)
: lsi-rom-dump ( dst len -- copied )
to _lsi_cnt to _lsi_dst
_lsi_cfg 0= if lsi-find 0= if 0 exit then then
_lsi_rom_en 0= if 0 exit then
_lsi_rpa _lsi_cnt _lsi_map 0= if _lsi_rom_rest 0 exit then
to _lsi_va _lsi_va _lsi_dst _lsi_cnt move
_lsi_va _lsi_cnt _lsi_unmap _lsi_rom_rest _lsi_cnt ;
\ Read Fusion-MPT System Interface regs from BAR0/BAR1 (MEM BAR)
: lsi-mpt-regs ( -- )
_lsi_cfg 0= if lsi-find 0= if exit then then
_lsi_bar0 1 and if _lsi_bar1 else _lsi_bar0 then fffffff0 and
dup 0= if drop " [LSI-MPT] No MEM BAR" type cr exit then
1000 _lsi_map 0= if " [LSI-MPT] cpeek failed" type cr exit then
to _lsi_va
" [LSI-MPT] Fusion-MPT Regs (BAR va=0x" type _lsi_va u. " ):" type cr
"   Doorbell   (+0x00)=" type _lsi_va rl@ u. cr
"   WriteSeq   (+0x04)=" type _lsi_va 4 + rl@ u. cr
"   HostDiag   (+0x08)=" type _lsi_va 8 + rl@ u. cr
"   HostIntSts (+0x30)=" type _lsi_va 30 + rl@ u. cr
"   HostIntMsk (+0x34)=" type _lsi_va 34 + rl@ u. cr
_lsi_va 1000 _lsi_unmap ;
: lsi-probe ( -- )
lsi-find if lsi-rom-info lsi-mpt-regs then ;
