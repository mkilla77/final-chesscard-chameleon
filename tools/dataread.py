"""Record which card-ROM bytes the ORIGINAL engine reads as data (not as instruction bytes) while playing,
and report patched bytes of a relocated ROM that are among them (false patches).
usage: dataread.py <brom 3.6|1.5> <patches.json> <think> "game1" ["game2" ...]
"""
import sys, json, collections, pickle
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from m65 import table
from robot import Robot, CRT_DIR

ver, pj, think = sys.argv[1], sys.argv[2], float(sys.argv[3])
games = [[m.split('-') for m in g.split(',')] for g in sys.argv[4:]]
tab = table(True)
patched = {int(k[1:], 16): v for k, v in json.load(open(pj))['patches'].items()}
data_reads = collections.Counter()
fetch_pcs = set()
for g in games:
    r = Robot(open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read())
    s = r.s
    cur = {'pc': 0, 'len': 1}
    orig_read = s.card_read

    def rd(a):
        v = orig_read(a)
        if a & 0x8000 and not (cur['pc'] <= a < cur['pc'] + cur['len']):
            data_reads[a] += 1
        return v
    s.card.read = rd

    def hook(cpu, pc, op):
        ent = tab.get(op)
        cur['pc'] = pc
        cur['len'] = 1 + ({'imp': 0, 'acc': 0}.get(ent[1], 2 if ent[1] in ('abs', 'abx', 'aby', 'ind', 'iax') else 1) if ent else 0)
        fetch_pcs.add(pc)
    s.card.trace_hook = hook
    r.boot()
    r.play(g, think)
bad = sorted(a for a in patched if a in data_reads)
print('ROM bytes read as data: %d; patched bytes among them: %d' % (len(data_reads), len(bad)))
for a in bad:
    print('  $%04X read %d times as data; patch %s' % (a, data_reads[a], patched[a]))
pickle.dump({'data_reads': dict(data_reads), 'fetch_pcs': fetch_pcs}, open(pj + '.dataread.pkl', 'wb'))
