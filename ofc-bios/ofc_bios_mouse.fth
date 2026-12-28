\ ofc_bios_mouse.fth -- Optional USB HID Boot-Mouse Module for OFC-BIOS v2.2
\ Safe/non-blocking: exits cleanly if no mouse node or HID read unsupported.
\ Fixes: _b2_set_tab dispatch, cursor erase, throttled non-blocking poll.
\ Public: oms-init, oms-poll, oms-draw, oms-free (all stack-balanced)
\ Namespace: _om_*

hex

0 value _om_ih
0 value _om_ok
0 value _om_x
0 value _om_y
0 value _om_ox
0 value _om_oy
0 value _om_drawn
0 value _om_btn
0 value _om_pbtn
0 value _om_sav
0 value _om_w
0 value _om_h
0 value _om_fb
0 value _om_buf
0 value _om_pms

: _om_f ( a l -- xt|0 )
  $find if else 2drop 0 then ;

: _om_clamp ( v lo hi -- v' )
  >r max r> min ;

: _om_find_mouse ( -- )
  0 to _om_ih 0 to _om_ok
  " mouse" ['] open-dev catch if 2drop exit then
  dup 0= if drop exit then
  to _om_ih 1 to _om_ok ;

: _om_rd ( -- n )
  _om_buf 4 " read" _om_ih $call-method ;

: _om_fb_rect ( color x y w h -- )
  " fill-rectangle" stdout @ ['] $call-method catch if
    2drop 2drop 2drop 2drop
  then ;

: _om_erase_cur ( -- )
  _om_fb 0= _om_drawn 0= or if exit then
  _om_sav if
    _om_sav _om_ox _om_oy 4 4 " draw-rectangle" stdout @
    ['] $call-method catch if
      2drop 2drop 2drop 2drop
      e1 _om_ox _om_oy 4 4 _om_fb_rect
    then
  else
    e1 _om_ox _om_oy 4 4 _om_fb_rect
  then
  0 to _om_drawn ;

: _om_save_px ( x y -- )
  _om_fb 0= _om_sav 0= or if 2drop exit then
  _om_sav -rot 4 4 " read-rectangle" stdout @ ['] $call-method catch if
    2drop 2drop 2drop 2drop
  then ;

: _om_draw_cur ( x y -- )
  _om_fb 0= if 2drop exit then
  2dup _om_save_px
  e5 -rot 4 1 _om_fb_rect
  e5 _om_x _om_y 1 4 _om_fb_rect
  1 to _om_drawn ;

: _om_hit_tab ( x y -- )
  \ Top tab bar switches F1..F7; body click forwards to _b2_ms_hit
  2dup nip " _ob_by" _om_f ?dup if execute else 2drop drop exit then
  - dup 0 >= swap 24 <= and 0= if
    " _b2_ms_hit" _om_f ?dup if execute else 2drop then exit
  then
  drop
  " _ob_ox" _om_f ?dup if execute else drop exit then
  " _ob_cw" _om_f ?dup if execute else 2drop exit then
  dup 0 <= if drop 2drop exit then
  >r - dup 0< if drop r> drop exit then
  8 * r> / 0 7 _om_clamp
  " _b2_set_tab" _om_f ?dup if execute else drop then ;

: oms-inv ( -- ) 0 to _om_drawn ;

: oms-init ( -- )
  _om_buf 0= if 10 alloc-mem to _om_buf then
  _om_sav 0= if 40 alloc-mem to _om_sav then
  _om_buf 10 erase _om_sav 40 erase
  0 to _om_drawn 0 to _om_pms 0 to _om_pbtn
  stdout @ 0= if 0 to _om_fb exit then
  1 to _om_fb
  " dimensions" stdout @ ['] $call-method catch if
    2drop 2drop 500 320
  then to _om_h to _om_w
  _om_w 2/ to _om_x _om_h 2/ to _om_y
  _om_x to _om_ox _om_y to _om_oy
  _om_find_mouse ;

: oms-poll ( -- )
  _om_ok 0= if exit then
  _om_ih 0= if exit then
  get-msecs _om_pms - 18 < if exit then
  get-msecs to _om_pms
  ['] _om_rd catch if drop exit then
  3 < if exit then
  _om_buf c@ to _om_btn
  _om_buf 1+ c@ dup 80 and if 100 - then
  _om_x + 0 _om_w 5 - _om_clamp to _om_x
  _om_buf 2 + c@ dup 80 and if 100 - then
  _om_y + 0 _om_h 5 - _om_clamp to _om_y
  _om_btn 1 and _om_pbtn 1 and 0= and if
    _om_x _om_y ['] _om_hit_tab catch if 2drop then
  then
  _om_btn to _om_pbtn ;

: oms-draw ( -- )
  _om_ok 0= if exit then
  _om_x _om_ox = _om_y _om_oy = and if exit then
  _om_erase_cur
  _om_x to _om_ox _om_y to _om_oy
  _om_x _om_y ['] _om_draw_cur catch if 2drop then ;

: oms-free ( -- )
  _om_erase_cur
  _om_ih ?dup if ['] close-dev catch if drop then 0 to _om_ih then
  _om_buf if _om_buf 10 free-mem 0 to _om_buf then
  _om_sav if _om_sav 40 free-mem 0 to _om_sav then
  0 to _om_ok ;
