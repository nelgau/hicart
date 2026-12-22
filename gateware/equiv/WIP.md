# Equivalence check: work in progress

Prototype, not wired to make yet. Two netlists (`gold.il`, `gate.il`,
from `platform.prepare(Top()).files["top.il"]`) flattened and compared
with Yosys's equiv passes.

Where it stands (12-22): with the vendor primitives as blackboxes,
equiv_simple proves all but one point (a register in the SD
peripheral's CSR mux), and equiv_induct stops at DCCA, which has no
model. Stand-in models for DCCA and EHXPLLL (their parameters stripped,
to be compared separately) leave 760 points unproven and stop at
USRMCLK. Next to try: cut the primitives out (their inputs compared,
their outputs the same free inputs on both sides) instead of modelling
them.
