hex
0 value _ob_w 0 value _ob_h 0 value _ob_ox 0 value _ob_oy 0 value _ob_cw 0
value _ob_ch 0 value _ob_rpw 0 value _ob_by
0 value _ob_tab 0 value _ob_sel 0 value _ob_go 0 value _ob_pause 0
value _ob_rem 0 value _ob_ms0 0 value _ob_poll0 0 value _ob_lrem
0 value _ob_fbok 0 value _ob_psav 0 value _ob_satok 0 value _ob_smu 0
value _ob_i2c 0 value _ob_pci 0 value _ob_ht 0 value _ob_eih
c0a80ac8 value _ob_lip 0 value _ob_cn 0 value _ob_oe 0 value _ob_ot 0
value _ob_sp 0 value _ob_sn
ff874280 value _ob_fadr b value _ob_fh 20 value _ob_fmin df value _ob_fnum
0 value _ta0 0 value _ta1 0 value _tb0 0 value _tb1 0 value _va0 0 value _va1
0 value _vb0 0 value _vb1
0 value _ia0 0 value _ia1 0 value _ib0 0 value _ib1 0 value _swv 0 value _sast
0 value _sbst
-1 value _fn0 -1 value _fn1 -1 value _fn2 -1 value _fn3 -1 value _fn4 -1
value _fn5 -1 value _fn6 -1 value _fn8
0 value _p1id 0 value _p1cl 0 value _p1ls 0 value _h2rx 0 value _h2lt 0
value _h2ls 0 value _h2id
0 value _h3rx 0 value _h3lt 0 value _h3ls 0 value _h3id 0 value _h4rx 0
value _h4lt 0 value _h4ls 0 value _h4id
0 value _g1id 0 value _g1cs 0 value _g2id 0 value _g2cs 0 value _u480 0
value _u4m 0 value _u4ok
0 value _cpvr 0 value _cpir 0 value _cmsr 0 value _csdr 0 value _ch0h 0
value _ch0l 0 value _ch1h 0 value _ch1l 0 value _ch4h 0 value _ch4l
0 value _pcrh 0 value _pcrl 0 value _psrh 0 value _psrl 0 value _ob_rxn 0
value _ob_txn 0 value _ob_rxms 0 value _ob_kms 0 value _ob_l2
0 value _ob_fg 0 value _ob_bg 0 value _ob_idx 0 value _ob_x 0 value _ob_y 0
value _ob_v1 0 value _ob_v2 0 value _ob_v3 0 value _ob_opt 0 value _ob_nc
0 value _fval 0 value _fcnt 0 value _fv1 0 value _bx 0 value _by0 0 value _bw
0 value _bh 0 value _bcol 0 value _cfx 0 value _cfy 0 value _cfw 0 value _cfh
0 value _cffg 0 value _cfbg 0 value _hx 0 value _hy 0 value _hw 0 value _hh 0
value _hfg 0 value _ht1 0 value _ht2
0 value _cad 0 value _cln 0 value _cpx 0 value _cpy 0 value _cfg 0 value _cbg
0 value _cgw 0 value _crow 0 value _ccol 0 value _cg1 0 value _cg2 0
value _cg3 0 value _sad 0 value _sln 0 value _spx 0 value _spy 0 value _sfg 0
value _sbg 0 value _scn 0 value _hw1 0 value _hw2 0 value _hw3
2100 alloc-mem value _obpx _obpx 2100 erase
: _obpb _obpx e00 + ; : _obsb _obpx e40 + ; : _oblm _obpx e80 + ; : _obstr
_obpx e90 + ;
: _obrx _obpx f00 + ; : _obtx _obpx 1540 + ; : _obcb _obpx 1b80 + ;
97f00000 constant _obfbp f6200000 constant _obfbv c0000 constant _obfbs
: _sa _ob_sp 5f < if _obstr _ob_sp + c! _ob_sp 1+ to _ob_sp else drop then ;
: _s0 0 to _ob_sp ; : _sr _obstr _ob_sp ;
: _shn f and dup 9 > if 37 + else 30 + then _sa ;
: _shd to _fcnt to _fval _fcnt 0 ?do _fval _fcnt 1- i - 4 * rshift _shn loop ;
: _sh2 2 _shd ; : _sh4 4 _shd ; : _sh8 8 _shd ;
: _shx 30 _sa 78 _sa _sh8 ;
: _sd to _fval _fval 0= if 30 _sa exit then 0 to _fcnt begin _fval 0> while
_fval a /mod to _fval 30 + _fcnt 1+ to _fcnt repeat _fcnt 0 ?do _sa loop ;
: _sdec _s0 _sd _sr ;
: _shex4 _s0 _sh4 _sr ; : _shex8 _s0 _sh8 _sr ; : _s0x8 _s0 _shx _sr ;
: _stemp _s0 to _fv1 _fv1 6 rshift _sd 2e _sa _fv1 3f and a * 6 rshift _sd 20
_sa 43 _sa _sr ;
: _samp _s0 to _fv1 _fv1 8 rshift _sd 2e _sa _fv1 ff and a * 8 rshift _sd 41
_sa _sr ;
: _svolt _s0 64 * c rshift to _fv1 _fv1 64 / _sd 2e _sa _fv1 64 mod dup a /
_sd a mod _sd 56 _sa _sr ;
: _dcol! " color!" stdout @ $call-method ;
: _dcol@ " color@" stdout @ $call-method ;
: _dfill " fill-rectangle" stdout @ $call-method ;
: _ddraw0 " draw-rectangle" stdout @ $call-method ;
0 value _ob_fbl 0 value _ob_fbst 0 value _ob_frx
0 value _ob_fry 0 value _ob_frw 0 value _ob_frh
0 value _ob_frc 0 value _ob_frs
: _ob_fp8 0 to _ob_fbl 0 to _ob_fbst stdout @ 0= if
exit then " frame-buffer-adr" $find if
['] execute catch if drop 0 then else 2drop 0 then
dup 0= if drop exit then to _ob_fbl
" depth" stdout @ ihandle>phandle
get-package-property 0= if 4 = if 4c@-be 8 = else
drop 0 then else 0 then 0= if 0 to _ob_fbl exit then
" linebytes" stdout @ ihandle>phandle
get-package-property 0= if 4 = if 4c@-be else drop
_ob_w then else _ob_w then dup _ob_w < if drop _ob_w
then to _ob_fbst ;
: _ddraw _ob_fbl 0= _ob_fbst 0= or if _ddraw0 exit
then to _ob_frh to _ob_frw to _ob_fry to _ob_frx
to _ob_frc _ob_frx 0< _ob_fry 0< or _ob_frw 1 < or
_ob_frh 1 < or if exit then _ob_frx _ob_frw + _ob_w >
_ob_fry _ob_frh + _ob_h > or if _ob_frc _ob_frx
_ob_fry _ob_frw _ob_frh _ddraw0 exit then
_ob_fry _ob_fbst * _ob_frx + _ob_fbl + to _ob_frs
_ob_frh 0 do _ob_frc _ob_frs _ob_frw move
_ob_frc _ob_frw + to _ob_frc _ob_frs _ob_fbst +
to _ob_frs loop ;
: _ddim " dimensions" stdout @ $call-method ;
: _ob_gdim _ddim ;
: _ob_csave _ob_idx _dcol@ >r >r _obpb _ob_idx e0 - 3 * + tuck c! r> over 1+
c! r> swap 2 + c! ;
: _ob_crest _obpb _ob_idx e0 - 3 * + dup c@ over 1+ c@ rot 2 + c@ _ob_idx
_dcol! ;
: _ob_psave _ob_fbok 0= _ob_psav or if exit then 10 0 do e0 i + to _ob_idx
['] _ob_csave catch drop loop 1 to _ob_psav ;
: _ob_prest _ob_psav 0= if exit then 10 0 do e0 i + to _ob_idx ['] _ob_crest
catch drop loop 0 to _ob_psav ;
: _ob_p0 9 d 16 e0 _dcol! 11 18 27 e1 _dcol! 1b 26 3b e2 _dcol! e 3a 5d e3
_dcol! 2a 3b 54 e4 _dcol! 0 e5 ff e5 _dcol! 10 e8 78 e6 _dcol! ;
: _ob_p1 ff b0 20 e7 _dcol! ff 38 60 e8 _dcol! f1 f5 f9 e9 _dcol! 8b 9b b4 ea
_dcol! 1e 29 3b eb _dcol! a8 55 f7 ec _dcol! b 12 20 ed _dcol! ;
: _ob_p2 1e 3a 5f ee _dcol! 38 bd f8 ef _dcol! ;
: _ob_pload _ob_fbok 0= if exit then _ob_p0 _ob_p1 _ob_p2 ;
: _rect _ob_fbok if _dfill else 2drop 2drop drop then ;
: _box to _bh to _bw to _by0 to _bx to _bcol _bcol _bx _by0 _bw 1 _rect _bcol
_bx _by0 _bh + 1- _bw 1 _rect _bcol _bx _by0 1 _bh _rect _bcol _bx _bw + 1-
_by0 1 _bh _rect ;
: _card to _cfh to _cfw to _cfy to _cfx to _cfbg to _cffg _cfbg _cfx _cfy _cfw
_cfh _rect _cffg _cfx _cfy _cfw _cfh _box ;
: _ob_finit ['] default-font catch if drop exit then to _ob_fnum to _ob_fmin
drop abs to _ob_fh drop to _ob_fadr _ob_fh 0= if b to _ob_fh then ;
: _gadr dup _ob_fmin _ob_fmin _ob_fnum + within not if drop _ob_fmin then
_ob_fmin - _ob_fh * _ob_fadr + ;
: _str1c to _cbg to _cfg to _cpy to _cpx to _cln to _cad _ob_fbok _cln 0> and
0= if exit then _cln 6 * to _cgw _obpx _cgw _ob_fh * _cbg fill _cln 0 do i
to _ccol _cad i + c@ _gadr to _cg1 _ob_fh 0 do i to _crow _cg1 i + c@ to _cg2
6 0 do _cg2 80 i rshift and if _cfg _obpx _crow _cgw * + _ccol 6 * + i + c!
then loop loop loop _obpx _cpx _cpy _cgw _ob_fh _ddraw ;
: _str to _sbg to _sfg to _spy to _spx to _sln to _sad _ob_fbok 0= if exit
then begin _sln 0> while _sln 30 min to _scn _sad _scn _spx _spy _sfg _sbg
_str1c _sad _scn + to _sad _sln _scn - to _sln _spx _scn 6 * + to _spx repeat
;
: _str2c to _cbg to _cfg to _cpy to _cpx to _cln to _cad _ob_fbok _cln 0> and
0= if exit then _cln c * to _cgw _obpx _cgw _ob_fh 2* * _cbg fill _cln 0 do i
to _ccol _cad i + c@ _gadr to _cg1 _ob_fh 0 do i to _crow _cg1 i + c@ to _cg2
6 0 do _cg2 80 i rshift and if _ccol c * i 2* + _crow 2* _cgw * + _obpx +
to _cg3 e0 _cg3 _cgw + 1+ c! e0 _cg3 _cgw + 2 + c! e0 _cg3 _cgw 2* + 2 + c!
then loop loop loop _cln 0 do i to _ccol _cad i + c@ _gadr to _cg1 _ob_fh 0 do
i to _crow _cg1 i + c@ to _cg2 6 0 do _cg2 80 i rshift and if _ccol c * i 2* +
_crow 2* _cgw * + _obpx + to _cg3 _cfg _cg3 c! _cfg _cg3 1+ c! _cfg _cg3 _cgw
+ c! _cfg _cg3 _cgw + 1+ c! then loop loop loop _obpx _cpx _cpy _cgw _ob_fh 2*
_ddraw ;
: _str2x to _sbg to _sfg to _spy to _spx to _sln to _sad _ob_fbok 0= if exit
then begin _sln 0> while _sln a min to _scn _sad _scn _spx _spy _sfg _sbg
_str2c _sad _scn + to _sad _sln _scn - to _sln _spx _scn c * + to _spx repeat
;
: _hbar to _hfg to _hh to _hw to _hy to _hx to _ht2 to _ht1 eb _hx _hy _hw _hh
_rect _ht2 0> if _ht1 _hw * _ht2 / 0 max _hw min ?dup if >r _hfg _hx _hy r>
_hh _rect then then ;
: _emblem to _ob_y to _ob_x e5 _ob_x 8 + _ob_y 8 + 20 20 _rect e0 _ob_x a +
_ob_y a + 1c 1c _rect e2 _ob_x e + _ob_y e + 14 14 _rect e5 _ob_x 13 + _ob_y
13 + a a _rect e6 _ob_x 16 + _ob_y 16 + 4 4 _rect 4 0 do ef _ob_x c + i 6 * +
_ob_y 2 + 3 6 _rect ef _ob_x c + i 6 * + _ob_y 28 + 3 6 _rect ef _ob_x 2 +
_ob_y c + i 6 * + 6 3 _rect ef _ob_x 28 + _ob_y c + i 6 * + 6 3 _rect loop ;
: _ob_open_smu " _smi" $find if execute to _ob_smu else 2drop 0 to _ob_smu
then _ob_smu 0= if " /smu@0" ['] open-dev catch if 2drop 0 then to _ob_smu
then ;
: _ob_open_i2c " /smu@0/smu-i2c-control@0/i2c-bus@b" ['] open-dev catch if
2drop 0 then to _ob_i2c ;
: _ob_open_bus " /pci@0,f0000000" ['] open-dev catch if 2drop 0 then dup 0= if
drop " /pci@0" ['] open-dev catch if 2drop 0 then then to _ob_pci
" /ht@0,f2000000" ['] open-dev catch if 2drop 0 then dup 0= if drop " /ht@0"
['] open-dev catch if 2drop 0 then then to _ob_ht ;
: _ob_i2r _obsb _hw1 _hw2 _hw3 " read-i2c-at" _ob_i2c $call-method drop ;
: _ob_satrd to _hw3 to _hw2 to _hw1 _obsb 10 0 fill _ob_i2c 0= if -1 exit then
['] _ob_i2r catch ;
: _ob_fgc _hw1 " getfanspeedbyid" _ob_smu $call-method ;
: _ob_fan to _hw1 _ob_smu 0= if -1 exit then ['] _ob_fgc catch if -1 exit then
if else drop -1 then ;
: _ob_swc " (read-smu-switches)" _ob_smu $call-method ;
: _ob_sw _ob_smu 0= if -1 exit then ['] _ob_swc catch if -1 then ;
: _ob_poll_sat 0 to _ob_satok 10 b0 3f _ob_satrd 0= if _obsb 8 + 2c@-be
to _ta0 _obsb a + 2c@-be to _ta1 _obsb 4 + 2c@-be to _va0 _obsb 6 + 2c@-be
to _va1 _obsb c + 2c@-be to _ia0 _obsb e + 2c@-be to _ia1 1 to _ob_satok then
2 b0 5 _ob_satrd 0= if _obsb 2c@-be to _sast then 10 b2 3f _ob_satrd 0= if
_obsb 8 + 2c@-be to _tb0 _obsb a + 2c@-be to _tb1 _obsb 4 + 2c@-be to _vb0
_obsb 6 + 2c@-be to _vb1 _obsb c + 2c@-be to _ib0 _obsb e + 2c@-be to _ib1
then 2 b2 5 _ob_satrd 0= if _obsb 2c@-be to _sbst then 0 _ob_fan to _fn0 1
_ob_fan to _fn1 2 _ob_fan to _fn2 3 _ob_fan to _fn3 4 _ob_fan to _fn4 5
_ob_fan to _fn5 6 _ob_fan to _fn6 8 _ob_fan to _fn8 _ob_sw to _swv ;
: _pcic _hw1 " config-l@" _ob_pci $call-method ;
: _pcil to _hw1 _ob_pci 0= if ffffffff exit then ['] _pcic catch if drop
ffffffff then ;
: _htc _hw1 " config-l@" _ob_ht $call-method ;
: _htl to _hw1 _ob_ht 0= if ffffffff exit then ['] _htc catch if drop ffffffff
then ;
: _pmaprd to _hw2 to _hw1 _hw1 f5f00000 1000 28 do-map f5f00000 _hw2 + cpeek
if drop f5f00000 _hw2 + 4c@-le else ffffffff then f5f00000 1000 do-unmap ;
: _ob_poll_pci a0000 _pcil to _p1id a0008 _pcil to _p1cl a0088 _pcil to _p1ls
1848 _htl to _h3rx 1874 _htl to _h3lt 18c0 _htl to _h3ls _h3lt 1f and 10 = if
60000 _htl else ffffffff then to _h3id 2848 _htl to _h2rx 2874 _htl to _h2lt
28c0 _htl to _h2ls _h2lt 1f and 10 = if 80000 _htl else ffffffff then to _h2id
3048 _htl to _h4rx 3074 _htl to _h4lt 30c0 _htl to _h4ls _h4lt 1f and 10 = if
90000 _htl else ffffffff then to _h4id 52000 _htl to _g1id 52004 _htl to _g1cs
52100 _htl to _g2id 52104 _htl to _g2cs 0 to _u4ok 80 _htl to _u480 f8090000
3f0 ['] _pmaprd catch if 2drop ffffffff then to _u4m _u480 ffffffff <> if 1
to _u4ok then ;
: _ob_poll_cpu ['] pvr@ catch if 0 then to _cpvr ['] pir@ catch if 0 then
to _cpir ['] msr@ catch if 0 then to _cmsr ['] sdr1@ catch if 0 then to _csdr
['] hid0@ catch if 0 0 then to _ch0h to _ch0l ['] hid1@ catch if 0 0 then
to _ch1h to _ch1l ['] hid4@ catch if 0 0 then to _ch4h to _ch4l aa001
['] scom@ catch if drop 0 0 then to _pcrh to _pcrl 408001 ['] scom@ catch if
drop 0 0 then to _psrh to _psrl ;
: _ob_optget _ob_opt 0= if " /options" find-package if to _ob_opt else 0
to _ob_opt then then _ob_opt 0= if 2drop 0 0 exit then _ob_opt
get-package-property if 0 0 else dup 0> if 1- then then ;
: _ob_dualfb _obfbp _obfbv _obfbs 28 do-map _obfbv 80 0 fill _obfbv 80 + 80 5
fill _obfbv 100 + 80 35 fill _obfbv 180 + 80 20 fill _obfbv 200 + 80 15 fill
_obfbv 280 + 80 d8 fill _obfbv 300 + 80 f5 fill _obfbv 380 + 80 ff fill 300 1
do _obfbv _obfbv i 400 * + 400 move loop 4f464346 _obfbv 4c!-be 42310000
_obfbv 4 + 4c!-be 400 _obfbv 8 + 4c!-be 300 _obfbv c + 4c!-be _obfbv _obfbs
do-unmap ;
: _ob_dualdt " /" find-device new-device " OFC,TestDisplay" device-name
" display" device-type 0 encode-int 97f00000 encode-int+ 100000 encode-int+
" reg" property " LCD" encode-string " display-type" property " display"
encode-string " OFC,TestFB" encode-string encode+ " compatible" property 400
encode-int " width" property 300 encode-int " height" property 8 encode-int
" depth" property 400 encode-int " linebytes" property 97f00000 encode-int
" address" property 97f00000 encode-int 100000 encode-int+ " AAPL,vram-memory"
property 100000 encode-int " VRAM,memsize" property " OFCFB1" encode-string
" ofc,magic" property finish-device device-end ;
: _ob_dual ['] _ob_dualfb catch drop ['] _ob_dualdt catch drop ;
: _ob_m6 6 move ; : _ob_rw _obrx + 2c@-be ; : _ob_ru _obrx + 4c@-be ;
: _ob_tw _obtx + 2c!-be ; : _ob_tu _obtx + 4c!-be ;
: _ob_ew 3c max _obtx swap " write" _ob_eih $call-method drop ;
: _ob_et _obtx 3c erase _obrx 6 + _obtx _ob_m6 _oblm _obtx 6 + _ob_m6 c _ob_tw
;
: _ob_fd dup 10 rshift swap ffff and + ;
: _ob_cs 0 18 _ob_tw 0 _obtx e + 14 bounds do i 2c@-be + 2 +loop _ob_fd _ob_fd
ffff xor 18 _ob_tw ;
: _ob_arp? c _ob_rw 806 = 14 _ob_rw 1 = and 26 _ob_ru _ob_lip = and ;
: _ob_arp! 806 _ob_et _obrx e + _obtx e + _ob_m6 2 14 _ob_tw _oblm _obtx 16 +
_ob_m6 _ob_lip 1c _ob_tu _obrx 16 + _obtx 20 + a move 2a _ob_ew ;
: _ob_udp? c _ob_rw 800 = _obrx 17 + c@ 11 = and 1e _ob_ru _ob_lip = and 24
_ob_rw 1092 = and 2a _ob_ru 4f464331 = and ;
: _ob_hd 800 _ob_et dup 4500002c + e _ob_tu 30 _ob_rw 12 _ob_tw 40004011 14
_ob_tu _ob_lip 1a _ob_tu 1a _ob_ru 1e _ob_tu _ob_cs 1092 22 _ob_tw 22 _ob_rw
24 _ob_tw 18 + 26 _ob_tw 4f464331 2a _ob_tu 30 _ob_rw 30 _ob_tw ;
: _ob_rp dup >r _ob_hd 2e _ob_tw 36 _ob_tu 32 _ob_tu _obtx 3a + r@ move r> 3a
+ _ob_ew ;
: _ob_pk cpeek dup if nip then ; : _ob_mp over + 1- _ob_pk swap _ob_pk and ;
: _ob_c+ _ob_cn 400 < if _obcb _ob_cn + c! _ob_cn 1+ to _ob_cn else drop then
;
: _ob_ce dup _ob_c+ _ob_oe execute ; : _ob_ct 2dup bounds ?do i c@ _ob_c+ loop
_ob_ot execute ;
: _ob_dp depth _obtx here rot 8100 0 _ob_rp ;
: _ob_dr _obtx 0 0 8500 0 _ob_rp 20 ms reset-all ;
: _ob_dm 32 _ob_ru 36 _ob_ru 400 min >r dup r@ _ob_mp if dup else _obcb r@
erase _obcb then swap r@ 8200 r> _ob_rp ;
: _ob_de 0 to _ob_cn 7fff to lines/page ['] emit behavior dup >r ['] type
behavior dup >r 32 _ob_ru if 2drop ['] drop ['] 2drop then to _ob_ot to _ob_oe
['] _ob_ce to emit ['] _ob_ct to type _obrx 3a + 36 _ob_ru ['] evaluate catch
dup if >r 2drop r> then r> to type r> to emit _obcb swap _ob_cn dup 8300 swap
_ob_rp ;
: _ob_dsp _obrx 2e + c@ case 1 of _ob_dp endof 2 of _ob_dm endof 3 of _ob_de
endof 5 of _ob_dr endof endcase ;
: _ob_net_init _ob_eih if exit then " enet:" ['] open-dev catch if 2drop 0
then dup to _ob_eih if " local-mac-address" _ob_eih ihandle>phandle
get-package-property 0= if drop _oblm _ob_m6 then then ;
: _ob_net_close _ob_eih ?dup if ['] close-dev catch if drop then 0 to _ob_eih
then ;
: _ob_net_rd _obrx 600 " read" _ob_eih $call-method ;
: _ob_net_1 _ob_eih 0= if 0 exit then ['] _ob_net_rd catch if drop 0 exit then
dup 29 > if drop get-msecs to _ob_rxms _ob_arp? if _ob_arp! _ob_txn 1+
to _ob_txn else _ob_udp? if _ob_rxn 1+ to _ob_rxn _ob_dsp then then 1 else 0>
if 1 else 0 then then ;
: _ob_net_poll 0 to _ob_nc begin _ob_nc 80 < while _ob_net_1 if _ob_nc 1+
to _ob_nc else _ob_nc exit then repeat _ob_nc ;
: _ob_geom _ob_w 30 - 4b0 min to _ob_cw _ob_h 30 - 2d8 min to _ob_ch _ob_w
_ob_cw - 2/ to _ob_ox _ob_h _ob_ch - 2/ to _ob_oy _ob_oy 62 + to _ob_by _ob_cw
1ec - 10 - to _ob_rpw ;
: _ob_draw_bg e0 0 0 _ob_w _ob_h _rect e4 0 0 _ob_w 2 _rect e5 0 0 _ob_w 4 / 2
_rect e4 0 _ob_h 2 - _ob_w 2 _rect ec _ob_w 4 / 3 * _ob_h 2 - _ob_w 4 / 2
_rect ;
: _ob_pill to _ob_fg to _ob_v2 to _ob_v1 to _ob_y to _ob_x _ob_fg ee _ob_x
_ob_y _ob_v2 6 * 10 + 16 _card _ob_v1 _ob_v2 _ob_x 8 + _ob_y 6 + _ob_fg ee
_str ;
: _ob_draw_hdr e4 e1 _ob_ox _ob_oy _ob_cw 54 _card e5 _ob_ox _ob_oy _ob_cw 2
_rect _ob_ox 12 + _ob_oy 12 + _emblem
" OFC-BIOS v2.2.0" _ob_ox 4e + _ob_oy 10 +
e5 e1 _str2x " VIRTUAL BOOTROM // UNIVERSAL PPC OF" _ob_ox 50 + _ob_oy
36 + ea e1 _str _ob_ox _ob_cw + 170 - _ob_oy 10 + _pcrl 80035469 = if
" 1.25 GHz SCOM" e6 else " 2.50 GHz WARN" e7 then _ob_pill _ob_ox _ob_cw + c8
- _ob_oy 10 + " SATA SPREAD OFF" ef _ob_pill _ob_ox _ob_cw + 170 - _ob_oy 30 +
_ob_eih if " UDP :4242 LIVE" e5 else " UDP :4242 OFF" e8 then _ob_pill _ob_ox
_ob_cw + c8 - _ob_oy 30 + " MAX FANS ACTIVE" ec _ob_pill ;
: _ob_mcbase to _ob_idx _ob_by 28 + _ob_idx 52 * + to _ob_y _ob_ox c +
to _ob_x _ob_idx _ob_sel = if e3 else ed then to _ob_bg _ob_idx _ob_sel = if
e5 else e4 then _ob_bg _ob_x _ob_y 1d4 4a _card _ob_idx _ob_sel = if e5 _ob_x
_ob_y 4 4a _rect then ;
: _ob_m0 0 _ob_mcbase " [1] Mac OS X 10.5.8 Leopard" _ob_x c + _ob_y a + e9
_ob_bg _str " Normal boot via hd:,\\:tbxi (default)" _ob_x 24 + _ob_y 20 + ea
_ob_bg _str " Restores CLUT 0xE0..EF & closes enet" _ob_x 24 + _ob_y 30 + ea
_ob_bg _str "  AUTO " _ob_x 19a + _ob_y 9 + e0 e6 _str ;
: _ob_m1 1 _ob_mcbase " [2] Mac OS X + Stage-1 Dual Display" _ob_x c + _ob_y a
+ e9 _ob_bg _str " Paints 1024x768 SMPTE @ 0x97F00000" _ob_x 24 + _ob_y 20 +
ea _ob_bg _str " Injects /OFC,TestDisplay (IOBootNDRV)" _ob_x 24 + _ob_y 30 +
ea _ob_bg _str "  NDRV " _ob_x 19a + _ob_y 9 + e0 ec _str ;
: _ob_m2 2 _ob_mcbase " [3] Mac OS X Verbose Mode (-v)" _ob_x c + _ob_y a + e9
_ob_bg _str " One-shot boot hd:,\\:tbxi -v" _ob_x 24 + _ob_y 20 + ea _ob_bg
_str " Zero NVRAM boot-args mutation" _ob_x 24 + _ob_y 30 + ea _ob_bg _str
"   -v  " _ob_x 19a + _ob_y 9 + e0 ef _str ;
: _ob_m3 3 _ob_mcbase " [4] Mac OS X Single-User Shell (-s)" _ob_x c + _ob_y a
+ e9 _ob_bg _str " One-shot root console boot" _ob_x 24 + _ob_y 20 + ea _ob_bg
_str " Runs boot hd:,\\:tbxi -s safely" _ob_x 24 + _ob_y 30 + ea _ob_bg _str
"   -s  " _ob_x 19a + _ob_y 9 + e0 e7 _str ;
: _ob_m4 4 _ob_mcbase " [5] Cycle Silicon Inspector Tab" _ob_x c + _ob_y a +
e9 _ob_bg _str " THERMAL/LCS | PCIe/HT | PPC970MP" _ob_x 24 + _ob_y 20 + ea
_ob_bg _str " Hotkey: [TAB] or [5] (pauses timer)" _ob_x 24 + _ob_y 30 + ea
_ob_bg _str "  TAB  " _ob_x 19a + _ob_y 9 + e0 e5 _str ;
: _ob_m5 5 _ob_mcbase " [6] Open Firmware 0 > Console" _ob_x c + _ob_y a + e9
_ob_bg _str " Restores text screen & drops cleanly" _ob_x 24 + _ob_y 20 + ea
_ob_bg _str " Uses quit (skips trailing mac-boot)" _ob_x 24 + _ob_y 30 + ea
_ob_bg _str "  0 >  " _ob_x 19a + _ob_y 9 + e0 ea _str ;
: _ob_draw_menu e4 e1 _ob_ox _ob_by 1ec 224 _card e4 e2 _ob_ox _ob_by 1ec 22
_card " BOOT & MODERNIZATION TARGETS" _ob_ox c + _ob_by c + e5 e2 _str _ob_m0
_ob_m1 _ob_m2 _ob_m3 _ob_m4 _ob_m5 ;
: _ob_tabbtn to _ob_idx _ob_ox 1fc + _ob_idx _ob_rpw 3 / * + to _ob_x _ob_rpw
3 / to _ob_v2 _ob_idx _ob_tab = if e5 e3 else e4 e2 then _ob_x _ob_by _ob_v2
24 _card _ob_idx _ob_tab = if e5 _ob_x _ob_by 22 + _ob_v2 2 _rect then _ob_idx
_ob_tab = if e3 else e2 then to _ob_bg _ob_idx _ob_tab = if e9 else ea then
to _ob_fg _ob_x e + _ob_by c + _ob_fg _ob_bg _str ;
: _ob_draw_tabs e4 e1 _ob_ox 1fc + _ob_by _ob_rpw 224 _card
" [A] THERMAL & LCS" 0 _ob_tabbtn " [B] PCIe & HT FABRIC" 1 _ob_tabbtn
" [C] PPC970MP & NVRAM" 2 _ob_tabbtn ;
: _tcol dup 1040 < if drop e6 else 14c0 < if e7 else e8 then then ;
: _ob_crow to _ob_y to _ob_v3 to _ob_v2 to _ob_v1 _ob_ox 20e + to _ob_x _ob_v1
_tcol to _ob_fg _ob_x _ob_y e9 ed _str _ob_v1 _stemp _ob_x 4e + _ob_y _ob_fg
ed _str _ob_v1 6 rshift 64 _ob_x 98 + _ob_y 138 a _ob_fg _hbar _ob_v2 _svolt
_ob_x 1de + _ob_y ef ed _str _ob_v3 _samp _ob_x 222 + _ob_y ea ed _str ;
: _ob_frow to _ob_y to _ob_v2 to _ob_v1 _ob_ox 20e + to _ob_x _ob_x _ob_y ea
ed _str _ob_v1 0< if " N/A" _ob_x c6 + _ob_y e8 ed _str 0 _ob_v2 _ob_x 118 +
_ob_y 14c 8 e4 _hbar else _ob_v1 _sdec _ob_x c6 + _ob_y e9 ed _str " RPM"
_ob_x f2 + _ob_y ea ed _str _ob_v1 _ob_v2 _ob_x 118 + _ob_y 14c 8 e5 _hbar
then ;
: _ob_draw_ta1 e4 ed _ob_ox 206 + _ob_by 2e + _ob_rpw 14 - c2 _card
" SATN 4-CORE DIE THERMALS, VCORE & IDD (i2c-bus@b reg 0x3F)" _ob_ox 210 +
_ob_by 38 + e5 ed _str _ob_satok if " CPU A0" _ta0 _va0 _ia0 _ob_by 52 +
_ob_crow " CPU A1" _ta1 _va1 _ia1 _ob_by 70 + _ob_crow " CPU B0" _tb0 _vb0
_ib0 _ob_by 8e + _ob_crow " CPU B1" _tb1 _vb1 _ib1 _ob_by ac + _ob_crow
" THRESH: <65C OK  65-82C WARN  >=83C HOT  SATN Kill 99.0C" _ob_ox 210 +
_ob_by d2 + ea ed _str else " SATN @ 0xB0 / 0xB2 not present on this platform"
_ob_ox 210 + _ob_by 7c + e7 ed _str then ;
: _ob_draw_ta2 e4 ed _ob_ox 206 + _ob_by fc + _ob_rpw 14 - 11a _card
" SMU COOLING & DELPHI LCS TELEMETRY (READ-ONLY)" _ob_ox 210 + _ob_by 106 + e5
ed _str " DELPHI PUMP #6" _fn6 e10 _ob_by 122 + _ob_frow " CPU A INTAKE #2"
_fn2 c80 _ob_by 13c + _ob_frow " CPU B INTAKE #3" _fn3 c80 _ob_by 156 +
_ob_frow " CPU A EXHAUST #4" _fn4 c80 _ob_by 170 + _ob_frow
" CPU B EXHAUST #5" _fn5 c80 _ob_by 18a + _ob_frow " PCIe BAY FAN #8" _fn8
1194 _ob_by 1a4 + _ob_frow " DRIVE BAY A #0" _fn0 fa0 _ob_by 1be + _ob_frow
" BACKSIDE #1" _fn1 bb8 _ob_by 1d8 + _ob_frow " DEFLECTOR:" _ob_ox 210 +
_ob_by 1f8 + ea ed _str _swv 1 and if " CLOSED" _ob_ox 252 + _ob_by 1f8 + e6
ed _str else " OPEN!" _ob_ox 252 + _ob_by 1f8 + e7 ed _str then " OVERTEMP:"
_ob_ox 2c0 + _ob_by 1f8 + ea ed _str _swv 20 and if " TRIP!" _ob_ox 2fa +
_ob_by 1f8 + e8 ed _str else " OK" _ob_ox 2fa + _ob_by 1f8 + e6 ed _str then ;
: _ob_draw_ta _ob_draw_ta1 _ob_draw_ta2 ;
: _ob_htrow to _ob_y to _ob_v3 to _ob_v2 to _ob_v1 _ob_ox 210 + to _ob_x _ob_x
_ob_y e9 ed _str _ob_v1 _s0x8 _ob_x 7e + _ob_y ea ed _str _ob_v2 _s0x8 _ob_x
ce + _ob_y _ob_v2 100000 and if e7 else ea then ed _str _ob_v3 ffffffff = if
" EMPTY" _ob_x 122 + _ob_y ea ed _str else _ob_v3 _s0x8 _ob_x 122 + _ob_y e6
ed _str then _ob_v2 100000 and _ob_v3 ffffffff = and if " POLL.COMPL" _ob_x
17c + _ob_y e7 ed _str else _ob_v2 1f and 10 = if " LINK L0" _ob_x 17c + _ob_y
e6 ed _str else _ob_v1 40000 and if " RXDETECT" _ob_x 17c + _ob_y ef ed _str
else " QUIET" _ob_x 17c + _ob_y ea ed _str then then then ;
: _ob_draw_tb1 e4 ed _ob_ox 206 + _ob_by 2e + _ob_rpw 14 - 12c _card
" PCIe & HYPERTRANSPORT SLOT FABRIC (U4 + HT2100)" _ob_ox 210 + _ob_by 38 + e5
ed _str " SLOT / PORT" _ob_ox 210 + _ob_by 52 + ea ed _str " VID/RXDET" _ob_ox
28e + _ob_by 52 + ea ed _str " CLS/LTSSM" _ob_ox 2de + _ob_by 52 + ea ed _str
" LSTS/SEC" _ob_ox 332 + _ob_by 52 + ea ed _str " STATE" _ob_ox 38c + _ob_by
52 + ea ed _str " SLOT-1 x16 U4" _ob_ox 210 + _ob_by 6e + e9 ed _str _p1id
_s0x8 _ob_ox 28e + _ob_by 6e + e6 ed _str _p1cl _s0x8 _ob_ox 2de + _ob_by 6e +
ea ed _str _p1ls 10 rshift _shex4 _ob_ox 332 + _ob_by 6e + ef ed _str
" L0 x16" _ob_ox 38c + _ob_by 6e + e6 ed _str " SLOT-2 x4 2800" _h2rx _h2lt
_h2id _ob_by 8e + _ob_htrow " SLOT-3 x8 1800" _h3rx _h3lt _h3id _ob_by ae +
_ob_htrow " SLOT-4 x4 3000" _h4rx _h4lt _h4id _ob_by ce + _ob_htrow ;
: _ob_draw_tb2 e4 ed _ob_ox 206 + _ob_by 168 + _ob_rpw 14 - ae _card
" U4 APERTURES & BROADCOM BCM5714 DUAL GbE" _ob_ox 210 + _ob_by 172 + e5 ed
_str " U4 HT Cfg 0x80:" _ob_ox 210 + _ob_by 18e + ea ed _str _u480 _s0x8
_ob_ox 288 + _ob_by 18e + e9 ed _str " 256MB 0xF80903F0:" _ob_ox 210 + _ob_by
1a8 + ea ed _str _u4m _s0x8 _ob_ox 288 + _ob_by 1a8 + ef ed _str
" BCM5714 #1 (05:04.0):" _ob_ox 210 + _ob_by 1c8 + ea ed _str _g1id _s0x8
_ob_ox 2a0 + _ob_by 1c8 + e6 ed _str " CMD/STS:" _ob_ox 300 + _ob_by 1c8 + ea
ed _str _g1cs _s0x8 _ob_ox 338 + _ob_by 1c8 + e9 ed _str
" BCM5714 #2 (05:04.1):" _ob_ox 210 + _ob_by 1e2 + ea ed _str _g2id _s0x8
_ob_ox 2a0 + _ob_by 1e2 + e6 ed _str " CMD/STS:" _ob_ox 300 + _ob_by 1e2 + ea
ed _str _g2cs _s0x8 _ob_ox 338 + _ob_by 1e2 + e9 ed _str ;
: _ob_draw_tb _ob_draw_tb1 _ob_draw_tb2 ;
: _ob_reg64 to _ob_y to _ob_v2 to _ob_v1 _ob_ox 210 + _ob_y ea ed _str _ob_v1
_s0x8 _ob_ox 264 + _ob_y e9 ed _str " :" _ob_ox 2a0 + _ob_y ea ed _str _ob_v2
_shex8 _ob_ox 2ae + _ob_y e9 ed _str ;
: _ob_draw_tc2 e4 ed _ob_ox 206 + _ob_by 170 + _ob_rpw 14 - a6 _card
" MEMORY MAP, NVRAM & OFC-LINK :4242 COUNTERS" _ob_ox 210 + _ob_by 17a + e5 ed
_str " HERE:" _ob_ox 210 + _ob_by 196 + ea ed _str here _s0x8 _ob_ox 250 +
_ob_by 196 + e9 ed _str " RW SCRATCH:" _ob_ox 2c8 + _ob_by 196 + ea ed _str
_obpx _s0x8 _ob_ox 338 + _ob_by 196 + e6 ed _str " boot-device:" _ob_ox 210 +
_ob_by 1b2 + ea ed _str " boot-device" _ob_optget _ob_ox 268 + _ob_by 1b2 + ef
ed _str " boot-command:" _ob_ox 210 + _ob_by 1cc + ea ed _str " boot-command"
_ob_optget _ob_ox 268 + _ob_by 1cc + ef ed _str " UDP RX/TX:" _ob_ox 210 +
_ob_by 1e6 + ea ed _str _ob_rxn _sdec _ob_ox 268 + _ob_by 1e6 + e9 ed _str
" /" _ob_ox 290 + _ob_by 1e6 + ea ed _str _ob_txn _sdec _ob_ox 2a4 + _ob_by
1e6 + e5 ed _str " UPTIME ms:" _ob_ox 2f0 + _ob_by 1e6 + ea ed _str get-msecs
_sdec _ob_ox 338 + _ob_by 1e6 + e9 ed _str ;
: _ob_draw_tc e4 ed _ob_ox 206 + _ob_by 2e + _ob_rpw 14 - 134 _card
" PPC970MP SPRs & SCOM POWERTUNE TELEMETRY" _ob_ox 210 + _ob_by 38 + e5 ed
_str " PVR:" _ob_ox 210 + _ob_by 54 + ea ed _str _cpvr _s0x8 _ob_ox 264 +
_ob_by 54 + e9 ed _str " PIR:" _ob_ox 2e0 + _ob_by 54 + ea ed _str _cpir _s0x8
_ob_ox 308 + _ob_by 54 + e9 ed _str " MSR:" _ob_ox 210 + _ob_by 6e + ea ed
_str _cmsr _s0x8 _ob_ox 264 + _ob_by 6e + e9 ed _str " SDR1:" _ob_ox 2e0 +
_ob_by 6e + ea ed _str _csdr _s0x8 _ob_ox 308 + _ob_by 6e + e9 ed _str
" HID0:" _ch0h _ch0l _ob_by 8a + _ob_reg64 " HID1:" _ch1h _ch1l _ob_by a4 +
_ob_reg64 " HID4:" _ch4h _ch4l _ob_by be + _ob_reg64 " SCOM AA001:" _pcrh
_pcrl _ob_by dc + _ob_reg64 " SCOM 408001:" _psrh _psrl _ob_by f6 + _ob_reg64
" POWERTUNE:" _ob_ox 210 + _ob_by 114 + ea ed _str _pcrl 80035469 = if
" STEP 2 (1.25 GHz SAFE)" _ob_ox 264 + _ob_by 114 + e6 ed _str else
" STEP 1 / OTHER" _ob_ox 264 + _ob_by 114 + e7 ed _str then _ob_draw_tc2 ;
: _ob_draw_right _ob_draw_tabs _ob_tab case 0 of _ob_draw_ta endof 1 of
_ob_draw_tb endof 2 of _ob_draw_tc endof endcase ;
: _ob_draw_ftr _ob_by 232 + to _ob_y e4 e1 _ob_ox _ob_y _ob_cw 44 _card
_ob_pause if " PAUSED -- Manual Control ([Space] resume, [1-4] boot, [6] 0 >)"
_ob_ox 10 + _ob_y c + ec e1 _str c c _ob_ox 10 + _ob_y 20 + _ob_cw 20 - a ec
_hbar else " Auto-booting [2] OS X 10.8.5 OFC2 in " _ob_ox 10 + _ob_y c +
e9 e1
_str "    " _ob_ox ea + _ob_y c + e9 e1 _str _ob_rem _sdec _ob_ox ea + _ob_y c
+ e7 e1 _str " s  " _ob_ox fe + _ob_y c + e9 e1 _str _ob_rem c _ob_ox 10 +
_ob_y 20 + _ob_cw 20 - a _ob_rem 3 <= if e7 else e5 then _hbar then
" [Tab/5]F1-F8 [B]Boot [Up/Dn]Nav [M/C/V/P/N]Diag [Space]Pause"
_ob_ox 10 + _ob_y 30 + ea e1 _str ;
: _ob_redraw _ob_draw_bg _ob_draw_hdr _ob_draw_menu _ob_draw_right
_ob_draw_ftr ;
: _ob_enter _ob_sel case 0 of 1 to _ob_go endof 1 of 2 to _ob_go endof 2 of 3
to _ob_go endof 3 of 4 to _ob_go endof 4 of 1 to _ob_pause _ob_tab 1+ 3 mod
to _ob_tab _ob_draw_right _ob_draw_ftr endof 5 of 6 to _ob_go endof endcase ;
: _ob_esc 1 to _ob_pause 1e ms key? if key 5b = if 1e ms key? if key case 41
of _ob_sel 5 + 6 mod to _ob_sel _ob_draw_menu endof 42 of _ob_sel 1+ 6 mod
to _ob_sel _ob_draw_menu endof endcase then then then _ob_draw_ftr ;
0 value _v12b 0 value _b2_nmp 0 value _b2_3dms
0 value _b2_3di 0 value _b2_3ds 0 value _b2_3dn 0 value _b2_3dd
0 value _b2_3df 0 value _b2_dti 0 value _b2_dtd 0 value _b2_dtp
0 value _b2_dtn 0 value _b2_vur 0 value _b2_vut
0 value _b2_lfk 0 value _b2_fk7 0 value _b2_fk8 0 value _b2_lpau
0 value _b2_tbar 0 value _b2_ltbr 0 value _b2_dts
0 value _b2_bmode c value _b2_tmax 0 value _b2_tn 0 value _b2_tb
0 value _b2_lb 0 value _b2_lh 0 value _b2_lhip
0 value _b2_lseq 0 value _b2_lx 0 value _b2_pb 0 value _b2_pd
: _b2_ltb _b2_lb + ;
: _b2_linit _b2_lb 0= if 100 alloc-mem to _b2_lb then
_b2_lb 100 erase 0 to _b2_lh 0 to _b2_lseq ;
: _b2_ltx ( a l -- ) _ob_eih 0= _b2_lhip 0= or if 2drop exit then
_obtx 0= if 2drop exit then 80 min to _b2_lx
_obtx 3c erase _obtx 6 ff fill _oblm _obtx 6 + 6 move
800 _obtx c + 2c!-be _b2_lx 2c + 45000000 or _obtx e + 4c!-be
_b2_lseq _obtx 12 + 2c!-be 40004011 _obtx 14 + 4c!-be
_ob_lip _obtx 1a + 4c!-be _b2_lhip _obtx 1e + 4c!-be _ob_cs
1093 _obtx 22 + 2c!-be 1093 _obtx 24 + 2c!-be
_b2_lx 18 + _obtx 26 + 2c!-be 4f464331 _obtx 2a + 4c!-be
8600 _obtx 2e + 2c!-be _b2_lseq _obtx 32 + 4c!-be
_b2_lx _obtx 36 + 4c!-be _obtx 3a + _b2_lx move
_b2_lseq 1+ to _b2_lseq _b2_lx 3a + 3c max _obtx swap
" write" _ob_eih ['] $call-method catch if 2drop 2drop drop else drop then ;
: _b2_log ( a l -- ) _b2_lb 0= if 2drop exit then
2dup ['] _b2_ltx catch if 2drop then
dup 0> if 7f min bounds ?do i c@ _b2_lh _b2_ltb c!
_b2_lh 1+ ff and to _b2_lh loop else 2drop then ;
: _b2_ta _b2_tn 3e < if _b2_tb _b2_tn + c! _b2_tn 1+ to _b2_tn
else drop then ;
: _b2_td ( n -- ) dup 64 >= if dup 64 / 30 + _b2_ta 64 mod
dup a / 30 + _b2_ta a mod 30 + _b2_ta else dup a >= if
dup a / 30 + _b2_ta a mod 30 + _b2_ta else 30 + _b2_ta then then ;
: _b2_tstr ( -- a l ) _b2_tb 0= if 40 alloc-mem to _b2_tb then
0 to _b2_tn " enet:telnet," bounds ?do i c@ _b2_ta loop
_ob_lip 18 rshift ff and _b2_td 2e _b2_ta
_ob_lip 10 rshift ff and _b2_td 2e _b2_ta
_ob_lip 8 rshift ff and _b2_td 2e _b2_ta
_ob_lip ff and _b2_td _b2_tb _b2_tn ;
: _b2_bcy _ob_tab 1 = if 1 to _ob_pause
_b2_bmode 1+ 4 mod to _b2_bmode then ;
: _b2_tcy _ob_tab 1 = if 1 to _ob_pause
_b2_tmax case c of 1e endof 1e of 0 endof c endcase to _b2_tmax
_b2_tmax to _ob_rem _b2_tmax to _ob_lrem
get-msecs to _ob_ms0 _b2_tmax 0= if 1 to _ob_pause then then ;
: _b2_fnd ( a l -- xt|0 ) $find if else 2drop 0 then ;
: _b2_pstr ( a l n -- pa pl )
_b2_pb 0= if 80 alloc-mem to _b2_pb then
" hd:" _b2_pb swap move 30 + _b2_pb 3 + c!
2c _b2_pb 4 + c! 5c _b2_pb 5 + c!
dup >r _b2_pb 6 + swap move _b2_pb r> 6 + ;
: _b2_chk108 ( a l -- flag ) ['] open-dev catch if 2drop 0 exit then
dup if ['] close-dev catch drop true else drop false then ;
: _b2_fndp ( a l -- n ) a 2 do 2dup i _b2_pstr _b2_chk108 if
2drop i unloop exit then loop 2drop 0 ;
: _v12_eval open-dev ?dup if >r 10000 alloc-mem to _v12b
_v12b " load" r@ $call-method r> close-dev 0 max
_v12b swap ['] evaluate catch if 2drop then
_v12b 10000 free-mem 0 to _v12b then ;
: _b2_ld ( a l -- ) _b2_pd 0= if " ofc_bios_v2.fth" _b2_fndp
?dup 0= if 3 then to _b2_pd then _b2_pd _b2_pstr _v12_eval ;
: _b2_ld_mem " ofc_bios_mem_f2.fth" _b2_ld
" ofc_u4_spd.fth" _b2_ld ;
: _b2_ld_cpu " ofc_bios_cpu_f3.fth" _b2_ld ;
0 value _b2_oc5_i 0 value _b2_oc5_d 0 value _b2_oc5_k 0 value _b2_oc5_c
0 value _b2_oc5_t
: _b2_ld_oc5 _b2_oc5_t if exit then 1 to _b2_oc5_t
" ofc_bios_oc_f5.fth" _b2_ld
" oc5-init" _b2_fnd to _b2_oc5_i
" oc5-draw" _b2_fnd to _b2_oc5_d
" oc5-key" _b2_fnd to _b2_oc5_k
" oc5-click" _b2_fnd to _b2_oc5_c
_b2_oc5_i ?dup if catch drop then ;
0 value _b2_rm_i 0 value _b2_rm_d 0 value _b2_rm_n 0 value _b2_rm_k
0 value _b2_rm_t 0 value _b2_rm_u 0 value _b2_rm_l 0 value _b2_rm_r
0 value _b2_rm_f
: _b2_ld_rm _b2_rm_t if exit then 1 to _b2_rm_t
" ofc_bios_readme.fth" _b2_ld
" rm-init" _b2_fnd to _b2_rm_i " rm-draw" _b2_fnd to _b2_rm_d
" rm-nav" _b2_fnd to _b2_rm_n " rm-key" _b2_fnd to _b2_rm_k
" rm-top?" _b2_fnd to _b2_rm_u " rm-l?" _b2_fnd to _b2_rm_l
" rm-r?" _b2_fnd to _b2_rm_r " rm-free" _b2_fnd to _b2_rm_f
_b2_rm_i ?dup if catch drop then ;
: _b2_ld_vlt " ofc_vault.fth" _b2_ld ;
: _b2_ld_nvme " nvme_disk.fth" _b2_ld ;
: _b2_ld_ssh " ofc_ssh_load.fth" _b2_ld ;
: _b2_nm_init " ofc_net_mux.fth" _b2_ld
" nm-init" $find if execute else 2drop then
" nm-poll" _b2_fnd to _b2_nmp
" _nm_urx" _b2_fnd to _b2_vur " _nm_utx" _b2_fnd to _b2_vut ;
: _b2_3d_init " ofc_bios_3d.fth" _b2_ld
" ofc-3d-init" _b2_fnd to _b2_3di
" ofc-3d-step" _b2_fnd to _b2_3ds
" ofc-3d-next-mac" _b2_fnd to _b2_3dn
" ofc-3d-draw" _b2_fnd to _b2_3dd
" ofc-3d-free" _b2_fnd to _b2_3df
_b2_3di ?dup if catch drop then ;
0 value _b2_ms_i 0 value _b2_ms_p 0 value _b2_ms_d 0 value _b2_ms_f
0 value _b2_ms_v 0 value _b2_ms_t
: _b2_set_tab ( n -- ) 0 max 7 min to _ob_tab ;
: _b2_ms_hit ( x y -- ) _ob_tab 4 = _b2_oc5_c 0<> and if
_b2_oc5_c ['] execute catch if 2drop drop exit then
1 to _ob_pause _ob_fbok if _b2_oc5_d ?dup if catch drop then then
else 2drop then ;
: _b2_ms_init _b2_ms_t if exit then 1 to _b2_ms_t
" ofc_bios_mouse.fth" _b2_ld
" oms-init" _b2_fnd to _b2_ms_i " oms-poll" _b2_fnd to _b2_ms_p
" oms-draw" _b2_fnd to _b2_ms_d " oms-free" _b2_fnd to _b2_ms_f
" oms-inv" _b2_fnd to _b2_ms_v
_b2_ms_i ?dup if catch drop then ;
: _b2_ms_tick _b2_ms_p ?dup if catch drop then
_ob_fbok if _b2_ms_d ?dup if catch drop then then ;
: _b2_dt_init " ofc_bios_dtmap.fth" _b2_ld
" dtm-init" _b2_fnd to _b2_dti " dtm-draw" _b2_fnd to _b2_dtd
" dtm-insp" _b2_fnd to _b2_dtp " dtm-nav" _b2_fnd to _b2_dtn
" dtm-sel" _b2_fnd to _b2_dts
_b2_dti ?dup if catch drop then ;
: _b2_net_poll _b2_nmp ?dup if execute dup if get-msecs to _ob_rxms
then else _ob_net_poll then ;
: _b2_sc_boot ( go -- ) _ob_tab 1 = if to _ob_go else drop then ;
: _b2_sel01 _b2_dts ?dup if execute 2 < else 0 then ;
: _b2_dtl? _b2_dts ?dup if execute case
0 of 1 endof 2 of 1 endof 4 of 1 endof 7 of 1 endof 0 swap endcase
else 0 then ;
: _b2_dtr? _b2_dts ?dup if execute case
1 of 1 endof 3 of 1 endof 6 of 1 endof 9 of 1 endof 0 swap endcase
else 0 then ;
: _b2_rm_up _b2_rm_u ?dup if execute else 1 then ;
: _b2_rm_lf _b2_rm_l ?dup if execute else 1 then ;
: _b2_rm_rt _b2_rm_r ?dup if execute else 1 then ;
: _b2_nav ( dir -- ) 1 to _ob_pause
_b2_tbar if 1 = if 0 to _b2_tbar then exit then
_ob_tab 0= if dup 0= _b2_sel01 and if drop 1 to _b2_tbar exit then
_b2_dtn ?dup if catch if drop then else drop then exit then
_ob_tab 7 = if dup 0= _b2_rm_up and if drop 1 to _b2_tbar exit then
_b2_rm_n ?dup if catch if drop then else drop then exit then
_ob_tab 4 = _b2_oc5_k 0<> and if
case 0 of 6b endof 1 of 6a endof 2 of 68 endof 3 of 2b endof 0 endcase
?dup if _b2_oc5_k ['] execute catch if 2drop else drop then
_ob_fbok if _b2_oc5_d ?dup if catch drop then then then exit then
_ob_tab 1 = if 0= if _ob_sel 0= _ob_sel 4 = or if 1 to _b2_tbar else
_ob_sel 1- to _ob_sel then else _ob_sel 3 <> _ob_sel 6 <> and if
_ob_sel 1+ to _ob_sel then then else drop then ;
: _b2_ftr_sync _ob_pause _b2_lpau <> if
_ob_pause to _b2_lpau _ob_fbok if _ob_draw_ftr then then ;
: _b2_gkm " get-key-map" stdin @ $call-method ;
: _b2_fkeys stdin @ 0= if exit then
['] _b2_gkm catch if 0 to _b2_lfk exit then
dup 0= if drop 0 to _b2_lfk exit then
dup 7 + c@ to _b2_fk7 8 + c@ to _b2_fk8 0
_b2_fk7 20 and if drop 1 then _b2_fk7 10 and if drop 2 then
_b2_fk7 8 and if drop 3 then _b2_fk7 4 and if drop 4 then
_b2_fk7 2 and if drop 5 then _b2_fk7 1 and if drop 6 then
_b2_fk8 80 and if drop 7 then _b2_fk8 40 and if drop 8 then
dup _b2_lfk = if drop exit then dup to _b2_lfk
?dup if 1- to _ob_tab 1 to _ob_pause _b2_ftr_sync then ;
: _b2_wk a 0 do key? if unloop 1 exit then 1 ms loop 0 ;
: _b2_csi2 _b2_wk 0= if exit then key case
31 of _b2_wk if key 7e = if 0 to _ob_tab then then endof
32 of _b2_wk if key 7e = if 1 to _ob_tab then then endof
33 of _b2_wk if key 7e = if 2 to _ob_tab then then endof
34 of _b2_wk if key 7e = if 3 to _ob_tab then then endof
35 of _b2_wk if key 7e = if 4 to _ob_tab then then endof
37 of _b2_wk if key 7e = if 5 to _ob_tab then then endof
38 of _b2_wk if key 7e = if 6 to _ob_tab then then endof
39 of _b2_wk if key 7e = if 7 to _ob_tab then then endof
endcase ;
: _b2_lr ( is_right -- ) 1 to _ob_pause
_b2_tbar if if _ob_tab 1+ 8 mod else _ob_tab 7 + 8 mod then
to _ob_tab exit then
_ob_tab 0= if if _b2_dtr? if _ob_tab 1+ 8 mod to _ob_tab
exit then 3 else _b2_dtl? if _ob_tab 7 + 8 mod to _ob_tab
exit then 2 then _b2_nav exit then
_ob_tab 7 = if if _b2_rm_rt if 0 to _ob_tab exit then 3
else _b2_rm_lf if 6 to _ob_tab exit then 2 then _b2_nav exit then
_ob_tab 1 = if if _ob_sel 3 < if _ob_sel 4 + to _ob_sel else
_ob_tab 1+ 8 mod to _ob_tab then else _ob_sel 4 >= if
_ob_sel 4 - to _ob_sel else _ob_tab 7 + 8 mod to _ob_tab
then then exit then
if _ob_tab 1+ 8 mod else _ob_tab 7 + 8 mod then to _ob_tab ;
: _b2_esc 1 to _ob_pause _b2_wk 0= if exit then key case
5b of _b2_wk if key case
41 of 0 _b2_nav endof 42 of 1 _b2_nav endof
43 of 1 _b2_lr endof
44 of 0 _b2_lr endof
31 of _b2_csi2 endof endcase then endof
4f of _b2_wk if key case
50 of 0 to _ob_tab endof 51 of 1 to _ob_tab endof
52 of 2 to _ob_tab endof 53 of 3 to _ob_tab endof
endcase then endof endcase ;
: _b2_ent 1 to _ob_pause _ob_tab 0= if 1 to _ob_tab exit then
_ob_tab 1 = if _ob_sel case 0 of 1 to _ob_go endof
1 of 2 to _ob_go endof 2 of 3 to _ob_go endof 3 of 4 to _ob_go endof
4 of _ob_tab 1+ 8 mod to _ob_tab endof 5 of 6 to _ob_go endof
6 of 7 to _ob_go endof endcase then ;
: _b2_3d_blit _ob_ox _ob_cw + 150 - _ob_by 4e +
_b2_3dd ?dup if catch if 2drop then else 2drop then ;
: _b2_3d_nxt 1 to _ob_pause _ob_tab 0= if
_b2_3dn ?dup if catch drop then _b2_3d_blit then ;
: _b2_rm_ke _b2_rm_k ['] execute catch if 2drop 0 then ;
: _b2_key_v2 stdin @ 0= if exit then _b2_fkeys key? 0= if exit then
key _ob_tab 7 = _b2_rm_k 0<> and if
dup 1b = if _b2_wk if drop _b2_esc exit then drop 1b _b2_rm_ke drop
1 to _ob_pause _b2_ftr_sync exit then
dup 9 <> if dup _b2_rm_ke if drop 1 to _ob_pause
_b2_ftr_sync exit then then then
_ob_tab 4 = _b2_oc5_k 0<> and if
dup 9 <> over 1b <> and if
dup _b2_oc5_k ['] execute catch if 2drop 0 then if
drop 1 to _ob_pause _ob_fbok if _b2_oc5_d ?dup if catch drop then then
_b2_ftr_sync exit then then then case
31 of 1 _b2_sc_boot endof 32 of 2 _b2_sc_boot endof
33 of 3 _b2_sc_boot endof 34 of 4 _b2_sc_boot endof
35 of 1 to _ob_pause _ob_tab 1+ 8 mod to _ob_tab endof
36 of 6 _b2_sc_boot endof 37 of 7 _b2_sc_boot endof
9 of 1 to _ob_pause _ob_tab 1+ 8 mod to _ob_tab endof
20 of _ob_pause 0= to _ob_pause endof
42 of 1 to _ob_pause 1 to _ob_tab endof
62 of 1 to _ob_pause 1 to _ob_tab endof
6a of 1 _b2_nav endof 6b of 0 _b2_nav endof
d of _b2_ent endof a of _b2_ent endof
1b of _b2_esc endof
50 of 1 to _ob_pause _b2_ms_init endof
70 of 1 to _ob_pause _b2_ms_init endof
41 of _b2_bcy endof 61 of _b2_bcy endof
54 of _b2_tcy endof 74 of _b2_tcy endof
4d of 1 to _ob_pause 3 to _ob_tab _b2_ld_mem endof
6d of 1 to _ob_pause 3 to _ob_tab _b2_ld_mem endof
43 of 1 to _ob_pause 4 to _ob_tab _b2_ld_cpu endof
63 of 1 to _ob_pause 4 to _ob_tab _b2_ld_cpu endof
56 of 1 to _ob_pause 6 to _ob_tab _b2_ld_vlt endof
76 of 1 to _ob_pause 6 to _ob_tab _b2_ld_vlt endof
4e of 1 to _ob_pause 5 to _ob_tab _b2_ld_nvme endof
6e of 1 to _ob_pause 5 to _ob_tab _b2_ld_nvme endof endcase
_b2_ftr_sync ;
: _ob_key stdin @ 0= if exit then key? 0= if exit then key case 31 of 1
to _ob_go endof 32 of 2 to _ob_go endof 33 of 3 to _ob_go endof 34 of 4
to _ob_go endof 35 of 1 to _ob_pause _ob_tab 1+ 3 mod to _ob_tab
_ob_draw_right _ob_draw_ftr endof 36 of 6 to _ob_go endof 9 of 1 to _ob_pause
_ob_tab 1+ 3 mod to _ob_tab _ob_draw_right _ob_draw_ftr endof 20 of _ob_pause
0= to _ob_pause _ob_draw_ftr endof 6a of 1 to _ob_pause _ob_sel 1+ 6 mod
to _ob_sel _ob_draw_menu _ob_draw_ftr endof 6b of 1 to _ob_pause _ob_sel 5 + 6
mod to _ob_sel _ob_draw_menu _ob_draw_ftr endof d of _ob_enter endof a of
_ob_enter endof 1b of _ob_esc endof endcase ;
: _ob_teardown _ob_net_close _ob_prest _ob_fbok if c emit then _obpx ?dup if
2100 free-mem 0 to _obpx then ;
: _ob_bv " hd:,\\:tbxi -v" $boot ;
: _ob_bs " hd:,\\:tbxi -s" $boot ;
: _ob_launch _ob_go case 1 of _ob_teardown mac-boot endof 2 of _ob_dual
_ob_teardown mac-boot endof 3 of _ob_teardown ['] _ob_bv catch drop mac-boot
endof 4 of _ob_teardown ['] _ob_bs catch drop mac-boot endof 6 of _ob_teardown
" [OFC-Boot] Open Firmware 0 > ready." type cr quit endof endcase ;
: _ob_init_fb 0 to _ob_fbok stdout @ 0= if ['] install-console catch drop then
stdout @ 0= if " screen" ['] output catch if 2drop then " keyboard" ['] input
catch if 2drop then then stdout @ 0= if exit then ['] _ob_gdim catch if 2drop
500 320 then to _ob_h to _ob_w _ob_w 200 < _ob_h 180 < or if exit then 1
to _ob_fbok _ob_geom _ob_fp8 _ob_finit _ob_psave _ob_pload ;
: _ob_tick _ob_poll_sat _ob_poll_pci _ob_poll_cpu _ob_fbok if _ob_draw_right
then ;
0 value _v12mb 0 value _v12rc 0 value _v12fi 0 value _v12f0
0 value _b2_tw 0 value _b2_tx 0 value _b2_lsel
: _v12_ram 0 to _v12mb " /memory@0" find-package if
" reg" rot get-package-property 0= if begin dup c >= while
decode-int drop decode-int drop decode-int 14 rshift
_v12mb + to _v12mb repeat 2drop then then
0 to _v12rc " /options" find-package if
" ram-size" rot get-package-property 0= if 2drop 1 to _v12rc then
then ;
: _b2_isq ( -- flag ) " /" find-package if
" model" rot get-package-property 0= if
dup 0> if 1- then " PowerMac11,2" $= else false then
else false then ;
: _b2_fsc " setfanspeedbyid" _ob_smu $call-method drop ;
: _b2_fset _ob_smu if ['] _b2_fsc catch if 2drop then
else 2drop then ;
: _b2_maxfans _ob_smu 0= if exit then _b2_isq 0= if exit then
fa0 0 _b2_fset bb8 1 _b2_fset c80 2 _b2_fset c80 3 _b2_fset
c80 4 _b2_fset c80 5 _b2_fset 1194 8 _b2_fset ;
: _v12_rrfan _ob_smu 0= _ob_tab 2 <> or if exit then
get-msecs _v12f0 - fa < if exit then get-msecs to _v12f0
_v12fi case
0 of 0 _ob_fan to _fn0 endof 1 of 1 _ob_fan to _fn1 endof
2 of 2 _ob_fan to _fn2 endof 3 of 3 _ob_fan to _fn3 endof
4 of 4 _ob_fan to _fn4 endof 5 of 5 _ob_fan to _fn5 endof
6 of 6 _ob_fan to _fn6 endof 7 of 8 _ob_fan to _fn8 endof
8 of _ob_sw to _swv endof
9 of 10 b0 3f _ob_satrd 0= if _obsb 8 + 2c@-be to _ta0
_obsb a + 2c@-be to _ta1 _obsb 4 + 2c@-be to _va0
_obsb 6 + 2c@-be to _va1 _obsb c + 2c@-be to _ia0
_obsb e + 2c@-be to _ia1 1 to _ob_satok then endof
a of 10 b2 3f _ob_satrd 0= if _obsb 8 + 2c@-be to _tb0
_obsb a + 2c@-be to _tb1 _obsb 4 + 2c@-be to _vb0
_obsb 6 + 2c@-be to _vb1 _obsb c + 2c@-be to _ib0
_obsb e + 2c@-be to _ib1 then endof endcase
_v12fi 1+ b mod to _v12fi ;
: _b2_tbtn ( a l idx -- ) to _ob_idx _ob_cw 8 / to _b2_tw
_ob_ox _ob_idx _b2_tw * + to _b2_tx
_ob_idx 7 = if _ob_ox _ob_cw + _b2_tx - to _b2_tw then
_ob_idx _ob_tab = if e5 e3 else e4 e2 then
_b2_tx _ob_by _b2_tw 24 _card
_ob_idx _ob_tab = if e5 _b2_tx _ob_by 22 + _b2_tw 2 _rect
_b2_tbar if e5 _b2_tx _ob_by _b2_tw 2 _rect then then
_ob_idx _ob_tab = if e3 else e2 then to _ob_bg
_ob_idx _ob_tab = if e9 else ea then to _ob_fg
_b2_tx a + _ob_by c + _ob_fg _ob_bg _str ;
: _b2_tabs_only
" [F1] System" 0 _b2_tbtn " [F2] Boot" 1 _b2_tbtn
" [F3] Thermal" 2 _b2_tbtn " [F4] Mem/SPD" 3 _b2_tbtn
" [F5] CPU/OC" 4 _b2_tbtn " [F6] PCIe/IO" 5 _b2_tbtn
" [F7] Net/Diag" 6 _b2_tbtn " [F8] README" 7 _b2_tbtn ;
: _b2_draw_tabs e4 e1 _ob_ox _ob_by _ob_cw 224 _card _b2_tabs_only ;
: _b2_3d_card e4 ed _ob_ox _ob_cw + 158 - _ob_by 2c + 14e ea _card
" 3D HARDWARE VIEWPORT [G]"
_ob_ox _ob_cw + 14e - _ob_by 36 + e5 ed _str _b2_3d_blit ;
: _b2_tab_0
_b2_dtd ?dup if catch drop else
e4 ed _ob_ox a + _ob_by 2c + _ob_cw 16c - 1ee _card
" [F1] DT MAP (ofc_bios_dtmap.fth standby)"
_ob_ox 16 + _ob_by 38 + e5 ed _str then
_b2_dtp ?dup if catch drop else
e4 ed _ob_ox _ob_cw + 158 - _ob_by 2c + 14e 1ee _card then ;
: _b2_bc ( idx -- ) to _ob_idx
_ob_idx 4 < if _ob_ox c + to _ob_x _ob_by 36 + _ob_idx 6e * + to _ob_y
else _ob_ox 258 + to _ob_x _ob_by 36 + _ob_idx 4 - 6e * + to _ob_y
then _ob_idx _ob_sel = if e3 else ed then to _ob_bg
_ob_idx _ob_sel = if e5 else e4 then _ob_bg _ob_x _ob_y 23c 62 _card
_ob_idx _ob_sel = if e5 _ob_x _ob_y 4 62 _rect then ;
: _b2_bcard ( t-a l s-a l b-a l bc idx -- ) _b2_bc >r >r >r >r >r
_ob_x c + _ob_y c + e9 _ob_bg _str
r> r> _ob_x 1c + _ob_y 28 + ea _ob_bg _str
r> r> _ob_x 1fc + _ob_y c + e0 r> _str ;
: _b2_1card ( idx -- ) case
0 of " [1] Mac OS X 10.5.8 (auto)" " Default hd:,\\:tbxi"
" AUTO" e6 0 _b2_bcard endof
1 of " [2] OS X 10.8.5 OFC2 (hd:2..9)" " 12F45-OFC2-RC1 Graphical (fn=1)"
" 10.8" e5 1 _b2_bcard endof
2 of " [3] NVMe / XNU [UNTESTED]" " nvme_disk + \\:tbxi"
" NVMe" e7 2 _b2_bcard endof
3 of " [4] Dual-Display IOBootNDRV" " Safe 0x97F00000"
" NDRV" ec 3 _b2_bcard endof
4 of " [5] Cycle BIOS Tab (F1..F8)" " Never triggers boot"
" TAB " ef 4 _b2_bcard endof
5 of " [6] Open Firmware 0 > Console" " Quit + free temp buffers"
" 0 > " ea 5 _b2_bcard endof
6 of " [7] Stock Apple ROM Telnet" " Dynamic enet:telnet,<lip>"
" TELN" e7 6 _b2_bcard endof endcase ;
: _b2_tab_1 7 0 do i _b2_1card loop
" [A] ARGS:" _ob_ox 258 + _ob_by 1f0 + ea e1 _str
_b2_bmode case
0 of " NORMAL (fn=1)" endof
1 of " VERBOSE -v KDP" endof
2 of " SINGLE-USER -s" endof
3 of " SAFE (-v -x)" endof endcase
_ob_ox 2a2 + _ob_by 1f0 + e5 e1 _str
" [T] TMO:" _ob_ox 258 + _ob_by 206 + ea e1 _str
_b2_tmax 0= if " OFF" else _b2_tmax _sdec then
_ob_ox 29e + _ob_by 206 + e7 e1 _str ;
: _b2_tab_2 e4 ed _ob_ox a + _ob_by 2e + 1ee 1e8 _card
" [F3] THERMAL & COOLING GUARD" _ob_ox 14 + _ob_by 38 + e5 ed _str
" SCOM FLOOR: 1.25 GHz (0x80035469)" _ob_ox 14 + _ob_by 58 + e6 ed _str
" AIR FANS #0..#5,#8: MAX COOLING" _ob_ox 14 + _ob_by 74 + e5 ed _str
" DELPHI LCS PUMPS #6/#7: UNTOUCHED" _ob_ox 14 + _ob_by 90 + e6 ed _str
_ob_draw_ta ;
: _b2_tab_3 e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - 1e8 _card
" [F4] MEMORY, U4 RANK MAP & SPD DIAGNOSTICS"
_ob_ox 18 + _ob_by 38 + e5 ed _str
" /memory@0 TOTAL:" _ob_ox 18 + _ob_by 5c + ea ed _str
_v12mb _sdec _ob_ox 98 + _ob_by 5c + e6 ed _str
" MB (12B reg, 2..4GB PCI hole aware)" _ob_ox c8 + _ob_by 5c + ea ed _str
" /options ram-size:" _ob_ox 18 + _ob_by 7c + ea ed _str
" ram-size" _ob_optget 2dup _ob_ox a8 + _ob_by 7c + ef ed _str
" 0x2000000" $= if
" (32MB CAP HAZARD - delete via nvram -d)" _ob_ox 118 + _ob_by 7c + e7 ed _str
else " (CUSTOM/RETAIL TRACKER)" _ob_ox 118 + _ob_by 7c + e6 ed _str then
" U4 MC 0xF8002200..2230 & KeyWest I2C SPD (0xA0..0xAE):"
_ob_ox 18 + _ob_by a8 + e9 ed _str
" Press [M] to load ofc_bios_mem_f2.fth & ofc_u4_spd.fth"
_ob_ox 18 + _ob_by c4 + e5 ed _str ;
: _b2_tab_4 _b2_oc5_d 0= if _b2_ld_oc5 then
_b2_oc5_d ?dup if catch if else exit then then
e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - dc _card
" [F5] PPC970MP SPRs & SCOM POWERTUNE (READ-ONLY)"
_ob_ox 18 + _ob_by 38 + e5 ed _str
" PVR:" _ob_ox 18 + _ob_by 54 + ea ed _str
_cpvr _s0x8 _ob_ox 6c + _ob_by 54 + e9 ed _str
" PIR:" _ob_ox f0 + _ob_by 54 + ea ed _str
_cpir _s0x8 _ob_ox 118 + _ob_by 54 + e9 ed _str
" MSR:" _ob_ox 1a0 + _ob_by 54 + ea ed _str
_cmsr _s0x8 _ob_ox 1c8 + _ob_by 54 + e9 ed _str
" SCOM 0x0AA001 PCR:" _ob_ox 18 + _ob_by 74 + ea ed _str
_pcrl _s0x8 _ob_ox a8 + _ob_by 74 + e6 ed _str
" Press [C] to load ofc_bios_cpu_f3.fth (read-only)"
_ob_ox 18 + _ob_by b8 + ef ed _str
e8 e0 _ob_ox a + _ob_by 114 + _ob_cw 14 - 102 _card
e7 _ob_ox c + _ob_by 116 + _ob_cw 18 - 1 _rect
" [ ] Might break your computer -- Experimental OC / Vcore / Cooling"
_ob_ox 18 + _ob_by 120 + e7 e0 _str
"     [UNTESTED - LOCKED] (0 hardware writes in OFC-BIOS v2.2.0)"
_ob_ox 18 + _ob_by 136 + e8 e0 _str
"   PCR Step (SCOM 0x0AA001)       : [LOCKED]"
_ob_ox 18 + _ob_by 154 + ea e0 _str
"   Pulsar2 Clock (0xD4)           : [LOCKED]"
_ob_ox 18 + _ob_by 16e + ea e0 _str
"   SATN Vcore (reg 0x30 / 0x31)   : [LOCKED]"
_ob_ox 18 + _ob_by 188 + ea e0 _str
"   SMU Fan / Pump (cmd 0x4A)      : [LOCKED]"
_ob_ox 18 + _ob_by 1a2 + ea e0 _str ;
: _b2_tab_5 e4 ed _ob_ox a + _ob_by 2e + 1ee 1e8 _card
" [F6] PCIe / GPU / NVMe STATUS" _ob_ox 14 + _ob_by 38 + e5 ed _str
" PRIMARY GPU: GeForce 6600 PCIe x16" _ob_ox 14 + _ob_by 58 + e6 ed _str
" STAGE-1 DUAL: 0x97F00000 IOBootNDRV" _ob_ox 14 + _ob_by 74 + ec ed _str
" NVMe: ofc_bios_v2 dir [N][UNTESTED]" _ob_ox 14 + _ob_by 90 + e7 ed _str
_ob_draw_tb ;
: _b2_urx _b2_vur ?dup if execute else 0 then ;
: _b2_utx _b2_vut ?dup if execute else 0 then ;
: _b2_tab_6 e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - 1e8 _card
" [F7] NET MUX (:4242 + :23 + :22) & OFCV VAULT"
_ob_ox 18 + _ob_by 38 + e5 ed _str
" UDP :4242 OFC-LINK RX/TX:" _ob_ox 18 + _ob_by 5c + ea ed _str
_ob_rxn _b2_urx + _sdec _ob_ox d8 + _ob_by 5c + e6 ed _str
" /" _ob_ox 100 + _ob_by 5c + ea ed _str
_ob_txn _b2_utx + _sdec _ob_ox 114 + _ob_by 5c + e5 ed _str
" TELNET :23 MUX:" _ob_ox 18 + _ob_by 7a + ea ed _str
_b2_nmp if " LIVE (NON-BLANKING)" else " STANDBY (ofc_net_mux.fth)" then
_ob_ox d8 + _ob_by 7a + e6 ed _str
" SSH :22 PLUGIN:" _ob_ox 18 + _ob_by 98 + ea ed _str
" /ofc_ssh.elf (_nm_ssh_vec slot)" _ob_ox d8 + _ob_by 98 + ef ed _str
" OFCV VAULT:" _ob_ox 18 + _ob_by b8 + ea ed _str
" /ofc_dumps.vault  [V] ofc_vault.fth" _ob_ox d8 + _ob_by b8 + e9 ed _str
" AAPL,OSXPanic:" _ob_ox 18 + _ob_by d6 + ea ed _str
" AAPL,OSXPanic" _ob_optget _ob_ox d8 + _ob_by d6 + e7 ed _str
" OPTICAL S/PDIF:" _ob_ox 18 + _ob_by f6 + ea ed _str
" PARKED (no RX detector in RC1)" _ob_ox d8 + _ob_by f6 + ea ed _str ;
: _b2_tab_7 _b2_rm_d 0= if _b2_ld_rm then
_b2_rm_d ?dup if catch drop else
e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - 1e8 _card
" [F8] README (ofc_bios_readme.fth missing on hd:2..9)"
_ob_ox 18 + _ob_by 38 + e7 ed _str then ;
: _b2_draw_right _b2_draw_tabs _ob_tab case
0 of _b2_tab_0 endof 1 of _b2_tab_1 endof 2 of _b2_tab_2 endof
3 of _b2_tab_3 endof 4 of _b2_tab_4 endof 5 of _b2_tab_5 endof
6 of _b2_tab_6 endof 7 of _b2_tab_7 endof endcase ;
: _b2_3d_tick ;
: _b2_teardown _b2_ms_f ?dup if catch drop then
_b2_rm_f ?dup if catch drop then
_b2_lb ?dup if 100 free-mem 0 to _b2_lb then
_b2_pb ?dup if 80 free-mem 0 to _b2_pb then
_b2_3df ?dup if catch drop then _ob_teardown ;
: _v12_ld_nvme " nvme_disk.fth" _b2_ld ;
: _v12_ld_xnu " ofc_xnu_bridge.fth" _b2_ld ;
: _v12_scc " /chosen" find-device
1 encode-int " AAPL,debug-scc" property device-end ;
: _v12_args " /options" find-device
encode-string " boot-args" property device-end ;
: _v12_nv_al " /aliases" find-device
" /ht@0,f2000000/pci@5/nvme@0" encode-string " nvme" property
device-end ;
: _b2_bargs _b2_bmode case
0 of " fn=1 wcte=1" endof
1 of " -v fn=1 wcte=1 debug=0x14e keepsyms=1" endof
2 of " -s fn=1 wcte=1" endof
3 of " -v -x fn=1 wcte=1" endof endcase _v12_args ;
: _v12_go_108 _v12_scc _b2_bargs
" private\etc\ofc-release.json" _b2_fndp ?dup 0= if 4 then
" \:tbxi" rot _b2_pstr $boot ;
: _v12_go_nvme _v12_ld_nvme _v12_ld_xnu _v12_scc _v12_nv_al
" -v keepsyms=1" _v12_args
" ofc_xnu_bridge.fth" _b2_fndp ?dup 0= if 7 then
" \:tbxi" rot _b2_pstr $boot ;
: _b2_go_tel " GO_TEL" _b2_log _b2_tstr _b2_teardown io ;
: _v12_launch _ob_go case
1 of _b2_teardown mac-boot endof
2 of " GO_108" _b2_log _b2_teardown ['] _v12_go_108 catch if drop then
endof
3 of _b2_teardown ['] _v12_go_nvme catch if drop then endof
4 of _ob_dual _b2_teardown mac-boot endof
6 of _b2_teardown " [OFC-BIOS v2.2.0] 0 > ready." type cr quit endof
7 of _b2_go_tel endof
endcase ;
: ob-main _v12_ram 0 to _b2_3dms 1 to _b2_lsel 0 to _b2_lpau
0 to _ob_go 0 to _ob_pause 1 to _ob_sel 0 to _ob_tab c to _ob_rem c
to _ob_lrem _ob_init_fb _ob_open_smu _b2_maxfans
_ob_open_i2c _ob_open_bus _ob_net_init
_b2_linit _b2_nm_init _b2_dt_init
1 to _b2_tbar 1 to _b2_ltbr
" BOOT_V220" _b2_log
_ob_poll_sat _ob_poll_pci _ob_poll_cpu _ob_fbok if _ob_draw_bg _ob_draw_hdr
_b2_draw_right _ob_draw_ftr then
get-msecs
to _ob_ms0 get-msecs to _ob_poll0 0 to _ob_rxms 0 to _ob_kms _ob_tab to _ob_l2
_v12_rrfan _b2_3d_tick _b2_ms_tick
begin _ob_go 0= while _b2_net_poll 0= if
_b2_key_v2 _ob_tab if 1 ms then then
_b2_3d_tick _b2_ms_tick
_ob_tab _ob_l2 <> if _ob_tab to _ob_l2
_b2_ms_v ?dup if catch drop then
_ob_fbok if _b2_draw_right then then
_ob_sel _b2_lsel <> _ob_tab 1 = and if
_ob_fbok if _b2_lsel _b2_1card _ob_sel _b2_1card then
_ob_sel to _b2_lsel then
_b2_tbar _b2_ltbr <> if _b2_tbar to _b2_ltbr
_ob_fbok if _b2_tabs_only then then
get-msecs _ob_poll0 - 7d0 > get-msecs
_ob_rxms - c8 > and if get-msecs to _ob_poll0
_ob_poll_pci _ob_poll_cpu
_ob_fbok if _ob_tab dup 2 = swap 4 >= or if
_b2_draw_right then then
then _ob_pause 0= if
get-msecs _ob_ms0 - 3e8 / to _ob_v1 _b2_tmax _ob_v1 - 0 max to _ob_rem _ob_rem
_ob_lrem <> if _ob_rem to _ob_lrem _ob_fbok if _ob_draw_ftr then then _ob_rem
0= _b2_tmax 0> and if 2 to _ob_go then
else get-msecs _b2_tmax _ob_rem - 3e8 * - to _ob_ms0 then
repeat _v12_launch ;
ob-main
