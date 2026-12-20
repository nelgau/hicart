# Captures

Logic analyzer captures of the cart's boot (Saleae Logic 2), the `.sal`
for Logic and the same data as CSV, compressed with `xz -9` (Python's
`lzma` reads it directly).

| Capture            | Cart's CIC | Console | Result              |
|--------------------|------------|---------|---------------------|
| `cic-ntsc-on-ntsc` | NTSC       | NTSC    | boots               |
| `cic-pal-on-ntsc`  | PAL        | NTSC    | locked out          |

Probes, in order (branch `probes-cic-capture`, f3ed5da; the PAL one with
`GET_REGION()` set to `REGION_PAL` in `firmware/cic/src/main.c`):

    0 /RESET   1 /NMI   2 CIC_CLK   3 CIC_DATA
    4 CIC_OE   5 /READ  6 AD0       7 AD1

Wire levels (/RESET, /NMI, /READ active low), except CIC_OE: our CIC's
output enable, high when the cart drives CIC_DATA.

Time is in seconds from T0, the rising edge of /NMI (the console powering
on), from 1 ms before it to 10 s after. Each started from power off,
through `make run-player`. The CSV has one row per change on any channel.
