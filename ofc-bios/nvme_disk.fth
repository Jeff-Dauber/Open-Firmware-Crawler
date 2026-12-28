hex
0 value _nvh 0 value _nvht 0 value _nvb0 0 value _nvv
0 value _nvds 0 value _nvbs 0 value _nvsh 0 value _nvsz
0 value _nvasq 0 value _nvasqd 0 value _nvacq 0 value _nvacqd
0 value _nvsq 0 value _nvsqd 0 value _nvcq 0 value _nvcqd
0 value _nvid 0 value _nvidd 0 value _nvpl 0 value _nvpld
0 value _nvdb 0 value _nvdbd 0 value _nvaq 0 value _nvah
1 value _nvap 0 value _nvit 0 value _nvih 1 value _nvip
1 value _nvcid 0 value _nvdeb 0 value _nvlbl 0 value _nvok
80000 value _nvbdf b0000000 value _nvbar f5200000 value _nvva
10 value _nvqd f value _nvqm
: _nvsw ( u -- u' ) lbsplit swap 2swap swap bljoin ;
: _nr@ ( off -- u32 ) _nvva + rl@ _nvsw ;
: _nr! ( u32 off -- ) swap _nvsw swap _nvva + rl! ;
: _nr64! ( lo hi off -- ) dup >r 4 + _nr! r> _nr! ;
: _nc@ ( off -- u32 ) " config-l@" _nvht $call-method ;
: _nc! ( u32 off -- ) " config-l!" _nvht $call-method ;
: _ncw@ ( off -- u16 ) " config-w@" _nvht $call-method ;
: _ncw! ( u16 off -- ) " config-w!" _nvht $call-method ;
: _ncb@ ( off -- u8 ) " config-b@" _nvht $call-method ;
: _nvbus " /ht@0,f2000000" open-dev dup 0= if
drop " /ht@0" open-dev then to _nvht
80 _nc@ 10 or 80 _nc!
b0f0b000 2820 _nc!
0 2828 _nc! 0 282c _nc!
7 2804 _ncw! ;
: _nvcap ( -- ) _nvbdf 34 + _ncb@ fc and
begin dup 40 >= while
dup _nvbdf + _ncb@ 10 = if
dup 8 + _nvbdf + dup _ncw@ 861f and 1000 or swap _ncw!
drop exit then
1 + _nvbdf + _ncb@ fc and repeat drop ;
: _nvpci ( -- ) _nvbus _nvcap
_nvbar _nvbdf 10 + _nc! 0 _nvbdf 14 + _nc!
_nvbdf 4 + _ncw@ 6 or _nvbdf 4 + _ncw!
_nvbar _nvva 10000 28 do-map ;
: _nvrng ( -- ) " /ht@0,f2000000/pci@5" find-device
82000000 encode-int 0 encode-int+ _nvbar encode-int+
82000000 encode-int+ 0 encode-int+ _nvbar encode-int+
0 encode-int+ 1000000 encode-int+ " ranges" property device-end ;
: _nvda ( len -- va dma ) dup " dma-alloc" $call-parent
tuck swap 0 " dma-map-in" $call-parent ;
: _nvdsy ( va dma len -- ) " dma-sync" $call-parent ;
: _nvdf ( va dma len -- ) >r over swap r@ " dma-map-out"
$call-parent r> " dma-free" $call-parent ;
: _nvdma ( -- )
1000 _nvda to _nvasqd to _nvasq _nvasq 1000 erase
1000 _nvda to _nvacqd to _nvacq _nvacq 1000 erase
1000 _nvda to _nvsqd to _nvsq _nvsq 1000 erase
1000 _nvda to _nvcqd to _nvcq _nvcq 1000 erase
1000 _nvda to _nvidd to _nvid _nvid 1000 erase
1000 _nvda to _nvpld to _nvpl _nvpl 1000 erase
10000 _nvda to _nvdbd to _nvdb ;
: _nvdb! ( val y -- ) 4 _nvds lshift * 1000 + _nr! ;
: _nvrdy ( want -- ok ) 1388 0 do
1c _nr@ 1 and over = if drop true unloop exit then
1 ms loop drop false ;
: _nncid ( -- cid ) _nvcid dup 1 + ffff and to _nvcid ;
: _nva0 ( -- sqe ) _nvaq 40 * _nvasq + dup 40 erase ;
: _nvago ( -- ok ) _nvaq 1 + _nvqd mod to _nvaq
_nvasq _nvasqd 1000 _nvdsy _nvaq 0 _nvdb!
1388 0 do _nvacq _nvacqd 1000 _nvdsy
_nvah 10 * _nvacq + c + 4c@-le dup 10 rshift 1 and _nvap = if
11 rshift 7fff and 0= _nvah 1 + dup _nvqd = if
drop 0 _nvap 1 xor to _nvap then to _nvah
_nvah 1 _nvdb! unloop exit then drop 1 ms loop false ;
: _nvide ( cns nsid -- ok ) _nva0 >r
6 _nncid 10 lshift or r@ 4c!-le
r@ 4 + 4c!-le _nvidd r@ 18 + 4c!-le 0 r@ 1c + 4c!-le
r> 28 + 4c!-le _nvago ;
: _nvicq ( -- ok ) _nva0 >r
5 _nncid 10 lshift or r@ 4c!-le
_nvcqd r@ 18 + 4c!-le 0 r@ 1c + 4c!-le
_nvqm 10 lshift 1 or r@ 28 + 4c!-le
1 r> 2c + 4c!-le _nvago ;
: _nvisq ( -- ok ) _nva0 >r
1 _nncid 10 lshift or r@ 4c!-le
_nvsqd r@ 18 + 4c!-le 0 r@ 1c + 4c!-le
_nvqm 10 lshift 1 or r@ 28 + 4c!-le
10001 r> 2c + 4c!-le _nvago ;
: _nvini ( -- ok ) _nvpci 4 _nr@ f and to _nvds
14 _nr@ fffffffe and 14 _nr! 0 _nvrdy 0= if false exit then
_nvdma _nvqm 10 lshift _nvqm or 24 _nr!
_nvasqd 0 28 _nr64! _nvacqd 0 30 _nr64!
0 to _nvaq 0 to _nvah 1 to _nvap 0 to _nvit 0 to _nvih 1 to _nvip
460001 14 _nr! 1 _nvrdy 0= if false exit then
1 0 _nvide 0= if false exit then
0 1 _nvide 0= if false exit then
_nvid _nvidd 1000 _nvdsy _nvid 4c@-le to _nvsz
_nvid 1a + c@ f and 4 * 82 + _nvid + c@ to _nvsh
1 _nvsh lshift to _nvbs
_nvicq 0= if false exit then _nvisq dup to _nvok ;
: _nvprp ( dma len -- prp1 prp2 ) over >r
over fff and 1000 swap - 2dup <= if 2drop r> 0 exit then
- swap fffff000 and 1000 + swap
dup 1000 <= if drop r> swap exit then
0 >r begin dup 0> while
over _nvpl r@ 8 * + 4c!-le 0 _nvpl r@ 8 * 4 + + 4c!-le
swap 1000 + swap 1000 - r> 1 + >r repeat
2drop r> drop _nvpl _nvpld 1000 _nvdsy r> _nvpld ;
: _nvio ( opc lba #blks dma len -- ok )
_nvprp >r >r _nvit 40 * _nvsq + >r
swap 1 - r@ 30 + 4c!-le
r@ 28 + 4c!-le 0 r@ 2c + 4c!-le
_nncid 10 lshift or r@ 4c!-le 1 r@ 4 + 4c!-le
r> r> over 18 + 4c!-le 0 over 1c + 4c!-le
r> over 20 + 4c!-le 0 swap 24 + 4c!-le
_nvit 1 + _nvqd mod to _nvit _nvsq _nvsqd 1000 _nvdsy
_nvit 2 _nvdb! 1388 0 do _nvcq _nvcqd 1000 _nvdsy
_nvih 10 * _nvcq + c + 4c@-le dup 10 rshift 1 and _nvip = if
11 rshift 7fff and 0= _nvih 1 + dup _nvqd = if
drop 0 _nvip 1 xor to _nvip then to _nvih
_nvih 3 _nvdb! unloop exit then drop 1 ms loop false ;
" /ht@0,f2000000/pci@5" find-device new-device
" nvme" device-name " block" device-type
" pci-nvme" encode-string " nvme" encode-string encode+
" compatible" property
: block-size ( -- n ) _nvbs ;
: max-transfer ( -- n ) 10000 ;
: read-blocks ( addr blk# #blks -- #read )
dup _nvbs * >r -rot 2 swap 2 pick _nvdbd r@ _nvio if
_nvdb _nvdbd r@ _nvdsy _nvdb rot r> move else
2drop r> drop 0 then ;
: write-blocks ( addr blk# #blks -- #written )
dup _nvbs * >r >r >r _nvdb r@ move
_nvdb _nvdbd r@ _nvdsy 1 r> r> dup >r _nvdbd r> _nvio if
r> else drop 0 then ;
: seek ( pos.lo pos.hi -- status ) " seek" _nvdeb $call-method ;
: read ( adr len -- actual ) " read" _nvdeb $call-method ;
: write ( adr len -- actual ) " write" _nvdeb $call-method ;
: load ( adr -- size ) " load" _nvlbl $call-method ;
: open ( -- ok ) _nvok 0= if _nvini 0= if false exit then then
0 0 " deblocker" $open-package to _nvdeb
_nvdeb 0= if false exit then
my-args " disk-label" $open-package to _nvlbl
_nvlbl 0= if _nvdeb close-package 0 to _nvdeb false exit then
true ;
: close ( -- ) _nvlbl ?dup if close-package 0 to _nvlbl then
_nvdeb ?dup if close-package 0 to _nvdeb then ;
finish-device device-end
: _nval ( -- ) " /aliases" find-device
" /ht@0,f2000000/pci@5/nvme@0" encode-string " nvme" property device-end ;
