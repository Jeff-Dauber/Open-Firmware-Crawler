# OFCProbeKext Makefile — Darwin 12.5.0 (OS X 10.8.5-OFC1) PowerPC Kext
# Uses isolated /Developer_PPC toolchain & SDK (NEVER touches /usr/lib!)

SDK     := /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk
CXX     := /Developer_PPC/usr/bin/g++-4.0
KEXT    := build/OFCProbeKext.kext
BIN     := $(KEXT)/Contents/MacOS/OFCProbeKext

CXXFLAGS := -arch ppc -fapple-kext -mkernel -msoft-float -mlong-branch \
            -fno-builtin -fno-exceptions -fno-rtti -fno-common -nostdinc \
            -DKERNEL -DKERNEL_PRIVATE -DDRIVER_PRIVATE -DAPPLE -DNeXT \
            -isysroot $(SDK) \
            -I$(SDK)/System/Library/Frameworks/Kernel.framework/Headers \
            -I$(SDK)/System/Library/Frameworks/Kernel.framework/PrivateHeaders

LDFLAGS  := -arch ppc -Xlinker -kext -nostdlib -lkmodc++ -lkmod -lcc_kext

all: $(BIN)

$(BIN): OFCProbeKext.cpp OFCProbeKext.h Info.plist
	mkdir -p $(KEXT)/Contents/MacOS
	cp Info.plist $(KEXT)/Contents/Info.plist
	$(CXX) $(CXXFLAGS) -c OFCProbeKext.cpp -o build/OFCProbeKext.o
	$(CXX) $(LDFLAGS) build/OFCProbeKext.o -o $(BIN)

check: $(BIN)
	kextlibs -xml $(KEXT)
	sudo kextutil -n -t $(KEXT)

clean:
	rm -rf build
