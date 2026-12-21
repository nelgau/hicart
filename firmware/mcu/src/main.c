#include <stdint.h>
#include "cic.h"
#include "cmd.h"
#include "sd.h"

int main(void)
{
    cic_init();

    while(1) {
        cmd_process();
        sd_process();
        cic_process();
    }
}
