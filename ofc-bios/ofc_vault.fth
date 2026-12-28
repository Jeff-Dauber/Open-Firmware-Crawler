\ ofc_vault.fth -- OFC-BIOS v2.0 Zero-Corruption OFCV Coredump Vault
\ Target: PowerMac11,2 (G5 Quad) Open Firmware 5.2.7f1
\ Namespace: ofcv-* (public: ofcv-status ofcv-list ofcv-read-hdr
\   ofcv-snap). Zero fan writes; cached /smu@0 handle.

hex

\ --- Constants & cached vault state ---
4f464356 constant ofcv-magic
4f464344 constant ofcv-smagic
edb88320 constant ofcv-poly
0 value ofcv-blk-ih
0 value ofcv-smu-ih
0 value ofcv-i2c-ih
0 value ofcv-lba
0 value ofcv-nonce
0 value ofcv-slots
0 value ofcv-slotsz
0 value ofcv-used
0 value ofcv-hcrc
0 value ofcv-ready
0 value ofcv-hbuf
0 value ofcv-sbuf
0 value ofcv-crc
0 value ofcv-idx
0 value ofcv-plen
0 value ofcv-pos
0 value ofcv-scrc
0 value ofcv-soff

\ ===================================================================
\ [1] Pure-Forth IEEE CRC-32 (0xEDB88320, matches Python zlib.crc32)
\ ===================================================================
: ofcv-crc-byte ( crc byte -- crc' )
  xor
  8 0 do
    dup 1 and if
      1 rshift ofcv-poly xor
    else
      1 rshift
    then
  loop ;

: ofcv-crc32 ( addr len -- crc32 )
  ffffffff to ofcv-crc
  0 ?do
    dup i + c@ ofcv-crc swap ofcv-crc-byte to ofcv-crc
  loop
  drop ofcv-crc ffffffff xor ;

\ ===================================================================
\ [2] Device Handles & 512-byte Block I/O (hd:0; /smu@0 cached open)
\ ===================================================================
: ofcv-blk-ensure ( -- ok? )
  ofcv-blk-ih if true exit then
  " hd:0" open-dev dup to ofcv-blk-ih 0<> ;

: ofcv-smu-ensure ( -- ok? )
  ofcv-smu-ih if true exit then
  " /smu@0" open-dev dup to ofcv-smu-ih 0<> ;

: ofcv-i2c-ensure ( -- ok? )
  ofcv-i2c-ih if true exit then
  " /smu@0/smu-i2c-control@0/i2c-bus@b" open-dev
  dup to ofcv-i2c-ih 0<> ;

: ofcv-rd-blks ( addr blk# #blks -- ok? )
  dup >r " read-blocks" ofcv-blk-ih $call-method r> = ;

: ofcv-wr-blks ( addr blk# #blks -- ok? )
  dup >r " write-blocks" ofcv-blk-ih $call-method r> = ;

\ ===================================================================
\ [3] Hard Guard: Verify OFCV Magic + Header CRC-32 + Instance Nonce
\     MUST pass before ANY write-blocks call!
\ ===================================================================
: ofcv-hdr-crc-ok? ( buf -- ok? )
  dup 18 + l@ >r
  0 over 18 + l!
  dup 200 ofcv-crc32
  r@ rot 18 + l!
  r> = ;

: ofcv-verify-hdr ( lba exp-nonce -- ok? )
  ofcv-blk-ensure 0= if 2drop false exit then
  ofcv-hbuf 0= if 200 alloc-mem to ofcv-hbuf then
  ofcv-hbuf 0= if 2drop false exit then
  ofcv-hbuf rot 1 ofcv-rd-blks 0= if drop false exit then
  ofcv-hbuf l@ ofcv-magic <> if drop false exit then
  ofcv-hbuf ofcv-hdr-crc-ok? 0= if drop false exit then
  ofcv-hbuf 10 + l@ dup 0= if 2drop false exit then
  over 0<> if = else nip 0<> then ;

\ ===================================================================
\ [4] Public Inspection Words: ofcv-read-hdr, ofcv-status, ofcv-list
\ ===================================================================
: ofcv-read-hdr ( lba -- ok? )
  dup 0 ofcv-verify-hdr 0= if
    drop 0 to ofcv-ready
    " [OFCV] ERROR: invalid OFCV magic or CRC-32 at LBA" type cr
    false exit
  then
  to ofcv-lba
  ofcv-hbuf 8 + l@ to ofcv-slots
  ofcv-hbuf c + l@ to ofcv-slotsz
  ofcv-hbuf 10 + l@ to ofcv-nonce
  ofcv-hbuf 14 + l@ to ofcv-used
  ofcv-hbuf 18 + l@ to ofcv-hcrc
  1 to ofcv-ready
  true ;

: ofcv-status ( -- )
  cr
  " [OFCV] Coredump Vault Status:" type cr
  ofcv-ready 0= if
    "   UNINITIALIZED (run: <lba> ofcv-read-hdr)" type cr exit
  then
  "   LBA=0x" type ofcv-lba u.
  "  Nonce=0x" type ofcv-nonce u.
  "  CRC32=0x" type ofcv-hcrc u. cr
  "   Slots=" type ofcv-used decimal . hex
  " / " type ofcv-slots decimal . hex
  "  SlotSz=0x" type ofcv-slotsz u. cr ;

: ofcv-list ( -- )
  cr
  " [OFCV] Directory Slots (0..7):" type cr
  ofcv-ready 0= if
    "   Not loaded (run: <lba> ofcv-read-hdr)" type cr exit
  then
  ofcv-slots 8 min 0 ?do
    ofcv-hbuf 40 + i 18 * +
    "   Slot[" type i decimal . hex " ]: " type
    dup l@ if
      " USED off=0x" type dup 4 + l@ u.
      "  len=0x" type dup 8 + l@ u.
      "  crc=0x" type dup c + l@ u.
      "  vec=0x" type dup 10 + l@ u.
    else
      " FREE off=0x" type dup 4 + l@ u.
    then
    drop cr
  loop ;

\ ===================================================================
\ [5] Snapshot Collectors: AAPL,OSXPanic, SMU RONH Ring, SATN 0x3F
\ ===================================================================
: ofcv-append-l ( val -- )
  ofcv-sbuf ofcv-pos + l!
  ofcv-pos 4 + to ofcv-pos ;

: ofcv-ronh-chunk ( addr len dst -- )
  -rot
  " get-smu-data-block-record" ofcv-smu-ih $call-method
  dup if rot swap move else 2drop drop then ;

: ofcv-collect-ronh ( -- )
  ofcv-smu-ensure 0= if
    ofcv-pos 60 + to ofcv-pos exit
  then
  6 0 do
    2127 i e * + e ofcv-sbuf ofcv-pos + i e * + ofcv-ronh-chunk
  loop
  217b c ofcv-sbuf ofcv-pos + 54 + ofcv-ronh-chunk
  ofcv-pos 60 + to ofcv-pos ;

: ofcv-collect-satn ( -- )
  ofcv-i2c-ensure 0= if
    ofcv-pos 20 + to ofcv-pos exit
  then
  ofcv-sbuf ofcv-pos + 10 b0 3f " read-i2c-at"
  ofcv-i2c-ih $call-method drop
  ofcv-pos 10 + to ofcv-pos
  ofcv-sbuf ofcv-pos + 10 b2 3f " read-i2c-at"
  ofcv-i2c-ih $call-method drop
  ofcv-pos 10 + to ofcv-pos ;

: ofcv-collect-panic ( -- )
  0 to ofcv-plen
  " /options" find-package if
    " AAPL,OSXPanic" rot get-package-property 0= if
      dup 400 min to ofcv-plen
      ofcv-sbuf ofcv-pos + ofcv-plen move
      drop
    then
  then
  ofcv-pos ofcv-plen + to ofcv-pos ;

\ ===================================================================
\ [6] Guarded Snapshot Writer: ofcv-snap (NEVER writes if unverified)
\ ===================================================================
: ofcv-build-record ( -- )
  ofcv-sbuf 1000 0 fill
  0 to ofcv-pos
  ofcv-smagic ofcv-append-l
  1 ofcv-append-l
  0 ofcv-append-l
  srr0@ ofcv-append-l
  msr@ ofcv-append-l
  pvr@ ofcv-append-l
  hid0@ ofcv-append-l
  hid4@ ofcv-append-l
  4 ofcv-append-l
  0 ofcv-append-l
  60 ofcv-append-l
  here ofcv-append-l
  depth ofcv-append-l
  aa001 scom@ ofcv-append-l ofcv-append-l
  ofcv-collect-panic
  ofcv-plen ofcv-sbuf 24 + l!
  ofcv-collect-ronh
  ofcv-collect-satn ;

: ofcv-snap-inner ( -- )
  ofcv-ready 0= ofcv-nonce 0= or if
    " [OFCV] REFUSE WRITE: vault not verified" type cr exit
  then
  ofcv-lba ofcv-nonce ofcv-verify-hdr 0= if
    " [OFCV] REFUSE WRITE: magic/CRC/nonce mismatch!" type cr
    exit
  then
  ofcv-used ofcv-slots mod to ofcv-idx
  ofcv-hbuf 40 + ofcv-idx 18 * + 4 + l@ to ofcv-soff
  ofcv-build-record
  ofcv-sbuf ofcv-pos ofcv-crc32 to ofcv-scrc
  ofcv-sbuf ofcv-lba ofcv-soff 9 rshift + 8 ofcv-wr-blks 0= if
    " [OFCV] ERROR: slot write-blocks failed" type cr exit
  then
  ofcv-hbuf 40 + ofcv-idx 18 * +
  1 over l!
  ofcv-pos over 8 + l!
  ofcv-scrc over c + l!
  0 over 10 + l!
  get-msecs swap 14 + l!
  ofcv-used 1 + ofcv-slots min to ofcv-used
  ofcv-used ofcv-hbuf 14 + l!
  0 ofcv-hbuf 18 + l!
  ofcv-hbuf 200 ofcv-crc32 dup to ofcv-hcrc ofcv-hbuf 18 + l!
  ofcv-hbuf ofcv-lba 1 ofcv-wr-blks if
    " [OFCV] SNAP OK slot=" type ofcv-idx decimal . hex
    "  len=0x" type ofcv-pos u.
    "  crc=0x" type ofcv-scrc u. cr
  else
    " [OFCV] ERROR: header write-blocks failed" type cr
  then ;

: ofcv-snap ( -- )
  cr
  1000 alloc-mem to ofcv-sbuf
  ofcv-sbuf 0= if
    " [OFCV] ERROR: alloc-mem 4KB failed" type cr exit
  then
  ofcv-snap-inner
  ofcv-sbuf 1000 free-mem 0 to ofcv-sbuf ;
