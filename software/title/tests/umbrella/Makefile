# The umbrella as a .glb (make_glb.py says why): umbrella.c built for this
# computer prints its canopy, and make_glb.py writes it out and checks it.
# Everything made goes in build/.

build/umbrella.glb: build/dump.txt make_glb.py ../../scripts/glb2c.py
	python3 make_glb.py build/dump.txt $@

build/dump.txt: build/dump
	build/dump > $@

# No fused multiply-adds, so the floats are each step's, as written.
build/dump: dump.c ../../src/umbrella.c ../../src/umbrella.h shim/libdragon.h
	@mkdir -p build
	cc -O0 -ffp-contract=off -Ishim -I../../src dump.c ../../src/umbrella.c -lm -o $@

.PHONY: clean
clean:
	rm -rf build

# The test: gallery 006b with the umbrella as an object, beside the
# gallery as it is, both built frozen (make_test_scene.py says why).
TEST_SCENE = build/scenes/umbrellatest/001
$(TEST_SCENE)/scene.glb: make_test_scene.py build/umbrella.glb ../../../../art/scenes/gallery/006b/scene.glb
	python3 make_test_scene.py ../../../../art/scenes/gallery/006b build/umbrella.glb $(TEST_SCENE)

.PHONY: test-scene
test-scene: $(TEST_SCENE)/scene.glb
