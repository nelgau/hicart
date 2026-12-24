# A scene for the title screen: the gallery

One of Alex's Vines, from 2013, is a rainbow umbrella spinning in a white
gallery room (2013-05-16, bEg9nFjOzqg; frames in `references/`). The title
screen already draws the umbrella, spinning. This scene is the room around
it, as an N64 game of 1998 would have had it.

**The umbrella.** Don't model it: we draw it. Put an empty node named
`umbrella` where its centre goes. At scale 1 it's 1.0 m across, a shallow
dome 0.12 m deep, facing along the node's local +Z and spinning about that
axis; scale the node to size it (the real one was about 1.1 m). In a
preview, a flat disc of radius 0.5 m will do.
