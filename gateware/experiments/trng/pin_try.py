# Try a placement on a synthesized netlist, quickly: set BEL attributes on
# cells and run nextpnr on it. Run from the build folder (yowasp can only
# see the folder it runs in):
#   python3 pin_try.py ring.json try.json inv0=X20/Y20/SLICEA.K0 !s1_TRELLIS_FF_Q=X20/Y20/SLICEB.FF0
# (a bare name is ring.<name>; ! takes the name as it is.)
import json, sys, subprocess, os
src, out, places = sys.argv[1], sys.argv[2], sys.argv[3:]
d = json.load(open(src))
mod = d['modules']['ring']
names = [n for n in mod['cells'] if n.startswith('ring.inv')]
names.sort()
for spec in places:
    n, bel = spec.split('=')
    key = n[1:] if n.startswith('!') else 'ring.'+n
    mod['cells'][key]['attributes']['BEL'] = bel
json.dump(d, open(out, 'w'))
r = subprocess.run(['/home/claude/hicart/gateware/.venv/bin/yowasp-nextpnr-ecp5', '--quiet', '--12k', '--package', 'CABGA256',
    '--speed', '6', '--json', out, '--lpf', 'ring.lpf', '--ignore-loops', '--write', 'try-routed.json'],
    capture_output=True, text=True)
if r.returncode:
    print("  CRASH", places)
else:
    rd = json.load(open('try-routed.json'))
    m = next(mm for mm in rd['modules'].values() if 'ring.inv0' in mm.get('cells', {}))
    print("  ok:", [(n, m['cells'][n]['attributes'].get('NEXTPNR_BEL')) for n in names])
