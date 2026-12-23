// The umbrella: Alex's rainbow one, from his Vines of 2013-05-01 ("Beach
// ball of doom finds me a home!") and 2013-05-16. Fourteen panels, each a
// flat colour, as on the real one.
#ifndef UMBRELLA_H
#define UMBRELLA_H

// Works the canopy out, once (the GL context must be up).
void umbrella_open(void);

// The canopy, drawn with GL in the current matrix: centred on the origin,
// facing +Z (its tip towards the viewer), one unit across. It gives GL its
// normals; lit, its panels shade as they turn.
void umbrella_draw(void);

void umbrella_close(void);

#endif
