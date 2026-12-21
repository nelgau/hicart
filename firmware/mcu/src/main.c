#include <stdint.h>
#include "cic.h"
#include "cmd.h"
#include "regs.h"
#include "sd.h"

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
