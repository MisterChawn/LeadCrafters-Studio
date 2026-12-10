"""Score + foley + the Earshot booking click → one stereo mix, 48 kHz, exactly 26.000 s, about −16 LUFS (core/render/mux.sh lifts it to −14).
The click is placed on its exact sample (16.000 s = frame 480) and also written alone to out/click_stem.wav for the Librosa check.
Usage: mix.py <score.wav> <sfx.wav> <click.wav> <out.wav>"""
import sys, os, re, subprocess, tempfile
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.join(os.environ['LIB'], 'core/audio'))
from sfx import SR, limit
CLICK_T = 16.0; DUR = 26.0; N = int(DUR * SR)
def read(p):
    x, sr = sf.read(p, always_2d=True); assert sr == SR, (p, sr)
    x = x if x.shape[1] == 2 else np.repeat(x, 2, 1); return np.vstack([x, np.zeros((max(0, N - len(x)), 2))])[:N]
m, f = read(sys.argv[1]), read(sys.argv[2])
c, sr = sf.read(sys.argv[3]); c = c if c.ndim == 1 else c.mean(1); assert sr == SR
clk = np.zeros((N, 2)); s = int(round(CLICK_T * SR)); clk[s:s + len(c)] = (c * 10 ** (-4 / 20))[:, None]
f *= 10 ** (-3 / 20)
for ch in range(2): f[:, ch] = limit(f[:, ch], .4)
mix = m * 1.6 + f + clk
for ch in range(2): mix[:, ch] = limit(mix[:, ch], .85)
def lufs(x):
    with tempfile.NamedTemporaryFile(suffix='.wav') as tf:
        sf.write(tf.name, np.clip(x, -1, 1), SR, subtype='PCM_16')
        err = subprocess.run(['ffmpeg', '-nostats', '-i', tf.name, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', err)[-1])
for _ in range(2):
    g = 10 ** ((-16.0 - lufs(mix)) / 20); mix *= g; clk *= g
    for ch in range(2): mix[:, ch] = limit(mix[:, ch], .7, .004)
fade = int(.08 * SR); mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
sf.write(sys.argv[4], mix, SR, subtype='PCM_16')
sf.write(os.path.join(os.path.dirname(sys.argv[4]), 'click_stem.wav'), clk, SR, subtype='PCM_16')
print('mix', round(lufs(mix), 2), 'LUFS, peak', round(float(np.abs(mix).max()), 3), '; click at sample', s)
