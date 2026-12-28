# Makefile for native PPC970MP AltiVec + 64-bit limb crypto pack
# Targets Power Mac G5 Quad (PowerMac11,2) via /opt/local GCC 10.5.0 or gcc-4.2.
# On Darwin 12.5.0 (10.8.5-OFC1) without /usr/lib/crt1.10.5.o, link with:
#   -B/opt/local/libexec/darwin-xtools/bin -mmacosx-version-min=10.6 -nostartfiles \
#   -Wl,-bind_at_load -L/opt/local/libexec/gcc10-bootstrap/lib/gcc/powerpc-apple-darwin10/10.5.0 \
#   -lgcc -lef_ppc -lSystem
# (saveGPR/restGPR/restGPRx/saveVEC/restVEC live in libef_ppc.a, not libgcc.a).
# Note: Build with nice -n 10 make -j2 to stay thermal-safe on LCS loops.

CC        ?= gcc
CFLAGS_970 = -O3 -mcpu=970 -mtune=970 -maltivec -mpowerpc64 -Wall -Wextra
CFLAGS_PORT= -O3 -Wall -Wextra

all: libofc_crypto_970.dylib crypto_970_bench

libofc_crypto_970.dylib: libofc_crypto_970.c
	$(CC) $(CFLAGS_970) -dynamiclib -install_name @rpath/libofc_crypto_970.dylib \
	  libofc_crypto_970.c -o $@

crypto_970_bench: libofc_crypto_970.c
	$(CC) $(CFLAGS_970) -DOFC_CRYPTO_BENCH libofc_crypto_970.c -o $@

portable_bench: libofc_crypto_970.c
	$(CC) $(CFLAGS_PORT) -DOFC_CRYPTO_BENCH libofc_crypto_970.c -o $@

clean:
	rm -f libofc_crypto_970.dylib crypto_970_bench portable_bench
