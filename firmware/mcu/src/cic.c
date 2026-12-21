#include <stdint.h>
#include "cic.h"
#include "regs.h"

// The console refused the region: claim the other one from its next
// power-on, and clear the news, in one write (NOTES, "detecting the
// wrong region").
void cic_process(void)
{
    uint32_t control = reg_read(REG_CIC_CONTROL);

    if (control & CIC_CONTROL_REGION_FAILED) {
        // REGION_FAILED is still set in control: writing it back clears it.
        reg_write(REG_CIC_CONTROL, control ^ CIC_CONTROL_REGION_PAL);
    }
}
