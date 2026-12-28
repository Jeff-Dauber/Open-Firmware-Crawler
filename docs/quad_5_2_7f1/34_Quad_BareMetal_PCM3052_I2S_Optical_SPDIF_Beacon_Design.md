# Power Mac G5 Quad (`PowerMac11,2`) — Bare-Metal `PCM3052` / `Shasta I2S` Optical S/PDIF Debug Beacon Design

*Generated automatically by `build_ofc_baremetal_spdif_tx.py` (`2026-12-21T10:27:54.241150+00:00`).*

- **Audited `5.2.7f1` Forth Prototype:** `ofc_spdif_beacon.fth` (`38` lines, max `69` chars/line, `0` unknown tokens, `0` forbidden fan/SMU writes)

---

## 1. Exact `PowerMac11,2` Audio / I2S / I2C Device Tree Map

### `/ht@0/pci@8/mac-io@7/i2c@18000,1000`
- **`name`:** `"i2c"`
- **`device_type`:** `"i2c"`
- **`reg`:** `<0x00018000 0x00001000>`
- **`compatible`:** `<6d61632d696f2d6932632d636f6e74726f6c006b322d693263006b6579776573742d6932630000>`
- **`interrupts`:** `<0x0000001B 0x00110003>`
- **`AAPL,address`:** `0x80018000 (2147581952)`
- **`AAPL,address-step`:** `0x00000010 (16)`
- **`AAPL,i2c-rate`:** `0x00000064 (100)`

### `/ht@0/pci@8/mac-io@7/i2c@18000,1000/i2c-bus@0/codec@8c`
- **`name`:** `"codec"`
- **`device_type`:** `"codec"`
- **`compatible`:** `<70636d3330353200636f6465630000>`
- **`reg`:** `0x0000008C (140)`

### `/ht@0/pci@8/mac-io@7/i2c@18000,1000/i2c-bus@0/codec@24`
- **`name`:** `"codec"`
- **`device_type`:** `"codec"`
- **`compatible`:** `<63733834313600636f6465630000>`
- **`reg`:** `0x00000024 (36)`

### `/ht@0/pci@8/mac-io@7/i2s@0/i2s-a@0`
- **`name`:** `"i2s-a"`
- **`device_type`:** `"soundbus"`
- **`compatible`:** `"i2sbus"`
- **`reg`:** `<000100000000100000008000000001000000810000000100>`
- **`interrupts`:** `<0000001c001200030000000b000100020000000c00020002>`

### `/ht@0/pci@8/mac-io@7/i2s@0/i2s-a@0/sound`
- **`name`:** `"sound"`
- **`device_type`:** `"soundchip"`
- **`compatible`:** `"AOAbase"`
- **`layout-id`:** `0x00000044 (68)`
- **`platform-onyx-codec-ref`:** `0xFF995BC8`

### `/ht@0/pci@8/mac-io@7/i2s@0/i2s-c@8`
- **`name`:** `"i2s-c"`
- **`device_type`:** `"soundbus"`
- **`compatible`:** `"i2sbus"`
- **`reg`:** `<000140000000100000008800000001000000890000000100>`
- **`interrupts`:** `<0000001e001400030000000f000500020000001000060002>`

### `/ht@0/pci@8/mac-io@7/i2s@0/i2s-c@8/sound`
- **`name`:** `"sound"`
- **`device_type`:** `"soundchip"`
- **`compatible`:** `"AOAbase3"`
- **`layout-id`:** `0x00000045 (69)`
- **`platform-topaz-codec-ref`:** `0xFF995D00`

### `/ht@0/pci@8/mac-io@7/gpio@50,3b/codec-clock-mux@31`
- **`name`:** `"codec-clock-mux"`
- **`device_type`:** `"gpio"`
- **`reg`:** `0x00000031 (49)`
- **`compatible`:** `<636f6465632d636c6f636b2d6d7578006770696f3431006770696f0000>`

### `/ht@0/pci@8/mac-io@7/gpio@50,3b/codec-error-irq@32`
- **`name`:** `"codec-error-irq"`
- **`device_type`:** `"gpio"`
- **`reg`:** `0x00000032 (50)`
- **`compatible`:** `<636f6465632d6572726f722d697271006770696f3432006770696f0000>`
- **`interrupts`:** `<0x00000055 0x00490002>`

---

## 2. `AppleOnyxAudio.kext` (`Burr-Brown PCM3052`, `codec@8c` = 7-bit `0x46`)

- **Bundle:** `com.apple.driver.AppleOnyxAudio` `2.5.8f1` | **PPC Symbols:** `448`
- **Key Methods (sample):** `__ZN14AppleOnyxAudio10initPluginEP17PlatformInterface`, `__ZN14AppleOnyxAudio11CODEC_ResetEv`, `__ZN14AppleOnyxAudio12setCodecMuteEb`, `__ZN14AppleOnyxAudio12setCodecMuteEbm`, `__ZN14AppleOnyxAudio12setInputGainEmm`, `__ZN14AppleOnyxAudio13getPluginTypeEv`, `__ZN14AppleOnyxAudio13hasAnalogMuteEv`, `__ZN14AppleOnyxAudio13setSampleRateEm`, `__ZN14AppleOnyxAudio13setSampleTypeEm`, `__ZN14AppleOnyxAudio13willTerminateEP9IOServicem`, `__ZN14AppleOnyxAudio14getActiveInputEv`, `__ZN14AppleOnyxAudio14getMaximumGainEv`, `__ZN14AppleOnyxAudio14getMinimumGainEv`, `__ZN14AppleOnyxAudio14getPluginStateEP24HardwarePluginDescriptor`, `__ZN14AppleOnyxAudio14hasDigitalMuteEv`, `__ZN14AppleOnyxAudio14setActiveInputEm`
- **Notable Strings (sample):** `AppleOnyxAudio`, `Sound assertion "!provider" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 41 goto Exi`, `Sound assertion "0 == mPlatformInterface" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at li`, `Sound assertion "0 != result" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 261 goto `, `Sound assertion "0 == cacheAddr" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 816 go`, `Sound assertion "0 == outState" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 983 got`, `Sound assertion "0 == mPlatformInterface || 0 == registerData" failed in "AppleOnboardAudio/Appl`, `Sound assertion "0 != result" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 853 goto `, `Sound assertion "0 != result" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 857 goto `, `Sound assertion "0 == mPlatformInterface" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at li`, `Sound assertion "0 != result" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 959 goto `, `Sound assertion "0 != result" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 964 goto `, `Sound assertion "0 == inState" failed in "AppleOnboardAudio/AppleOnyxAudio.cpp" at line 1011 got`, `Sound assertion "sizeof ( mShadowRegs ) != inState->registerCacheSize" failed in "AppleOnboardAu`

---

## 3. Verified `OFC1` Optical S/PDIF BFSK Framing Specification

| Parameter | Verified Value |
| :--- | :--- |
| Live Capture Endpoint | `PowerMac11,2` Rear TOSLINK -> `Astro A50` (`IN[1]: Line (Astro A50 Game)`) |
| Verified Live Result | **3/3 Left + 3/3 Right bit-exact CRC-16/X.25 (`0xa858`) frames** |
| Measured SNR / Noise Floor | **`75.4 dB` SNR** (`noise_floor_rms = 0.54`) |
| Sample Rate Ratio | `rate_scale = 0.91875` (`44.1 kHz / 48 kHz`) |
| Pilot Tone | **`1,000 Hz`** continuous sync pilot |
| BFSK Mark / Space | **`1,500 Hz` / `3,000 Hz`** |
| Frame Integrity | **`CRC-16/X.25`** (reflected, `poly = 0x8408`, `init = 0x0000`) |

---

## 4. Minimal Post-`quiesce` `XNU` / `BootX` Early Panic & `kprintf` Optical Beacon (Sketch)

```c
/* Minimal PowerMac11,2 Shasta I2S-A + PCM3052 (0x8C) optical beacon sketch */
#define SHASTA_I2S_A_BASE   0x80010000U  /* mac-io@7 + 0x10000 */
#define SHASTA_DBDMA_TX     0x80008000U  /* i2s-a TX DBDMA */
#define PCM3052_I2C_ADDR8   0x8CU        /* 7-bit 0x46 on mac-io i2c@18000 */

static inline uint16_t ofc_crc16_x25(const uint8_t *buf, uint32_t len) {
    uint16_t crc = 0x0000;
    for (uint32_t i = 0; i < len; i++) {
        crc ^= buf[i];
        for (int b = 0; b < 8; b++)
            crc = (crc & 1) ? ((crc >> 1) ^ 0x8408) : (crc >> 1);
    }
    return crc;
}

/* Emit 1kHz pilot + 1500/3000Hz BFSK PCM samples into I2S-A TX DBDMA ring */
void ofc_spdif_panic_beacon(const char *msg, uint32_t len);
```

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Solder, Zero-Case-Opening Out-of-Band Kernel/Boot Telemetry:** Proven live at **`75.4 dB` SNR (`3/3` bit-exact L+R CRC-16 frames)** into an off-the-shelf Astro A50 headset dock, optical S/PDIF gives OFC a **galvanically isolated, post-`quiesce` debug channel** that works even when USB, Ethernet, and the GPU are completely dead or mid-bring-up!
2. **Exact Hardware Blueprint for `OFC-Boot` & `10.6.8`/`XNU` Early Panic Logging:** Pairing exact `PowerMac11,2` DT addresses (`i2c@18000`, `codec@8c` `PCM3052`, `codec@24` `CS84xx`, `i2s-a`/`i2s-c`, `codec-clock-mux@31`) with a dictionary-verified Forth prototype and C `CRC-16/X.25` sketch bridges directly from prototype to real `BootX`/`XNU` panic beacons.
3. **Safe Dual-Channel Debug Strategy:** Complements `J800` (`AAPL,debug-scc`) serial debugging with a zero-wire rear-panel optical channel — ideal for diagnosing `ML-PPC` / `10.6.8` / modern `XNU` hangs without pulling the G5 Quad off the desk!
