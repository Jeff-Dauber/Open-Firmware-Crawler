\ ofc_bios_mem_f2.fth -- OFC-BIOS v2.0 F2 Memory, SPD & POST Module
\ Target: PowerMac11,2 (G5 Quad) Open Firmware 5.2.7f1
\ Pure flat colon defs; <= 78 chars/line; 0 SMU fan writes; read-only
\ U4/SPD/SMU; keep /smu@0 handle cached open; leak-free unmap/free.

hex

\ --- Shared constants & state values ---
f8002000 constant f2-u4mc-pa
f8001000 constant f2-u4i2c-pa
10000 constant f2-rt-sz
0 value f2-u4mc-va
0 value f2-u4i2c-va
0 value f2-smu-ih
0 value f2-pram-buf
0 value f2-tot-mb
0 value f2-pop-mask
0 value f2-fail-mask
1 constant f2-wp-ro
0 value f2-reg-idx
0 value f2-bhi
0 value f2-blo
0 value f2-szb
0 value f2-spd-dev
0 value f2-spd-sum
0 value f2-spd-b63
0 value f2-rt-buf
0 value f2-rt-err
0 value f2-rt-pat
0 value f2-rt-off

\ --- Safe 4 KB MMIO map/unmap (mode 0x28 = WIMG=0101 CI+G) ---
: f2-mmio-map ( pa -- va ok? )
  dup dup 1000 28 do-map
  dup cpeek if
    drop true
  else
    drop 0 false
  then ;

: f2-mmio-unmap ( va -- )
  dup if 1000 do-unmap else drop then ;

\ ===================================================================
\ [1] 12-byte (#address-cells=2,#size-cells=1) /memory@0 + /options
\ ===================================================================
: f2-print-mb ( bytes -- )
  14 rshift decimal . hex
  " MB" type ;

: f2-memmap-regs ( prop-a prop-l -- )
  0 to f2-tot-mb
  0 to f2-reg-idx
  begin dup c >= while
    decode-int to f2-bhi
    decode-int to f2-blo
    decode-int to f2-szb
    f2-szb 0<> if
      "   Region[" type f2-reg-idx . " ]: base=0x" type
      f2-bhi u. " :" type f2-blo u.
      "  size=" type f2-szb f2-print-mb cr
      f2-szb 14 rshift f2-tot-mb + to f2-tot-mb
      f2-reg-idx 1 + to f2-reg-idx
    then
  repeat
  2drop ;

: f2-options-ramsize ( -- )
  " /options" find-package if
    " ram-size" rot get-package-property 0= if
      "   /options/ram-size = " type
      decode-string type 2drop cr
      "   (Note: 0x2000000 is benign 5.2.7f1 ROM default," type
      " NOT a 32MB cap)" type cr
    else
      "   /options/ram-size = <unset>" type cr
    then
  else
    "   /options package not found" type cr
  then ;

: ofc-f2-memmap ( -- )
  cr
  " [OFC-F2] /memory@0 64-bit Map (12-byte tuples, 2..4GB hole):"
  type cr
  " /memory@0" find-package if
    " reg" rot get-package-property 0= if
      f2-memmap-regs
      "   Total usable RAM = " type
      decimal f2-tot-mb . hex " MB" type cr
    else
      "   ERROR: /memory@0 reg property missing" type cr
    then
  else
    "   ERROR: /memory@0 not found" type cr
  then
  f2-options-ramsize ;

\ ===================================================================
\ [2] U4 MC Pair/Rank Enable Status (0xF8002200..0xF8002240, RO)
\ ===================================================================
: f2-u4mc-pair ( pair# off -- )
  "   Pair " type swap . " (0xF8002" type dup u.
  " ) = 0x" type f2-u4mc-va + rl@ dup u.
  if " [ACTIVE]" else " [EMPTY/OFF]" then type cr ;

: f2-u4mc-inner ( -- )
  " [OFC-F2] U4 MC Pair/Rank Status (0xF8002200..0xF8002240):"
  type cr
  0 200 f2-u4mc-pair
  1 210 f2-u4mc-pair
  2 220 f2-u4mc-pair
  3 230 f2-u4mc-pair
  "   MCCfg  (2240) = 0x" type f2-u4mc-va 240 + rl@ u. cr ;

: ofc-f2-u4mc ( -- )
  cr
  f2-u4mc-pa f2-mmio-map 0= if
    " [OFC-F2] ABORT: cpeek failed on U4 MC 0xF8002000" type cr
    exit
  then
  to f2-u4mc-va
  f2-u4mc-inner
  f2-u4mc-va f2-mmio-unmap 0 to f2-u4mc-va ;

\ ===================================================================
\ [3] SMU POST PRAM (PMU 0x39 / SMU 0x8E 29+2A) Failed-DIMM Mask
\     Read-only; 0 fan writes; keeps /smu@0 handle cached open!
\ ===================================================================
: f2-smu-ensure ( -- ok? )
  f2-smu-ih if true exit then
  " /smu@0" open-dev dup to f2-smu-ih 0<> ;

: f2-smu39-decode-mask ( mask -- )
  dup to f2-fail-mask
  "   Last-POST Failed-DIMM Mask (PRAM[12]) = 0x" type dup u.
  dup 0= if
    drop " (ALL PASS / NONE)" type cr exit
  then
  " -> FAILED:" type
  8 0 do
    dup 1 i lshift and if
      " 0x" type a0 i 2 * + u.
    then
  loop
  drop cr ;

: f2-smu39-inner ( -- )
  f2-pram-buf 14 0 fill
  f2-pram-buf 14 0 " smu-read-pram" f2-smu-ih $call-method
  14 < if
    "   WARN: smu-read-pram returned < 20 bytes" type cr exit
  then
  "   PRAM[0..19]: " type
  14 0 do f2-pram-buf i + c@ u. loop cr
  f2-pram-buf c + c@ f2-smu39-decode-mask ;

: ofc-f2-smu39 ( -- )
  cr
  " [OFC-F2] SMU POST PRAM (ROM 0xFFF0EEA0/0xFFF0F270, RO):"
  type cr
  f2-smu-ensure 0= if
    "   WARN: /smu@0 unavailable" type cr exit
  then
  14 alloc-mem to f2-pram-buf
  f2-pram-buf 0= if
    "   ERROR: alloc-mem failed for PRAM buffer" type cr exit
  then
  f2-smu39-inner
  f2-pram-buf 14 free-mem 0 to f2-pram-buf ;

\ ===================================================================
\ [4] ROM-Exact 0xF8001003 KeyWest I2C Read-Only 8-Slot SPD Scanner
\     Verified ROM 0xFFF0E7A4..0xFFF0E9AC (Mode/Ctrl/Stat/ISR/Addr)
\ ===================================================================
: f2-kw@ ( off -- val ) f2-u4i2c-va 3 + + rb@ ;
: f2-kw! ( val off -- ) f2-u4i2c-va 3 + + rb! ;

: f2-kw-wait ( mask -- ok? )
  4000 0 do
    30 f2-kw@ over and if drop true unloop exit then
  loop
  drop false ;

: f2-kw-abort ( -- )
  02 30 f2-kw!
  04 f2-kw-wait drop
  04 30 f2-kw! ;

: f2-spd-r ( dev8 reg -- val ok? )
  0c 00 f2-kw!
  swap 1 or 50 f2-kw!
  60 f2-kw!
  02 10 f2-kw!
  02 f2-kw-wait 0= if f2-kw-abort 0 false exit then
  20 f2-kw@ 02 and 0= if f2-kw-abort 0 false exit then
  02 30 f2-kw!
  01 f2-kw-wait 0= if f2-kw-abort 0 false exit then
  10 f2-kw@ 01 or 10 f2-kw!
  70 f2-kw@ >r
  01 30 f2-kw!
  04 f2-kw-wait drop
  04 30 f2-kw!
  r> true ;

: f2-spd-speed ( b9 -- )
  case
    50 of " DDR2-400" type endof
    3d of " DDR2-533" type endof
    30 of " DDR2-667" type endof
    dup " tCK=0x" type u.
  endcase ;

: f2-spd-cksum ( dev8 -- calc ok? )
  to f2-spd-dev
  0 to f2-spd-sum
  0 to f2-spd-b63
  3f 0 do
    f2-spd-dev i f2-spd-r if
      f2-spd-sum + to f2-spd-sum
    else
      drop 0 false unloop exit
    then
  loop
  f2-spd-dev 3f f2-spd-r 0= if drop 0 false exit then
  to f2-spd-b63
  f2-spd-sum ff and dup f2-spd-b63 = ;

: f2-spd-slot ( idx -- )
  dup >r
  dup 2 / >r
  a0 swap 2 * +
  "   Pair" type r> . " 0x" type dup u. " : " type
  dup 0 f2-spd-r 0= if
    r> drop 2drop " <empty>" type cr exit
  then
  drop
  1 r> lshift f2-pop-mask or to f2-pop-mask
  " type=" type dup 2 f2-spd-r drop u.
  " R=" type dup 3 f2-spd-r drop decimal . hex
  " C=" type dup 4 f2-spd-r drop decimal . hex
  " B=" type dup 11 f2-spd-r drop decimal . hex
  " rk=" type dup 5 f2-spd-r drop 7 and 1 + decimal . hex
  dup 9 f2-spd-r drop f2-spd-speed
  " b12=0x" type dup c f2-spd-r drop u.
  f2-spd-cksum if
    " cksum=0x" type u. " (OK)" type
  else
    " cksum=0x" type u. " (BAD exp=0x" type f2-spd-b63 u.
    " )" type
  then cr ;

: f2-spd-inner ( -- )
  0 to f2-pop-mask
  " [OFC-F2] U4 KeyWest I2C 0xF8001003 SPD Scan (0xA0..0xAE):"
  type cr
  8 0 do i f2-spd-slot loop
  "   Summary: pop-mask=0x" type f2-pop-mask u.
  "  fail-mask=0x" type f2-fail-mask u.
  "  SPD-WP=RO (read-only)" type cr ;

: ofc-f2-spd ( -- )
  cr
  f2-u4i2c-pa f2-mmio-map 0= if
    " [OFC-F2] ABORT: cpeek failed on U4 I2C 0xF8001000" type cr
    exit
  then
  to f2-u4i2c-va
  f2-spd-inner
  f2-u4i2c-va f2-mmio-unmap 0 to f2-u4i2c-va ;

\ ===================================================================
\ [5] Safe Non-Destructive Walking-1/0 Byte-Lane RAM Test (64 KB)
\     Allocates 0x10000 via alloc-mem; guaranteed free-mem on exit.
\ ===================================================================
: f2-rt-pass ( pat -- ok? )
  to f2-rt-pat
  f2-rt-buf f2-rt-sz f2-rt-pat fill
  f2-rt-sz 0 do
    f2-rt-buf i + c@ f2-rt-pat <> if
      i to f2-rt-off
      f2-rt-err 1 + to f2-rt-err
      false unloop exit
    then
  loop
  true ;

: f2-rt-walk-lanes ( -- ok? )
  8 0 do
    1 i lshift dup f2-rt-pass 0= if drop false unloop exit then
    ff xor f2-rt-pass 0= if false unloop exit then
  loop
  55 f2-rt-pass 0= if false exit then
  aa f2-rt-pass ;

: f2-rt-inner ( -- )
  0 to f2-rt-err
  0 to f2-rt-off
  " [OFC-F2] Walking-1/0 Byte-Lane RAM Test (64KB @ 0x" type
  f2-rt-buf u. " ):" type cr
  f2-rt-walk-lanes if
    "   PASS: 18 patterns (walk-1, walk-0, 0x55, 0xAA) 0 errors"
    type cr
  else
    "   FAIL: pat=0x" type f2-rt-pat u.
    "  off=0x" type f2-rt-off u. cr
  then ;

: ofc-f2-ramtest ( -- )
  cr
  f2-rt-sz alloc-mem to f2-rt-buf
  f2-rt-buf 0= if
    " [OFC-F2] ABORT: alloc-mem 64KB failed" type cr exit
  then
  f2-rt-inner
  f2-rt-buf f2-rt-sz free-mem 0 to f2-rt-buf ;

\ ===================================================================
\ [6] Unified OFC-BIOS v2.0 F2 Memory & SPD Entry Point
\ ===================================================================
: ofc-bios-f2 ( -- )
  cr
  " === OFC-BIOS v2.0 [F2] Memory, U4 MC, SPD & POST Audit ==="
  type cr
  ofc-f2-memmap
  ofc-f2-u4mc
  ofc-f2-smu39
  ofc-f2-spd
  ofc-f2-ramtest
  " === [F2] Memory & SPD Audit Complete ===" type cr ;
