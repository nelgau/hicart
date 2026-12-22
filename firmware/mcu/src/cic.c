#include <stdbool.h>
#include <stdint.h>
#include "cic.h"
#include "eeprom.h"
#include "regs.h"

// The region, as last proven by a refusal, kept in the EEPROM (NOTES,
// "the region, remembered"). A blank chip, a torn write or no EEPROM at
// all read as nothing saved: NTSC.

#define RECORD_ADDRESS      0x00
#define RECORD_MAGIC        0x64
#define RECORD_VERSION      0x01

#define RECORD_REGION_NTSC  0x00
#define RECORD_REGION_PAL   0x01

static uint8_t record_check(uint8_t magic, uint8_t version, uint8_t region)
{
    uint8_t sum = magic + version + region;
    return ~sum;
}

// True if the record says PAL; false if it says NTSC, or nothing is saved.
static bool record_load_is_pal(void)
{
    uint8_t magic;
    uint8_t version;
    uint8_t region;
    uint8_t check;

    if (!eeprom_read(RECORD_ADDRESS + 0, &magic))
        return false;
    if (!eeprom_read(RECORD_ADDRESS + 1, &version))
        return false;
    if (!eeprom_read(RECORD_ADDRESS + 2, &region))
        return false;
    if (!eeprom_read(RECORD_ADDRESS + 3, &check))
        return false;

    if (magic != RECORD_MAGIC)
        return false;
    if (version != RECORD_VERSION)
        return false;

    uint8_t expected = record_check(magic, version, region);
    if (check != expected)
        return false;

    return region == RECORD_REGION_PAL;
}

static void record_save(bool is_pal)
{
    uint8_t region = RECORD_REGION_NTSC;
    if (is_pal)
        region = RECORD_REGION_PAL;

    uint8_t check = record_check(RECORD_MAGIC, RECORD_VERSION, region);

    // If a write fails, there's no EEPROM, or no answer: nothing more to do.
    if (!eeprom_write(RECORD_ADDRESS + 0, RECORD_MAGIC))
        return;
    if (!eeprom_write(RECORD_ADDRESS + 1, RECORD_VERSION))
        return;
    if (!eeprom_write(RECORD_ADDRESS + 2, region))
        return;
    if (!eeprom_write(RECORD_ADDRESS + 3, check))
        return;
}

// Where the CIC starts: the saved region, unless a bench build says
// otherwise (make send REGION=ntsc or pal). It's only where it starts:
// a refusal still flips it, and saves the flip.
static bool start_is_pal(void)
{
#if defined(START_REGION_PAL)
    return true;
#elif defined(START_REGION_NTSC)
    return false;
#else
    return record_load_is_pal();
#endif
}

// Before the console lets go of /RESET (about 300 ms after power-on): the
// region is set while the CIC is held, then it may run.
void cic_init(void)
{
    uint32_t control = CIC_CONTROL_RUN;

    if (start_is_pal())
        control |= CIC_CONTROL_REGION_PAL;

    reg_write(REG_CIC_CONTROL, control);
}

// The console refused the region: claim the other one from its next
// power-on, clear the news, and remember it (NOTES, "detecting the wrong
// region"). The console is locked out, so the few milliseconds the save
// takes keep no one waiting.
static void swap_region(void)
{
    uint32_t control = reg_read(REG_CIC_CONTROL);

    bool was_pal = (control & CIC_CONTROL_REGION_PAL) != 0;
    bool is_pal = !was_pal;

    // Writing 1 to REGION_FAILED clears it.
    uint32_t next = CIC_CONTROL_RUN | CIC_CONTROL_REGION_FAILED;
    if (is_pal)
        next |= CIC_CONTROL_REGION_PAL;

    reg_write(REG_CIC_CONTROL, next);
    record_save(is_pal);
}

void cic_process(void)
{
    uint32_t control = reg_read(REG_CIC_CONTROL);

    if (control & CIC_CONTROL_REGION_FAILED)
        swap_region();
}
