\ ofc_bios_cpu_f3.fth -- OFC-BIOS v2.0 [C/F3] CPU, SATN & OC Gate
\ Target: PowerMac11,2 (G5 Quad) Open Firmware 5.2.7f1
\ Strictly READ-ONLY: 0 hardware writes; cached /smu@0 handle.
\ Namespace: f3-* (public entry: ofc-bios-f3).

hex

\ --- Cached state & locked experimental gate constant ---
0 constant f3-exp-chk
0 value f3-smu-ih
0 value f3-i2c-ih
0 value f3-sat-buf
0 value f3-pcr-lo
0 value f3-pcr-hi
0 value f3-pvr
0 value f3-sat-ver

\ ===================================================================
\ [1] Read-Only PPC970MP SPRs & SCOM 0x0AA001 (PowerTune PCR)
\ ===================================================================
: f3-pcr-decode ( hi -- )
  case
    8001566b of " (2.50 GHz Full)" type endof
    80035469 of " (1.25 GHz Half)" type endof
    8002556a of " (625 MHz Quarter)" type endof
    " (Custom/Other)" type
  endcase ;

: f3-spr-dump ( -- )
  cr
  " [OFC-F3] PPC970MP SPRs & SCOM 0x0AA001 (Read-Only):" type cr
  pvr@ dup to f3-pvr
  "   PVR  = 0x" type u. cr
  "   HID0 = 0x" type hid0@ u. cr
  "   HID1 = 0x" type hid1@ u. cr
  "   HID4 = 0x" type hid4@ u. cr
  "   MSR  = 0x" type msr@ u. cr
  "   SDR1 = 0x" type sdr1@ u. cr
  aa001 scom@ to f3-pcr-hi to f3-pcr-lo
  "   PCR (0x0AA001) = 0x" type f3-pcr-hi u.
  " :0x" type f3-pcr-lo u.
  f3-pcr-hi f3-pcr-decode cr ;

\ ===================================================================
\ [2] Read-Only SATN 0xB0/0xB2 (reg 0x00 v0068 & reg 0x3F telemetry)
\ ===================================================================
: f3-i2c-ensure ( -- ok? )
  f3-i2c-ih if true exit then
  " /smu@0/smu-i2c-control@0/i2c-bus@b" open-dev
  dup to f3-i2c-ih 0<> ;

: f3-sat-read ( len dev8 reg -- ok? )
  >r >r f3-sat-buf swap r> r>
  " read-i2c-at" f3-i2c-ih $call-method 0= ;

: f3-sat-dump-one ( dev8 -- )
  "   SATN 0x" type dup u. " : " type
  f3-sat-buf 40 0 fill
  dup 4 swap 0 f3-sat-read if
    f3-sat-buf w@ dup to f3-sat-ver
    " fw=0x" type dup u.
    68 = if " (v0068 OK)" else " (check rev)" then type
  else
    " reg00=ERR" type
  then
  f3-sat-buf 40 0 fill
  10 swap 3f f3-sat-read if
    "  reg3F[" type
    10 0 do f3-sat-buf i + c@ u. loop
    " ]" type
  else
    "  reg3F=ERR" type
  then cr ;

: f3-sat-inner ( -- )
  " [OFC-F3] SATN 0xB0/0xB2 Live Vcore/Temp/Idd (reg 0x00/0x3F):"
  type cr
  b0 f3-sat-dump-one
  b2 f3-sat-dump-one ;

: f3-sat-dump ( -- )
  cr
  f3-i2c-ensure 0= if
    " [OFC-F3] WARN: i2c-bus@b unavailable" type cr exit
  then
  40 alloc-mem to f3-sat-buf
  f3-sat-buf 0= if
    " [OFC-F3] ERROR: alloc-mem 64B failed" type cr exit
  then
  f3-sat-inner
  f3-sat-buf 40 free-mem 0 to f3-sat-buf ;

\ ===================================================================
\ [3] Read-Only SMU 9-Channel Fan & LCS Pump RPM Readout (0..8)
\ ===================================================================
: f3-smu-ensure ( -- ok? )
  f3-smu-ih if true exit then
  " /smu@0" open-dev dup to f3-smu-ih 0<> ;

: f3-fan-dump ( -- )
  cr
  " [OFC-F3] SMU 9-Channel Fan & LCS Pump RPM (Read-Only):" type cr
  f3-smu-ensure 0= if
    "   WARN: /smu@0 unavailable" type cr exit
  then
  9 0 do
    "   Ch " type i decimal . hex " : " type
    i " GetFanSpeedByID" f3-smu-ih $call-method if
      decimal . hex " RPM" type
    else
      drop " <err>" type
    then cr
  loop ;

\ ===================================================================
\ [4] Locked Experimental OC / Vcore / Cooling Gate (ZERO writes)
\ ===================================================================
: f3-oc-gate ( -- )
  cr
  " [OFC-F3] Experimental OC / Vcore / Cooling Gate:" type cr
  "   [ ] Might break your computer  [UNTESTED - LOCKED]" type cr
  "   f3-exp-chk = " type f3-exp-chk .
  " (hardcoded RO in v2.0; 0 hardware writes)" type cr
  "   Clock  : SCOM 0x0AA001 + Pulsar2 0xD4 + SATN 0x18/0x19"
  type cr
  "   Vcore  : SATN reg 0x30/0x31 Q12 (future clamp <= 1.40V)"
  type cr
  "   Cooling: SMU cmd 0x4A fans (future clamp Pump >= 3200 RPM)"
  type cr ;

\ ===================================================================
\ [5] Unified OFC-BIOS v2.0 [C/F3] Entry Point
\ ===================================================================
: ofc-bios-f3 ( -- )
  cr
  " === OFC-BIOS v2.0 [C/F3] CPU, SATN, Fans & OC Gate ==="
  type cr
  f3-spr-dump
  f3-sat-dump
  f3-fan-dump
  f3-oc-gate
  " === [C/F3] Read-Only Audit Complete ===" type cr ;
