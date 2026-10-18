#ifndef __SDHI_H
#define __SDHI_H

bool sdhi_init(void);

// The FatFs volume number of sdhi:/ (FatFs paths are "N:/name").
int sdhi_volume(void);

#endif
