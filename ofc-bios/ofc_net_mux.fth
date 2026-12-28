\ ofc_net_mux.fth -- OFC-BIOS v2.0 Cooperative ARP+UDP:4242+TCP:23 Mux
\ Namespace: _nm_* (public: nm-init, nm-poll); zero screen blanking!
hex
0 value _nm_buf 0 value _nm_eih 0 value _nm_rx 0 value _nm_lm
c0a80ac8 value _nm_lip 0 value _nm_arp_v 0 value _nm_udp_v
0 value _nm_ssh_vec 0 value _nm_st 0 value _nm_seq 0 value _nm_ack
0 value _nm_rip 0 value _nm_rport 0 value _nm_llen 0 value _nm_iac
0 value _nm_on 0 value _nm_oe 0 value _nm_ot 0 value _nm_trx
0 value _nm_ttx 0 value _nm_urx 0 value _nm_utx 0 value _nm_flen
0 value _nm_ihl 0 value _nm_toff 0 value _nm_plen 0 value _nm_padr
0 value _nm_flg 0 value _nm_tlen 0 value _nm_sum 0 value _nm_nc
0 value _nm_pa 0 value _nm_pl
: _nm_ln _nm_buf ;
: _nm_out _nm_buf 100 + ;
: _nm_tx _nm_buf 500 + ;
: _nm_m6 6 move ;
: _nm_rw _nm_rx + 2c@-be ;
: _nm_ru _nm_rx + 4c@-be ;
: _nm_tw _nm_tx + 2c!-be ;
: _nm_tu _nm_tx + 4c!-be ;
: _nm_fd dup 10 rshift swap ffff and + ;
: _nm_cs16 ( adr len init -- cs )
to _nm_sum begin dup 1 > while
over 2c@-be _nm_sum + to _nm_sum swap 2 + swap 2 - repeat
if c@ 8 lshift _nm_sum + to _nm_sum else drop then
_nm_sum _nm_fd _nm_fd ffff xor ;
: _nm_ipcs 0 18 _nm_tw _nm_tx e + 14 0 _nm_cs16 18 _nm_tw ;
: _nm_tcpcs ( tlen -- )
to _nm_tlen 0 32 _nm_tw
_nm_lip dup 10 rshift swap ffff and +
_nm_rip dup 10 rshift swap ffff and + + 6 + _nm_tlen +
_nm_tx 22 + _nm_tlen rot _nm_cs16 32 _nm_tw ;
: _nm_send ( pay-adr pay-len flags -- )
to _nm_flg to _nm_pl to _nm_pa
_nm_tx 36 erase
_nm_rx 6 + _nm_tx _nm_m6 _nm_lm _nm_tx 6 + _nm_m6 800 c _nm_tw
_nm_pl 28 + 45000000 or e _nm_tu
_nm_ttx 12 _nm_tw 40004006 14 _nm_tu
_nm_lip 1a _nm_tu _nm_rip 1e _nm_tu _nm_ipcs
17 22 _nm_tw _nm_rport 24 _nm_tw
_nm_seq 26 _nm_tu _nm_ack 2a _nm_tu
5000 _nm_flg or 2e _nm_tw 400 30 _nm_tw
_nm_pl 0> if _nm_pa _nm_tx 36 + _nm_pl move then
_nm_pl 14 + _nm_tcpcs
_nm_pl 36 + 3c max _nm_tx swap " write" _nm_eih $call-method drop
_nm_ttx 1+ to _nm_ttx ;
: _nm_c+ _nm_on 3e0 < if _nm_out _nm_on + c! _nm_on 1+ to _nm_on
else drop then ;
: _nm_ce dup _nm_c+ _nm_oe execute ;
: _nm_ct 2dup bounds ?do i c@ _nm_c+ loop _nm_ot execute ;
: _nm_pr d _nm_c+ a _nm_c+ 30 _nm_c+ 20 _nm_c+ 3e _nm_c+ 20 _nm_c+ ;
: _nm_eval_ln
0 to _nm_on ['] emit behavior dup >r ['] type behavior dup >r
to _nm_ot to _nm_oe ['] _nm_ce to emit ['] _nm_ct to type
_nm_ln _nm_llen ['] evaluate catch if 2drop then
r> to type r> to emit _nm_pr
_nm_out _nm_on 18 _nm_send _nm_seq _nm_on + to _nm_seq
0 to _nm_llen ;
: _nm_feed ( ch -- )
_nm_iac 1 = if dup fb >= over fe <= and if drop 2 to _nm_iac
else drop 0 to _nm_iac then exit then
_nm_iac 2 = if drop 0 to _nm_iac exit then
dup ff = if drop 1 to _nm_iac exit then
dup d = over a = or if drop _nm_llen 0> if _nm_eval_ln then exit then
dup 8 = over 7f = or if drop _nm_llen 0> if _nm_llen 1- to _nm_llen
then exit then
dup 20 >= over 7e <= and if
_nm_llen fc < if _nm_ln _nm_llen + c! _nm_llen 1+ to _nm_llen
else drop then else drop then ;
: _nm_arp? c _nm_rw 806 = 14 _nm_rw 1 = and 26 _nm_ru _nm_lip = and ;
: _nm_udp? c _nm_rw 800 = _nm_rx 17 + c@ 11 = and 1e _nm_ru _nm_lip =
and 24 _nm_rw 1092 = and 2a _nm_ru 4f464331 = and ;
: _nm_tcp? c _nm_rw 800 = _nm_rx 17 + c@ 6 = and 1e _nm_ru _nm_lip =
and ;
: _nm_tcp23
_nm_rx e + c@ f and 2 lshift to _nm_ihl
_nm_ihl e + to _nm_toff
_nm_rx _nm_toff + d + c@ to _nm_flg
_nm_rx _nm_toff + c + c@ 4 rshift 2 lshift
10 _nm_rw _nm_ihl - over - 0 max to _nm_plen
_nm_rx _nm_toff + + to _nm_padr
_nm_flg 4 and if 0 to _nm_st 0 to _nm_llen 0 to _nm_iac exit then
_nm_flg 2 and if
1 to _nm_st 1a _nm_ru to _nm_rip _nm_rx _nm_toff + 2c@-be to _nm_rport
_nm_rx _nm_toff + 4 + 4c@-be 1+ to _nm_ack 4f464301 to _nm_seq
0 to _nm_llen 0 to _nm_iac 0 0 12 _nm_send _nm_seq 1+ to _nm_seq
exit then
_nm_st 0= if exit then
_nm_flg 1 and if
_nm_ack _nm_plen + 1+ to _nm_ack 0 0 11 _nm_send
_nm_seq 1+ to _nm_seq 0 to _nm_st exit then
_nm_plen 0> if
_nm_ack _nm_plen + to _nm_ack
_nm_padr _nm_plen bounds ?do i c@ _nm_feed loop
_nm_on 0= if 0 0 10 _nm_send then 0 to _nm_on then ;
: _nm_rd _nm_rx 600 " read" _nm_eih $call-method ;
: _nm_rx1 _nm_eih 0= if 0 exit then
['] _nm_rd catch if drop 0 exit then
dup to _nm_flen dup 29 > if drop
_nm_arp? if _nm_arp_v ?dup if execute _nm_utx 1+ to _nm_utx then else
_nm_udp? if _nm_urx 1+ to _nm_urx _nm_udp_v ?dup if execute then else
_nm_tcp? if _nm_rx e + c@ f and 2 lshift e + _nm_rx + 2 + 2c@-be
dup 17 = if drop _nm_trx 1+ to _nm_trx _nm_tcp23 else
16 = if _nm_ssh_vec ?dup if execute then then then then then then 1
else 0> if 1 else 0 then then ;
: _nm_bind
" _ob_eih" $find if execute to _nm_eih else 2drop then
" _obrx" $find if execute to _nm_rx else 2drop then
" _oblm" $find if execute to _nm_lm else 2drop then
" _ob_arp!" $find if to _nm_arp_v else 2drop then
" _ob_dsp" $find if to _nm_udp_v else 2drop then ;
: nm-init _nm_buf 0= if 1800 alloc-mem to _nm_buf then _nm_bind
_nm_rx 0= if _nm_buf b00 + to _nm_rx then
_nm_lm 0= if _nm_buf 1100 + to _nm_lm then
_nm_eih 0= if " enet:" ['] open-dev catch if 2drop 0 then to _nm_eih
then 0 to _nm_st 0 to _nm_llen 0 to _nm_iac 0 to _nm_trx 0 to _nm_ttx
0 to _nm_urx 0 to _nm_utx ;
: nm-poll 0 to _nm_nc begin _nm_nc 80 < while
_nm_rx1 if _nm_nc 1+ to _nm_nc else _nm_nc exit then repeat _nm_nc ;
