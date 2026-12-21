#include <stdint.h>
#include "cmd.h"
#include "regs.h"
#include "sd.h"

// The console refused the region: claim the other one from its next
// power-on, and clear the news, in one write (NOTES, "detecting the
// wrong region").
static void cic_process(void)
{
    uint32_t control = reg_read(REG_CIC_CONTROL);

    if (control & CIC_CONTROL_REGION_FAILED) {
        // REGION_FAILED is still set in control: writing it back clears it.
        reg_write(REG_CIC_CONTROL, control ^ CIC_CONTROL_REGION_PAL);
    }
}

int main(void)
{
    // NTSC for now. The region is set while the CIC is held, then it may run.
    reg_write(REG_CIC_CONTROL, CIC_CONTROL_RUN);

    while(1) {
        cmd_process();
        sd_process();
        cic_process();
    }
}
