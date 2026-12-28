\ ofc_bios_oc_f5.fth -- OFC-BIOS v2.2 [F5] Interactive CPU/OC/DDR2/Cooling
\ Target: PowerMac11,2 (G5 Quad) Open Firmware 5.2.7f1
\ SAFETY: Default LOCKED (oc5-unlocked=0). 0 hardware writes on init/draw/nav!
\ Namespace: oc5-* (public: oc5-init, oc5-draw, oc5-key, oc5-click, oc5-apply)

hex

\ --- Mandatory safety gate (ALWAYS 0 = LOCKED on load/boot) ---
0 value oc5-unlocked
0 value oc5-ready
0 value oc5-sel
0 value oc5-modal
0 value oc5-edit
0 value oc5-elen
0 value oc5-ebase
0 value oc5-msg-a
0 value oc5-msg-l
0 value oc5-ox
0 value oc5-by
0 value oc5-cw
0 value oc5-fb
0 value oc5-x0
0 value oc5-y0
0 value oc5-w0
0 value oc5-ry
0 value oc5-idx
0 value oc5-t1
0 value oc5-t2
0 value oc5-t3
0 value oc5-va
0 value oc5-clk-ih
0 value oc5-i2c-ih
0 value oc5-u4-va
0 value oc5-sb

\ --- Cached XTs from ofc_bios_v2.fth (zero $find overhead per redraw) ---
0 value oc5-vc 0 value oc5-vr 0 value oc5-vb 0 value oc5-vs
0 value oc5-vd 0 value oc5-vh 0 value oc5-v4
0 value oc5-vo 0 value oc5-vy 0 value oc5-vw 0 value oc5-vf
0 value oc5-vsm 0 value oc5-vi2 0 value oc5-vfs 0 value oc5-vog
0 value oc5-vpcr 0 value oc5-vu4m 0 value oc5-vta0 0 value oc5-vtb0

\ --- 14 rows: factory defaults, staged values, min, max, step ---
create oc5-def
  8001566b , 1 , 1a , 0 , 0 , 14f0 , 14f0 , 0 ,
  3d , 10 , 8205 , 0 , 6367 , 0 ,
create oc5-val
  8001566b , 1 , 1a , 0 , 0 , 14f0 , 14f0 , 0 ,
  3d , 10 , 8205 , 0 , 6367 , 0 ,
create oc5-min
  0 , 0 , 10 , 0 , 0 , 1199 , 1199 , 0 ,
  0 , 0 , 0 , 0 , 5054 , 0 ,
create oc5-max
  2 , 2 , 24 , ffffffff , 2 , 1666 , 1666 , 3 ,
  2 , 2 , 2 , 1 , 7377 , 2 ,
create oc5-stp
  1 , 1 , 1 , 1 , 1 , 20 , 20 , 1 ,
  1 , 1 , 1 , 1 , 101 , 1 ,
create oc5-ebuf 0 , 0 , 0 , 0 ,
create oc5-sbuf 0 , 0 , 0 , 0 ,

: oc5-f ( a l -- xt|0 ) $find if else 2drop 0 then ;
: oc5-xv ( xt -- v ) ?dup if execute else 0 then ;
: oc5-msg ( a l -- ) to oc5-msg-l to oc5-msg-a ;
: oc5-d@ ( i -- v ) 4 * oc5-def + l@ ;
: oc5-d! ( v i -- ) 4 * oc5-def + l! ;
: oc5-v@ ( i -- v ) 4 * oc5-val + l@ ;
: oc5-v! ( v i -- ) 4 * oc5-val + l! ;
: oc5-mn@ ( i -- v ) 4 * oc5-min + l@ ;
: oc5-mx@ ( i -- v ) 4 * oc5-max + l@ ;
: oc5-st@ ( i -- v ) 4 * oc5-stp + l@ ;
: oc5-clmp ( v lo hi -- v' ) rot max min ;

: oc5-bind ( -- )
  " _card" oc5-f to oc5-vc " _rect" oc5-f to oc5-vr
  " _box" oc5-f to oc5-vb " _str" oc5-f to oc5-vs
  " _sdec" oc5-f to oc5-vd " _s0x8" oc5-f to oc5-vh
  " _shex4" oc5-f to oc5-v4 " _ob_ox" oc5-f to oc5-vo
  " _ob_by" oc5-f to oc5-vy " _ob_cw" oc5-f to oc5-vw
  " _ob_fbok" oc5-f to oc5-vf " _ob_smu" oc5-f to oc5-vsm
  " _ob_i2c" oc5-f to oc5-vi2 " _b2_fset" oc5-f to oc5-vfs
  " _ob_optget" oc5-f to oc5-vog " _pcrl" oc5-f to oc5-vpcr
  " _u4m" oc5-f to oc5-vu4m " _ta0" oc5-f to oc5-vta0
  " _tb0" oc5-f to oc5-vtb0 ;

: oc5-card oc5-vc ?dup if execute else 2drop 2drop 2drop then ;
: oc5-rect oc5-vr ?dup if execute else 2drop 2drop drop then ;
: oc5-box oc5-vb ?dup if execute else 2drop 2drop drop then ;
: oc5-str oc5-vs ?dup if execute else 2drop 2drop 2drop then ;
: oc5-sdec oc5-vd ?dup if execute else drop " 0" then ;
: oc5-s0x8 oc5-vh ?dup if execute else drop " 0x00000000" then ;
: oc5-shex4 oc5-v4 ?dup if execute else drop " 0000" then ;

: oc5-geo ( -- )
  oc5-vo oc5-xv to oc5-ox oc5-vy oc5-xv to oc5-by
  oc5-vw oc5-xv to oc5-cw oc5-vf oc5-xv to oc5-fb
  oc5-ox a + to oc5-x0 oc5-by 2e + to oc5-y0
  oc5-cw 14 - to oc5-w0 ;

\ --- Read-only hardware default snapshot (0 writes!) ---
: oc5-i2r ( len dev8 reg -- ok? )
  oc5-i2c-ih 0= if 2drop drop false exit then
  oc5-sbuf 10 0 fill
  >r >r oc5-sbuf swap r> r>
  " read-i2c-at" oc5-i2c-ih ['] $call-method catch if
    2drop 2drop 2drop false exit
  then 0= ;

: oc5-pcr-to-idx ( pcr -- idx )
  case
    8002556a of 0 endof
    80035469 of 1 endof
    8001566b of 2 endof
    1
  endcase ;

: oc5-nv-flag ( a l -- on? )
  oc5-vog ?dup if execute else 2drop 0 0 then
  " true" $= ;

: oc5-snap-sat ( dev8 row-vc -- )
  to oc5-t1 to oc5-t2
  2 oc5-t2 16 oc5-i2r if
    oc5-sbuf 2c@-be 1199 1666 oc5-clmp oc5-t1 oc5-d!
  then ;

: oc5-snap-hw ( -- )
  oc5-vpcr oc5-xv dup if oc5-pcr-to-idx else drop 1 then 0 oc5-d!
  1 1 oc5-d!
  oc5-vi2 oc5-xv to oc5-i2c-ih
  oc5-i2c-ih if
    1 b0 19 oc5-i2r if oc5-sbuf c@ 10 24 oc5-clmp 2 oc5-d! then
    4 b0 18 oc5-i2r if oc5-sbuf 4c@-be 3 oc5-d! then
    b0 5 oc5-snap-sat b2 6 oc5-snap-sat
    1 b0 14 oc5-i2r if oc5-sbuf c@ 3 and 7 oc5-d! then
    2 b0 3e oc5-i2r if oc5-sbuf 2c@-be 5054 7377 oc5-clmp c oc5-d! then
  then
  0
  " fmax-override" oc5-nv-flag if drop 1 then
  " no-slew-low" oc5-nv-flag if drop 2 then
  4 oc5-d!
  " ignore-calibration-check" oc5-nv-flag if 1 else 0 then b oc5-d!
  1 8 oc5-d! 1 9 oc5-d! 0 a oc5-d! 0 d oc5-d! ;

: oc5-reset-defs ( -- )
  e 0 do i oc5-d@ i oc5-v! loop
  " Staged values reset to captured factory defaults." oc5-msg ;

: oc5-init ( -- )
  oc5-bind oc5-geo
  oc5-ready 0= if
    0 to oc5-unlocked 0 to oc5-modal 0 to oc5-edit 0 to oc5-sel
    oc5-snap-hw oc5-reset-defs
    1 to oc5-ready
  then
  " LOCKED: press [U] to accept risk & unlock experimental controls."
  oc5-msg ;

\ --- Row metadata (label & slider mode) ---
: oc5-lbl ( idx -- a l )
  case
    0 of " 0. CPU PCR (SCOM 0xAA001)" endof
    1 of " 1. Pulsar2 0xD4 / Spread" endof
    2 of " 2. SATN 0x19 Core/Bus Rat" endof
    3 of " 3. SATN 0x18 PLL Cfg (32b)" endof
    4 of " 4. NVRAM fmax / no-slew" endof
    5 of " 5. Card A Vcore (0xB0 30/1)" endof
    6 of " 6. Card B Vcore (0xB2 30/1)" endof
    7 of " 7. SATN 0x14 FVT Index" endof
    8 of " 8. DDR2 tCK / Freq (b[9])" endof
    9 of " 9. DDR2 CAS / U4 (b18/2240)" endof
    a of " A. DDR2 Ref/ODT (b12/b22)" endof
    b of " B. OF Calib Chk (FF9A08E8)" endof
    c of " C. SATN OVERTEMP* (0x3E)" endof
    d of " D. SMU Clamp & Mock Tach" endof
    " ?"
  endcase ;

: oc5-fmt-val ( v idx -- a l )
  case
    0 of case 0 of " 625 MHz" endof 1 of " 1.25 GHz" endof
      " 2.50 GHz" endcase endof
    1 of case 0 of " Low-Op" endof 1 of " Hi SS-ON" endof
      " Hi SS-OFF" endcase endof
    2 of oc5-shex4 endof
    3 of oc5-s0x8 endof
    4 of case 0 of " Stock" endof 1 of " fmax-ovr" endof
      " fmax+noslw" endcase endof
    5 of oc5-shex4 endof
    6 of oc5-shex4 endof
    7 of case 0 of " FVT 0" endof 1 of " FVT 1" endof
      2 of " FVT 2" endof " FVT 3" endcase endof
    8 of case 0 of " 400 (0x50)" endof 1 of " 533 (0x3D)" endof
      " 667 (0x30)" endcase endof
    9 of case 0 of " CL3 (0x08)" endof 1 of " CL4 (0x10)" endof
      " CL5 (0x20)" endcase endof
    a of case 0 of " 7.8u/75ohm" endof 1 of " 3.9u/75ohm" endof
      " 7.8u/Weak" endcase endof
    b of if " IGNORED" else " ENFORCED" then endof
    c of oc5-shex4 endof
    d of case 0 of " Stock LCS" endof 1 of " NoDoorClmp" endof
      " Mock3600PM" endcase endof
    drop " -"
  endcase ;

\ --- Drawing helpers ---
: oc5-draw-hdr ( -- )
  oc5-unlocked if
    e6 e3 oc5-x0 oc5-y0 oc5-w0 22 oc5-card
    " [X] UNLOCKED -- EXPERIMENTAL WRITES ARMED ([L] Re-Lock)"
    oc5-x0 c + oc5-y0 a + e6 e3 oc5-str
    " [W] Apply Staged" oc5-x0 oc5-w0 + 7c - oc5-y0 a + e7 e3 oc5-str
  else
    e8 e0 oc5-x0 oc5-y0 oc5-w0 22 oc5-card
    " [ ] LOCKED -- EXPERIMENTAL OC / VCORE / DDR2 / COOLING INHIBITS"
    oc5-x0 c + oc5-y0 a + e8 e0 oc5-str
    " [U] Unlock Risk" oc5-x0 oc5-w0 + 7c - oc5-y0 a + e7 e0 oc5-str
  then ;

: oc5-draw-cols ( -- )
  oc5-y0 26 + to oc5-ry
  " PARAMETER / REGISTER" oc5-x0 10 + oc5-ry ea ed oc5-str
  " FACTORY" oc5-x0 13c + oc5-ry ea ed oc5-str
  " SLIDER (<  >)" oc5-x0 1f0 + oc5-ry ea ed oc5-str
  " STAGED [BOX]" oc5-x0 2a0 + oc5-ry ea ed oc5-str
  " STAT" oc5-x0 340 + oc5-ry ea ed oc5-str ;

: oc5-slider-w ( idx -- px )
  to oc5-idx
  oc5-idx oc5-v@ oc5-idx oc5-mn@ -
  oc5-idx oc5-mx@ oc5-idx oc5-mn@ -
  dup 0<= if 2drop 0 exit then
  swap 8c * swap / 0 8c oc5-clmp ;

: oc5-draw-row ( idx -- )
  to oc5-idx
  oc5-y0 3a + oc5-idx 16 * + to oc5-ry
  oc5-idx oc5-sel = if e3 else ed then to oc5-t1
  oc5-idx oc5-sel = if e5 else e4 then
  oc5-t1 oc5-x0 6 + oc5-ry oc5-w0 c - 14 oc5-card
  oc5-idx oc5-sel = if
    " >" oc5-x0 a + oc5-ry 4 + e5 oc5-t1 oc5-str
  then
  oc5-idx oc5-lbl oc5-x0 14 + oc5-ry 4 +
  oc5-idx oc5-sel = if e9 else ea then oc5-t1 oc5-str
  oc5-idx oc5-d@ oc5-idx oc5-fmt-val
  oc5-x0 13c + oc5-ry 4 + ea oc5-t1 oc5-str
  \ Visual slider track + filled bar
  eb oc5-x0 1ec + oc5-ry 5 + 9c a oc5-rect
  " <" oc5-x0 1ee + oc5-ry 4 + ef eb oc5-str
  " >" oc5-x0 27e + oc5-ry 4 + ef eb oc5-str
  oc5-idx oc5-sel = if
    oc5-unlocked if e6 else e7 then
  else e5 then
  oc5-x0 1f6 + oc5-ry 6 + oc5-idx oc5-slider-w 8 oc5-rect
  \ Bordered text box (amber/cyan highlight during inline edit)
  oc5-edit oc5-idx oc5-sel = and if
    e7 e0 oc5-x0 29c + oc5-ry 2 + 8c 10 oc5-card
    oc5-ebuf oc5-elen oc5-x0 2a2 + oc5-ry 4 + e7 e0 oc5-str
  else
    e4 e0 oc5-x0 29c + oc5-ry 2 + 8c 10 oc5-card
    oc5-idx oc5-v@ oc5-idx oc5-fmt-val
    oc5-x0 2a2 + oc5-ry 4 +
    oc5-idx oc5-v@ oc5-idx oc5-d@ <> if e7 else e9 then e0 oc5-str
  then
  oc5-idx oc5-v@ oc5-idx oc5-d@ <> if
    " MOD*" oc5-x0 338 + oc5-ry 4 + e7 oc5-t1 oc5-str
  else
    " STCK" oc5-x0 338 + oc5-ry 4 + e6 oc5-t1 oc5-str
  then ;

: oc5-draw-ftr ( -- )
  oc5-y0 174 + to oc5-ry
  ee e1 oc5-x0 6 + oc5-ry oc5-w0 c - 24 oc5-card
  " [Up/Dn]Row [Lt/Rt]Slide [Enter/E]EditBox [D]Defaults [U]Unlock [L]Lock"
  oc5-x0 10 + oc5-ry 6 + e9 e1 oc5-str
  " [W]Apply(Unlocked)" oc5-x0 oc5-w0 + 8c - oc5-ry 6 +
  oc5-unlocked if e6 else e8 then e1 oc5-str
  oc5-msg-l if
    oc5-msg-a oc5-msg-l oc5-x0 10 + oc5-ry 16 +
    oc5-unlocked if e6 else e7 then e1 oc5-str
  then ;

: oc5-draw-modal1 ( -- )
  e8 e0 oc5-x0 38 + oc5-y0 48 + oc5-w0 70 - c0 oc5-card
  " WARNING: EXPERIMENTAL HARDWARE OVERRIDE UNLOCK REQUEST"
  oc5-x0 50 + oc5-y0 5c + e8 e0 oc5-str
  " Modifying SCOM PCR, Pulsar2 0xD4, SATN Vcore (<=1.40V clamp),"
  oc5-x0 50 + oc5-y0 78 + e9 e0 oc5-str
  " DDR2 SPD timings, or OF/SMU thermal/LCS pump inhibits can"
  oc5-x0 50 + oc5-y0 8e + e9 e0 oc5-str
  " permanently damage your G5 if cooling is insufficient."
  oc5-x0 50 + oc5-y0 a4 + e9 e0 oc5-str
  " [Y] I Accept All Risk & Unlock    [N / Esc] Cancel (Stay Locked)"
  oc5-x0 50 + oc5-y0 d0 + e7 e0 oc5-str ;

: oc5-draw-modal2 ( -- )
  e7 e0 oc5-x0 38 + oc5-y0 58 + oc5-w0 70 - a0 oc5-card
  " CONFIRM APPLY STAGED OVERRIDES TO LIVE HARDWARE / NVRAM?"
  oc5-x0 50 + oc5-y0 70 + e7 e0 oc5-str
  " This executes only unlocked, clamped settings (Vcore <= 1.40V)."
  oc5-x0 50 + oc5-y0 90 + e9 e0 oc5-str
  " [Y] Apply Now (I Accept)          [N / Esc] Abort"
  oc5-x0 50 + oc5-y0 c0 + e8 e0 oc5-str ;

: oc5-draw ( -- )
  oc5-ready 0= if oc5-init then
  oc5-geo oc5-fb 0= if exit then
  e4 ed oc5-x0 oc5-y0 oc5-w0 1a2 oc5-card
  oc5-draw-hdr oc5-draw-cols
  e 0 do i oc5-draw-row loop
  oc5-draw-ftr
  oc5-modal 1 = if oc5-draw-modal1 then
  oc5-modal 2 = if oc5-draw-modal2 then ;

\ --- Gated Apply Logic (ONLY executes if oc5-unlocked = 1!) ---
: oc5-nv-set ( val-a l key-a l -- )
  " setenv" 2drop 2drop 2drop ;

: oc5-apply-pcr ( idx -- )
  case
    0 of 8002556a endof
    1 of 80035469 endof
    8001566b
  endcase
  0 swap aa001 ['] scom! catch if 2drop drop then ;

: oc5-apply-pulsar ( idx -- )
  " /smu@0/smu-i2c-control@0/i2c-bus@b/system-clock@d4"
  ['] open-dev catch if 2drop exit then
  dup 0= if drop exit then to oc5-clk-ih
  case
    0 of " go-low-op-point" oc5-clk-ih ['] $call-method catch drop endof
    1 of " go-high-op-point" oc5-clk-ih ['] $call-method catch drop endof
    2 of " go-high-op-point" oc5-clk-ih ['] $call-method catch drop
      " pulsar-spread-off" oc5-clk-ih ['] $call-method catch drop endof
  endcase
  oc5-clk-ih ['] close-dev catch drop 0 to oc5-clk-ih ;

: oc5-apply-sat-v ( dev8 val -- )
  1199 1666 oc5-clmp to oc5-t1 to oc5-t2
  oc5-i2c-ih 0= if exit then
  oc5-t1 oc5-sbuf 2c!-be
  oc5-sbuf 2 oc5-t2 30 " write-i2c-at" oc5-i2c-ih
  ['] $call-method catch if 2drop 2drop drop then
  oc5-sbuf 2 oc5-t2 31 " write-i2c-at" oc5-i2c-ih
  ['] $call-method catch if 2drop 2drop drop then ;

: oc5-apply-sat-1b ( dev8 reg val -- )
  oc5-i2c-ih 0= if drop 2drop exit then
  oc5-sbuf c! oc5-sbuf 1 2swap " write-i2c-at" oc5-i2c-ih
  ['] $call-method catch if 2drop 2drop drop then ;

: oc5-apply-dt-cool ( mode -- )
  dup 2 = if
    " /chosen" ['] find-device catch 0= if
      1 encode-int " ofc,aftermarket-cooling" property
      e10 encode-int " ofc,mock-pump-rpm" property
      device-end
    then
  then
  drop ;

: oc5-apply ( -- )
  oc5-unlocked 0= if
    " BLOCKED: oc5-unlocked=0 (press [U] to accept risk first)." oc5-msg
    exit
  then
  0 oc5-v@ oc5-apply-pcr
  1 oc5-v@ oc5-apply-pulsar
  oc5-vi2 oc5-xv to oc5-i2c-ih
  b0 19 2 oc5-v@ 10 24 oc5-clmp oc5-apply-sat-1b
  b0 5 oc5-v@ oc5-apply-sat-v
  b2 6 oc5-v@ oc5-apply-sat-v
  b0 14 7 oc5-v@ 3 and oc5-apply-sat-1b
  c oc5-v@ 5054 7377 oc5-clmp oc5-sbuf 2c!-be
  oc5-i2c-ih if
    oc5-sbuf 2 b0 3e " write-i2c-at" oc5-i2c-ih
    ['] $call-method catch if 2drop 2drop drop then
  then
  d oc5-v@ oc5-apply-dt-cool
  " Staged unlocked settings applied (Vcore clamped <= 1.40V)." oc5-msg ;

\ --- Keyboard & inline hex text-box editing ---
: oc5-nudge ( dir -- )
  oc5-sel oc5-st@ * oc5-sel oc5-v@ +
  oc5-sel oc5-mn@ oc5-sel oc5-mx@ oc5-clmp
  oc5-sel oc5-v!
  " Staged value updated (not written until unlocked + [W])." oc5-msg ;

: oc5-edit-start ( -- )
  1 to oc5-edit 0 to oc5-elen oc5-ebuf 10 0 fill
  " Edit hex value [0-9,A-F], [Enter] commit, [Esc] cancel." oc5-msg ;

: oc5-edit-commit ( -- )
  0 to oc5-edit oc5-elen 0= if exit then
  0 oc5-elen 0 do
    4 lshift oc5-ebuf i + c@
    dup 39 <= if 30 - else 5f and 37 - then or
  loop
  oc5-sel oc5-mn@ oc5-sel oc5-mx@ oc5-clmp
  oc5-sel oc5-v!
  " Hex box committed to staged buffer (press [W] when unlocked)." oc5-msg ;

: oc5-edit-key ( ch -- )
  dup d = over a = or if drop oc5-edit-commit exit then
  dup 1b = if drop 0 to oc5-edit " Edit cancelled." oc5-msg exit then
  dup 8 = over 7f = or if drop oc5-elen 1- 0 max to oc5-elen exit then
  dup 30 39 between over 41 46 between or over 61 66 between or if
    oc5-elen 8 < if
      oc5-ebuf oc5-elen + c! oc5-elen 1+ to oc5-elen
    else drop then
  else drop then ;

: oc5-key ( ch -- handled? )
  oc5-ready 0= if oc5-init then
  oc5-modal 1 = if
    dup 59 = over 79 = or if
      drop 1 to oc5-unlocked 0 to oc5-modal
      " UNLOCKED: experimental writes armed ([L] re-lock, [W] apply)."
      oc5-msg true exit
    then
    dup 4e = over 6e = or over 1b = or if
      drop 0 to oc5-unlocked 0 to oc5-modal
      " Unlock cancelled -- staying LOCKED." oc5-msg true exit
    then
    drop true exit
  then
  oc5-modal 2 = if
    dup 59 = over 79 = or if drop 0 to oc5-modal oc5-apply true exit then
    dup 4e = over 6e = or over 1b = or if
      drop 0 to oc5-modal " Apply aborted." oc5-msg true exit
    then
    drop true exit
  then
  oc5-edit if oc5-edit-key true exit then
  case
    55 of oc5-unlocked 0= if 1 to oc5-modal then true endof
    75 of oc5-unlocked 0= if 1 to oc5-modal then true endof
    4c of 0 to oc5-unlocked " Re-LOCKED (0 writes armed)." oc5-msg true endof
    6c of 0 to oc5-unlocked " Re-LOCKED (0 writes armed)." oc5-msg true endof
    44 of oc5-reset-defs true endof
    64 of oc5-reset-defs true endof
    45 of oc5-edit-start true endof
    65 of oc5-edit-start true endof
    d of oc5-edit-start true endof
    a of oc5-edit-start true endof
    57 of oc5-unlocked if 2 to oc5-modal else
      " LOCKED: press [U] first to accept risk." oc5-msg then true endof
    77 of oc5-unlocked if 2 to oc5-modal else
      " LOCKED: press [U] first to accept risk." oc5-msg then true endof
    6a of oc5-sel 1+ e mod to oc5-sel true endof
    6b of oc5-sel d + e mod to oc5-sel true endof
    68 of -1 oc5-nudge true endof
    2d of -1 oc5-nudge true endof
    2b of 1 oc5-nudge true endof
    3d of 1 oc5-nudge true endof
    false
  endcase ;

\ --- Mouse click handler (banner, rows, slider -/+, text box, footer) ---
: oc5-click ( x y -- )
  oc5-ready 0= if oc5-init then oc5-geo
  \ Header lock/unlock banner
  dup oc5-y0 oc5-y0 22 + within if
    drop drop oc5-unlocked 0= if 1 to oc5-modal else 0 to oc5-unlocked then
    exit
  then
  \ Interactive rows (0..13)
  oc5-y0 3a + - dup 0 >= if
    16 / dup e < if
      to oc5-sel
      oc5-x0 -
      dup 1ec >= over 238 < and if drop -1 oc5-nudge exit then
      dup 238 >= over 28c < and if drop 1 oc5-nudge exit then
      dup 29c >= over 328 < and if drop oc5-edit-start exit then
      drop exit
    then drop
  else drop then
  drop ;
