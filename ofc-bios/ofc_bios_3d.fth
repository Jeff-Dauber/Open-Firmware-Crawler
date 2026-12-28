\ ofc_bios_3d.fth -- OFC-BIOS v2.2 Fast Multi-Mac 3D Wireframe Engine
\ Target: PowerPC Open Firmware 5.2.7f1 (320x192 8-bpp CLUT)
\ Optimizations: 8-corner vertex cache, branchless-clip fast Bresenham,
\   native fill for H-edges, dirty-row clear/blit, direct VRAM row move.
\ Namespace: _3d_* (public: ofc-3d-init/step/next-mac/draw/free)

hex

0 value _3d_buf 0 value _3d_yaw 0 value _3d_det
0 value _3d_prof -1 value _3d_mode e5 value _3d_col
0 value _3d_x_sel 0 value _3d_x_ta0 0 value _3d_x_tb0
0 value _3d_x_rxn 0 value _3d_x_urx
0 value _3d_sub 0 value _3d_tx 0 value _3d_ty 0 value _3d_tval
0 value _3d_qx0 0 value _3d_qy0 0 value _3d_qx1 0 value _3d_qy1
0 value _3d_qx2 0 value _3d_qy2 0 value _3d_tc 0 value _3d_t20
0 value _3d_t10 0 value _3d_t21 0 value _3d_xa 0 value _3d_xb
0 value _3d_bob 0 value _3d_ta 0 value _3d_tb 0 value _3d_gx
0 value _3d_gz 0 value _3d_gh 0 value _3d_gpx 0 value _3d_gpy
0 value _3d_fx0 0 value _3d_fy0 0 value _3d_fx1 0 value _3d_fy1
0 value _3d_fx2 0 value _3d_fy2
0 value _3d_x_fbl 0 value _3d_x_fbs 0 value _3d_x_w 0 value _3d_x_h
0 value _3d_sy 0 value _3d_cy 0 value _3d_xr 0 value _3d_yr
0 value _3d_zr 0 value _3d_zp 0 value _3d_x0 0 value _3d_y0
0 value _3d_x1 0 value _3d_y1 0 value _3d_dx 0 value _3d_dy
0 value _3d_sx 0 value _3d_syi 0 value _3d_er 0 value _3d_e2
0 value _3d_pt 0 value _3d_ys
0 value _3d_miny bf value _3d_maxy 0 value _3d_pmy bf value _3d_pxy
0 value _3d_bl0 0 value _3d_bl1 0 value _3d_bsrc 0 value _3d_bdst
0 value _3d_fbv 0 value _3d_fbst
0 value _3d_bx0 0 value _3d_by0 0 value _3d_bz0
0 value _3d_bx1 0 value _3d_by1 0 value _3d_bz1
0 value _3d_p0x 0 value _3d_p0y 0 value _3d_p1x 0 value _3d_p1y
0 value _3d_p2x 0 value _3d_p2y 0 value _3d_p3x 0 value _3d_p3y
0 value _3d_p4x 0 value _3d_p4y 0 value _3d_p5x 0 value _3d_p5y
0 value _3d_p6x 0 value _3d_p6y 0 value _3d_p7x 0 value _3d_p7y
0 value _3d_ix 0 value _3d_iy 0 value _3d_iz
0 value _3d_mx 0 value _3d_my

create _3d_stbl
  80 c, 8c c, 99 c, a5 c, b1 c, bc c, c7 c, d1 c,
  da c, e2 c, ea c, f0 c, f5 c, fa c, fd c, fe c,
  ff c, fe c, fd c, fa c, f5 c, f0 c, ea c, e2 c,
  da c, d1 c, c7 c, bc c, b1 c, a5 c, 99 c, 8c c,
  80 c, 74 c, 67 c, 5b c, 4f c, 44 c, 39 c, 2f c,
  26 c, 1e c, 16 c, 10 c, 0b c, 06 c, 03 c, 02 c,
  01 c, 02 c, 03 c, 06 c, 0b c, 10 c, 16 c, 1e c,
  26 c, 2f c, 39 c, 44 c, 4f c, 5b c, 67 c, 74 c,

\ 256-step interpolated sin/cos (~4.3s/rev @ 60 FPS, 0 extra LUT bytes)
: _3d_sin ( a -- s )
  ff and dup 2 rshift dup _3d_stbl + c@ 80 -
  swap 1+ 3f and _3d_stbl + c@ 80 -
  rot 3 and dup >r * swap 4 r> - * + 4 / ;
: _3d_cos ( a -- c ) 40 + _3d_sin ;

\ --- Clipped fallback & fast unclipped Bresenham line drawer ---
: _3d_px ( x y -- )
  dup 0 >= over c0 < and if
    over 0 >= 2 pick 140 < and if
      140 * + _3d_buf + _3d_col swap c! exit
    then
  then 2drop ;

: _3d_ok? ( -- flag )
  _3d_x0 _3d_x1 or _3d_y0 or _3d_y1 or 0< if 0 exit then
  _3d_x0 140 < _3d_x1 140 < and
  _3d_y0 c0 < and _3d_y1 c0 < and ;

: _3d_dtrack ( -- )
  _3d_y0 _3d_y1 min 0 max bf min _3d_miny min to _3d_miny
  _3d_y0 _3d_y1 max 0 max bf min _3d_maxy max to _3d_maxy ;

: _3d_lc ( -- )
  _3d_dx _3d_dy + to _3d_er
  190 0 do
    _3d_x0 _3d_y0 _3d_px
    _3d_x0 _3d_x1 = _3d_y0 _3d_y1 = and if unloop exit then
    _3d_er 2* dup _3d_dy >= if
      _3d_er _3d_dy + to _3d_er _3d_x0 _3d_sx + to _3d_x0
    then
    _3d_dx <= if
      _3d_er _3d_dx + to _3d_er _3d_y0 _3d_syi + to _3d_y0
    then
  loop ;

: _3d_lf ( -- )
  _3d_dy 0= if
    _3d_x0 _3d_x1 min _3d_y0 140 * + _3d_buf +
    _3d_dx 1+ _3d_col fill exit
  then
  _3d_y0 140 * _3d_x0 + _3d_buf + to _3d_pt
  _3d_syi 0< if -140 else 140 then to _3d_ys
  _3d_dx 0= if
    _3d_dy negate 1+ 0 do
      _3d_col _3d_pt c! _3d_pt _3d_ys + to _3d_pt
    loop exit
  then
  _3d_dx _3d_dy negate > if
    _3d_dy negate 2* to _3d_e2
    _3d_e2 _3d_dx - to _3d_er
    _3d_e2 _3d_dx 2* - to _3d_bx0
    _3d_dx 1+ 0 do
      _3d_col _3d_pt c!
      _3d_pt _3d_sx +
      _3d_er 0< if _3d_er _3d_e2 + else _3d_ys + _3d_er _3d_bx0 + then
      to _3d_er to _3d_pt
    loop exit
  then
  _3d_dx 2* to _3d_e2
  _3d_e2 _3d_dy + to _3d_er
  _3d_e2 _3d_dy 2* + to _3d_bx0
  _3d_dy negate 1+ 0 do
    _3d_col _3d_pt c!
    _3d_pt _3d_ys +
    _3d_er 0< if _3d_er _3d_e2 + else _3d_sx + _3d_er _3d_bx0 + then
    to _3d_er to _3d_pt
  loop ;

: _3d_line ( x0 y0 x1 y1 -- )
  to _3d_y1 to _3d_x1 to _3d_y0 to _3d_x0
  _3d_dtrack
  _3d_x1 _3d_x0 - abs to _3d_dx
  _3d_y1 _3d_y0 - abs negate to _3d_dy
  _3d_x0 _3d_x1 < if 1 else -1 then to _3d_sx
  _3d_y0 _3d_y1 < if 1 else -1 then to _3d_syi
  _3d_ok? if _3d_lf else _3d_lc then ;

\ --- Fixed-point 3D projection (pitch cos=117/0x75 sin=49/0x31) ---
: _3d_proj ( x y z -- sx sy )
  to _3d_iz to _3d_iy to _3d_ix
  _3d_ix _3d_cy * _3d_iz _3d_sy * + 80 / to _3d_xr
  _3d_iz _3d_cy * _3d_ix _3d_sy * - 80 / to _3d_zr
  _3d_iy 75 * _3d_zr 31 * - 80 / to _3d_yr
  _3d_iy 31 * _3d_zr 75 * + 80 / to _3d_zp
  104 _3d_zp + 40 max
  dup _3d_xr dc * swap / a0 +
  swap 60 _3d_yr dc * rot / - ;

: _3d_edge ( x0 y0 z0 x1 y1 z1 -- )
  _3d_proj >r >r _3d_proj r> r> _3d_line ;

\ Project all 8 box corners ONCE (120 vs 360 calls on Quad Profile 0!)
: _3d_box ( x0 y0 z0 x1 y1 z1 -- )
  to _3d_bz1 to _3d_by1 to _3d_bx1
  to _3d_bz0 to _3d_by0 to _3d_bx0
  _3d_bx0 _3d_by0 _3d_bz0 _3d_proj to _3d_p0y to _3d_p0x
  _3d_bx1 _3d_by0 _3d_bz0 _3d_proj to _3d_p1y to _3d_p1x
  _3d_bx1 _3d_by0 _3d_bz1 _3d_proj to _3d_p2y to _3d_p2x
  _3d_bx0 _3d_by0 _3d_bz1 _3d_proj to _3d_p3y to _3d_p3x
  _3d_bx0 _3d_by1 _3d_bz0 _3d_proj to _3d_p4y to _3d_p4x
  _3d_bx1 _3d_by1 _3d_bz0 _3d_proj to _3d_p5y to _3d_p5x
  _3d_bx1 _3d_by1 _3d_bz1 _3d_proj to _3d_p6y to _3d_p6x
  _3d_bx0 _3d_by1 _3d_bz1 _3d_proj to _3d_p7y to _3d_p7x
  _3d_p0x _3d_p0y _3d_p1x _3d_p1y _3d_line
  _3d_p1x _3d_p1y _3d_p2x _3d_p2y _3d_line
  _3d_p2x _3d_p2y _3d_p3x _3d_p3y _3d_line
  _3d_p3x _3d_p3y _3d_p0x _3d_p0y _3d_line
  _3d_p4x _3d_p4y _3d_p5x _3d_p5y _3d_line
  _3d_p5x _3d_p5y _3d_p6x _3d_p6y _3d_line
  _3d_p6x _3d_p6y _3d_p7x _3d_p7y _3d_line
  _3d_p7x _3d_p7y _3d_p4x _3d_p4y _3d_line
  _3d_p0x _3d_p0y _3d_p4x _3d_p4y _3d_line
  _3d_p1x _3d_p1y _3d_p5x _3d_p5y _3d_line
  _3d_p2x _3d_p2y _3d_p6x _3d_p6y _3d_line
  _3d_p3x _3d_p3y _3d_p7x _3d_p7y _3d_line ;

\ --- Safe dynamic $find telemetry helpers (cached once in ofc-3d-init) ---
: _3d_find ( adr len -- xt|0 )
  $find if else 2drop 0 then ;

: _3d_xv ( xt def -- val )
  swap ?dup if nip execute else then ;

: _3d_tcol ( rawQ6 -- col )
  dup 1040 < if drop e6 exit then
  14c0 < if e7 else e8 then ;

: _3d_gcol ( -- col )
  _3d_x_rxn 0 _3d_xv _3d_x_urx 0 _3d_xv +
  if e6 else e5 then ;

\ --- Ground grid & 6 Parametric Mac Silhouettes ---
: _3d_grid ( -- )
  e4 to _3d_col
  -40 -44 -40 40 -44 -40 _3d_edge
  -40 -44 0 40 -44 0 _3d_edge
  -40 -44 40 40 -44 40 _3d_edge
  -40 -44 -40 -40 -44 40 _3d_edge
  0 -44 -40 0 -44 40 _3d_edge
  40 -44 -40 40 -44 40 _3d_edge ;

: _3d_g5body ( -- )
  e5 to _3d_col -1a -36 -2e 1a 36 2e _3d_box
  ef to _3d_col
  -1a 36 -2e -14 42 2e _3d_box 14 36 -2e 1a 42 2e _3d_box
  -1a -42 -2e -14 -36 2e _3d_box 14 -42 -2e 1a -36 2e _3d_box ;

-1 value _3d_csel

: _3d_ncol ( def id -- col )
  _3d_csel = if drop e5 then ;

: _3d_p0 ( -- )
  _3d_x_sel 0= if " dtm-sel" _3d_find to _3d_x_sel then
  _3d_x_sel -1 _3d_xv to _3d_csel
  _3d_g5body
  \ [0] CPU Module A & [1] CPU Module B (thermal-colored, cyan when selected)
  _3d_x_ta0 dc0 _3d_xv _3d_tcol 0 _3d_ncol to _3d_col
  -12 -c -1c 12 10 -4 _3d_box
  _3d_x_tb0 dc0 _3d_xv _3d_tcol 1 _3d_ncol to _3d_col
  -12 -c 4 12 10 1c _3d_box
  \ [2] U4 Kodiak Northbridge slab
  ef 2 _3d_ncol to _3d_col
  -14 -1c -18 14 -12 18 _3d_box
  \ [3] DDR2 8-DIMM Array (front & rear banks)
  e6 3 _3d_ncol to _3d_col
  14 -c -24 19 1a -1c _3d_box
  14 -c 1c 19 1a 24 _3d_box
  \ [4] Primary PCIe x16 GPU card
  ec 4 _3d_ncol to _3d_col
  -16 -2c -20 12 -20 -6 _3d_box
  \ [5] HT2100 + Shasta Southbridge
  ef 5 _3d_ncol to _3d_col
  -12 -2e 4 12 -22 1c _3d_box
  \ [6] SATA Drive Bay (upper front)
  e7 6 _3d_ncol to _3d_col
  -14 1c -26 14 30 -8 _3d_box
  \ [7] SMU M16C / LCS Pump Block
  e7 7 _3d_ncol to _3d_col
  -12 -34 -28 0 -24 -1e _3d_box
  \ [8] BCM5714 GbE Port (rear panel)
  e6 8 _3d_ncol to _3d_col
  -8 -28 24 8 -1c 2e _3d_box
  \ [9] OFC-Link Host Vector Arrow
  _3d_gcol _3d_csel 9 = if drop e7 then to _3d_col
  0 -22 2e 0 -22 48 _3d_edge
  -6 -22 40 0 -22 48 _3d_edge 6 -22 40 0 -22 48 _3d_edge ;

: _3d_p1 ( -- )
  _3d_g5body
  ec to _3d_col -10 -12 -12 10 12 12 _3d_box
  _3d_gcol to _3d_col 0 -22 2e 0 -22 46 _3d_edge ;

: _3d_p2 ( -- )
  e5 to _3d_col -40 -1a -8 40 30 8 _3d_box
  e9 to _3d_col -40 -a -8 40 -a -8 _3d_edge
  e6 to _3d_col -5 2a -9 5 30 -7 _3d_box
  ef to _3d_col -e -3a 6 e -e e _3d_box
  -16 -40 -e 16 -3a 16 _3d_box ;

: _3d_p3 ( -- )
  e5 to _3d_col -48 -c -2c 48 c 2c _3d_box
  ef to _3d_col -50 -c -2c -48 c -26 _3d_box
  48 -c -2c 50 c -26 _3d_box
  e7 to _3d_col -42 -8 -2d -1a 8 -29 _3d_box
  -14 -8 -2d 14 8 -29 _3d_box 1a -8 -2d 42 8 -29 _3d_box
  _3d_gcol to _3d_col 0 0 2c 0 0 46 _3d_edge ;

: _3d_p4 ( -- )
  e5 to _3d_col -2a -e -2a 2a e 2a _3d_box
  e9 to _3d_col -26 e -26 26 11 26 _3d_box
  ef to _3d_col -1a 2 -2b 1a 2 -2b _3d_edge
  _3d_gcol to _3d_col -1c -8 29 1c 4 2b _3d_box ;

: _3d_p5 ( -- )
  e5 to _3d_col -1e -32 -2a 1e 32 2a _3d_box
  ec to _3d_col
  -22 32 -2a -18 3e -1a _3d_box 18 32 -2a 22 3e -1a _3d_box
  -22 32 1a -18 3e 2a _3d_box 18 32 1a 22 3e 2a _3d_box
  e9 to _3d_col
  -18 12 -2b 18 1e -29 _3d_box -18 20 -2b 18 2c -29 _3d_box ;

\ --- Auto-detect Mac model from DT /model, /cpus, pvr@ ---
: _3d_ncpu ( -- n )
  0 " /cpus" find-package if
    child begin dup while swap 1+ swap peer repeat drop
  then ;

: _3d_has ( str len sub slen -- flag )
  search nip nip ;

: _3d_detect ( -- prof )
  " /" find-package if
    " model" rot get-package-property 0= if
      decode-string 2swap 2drop
      2dup " PowerMac11,2" _3d_has if 2drop 0 exit then
      2dup " PowerMac12," _3d_has if 2drop 2 exit then
      2dup " PowerMac8," _3d_has if 2drop 2 exit then
      2dup " RackMac3," _3d_has if 2drop 3 exit then
      2dup " PowerMac10," _3d_has if 2drop 4 exit then
      2dup " PowerMac3," _3d_has if 2drop 5 exit then
      2dup " PowerMac7," _3d_has if 2drop 1 exit then
      2dup " PowerMac9," _3d_has if 2drop 1 exit then
      2drop
    then
  then
  pvr@ 10 rshift dup 39 = over 3c = or over 44 = or swap 45 = or
  if _3d_ncpu 4 >= if 0 else 1 then else 5 then ;

\ --- Dirty-row direct-VRAM blit (safe fallback to draw-rectangle) ---
: _3d_blit_dir ( -- ok? )
  _3d_x_fbl 0= _3d_x_fbs 0= or _3d_x_w 0= or _3d_x_h 0= or if 0 exit then
  _3d_x_fbl execute to _3d_fbv _3d_x_fbs execute to _3d_fbst
  _3d_fbv 0= _3d_fbst 140 < or if 0 exit then
  _3d_mx 0< _3d_my 0< or if 0 exit then
  _3d_mx 140 + _3d_x_w execute > if 0 exit then
  _3d_my c0 + _3d_x_h execute > if 0 exit then
  _3d_bl0 140 * _3d_buf + to _3d_bsrc
  _3d_my _3d_bl0 + _3d_fbst * _3d_mx + _3d_fbv + to _3d_bdst
  _3d_bl1 _3d_bl0 - 1+ 0 do
    _3d_bsrc _3d_bdst 140 move
    _3d_bsrc 140 + to _3d_bsrc
    _3d_bdst _3d_fbst + to _3d_bdst
  loop 1 ;

\ Clean CAD HUD: corner brackets, rotating 3D XYZ triad, CPU A/B temp bars
: _3d_hud_b ( -- )
  e4 to _3d_col
  2 2 c 2 _3d_line 2 2 2 c _3d_line
  133 2 13d 2 _3d_line 13d 2 13d c _3d_line
  2 bd c bd _3d_line 2 b3 2 bd _3d_line
  133 bd 13d bd _3d_line 13d b3 13d bd _3d_line ;

: _3d_triad ( -- )
  \ Origin (24,160) rotated X=crimson, Y=emerald, Z=cyan
  e8 to _3d_col 18 a0 18 _3d_cy 10 * 80 / + a0 _3d_sy 5 * 80 / - _3d_line
  e6 to _3d_col 18 a0 18 90 _3d_line
  e5 to _3d_col 18 a0 18 _3d_sy 10 * 80 / + a0 _3d_cy 5 * 80 / + _3d_line ;

: _3d_tbar ( rawQ6 x -- )
  to _3d_tx to _3d_tval
  _3d_buf bb 140 * + _3d_tx + 64 eb fill
  _3d_buf bc 140 * + _3d_tx + 64 eb fill
  _3d_buf bd 140 * + _3d_tx + 64 eb fill
  _3d_tval 6 rshift 0 max 64 min _3d_tval _3d_tcol >r
  dup if
    _3d_buf bb 140 * + _3d_tx + over r@ fill
    _3d_buf bc 140 * + _3d_tx + over r@ fill
    _3d_buf bd 140 * + _3d_tx + swap r> fill
  else drop r> drop then ;

: _3d_hud ( -- )
  _3d_hud_b _3d_triad
  _3d_x_ta0 dc0 _3d_xv 34 _3d_tbar
  _3d_x_tb0 980 _3d_xv a8 _3d_tbar ;

\ --- Fast native-fill solid triangle rasterizer (back-face culled) ---
: _3d_span ( y xa xb -- )
  2dup > if swap then
  0 max 13f min to _3d_xb
  0 max 13f min to _3d_xa
  _3d_xa _3d_xb > if drop exit then
  dup 0< over bf > or if drop exit then
  140 * _3d_buf + _3d_xa + _3d_xb _3d_xa - 1+ _3d_tc fill ;

: _3d_s01 ( -- )
  _3d_qy0 _3d_qy1 > if
    _3d_qx0 _3d_qx1 to _3d_qx0 to _3d_qx1
    _3d_qy0 _3d_qy1 to _3d_qy0 to _3d_qy1
  then ;
: _3d_s12 ( -- )
  _3d_qy1 _3d_qy2 > if
    _3d_qx1 _3d_qx2 to _3d_qx1 to _3d_qx2
    _3d_qy1 _3d_qy2 to _3d_qy1 to _3d_qy2
  then ;

: _3d_tri ( x0 y0 x1 y1 x2 y2 col -- )
  to _3d_tc to _3d_qy2 to _3d_qx2 to _3d_qy1 to _3d_qx1
  to _3d_qy0 to _3d_qx0
  _3d_s01 _3d_s12 _3d_s01
  _3d_qy2 _3d_qy0 - to _3d_t20 _3d_t20 0= if exit then
  _3d_qy0 _3d_miny min 0 max bf min to _3d_miny
  _3d_qy2 _3d_maxy max 0 max bf min to _3d_maxy
  _3d_qy1 _3d_qy0 - to _3d_t10
  _3d_qy2 _3d_qy1 - to _3d_t21
  _3d_qy2 1+ _3d_qy0 do
    _3d_qx0 _3d_qx2 _3d_qx0 - i _3d_qy0 - * _3d_t20 / + to _3d_xa
    i _3d_qy1 < if
      _3d_t10 if
        _3d_qx0 _3d_qx1 _3d_qx0 - i _3d_qy0 - * _3d_t10 / +
      else _3d_qx1 then
    else
      _3d_t21 if
        _3d_qx1 _3d_qx2 _3d_qx1 - i _3d_qy1 - * _3d_t21 / +
      else _3d_qx2 then
    then to _3d_xb
    i _3d_xa _3d_xb _3d_span
  loop ;

\ Front-face lit triangle: area > 0 -> shade across palette ramp + crisp edge
: _3d_flit ( x0 y0 x1 y1 x2 y2 shade_base -- )
  drop to _3d_fy2 to _3d_fx2 to _3d_fy1 to _3d_fx1 to _3d_fy0 to _3d_fx0
  _3d_fx1 _3d_fx0 - _3d_fy2 _3d_fy0 - *
  _3d_fy1 _3d_fy0 - _3d_fx2 _3d_fx0 - * -
  dup 1 < if drop exit then
  dup 1200 > if e9 else dup 900 > if e5 else
  dup 380 > if ef else e3 then then then nip
  >r _3d_fx0 _3d_fy0 _3d_fx1 _3d_fy1 _3d_fx2 _3d_fy2 r> _3d_tri
  e5 to _3d_col
  _3d_fx0 _3d_fy0 _3d_fx1 _3d_fy1 _3d_line
  _3d_fx1 _3d_fy1 _3d_fx2 _3d_fy2 _3d_line
  _3d_fx2 _3d_fy2 _3d_fx0 _3d_fy0 _3d_line ;

\ Mode 6: Solid flat-shaded 3D SGI Octahedron Crystal + Horizon Grid
: _3d_p6 ( -- )
  _3d_yaw 2* _3d_sin a * 80 / to _3d_bob
  _3d_grid
  \ 6 crystal vertices: p0=top, p1=bot, p2..p5=equator
  0 44 _3d_bob + 0 _3d_proj to _3d_p0y to _3d_p0x
  0 -38 _3d_bob + 0 _3d_proj to _3d_p1y to _3d_p1x
  38 _3d_bob 0 _3d_proj to _3d_p2y to _3d_p2x
  0 _3d_bob 38 _3d_proj to _3d_p3y to _3d_p3x
  -38 _3d_bob 0 _3d_proj to _3d_p4y to _3d_p4x
  0 _3d_bob -38 _3d_proj to _3d_p5y to _3d_p5x
  \ Draw 4 upper & 4 lower back-face-culled lit facets (CCW front-face)
  _3d_p0x _3d_p0y _3d_p2x _3d_p2y _3d_p3x _3d_p3y 0 _3d_flit
  _3d_p0x _3d_p0y _3d_p3x _3d_p3y _3d_p4x _3d_p4y 0 _3d_flit
  _3d_p0x _3d_p0y _3d_p4x _3d_p4y _3d_p5x _3d_p5y 0 _3d_flit
  _3d_p0x _3d_p0y _3d_p5x _3d_p5y _3d_p2x _3d_p2y 0 _3d_flit
  _3d_p1x _3d_p1y _3d_p3x _3d_p3y _3d_p2x _3d_p2y 0 _3d_flit
  _3d_p1x _3d_p1y _3d_p4x _3d_p4y _3d_p3x _3d_p3y 0 _3d_flit
  _3d_p1x _3d_p1y _3d_p5x _3d_p5y _3d_p4x _3d_p4y 0 _3d_flit
  _3d_p1x _3d_p1y _3d_p2x _3d_p2y _3d_p5x _3d_p5y 0 _3d_flit ;

\ Mode 7: Live 3D Thermal Elevation Terrain Mesh (driven by TA0/TB0)
: _3d_th ( gx gz -- h col )
  to _3d_gz to _3d_gx
  _3d_gx 1e * _3d_yaw 2* + _3d_sin
  _3d_gz 22 * _3d_yaw - _3d_sin + 2/
  _3d_gx 4 < if _3d_ta else _3d_tb then
  dup 6 rshift 28 - 0 max 34 min
  rot 22 * 80 / + -1c +
  swap _3d_tcol ;

: _3d_p7 ( -- )
  _3d_x_ta0 12c0 _3d_xv to _3d_ta
  _3d_x_tb0 980 _3d_xv to _3d_tb
  7 0 do
    8 0 do
      i j _3d_th to _3d_col to _3d_gh
      i 4 - 16 * _3d_gh j 3 - 14 * _3d_proj to _3d_gpy to _3d_gpx
      i 7 < if
        i 1+ j _3d_th drop to _3d_gh
        _3d_gpx _3d_gpy
        i 3 - 16 * _3d_gh j 3 - 14 * _3d_proj _3d_line
      then
      j 6 < if
        i j 1+ _3d_th drop to _3d_gh
        _3d_gpx _3d_gpy
        i 4 - 16 * _3d_gh j 2 - 14 * _3d_proj _3d_line
      then
    loop
  loop ;

\ --- Public OFC-BIOS v2.2 3D Engine API (320x192, cached XTs) ---
: ofc-3d-init ( -- )
  _3d_buf 0= if f000 alloc-mem to _3d_buf then
  " dtm-sel" _3d_find to _3d_x_sel
  " _ta0" _3d_find to _3d_x_ta0
  " _tb0" _3d_find to _3d_x_tb0
  " _ob_rxn" _3d_find to _3d_x_rxn
  " _nm_urx" _3d_find to _3d_x_urx
  " _ob_fbl" _3d_find to _3d_x_fbl
  " _ob_fbst" _3d_find to _3d_x_fbs
  " _ob_w" _3d_find to _3d_x_w
  " _ob_h" _3d_find to _3d_x_h
  0 to _3d_pmy bf to _3d_pxy 0 to _3d_sub
  _3d_detect to _3d_det
  6 to _3d_mode 6 to _3d_prof 20 to _3d_yaw ;

: ofc-3d-step ( -- )
  _3d_sub 1+ 1 and dup to _3d_sub
  if _3d_yaw 1+ ff and to _3d_yaw then ;

: ofc-3d-next-mac ( -- )
  _3d_mode 1+ dup 7 > if drop -1 then to _3d_mode
  _3d_mode 0< if _3d_det else _3d_mode then to _3d_prof
  0 to _3d_pmy bf to _3d_pxy ;

: ofc-3d-draw ( x y -- )
  to _3d_my to _3d_mx
  _3d_buf 0= if exit then
  _3d_pmy _3d_pxy <= if
    _3d_buf _3d_pmy 140 * + _3d_pxy _3d_pmy - 1+ 140 * ed fill
  then
  bf to _3d_miny 0 to _3d_maxy
  _3d_yaw _3d_sin to _3d_sy _3d_yaw _3d_cos to _3d_cy
  _3d_hud
  _3d_prof 6 < if _3d_grid then
  _3d_prof case
    0 of _3d_p0 endof 1 of _3d_p1 endof 2 of _3d_p2 endof
    3 of _3d_p3 endof 4 of _3d_p4 endof 5 of _3d_p5 endof
    6 of _3d_p6 endof _3d_p7
  endcase
  _3d_miny _3d_pmy min to _3d_bl0
  _3d_maxy _3d_pxy max to _3d_bl1
  _3d_miny to _3d_pmy _3d_maxy to _3d_pxy
  _3d_bl0 _3d_bl1 <= if
    _3d_blit_dir 0= if
      stdout @ if
        _3d_buf _3d_mx _3d_my 140 c0 " draw-rectangle"
        stdout @ $call-method
      then
    then
  then ;

: ofc-3d-free ( -- )
  _3d_buf if _3d_buf f000 free-mem 0 to _3d_buf then ;
