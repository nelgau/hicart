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
