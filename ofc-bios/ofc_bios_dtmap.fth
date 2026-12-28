\ ofc_bios_dtmap.fth -- OFC-BIOS v2.1 Interactive DT & Host Map
\ Public: dtm-sel, dtm-init, dtm-draw, dtm-insp, dtm-nav
hex
0 value dtm-sel
0 value _dtm_buf 0 value _dtm_pls 0 value _dtm_x0 0 value _dtm_y0
0 value _dtm_ix 0 value _dtm_iy 0 value _dtm_ox 0 value _dtm_by
0 value _dtm_cw 0 value _dtm_fb 0 value _dtm_nx 0 value _dtm_ny
0 value _dtm_nw 0 value _dtm_nh 0 value _dtm_id 0 value _dtm_bg
0 value _dtm_ph 0 value _dtm_v1 0 value _dtm_v2 0 value _dtm_v3
0 value _dtm_vc 0 value _dtm_vr 0 value _dtm_vs 0 value _dtm_vd
0 value _dtm_vh 0 value _dtm_vo 0 value _dtm_vb 0 value _dtm_vw
0 value _dtm_vf 0 value _dtm_vm 0 value _dtm_vta 0 value _dtm_vtb
0 value _dtm_vrx 0 value _dtm_vtx 0 value _dtm_vur 0 value _dtm_vut
0 value _dtm_vtr 0 value _dtm_vtt 0 value _dtm_vip 0 value _dtm_vnm
0 value _dtm_vf2 0 value _dtm_vf3 0 value _dtm_vf4 0 value _dtm_vf5
0 value _dtm_vf6 0 value _dtm_vf8 0 value _dtm_vsw
: _dtm_f ( adr len -- xt|0 ) $find if else 2drop 0 then ;
: _dtm_xv ( xt -- val ) ?dup if execute else 0 then ;
: _dtm_bind
" _card" _dtm_f to _dtm_vc " _rect" _dtm_f to _dtm_vr
" _str" _dtm_f to _dtm_vs " _sdec" _dtm_f to _dtm_vd
" _s0x8" _dtm_f to _dtm_vh " _ob_ox" _dtm_f to _dtm_vo
" _ob_by" _dtm_f to _dtm_vb " _ob_cw" _dtm_f to _dtm_vw
" _ob_fbok" _dtm_f to _dtm_vf " _v12mb" _dtm_f to _dtm_vm
" _ta0" _dtm_f to _dtm_vta " _tb0" _dtm_f to _dtm_vtb
" _ob_rxn" _dtm_f to _dtm_vrx " _ob_txn" _dtm_f to _dtm_vtx
" _nm_urx" _dtm_f to _dtm_vur " _nm_utx" _dtm_f to _dtm_vut
" _nm_trx" _dtm_f to _dtm_vtr " _nm_ttx" _dtm_f to _dtm_vtt
" _nm_rip" _dtm_f to _dtm_vip " _b2_nmp" _dtm_f to _dtm_vnm
" _fn2" _dtm_f to _dtm_vf2 " _fn3" _dtm_f to _dtm_vf3
" _fn4" _dtm_f to _dtm_vf4 " _fn5" _dtm_f to _dtm_vf5
" _fn6" _dtm_f to _dtm_vf6 " _fn8" _dtm_f to _dtm_vf8
" _swv" _dtm_f to _dtm_vsw ;
: _dtm_card _dtm_vc ?dup if execute else 2drop 2drop 2drop then ;
: _dtm_rect _dtm_vr ?dup if execute else 2drop 2drop drop then ;
: _dtm_str _dtm_vs ?dup if execute else 2drop 2drop 2drop then ;
: _dtm_dec _dtm_vd ?dup if execute else drop 0 0 then ;
: _dtm_hex _dtm_vh ?dup if execute else drop 0 0 then ;
: _dtm_geo
_dtm_vo _dtm_xv to _dtm_ox _dtm_vb _dtm_xv to _dtm_by
_dtm_vw _dtm_xv to _dtm_cw _dtm_vf _dtm_xv to _dtm_fb
_dtm_ox a + to _dtm_x0 _dtm_by 2c + to _dtm_y0
_dtm_ox _dtm_cw + 158 - to _dtm_ix _dtm_by 2c + to _dtm_iy ;
: _dtm_ph@ ( id -- ph ) 4 * _dtm_buf + l@ ;
: _dtm_ph! ( ph id -- ) 4 * _dtm_buf + l! ;
: _dtm_st@ ( id -- st ) 4 * _dtm_buf 28 + + l@ ;
: _dtm_st! ( st id -- ) 4 * _dtm_buf 28 + + l! ;
: _dtm_fp ( adr len -- ph ) ['] find-package catch if 2drop 0 exit
then 0= if 0 then ;
: _dtm_probe ( adr len id -- )
>r _dtm_fp dup r@ _dtm_ph! 0<> if 1 else 0 then r> _dtm_st! ;
: _dtm_cpus
" /cpus" _dtm_fp ?dup if child dup 0 _dtm_ph! dup if 1 0 _dtm_st!
peer dup 1 _dtm_ph! if 1 1 _dtm_st! then else drop then then ;
: _dtm_disp stdout @ ?dup if ['] ihandle>phandle catch if drop 0 then
dup 4 _dtm_ph! if 1 4 _dtm_st! then then ;
: dtm-init ( -- )
_dtm_buf 0= if 80 alloc-mem to _dtm_buf then _dtm_buf 80 erase
_dtm_bind _dtm_geo _dtm_cpus
" /u4@0,f8000000" 2 _dtm_probe
2 _dtm_st@ 0= if " /pci@0" 2 _dtm_probe then
" /memory@0" 3 _dtm_probe _dtm_disp
" /ht@0,f2000000" 5 _dtm_probe
" hd" 6 _dtm_probe " /smu@0" 7 _dtm_probe
" enet" 8 _dtm_probe
8 _dtm_st@ 0= if " /ht@0,f2000000/pci@1/bcom5714@4" 8 _dtm_probe then
0 9 _dtm_ph! 1 9 _dtm_st! ;
: _dtm_node to _dtm_id to _dtm_nh to _dtm_nw to _dtm_ny to _dtm_nx
_dtm_x0 _dtm_nx + to _dtm_nx _dtm_y0 _dtm_ny + to _dtm_ny
_dtm_id dtm-sel = if e3 else ed then to _dtm_bg
_dtm_id dtm-sel = if e5 else _dtm_id _dtm_st@ if e6 else e4 then
then _dtm_bg _dtm_nx _dtm_ny _dtm_nw _dtm_nh _dtm_card
_dtm_id dtm-sel = if e5 _dtm_nx _dtm_ny 4 _dtm_nh _dtm_rect then
_dtm_nx 8 + _dtm_ny 1c + ea _dtm_bg _dtm_str
_dtm_nx 8 + _dtm_ny 8 + e9 _dtm_bg _dtm_str ;
: _dtm_bus
e5 _dtm_x0 6a + _dtm_y0 60 + 2 2c _dtm_rect
e5 _dtm_x0 138 + _dtm_y0 60 + 2 2c _dtm_rect
e5 _dtm_x0 6a + _dtm_y0 8a + d0 2 _dtm_rect
" API0/API1" _dtm_x0 c0 + _dtm_y0 74 + ef ed _dtm_str
e6 _dtm_x0 132 + _dtm_y0 a8 + 52 3 _dtm_rect
" 128b DDR2" _dtm_x0 138 + _dtm_y0 96 + e6 ed _dtm_str
ec _dtm_x0 6a + _dtm_y0 c6 + 2 32 _dtm_rect
ec _dtm_x0 6a + _dtm_y0 c6 + 28 2 _dtm_rect
" PCIe x16" _dtm_x0 1a + _dtm_y0 d2 + ec ed _dtm_str
ef _dtm_x0 d6 + _dtm_y0 c6 + 2 4e _dtm_rect
ef _dtm_x0 d6 + _dtm_y0 112 + ae 2 _dtm_rect
" HT x16" _dtm_x0 100 + _dtm_y0 100 + ef ed _dtm_str
e7 _dtm_x0 23e + _dtm_y0 112 + 32 2 _dtm_rect
e7 _dtm_x0 6a + _dtm_y0 14a + 15e 2 _dtm_rect
e7 _dtm_x0 6a + _dtm_y0 14a + 2 2c _dtm_rect
" Shasta gpio@50 DB/IRQ (0x35/0x30)" _dtm_x0 76 + _dtm_y0 13a +
e7 ed _dtm_str
e6 _dtm_x0 1c8 + _dtm_y0 12e + 2 48 _dtm_rect
" HT/PCI2" _dtm_x0 1d0 + _dtm_y0 154 + e6 ed _dtm_str
e5 _dtm_x0 1dc + _dtm_y0 18a + 6e 2 _dtm_rect
e6 _dtm_x0 1dc + _dtm_y0 198 + 6e 2 _dtm_rect
" :4242 UDP" _dtm_x0 1e4 + _dtm_y0 176 + e5 ed _dtm_str
" :23 TELNET" _dtm_x0 1e2 + _dtm_y0 1a0 + e6 ed _dtm_str
_dtm_pls 1+ 4 mod to _dtm_pls
" >>>" _dtm_x0 1e0 + _dtm_pls 14 * + _dtm_y0 18c + e7 ed _dtm_str ;
: dtm-draw ( -- )
_dtm_geo _dtm_fb 0= if exit then
e4 e1 _dtm_x0 _dtm_y0 _dtm_cw 16c - 1ee _dtm_card
" [F1] LIVE OPEN FIRMWARE DEVICE-TREE & OFC-LINK TOPOLOGY"
_dtm_x0 c + _dtm_y0 a + e5 e1 _dtm_str
_dtm_bus
" [0] CPU Module A" " 2x PPC970MP API0" 12 2a b0 36 0 _dtm_node
" [1] CPU Module B" " 2x PPC970MP API1" e0 2a b0 36 1 _dtm_node
" [2] U4 Kodiak NB" " 0xF8000000 Hub" 78 8c ba 3a 2 _dtm_node
" [3] DDR2 Array" " 128b 8-DIMM MC" 184 8c b0 3a 3 _dtm_node
" [4] Primary GPU" " PCIe x16 Display" 12 f8 b0 36 4 _dtm_node
" [5] HT2100+Shasta" " HT x16 Southbrg" 184 f8 ba 36 5 _dtm_node
" [6] SATA + S/PDIF" " hd:3 & Optical" 270 f8 c0 36 6 _dtm_node
" [7] SMU M16C LCS" " Fans/LCS/I2C/RTC/Pwr" 12 176 ba 3e 7 _dtm_node
" [8] GbE NIC .200" " BCM5714 Dual GbE" 10c 176 d0 3e 8 _dtm_node
" [9] Host .100 (MC)" " Mission Ctrl / OFC-Link" 24a 176 e6 3e 9 _dtm_node
" [Arrows]2D Nav [Up@CPU]Tabs [Enter/B]Boot [F8]README"
_dtm_x0 c + _dtm_y0 1d6 + ea e1 _dtm_str ;
: _dtm_1n ( id -- )
_dtm_geo _dtm_fb 0= if drop exit then case
0 of " [0] CPU Module A" " 2x PPC970MP API0" 12 2a b0 36 0 _dtm_node endof
1 of " [1] CPU Module B" " 2x PPC970MP API1" e0 2a b0 36 1 _dtm_node endof
2 of " [2] U4 Kodiak NB" " 0xF8000000 Hub" 78 8c ba 3a 2 _dtm_node endof
3 of " [3] DDR2 Array" " 128b 8-DIMM MC" 184 8c b0 3a 3 _dtm_node endof
4 of " [4] Primary GPU" " PCIe x16 Display" 12 f8 b0 36 4 _dtm_node endof
5 of " [5] HT2100+Shasta" " HT x16 Southbrg" 184 f8 ba 36 5 _dtm_node endof
6 of " [6] SATA + S/PDIF" " hd:3 & Optical" 270 f8 c0 36 6 _dtm_node endof
7 of " [7] SMU M16C LCS" " Fans/LCS/I2C/RTC/Pwr"
12 176 ba 3e 7 _dtm_node endof
8 of " [8] GbE NIC .200" " BCM5714 Dual GbE" 10c 176 d0 3e 8 _dtm_node endof
9 of " [9] Host .100 (MC)" " Mission Ctrl / OFC-Link"
24a 176 e6 3e 9 _dtm_node endof endcase ;
: _dtm_pstr ( prop-a l ph -- adr len )
dup 0= if drop 2drop 0 0 exit then
get-package-property if 0 0 else dup 0> if 1- then 1c min then ;
: _dtm_prow ( lbl-a l prop-a l y -- )
to _dtm_v3 >r >r _dtm_ix a + _dtm_v3 ea ed _dtm_str
r> r> _dtm_ph _dtm_pstr dup 0= if 2drop " <n/a>" then
_dtm_ix 66 + _dtm_v3 e9 ed _dtm_str ;
: _dtm_i7
" NODE: [7] SMU M16C/62 (/smu@0)" _dtm_ix a + _dtm_iy 24 + e6 ed _dtm_str
" BUS: Shasta mac-io/gpio@50" _dtm_ix a + _dtm_iy 34 + ef ed _dtm_str
" DB: gpio10 (0x35) IRQ: gpio05 (0x30)"
_dtm_ix a + _dtm_iy 44 + e7 ed _dtm_str
" GPU: PCIe x16 only (NOT via GPU)"
_dtm_ix a + _dtm_iy 54 + ea ed _dtm_str
" PUMP #6:" _dtm_ix a + _dtm_iy 6c + ea ed _dtm_str
_dtm_vf6 _dtm_xv _dtm_dec _dtm_ix 5e + _dtm_iy 6c + e5 ed _dtm_str
" RPM" _dtm_ix 96 + _dtm_iy 6c + ea ed _dtm_str
" CPU A/B IN:" _dtm_ix a + _dtm_iy 84 + ea ed _dtm_str
_dtm_vf2 _dtm_xv _dtm_dec _dtm_ix 66 + _dtm_iy 84 + e9 ed _dtm_str
" /" _dtm_ix 96 + _dtm_iy 84 + ea ed _dtm_str
_dtm_vf3 _dtm_xv _dtm_dec _dtm_ix aa + _dtm_iy 84 + e9 ed _dtm_str
" CPU A/B EX:" _dtm_ix a + _dtm_iy 9c + ea ed _dtm_str
_dtm_vf4 _dtm_xv _dtm_dec _dtm_ix 66 + _dtm_iy 9c + e9 ed _dtm_str
" /" _dtm_ix 96 + _dtm_iy 9c + ea ed _dtm_str
_dtm_vf5 _dtm_xv _dtm_dec _dtm_ix aa + _dtm_iy 9c + e9 ed _dtm_str
" PCIe FAN #8:" _dtm_ix a + _dtm_iy b4 + ea ed _dtm_str
_dtm_vf8 _dtm_xv _dtm_dec _dtm_ix 66 + _dtm_iy b4 + e9 ed _dtm_str
" DOOR/OVT:" _dtm_ix a + _dtm_iy cc + ea ed _dtm_str
_dtm_vsw _dtm_xv dup 1 and if " CLS" else " OPN!" then
_dtm_ix 5e + _dtm_iy cc + e6 ed _dtm_str
20 and if " TRIP!" else " OK" then
_dtm_ix 92 + _dtm_iy cc + e5 ed _dtm_str
" SATN A0/B0:" _dtm_ix a + _dtm_iy e4 + ea ed _dtm_str
_dtm_vta _dtm_xv 6 rshift _dtm_dec _dtm_ix 66 + _dtm_iy e4 + e7 ed _dtm_str
" C/" _dtm_ix 7e + _dtm_iy e4 + ea ed _dtm_str
_dtm_vtb _dtm_xv 6 rshift _dtm_dec _dtm_ix 96 + _dtm_iy e4 + e6 ed _dtm_str
" C" _dtm_ix ae + _dtm_iy e4 + ea ed _dtm_str
" I2C: sat@b0/b2 on i2c-bus@b"
_dtm_ix a + _dtm_iy fc + ea ed _dtm_str ;
: _dtm_i9
" NODE: [9] Host (Mission Control)" _dtm_ix a + _dtm_iy 24 + e6 ed _dtm_str
" LINK: OFC-Link (:4242/:23/:4243)" _dtm_ix a + _dtm_iy 34 + ef ed _dtm_str
" HOST IP:" _dtm_ix a + _dtm_iy 48 + ea ed _dtm_str
_dtm_vip _dtm_xv dup 0= if drop c0a80a64 then
_dtm_hex _dtm_ix 66 + _dtm_iy 48 + ef ed _dtm_str
" UDP :4242:" _dtm_ix a + _dtm_iy 62 + ea ed _dtm_str
_dtm_vrx _dtm_xv _dtm_vur _dtm_xv + _dtm_dec
_dtm_ix 66 + _dtm_iy 62 + e6 ed _dtm_str
" /" _dtm_ix 8e + _dtm_iy 62 + ea ed _dtm_str
_dtm_vtx _dtm_xv _dtm_vut _dtm_xv + _dtm_dec
_dtm_ix a2 + _dtm_iy 62 + e5 ed _dtm_str
" TELNET :23:" _dtm_ix a + _dtm_iy 7c + ea ed _dtm_str
_dtm_vtr _dtm_xv _dtm_dec _dtm_ix 66 + _dtm_iy 7c + e6 ed _dtm_str
" /" _dtm_ix 8e + _dtm_iy 7c + ea ed _dtm_str
_dtm_vtt _dtm_xv _dtm_dec _dtm_ix a2 + _dtm_iy 7c + e5 ed _dtm_str
" MUX STATE:" _dtm_ix a + _dtm_iy 96 + ea ed _dtm_str
_dtm_vnm _dtm_xv if " ACTIVE (:4242+:23+:22)" else " STANDBY" then
_dtm_ix 66 + _dtm_iy 96 + e5 ed _dtm_str ;
: dtm-insp ( -- )
_dtm_geo _dtm_fb 0= if exit then
e4 ed _dtm_ix _dtm_iy 14e 1ee _dtm_card
" DT NODE INSPECTOR" _dtm_ix a + _dtm_iy a + e5 ed _dtm_str
dtm-sel 9 = if _dtm_i9 exit then
dtm-sel 7 = if _dtm_i7 exit then
dtm-sel _dtm_ph@ to _dtm_ph
" PHANDLE:" _dtm_ix a + _dtm_iy 26 + ea ed _dtm_str
_dtm_ph _dtm_hex _dtm_ix 66 + _dtm_iy 26 + ef ed _dtm_str
" name:" " name" _dtm_iy 40 + _dtm_prow
" type:" " device_type" _dtm_iy 58 + _dtm_prow
" compat:" " compatible" _dtm_iy 70 + _dtm_prow
" RAM MB:" _dtm_ix a + _dtm_iy 90 + ea ed _dtm_str
_dtm_vm _dtm_xv _dtm_dec _dtm_ix 66 + _dtm_iy 90 + e6 ed _dtm_str
" SATN A0:" _dtm_ix a + _dtm_iy a8 + ea ed _dtm_str
_dtm_vta _dtm_xv 6 rshift _dtm_dec _dtm_ix 66 + _dtm_iy a8 + e5 ed _dtm_str
" C  B0:" _dtm_ix 84 + _dtm_iy a8 + ea ed _dtm_str
_dtm_vtb _dtm_xv 6 rshift _dtm_dec _dtm_ix b8 + _dtm_iy a8 + e5 ed _dtm_str
" C" _dtm_ix d2 + _dtm_iy a8 + ea ed _dtm_str ;
: _dtm_up ( id -- id' ) case
2 of 0 endof 3 of 1 endof 4 of 2 endof 5 of 3 endof 6 of 3 endof
7 of 4 endof 8 of 5 endof 9 of 6 endof dup endcase ;
: _dtm_dn ( id -- id' ) case
0 of 2 endof 1 of 2 endof 2 of 4 endof 3 of 5 endof 4 of 7 endof
5 of 8 endof 6 of 9 endof dup endcase ;
: _dtm_lt ( id -- id' ) case
1 of 0 endof 3 of 2 endof 5 of 4 endof 6 of 5 endof 8 of 7 endof
9 of 8 endof dup endcase ;
: _dtm_rt ( id -- id' ) case
0 of 1 endof 2 of 3 endof 3 of 6 endof 4 of 5 endof 5 of 6 endof
7 of 8 endof 8 of 9 endof dup endcase ;
: dtm-nav ( dir -- )
dtm-sel >r case
0 of dtm-sel _dtm_up endof 1 of dtm-sel _dtm_dn endof
2 of dtm-sel _dtm_lt endof 3 of dtm-sel _dtm_rt endof
dtm-sel swap endcase to dtm-sel r>
dup dtm-sel <> if _dtm_1n dtm-sel _dtm_1n dtm-insp else drop then ;
