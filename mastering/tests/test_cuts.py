import numpy as np

from mastering.cuts import SIZE, detect


def test_a_new_shot_is_a_cut_and_a_pan_isnt():
    x = np.linspace(0, 255, SIZE, dtype=np.float32)
    left_to_right = np.tile(x, (SIZE, 1))           # dark at the left, bright at the right
    top_to_bottom = left_to_right.T[::-1]           # another shot: bright at the top
    frames = np.stack([left_to_right,
                       np.roll(left_to_right, 6, axis=1),
                       np.roll(left_to_right, 12, axis=1),
                       top_to_bottom])
    assert [i for i, _, _ in detect(frames)] == [2]
