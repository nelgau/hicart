#include "title/scene_order.h"

// The search (scene_order.h), as scripts/title/scene_order.py does it.

#define MAX_ORDERED 32

static uint32_t xorshift32(uint32_t state)
{
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

// Whether a scene ending `ended` can be followed by one starting `starts`:
// not when both must be live.
static bool follows(scene_edge_t ended, scene_edge_t starts)
{
    return !(ended == SCENE_LIVE && starts == SCENE_LIVE);
}

typedef struct {
    const scene_edge_t *starts, *ends;
    int count;
    int tries[MAX_ORDERED];     // the scenes, shuffled: the order they're tried in
    bool used[MAX_ORDERED];
    int *path;
    int length;
} search_t;

static bool extend(search_t *s)
{
    int last = s->path[s->length - 1];
    if (s->length == s->count)
        return follows(s->ends[last], s->starts[s->path[0]]);
    for (int t = 0; t < s->count; t++) {
        int next = s->tries[t];
        if (s->used[next] || !follows(s->ends[last], s->starts[next]))
            continue;
        s->path[s->length++] = next;
        s->used[next] = true;
        if (extend(s))
            return true;
        s->length--;
        s->used[next] = false;
    }
    return false;
}

bool scene_order_find(const scene_edge_t *starts, const scene_edge_t *ends, int count, uint32_t seed, int *order)
{
    if (count <= 0 || count > MAX_ORDERED)
        return false;
    if (count == 1) {
        order[0] = 0;
        return true;
    }
    search_t s = { .starts = starts, .ends = ends, .count = count, .path = order };
    for (int i = 0; i < count; i++)
        s.tries[i] = i;
    uint32_t state = seed ? seed : 1;
    for (int i = count - 1; i > 0; i--) {
        state = xorshift32(state);
        int j = (int)(state % (uint32_t)(i + 1));
        int swap = s.tries[i];
        s.tries[i] = s.tries[j];
        s.tries[j] = swap;
    }
    order[0] = s.tries[0];
    s.used[s.tries[0]] = true;
    s.length = 1;
    return extend(&s);
}
