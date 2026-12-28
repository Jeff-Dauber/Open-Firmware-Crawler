#include "OFCProbeKext.h"
#include <IOKit/IOLib.h>

#define super IOService
OSDefineMetaClassAndStructors(org_ofc_OFCProbeKext, IOService)

UInt32 org_ofc_OFCProbeKext::readPVR(void)
{
    UInt32 pvr = 0;
#if defined(__ppc__) || defined(__ppc64__)
    __asm__ volatile("mfpvr %0" : "=r"(pvr));
#endif
    return pvr;
}

UInt32 org_ofc_OFCProbeKext::readBAR0(IOPCIDevice *pci)
{
    if (!pci) {
        return 0;
    }
    return pci->configRead32(kIOPCIConfigBaseAddress0);
}

bool org_ofc_OFCProbeKext::init(OSDictionary *dictionary)
{
    if (!super::init(dictionary)) {
        return false;
    }
    IOLog("OFCProbeKext: init (Darwin 12.5.0 KPI 12.5.0)\n");
    return true;
}

bool org_ofc_OFCProbeKext::start(IOService *provider)
{
    if (!super::start(provider)) {
        return false;
    }
    UInt32 pvr = readPVR();
    IOPCIDevice *pci = OSDynamicCast(IOPCIDevice, provider);
    UInt32 bar0 = readBAR0(pci);
    IOLog("OFCProbeKext: PVR=0x%08x BAR0=0x%08x (read-only)\n",
          (unsigned int)pvr, (unsigned int)bar0);
    setProperty("OFC_PVR", (unsigned long long)pvr, 32);
    setProperty("OFC_BAR0", (unsigned long long)bar0, 32);
    registerService();
    return true;
}

void org_ofc_OFCProbeKext::stop(IOService *provider)
{
    IOLog("OFCProbeKext: stop\n");
    super::stop(provider);
}
