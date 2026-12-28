#ifndef OFC_PROBE_KEXT_H
#define OFC_PROBE_KEXT_H

#include <IOKit/IOService.h>
#include <IOKit/pci/IOPCIDevice.h>

class org_ofc_OFCProbeKext : public IOService {
    OSDeclareDefaultStructors(org_ofc_OFCProbeKext)

public:
    virtual bool init(OSDictionary *dictionary = 0);
    virtual bool start(IOService *provider);
    virtual void stop(IOService *provider);

private:
    UInt32 readPVR(void);
    UInt32 readBAR0(IOPCIDevice *pci);
};

#endif /* OFC_PROBE_KEXT_H */
