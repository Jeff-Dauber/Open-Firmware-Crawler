/*
 * libofc_mozglue_shim.c — Safe DYLD_INSERT_LIBRARIES interposer guarding
 * invalid 0x28xxxx cross-zone free() calls observed in PowerFox 26.4.1 on
 * Mac OS X 10.8.5-OFC1 (PowerMac11,2).
 */
#include <malloc/malloc.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define DYLD_INTERPOSE(_replacement, _replacee) \
    __attribute__((used)) static struct { \
        const void *replacement; \
        const void *replacee; \
    } _interpose_##_replacee \
    __attribute__((section("__DATA,__interpose"))) = { \
        (const void *)(unsigned long)&_replacement, \
        (const void *)(unsigned long)&_replacee \
    };

static void ofc_safe_free(void *ptr)
{
    if (!ptr) {
        return;
    }
    uintptr_t addr = (uintptr_t)ptr;
    malloc_zone_t *zone = malloc_zone_from_ptr(ptr);
    if (!zone) {
        fprintf(stderr, "[OFC-MOZGLUE] GUARDED unowned free ptr=0x%08lx\n",
                (unsigned long)addr);
        return;
    }
    /* Guard known bogus 0x28xxxx cross-zone pointers from crashing allocator */
    if ((addr & 0xFF000000UL) == 0x28000000UL ||
        (addr & 0xFFFF0000UL) == 0x00280000UL) {
        fprintf(stderr, "[OFC-MOZGLUE] GUARDED 0x28xxxx cross-zone free ptr=0x%08lx zone=%p\n",
                (unsigned long)addr, (void *)zone);
        return;
    }
    malloc_zone_free(zone, ptr);
}

DYLD_INTERPOSE(ofc_safe_free, free)
