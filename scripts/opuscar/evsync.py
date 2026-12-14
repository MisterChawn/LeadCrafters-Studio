import sys, json, numpy as np, librosa
from pathlib import Path
master, events, sfxdir, keys = sys.argv[1], sys.argv[2], Path(sys.argv[3]), json.loads(sys.argv[4])
y, sr = librosa.load(master, sr=48000, mono=True)
on = librosa.onset.onset_detect(y=y, sr=sr, units='time', hop_length=128, backtrack=False)
def lead(name):   # attack offset of the sound itself
    s, _ = librosa.load(str(sfxdir / f'{name}.wav'), sr=48000); o = librosa.onset.onset_detect(y=s, sr=48000, units='time', hop_length=128)
    return float(o[0]) if len(o) else 0.0
ev = json.load(open(events))['ev']; rows = []; ok = True
for e in ev:
    if e['type'] not in keys: continue
    want = e['t'] + keys[e['type']][1] + lead(keys[e['type']][0])
    d = float(np.min(np.abs(on - want))) if len(on) else 9
    f = d * 30; ok &= f <= 2; rows.append((round(e['t'], 2), e['type'], round(f, 2), 'OK' if f <= 2 else 'BAD'))
for r in rows: print(*r)
print('ALL WITHIN 2 FRAMES' if ok else 'SOME EVENTS OFF'); sys.exit(0 if ok else 1)
