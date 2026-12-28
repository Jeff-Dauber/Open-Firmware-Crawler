# libofc_mozglue_shim Makefile — Build DYLD_INSERT_LIBRARIES guard for PowerFox
# On Darwin 12.5.0 (10.8.5-OFC1) using /opt/local GCC 10.5.0 + darwin-xtools ld,
# add -nostartfiles -Wl,-bind_at_load -lef_ppc (saveGPR/restGPR live in libef_ppc.a).
CC      := /Developer_PPC/usr/bin/gcc-4.2
SDK     := /Developer_PPC/SDKs/MacOSX10.5.sdk
TARGET  := build/libofc_mozglue_shim.dylib

CFLAGS  := -arch ppc -mcpu=970 -O2 -Wall -dynamiclib -isysroot $(SDK)

all: $(TARGET)

$(TARGET): libofc_mozglue_shim.c
	mkdir -p build
	$(CC) $(CFLAGS) -install_name @rpath/libofc_mozglue_shim.dylib \
	  libofc_mozglue_shim.c -o $(TARGET)

clean:
	rm -rf build
