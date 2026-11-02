// The order the cart shows the clips in: mastering/order.py says how, step
// by step. This is the same, for the review page's flip simulator, and must
// give the same order for the same inputs (tests/test_order.py checks).
"use strict";

const ORDER = (() => {
  const U = 1024, GOLDEN = 0x9E3779B9, LIMIT = 2 ** 30;

  function xorshift32(seed) {
    let x = (seed >>> 0) || GOLDEN;
    return () => {
      x ^= x << 13; x >>>= 0;
      x ^= x >>> 17;
      x ^= x << 5; x >>>= 0;
      return x;
    };
  }

  function lap(ratings, weights) { return ratings.reduce((s, r) => s + weights[r - 1], 0); }

  function check(ratings, weights) {
    if (weights.length !== 5 || !weights.every(w => Number.isInteger(w) && w >= 1))
      throw new Error("five weights, each a whole number, 1 or more (every clip comes up)");
    if (!ratings.length || !ratings.every(r => Number.isInteger(r) && r >= 1 && r <= 5))
      throw new Error("a rating for each clip, 1 to 5");
    if (lap(ratings, weights) * U >= LIMIT) throw new Error("the lap's too long for 32 bits");
  }

  // The clips' indexes, flip by flip, for one lap (a circle).
  function order(ratings, weights, seed) {
    check(ratings, weights);
    const next = xorshift32(seed);
    const clock = lap(ratings, weights) * U;
    const pins = [];
    ratings.forEach((r, i) => {
      const k = weights[r - 1], slice = Math.floor(clock / k);
      const phase = next() % slice;
      for (let j = 0; j < k; j++) {
        const q = Math.floor(slice / 2);
        const jitter = q ? next() % q - Math.floor(q / 2) : 0;
        pins.push([(((j * slice + phase + jitter) % clock) + clock) % clock, i, j]);
      }
    });
    pins.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
    const out = pins.map(p => p[1]);
    const top = Math.max(...ratings);
    const starts = [];
    out.forEach((i, n) => { if (ratings[i] === top) starts.push(n); });
    const s = starts[next() % starts.length];
    return out.slice(s).concat(out.slice(0, s));
  }

  return {order, lap, U};
})();

if (typeof module !== "undefined") module.exports = ORDER;
