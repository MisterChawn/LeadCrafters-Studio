"""Score for "Booked While You Work": 26 s, 120 BPM, D major, 13 bars of 2 s from 0.0. Synthesised (the library's sample packs are a
network download this build environment can't reach): marimba, glockenspiel, a soft plucked bass, a sine-pad, kick and shaker.
Shape (TREATMENT.md): motif alone (bars 1–2) → bed enters with Send (bar 3) → thins after the consent → near silence 14.0–15.75 →
the reverse pop resolves on bar 9's downbeat (16.0, the booking click) → theme → curtain call → near silence 21.5–22.0 → final chord on the title (22.0).
Usage: LIB=<lemo-opuscar> python -I audio/compose.py   (writes music/score.wav and music/harmony.json)"""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(os.environ['LIB'], 'core/audio'))
import numpy as np, soundfile as sf
from scipy.signal import fftconvolve
from sfx import SR, t_, env_exp, lp, hp, bp, noise, norm, add

DUR = 26.0; BAR = 2.0; BEAT = .5
CH = ['D', 'G', 'D', 'A', 'Bm', 'G', 'Em', 'A', 'D', 'G', 'Bm', 'D', 'D']
TONES = {'D': [50, 54, 57], 'G': [55, 59, 62], 'A': [57, 61, 64], 'Bm': [59, 62, 66], 'Em': [52, 55, 59]}   # MIDI
ROOTS = {'D': 38, 'G': 43, 'A': 45, 'Bm': 47, 'Em': 40}
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
N = int(DUR * SR); mus = np.zeros((N, 2))

def marimba(f, d=.7, v=1.0):
    tt = t_(d); x = np.sin(2 * np.pi * f * tt) * env_exp(d, .3) + .3 * np.sin(2 * np.pi * f * 3.93 * tt) * env_exp(d, .045) + .08 * np.sin(2 * np.pi * f * 9.2 * tt) * env_exp(d, .01)
    return norm(x * (1 - np.exp(-tt / .0015))) * v
def glock(f, d=1.2, v=1.0):
    tt = t_(d); return norm(sum(a * np.sin(2 * np.pi * f * r * tt) * env_exp(d, tau) for r, a, tau in [(1, 1, .6), (2.76, .35, .25), (5.4, .15, .08)])) * v
def bass(f, d=.45, v=1.0):
    tt = t_(d); x = np.sin(2 * np.pi * f * tt) + .35 * np.sin(4 * np.pi * f * tt) * env_exp(d, .08) + .12 * np.sin(6 * np.pi * f * tt) * env_exp(d, .04)
    return norm(lp(x * env_exp(d, .22) * (1 - np.exp(-tt / .004)), 900)) * v
def pad(fs, d, v=1.0, att=.5, rel=.6):
    tt = t_(d); x = sum(np.sin(2 * np.pi * f * (1 + .002 * np.sin(2 * np.pi * 4.8 * tt + k)) * tt) + .2 * np.sin(4 * np.pi * f * tt) for k, f in enumerate(fs))
    e = np.minimum(1, tt / att) * np.minimum(1, (d - tt) / rel); return norm(lp(x, 2200) * e) * v
def kick(v):
    d = .22; tt = t_(d); f = 60 + 70 * np.exp(-tt / .03); return (np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(d, .07) * v)
def shaker(v):
    d = .08; return norm(hp(noise(d), 5500) * env_exp(d, .018) * np.minimum(1, t_(d) / .006)) * v

MOTIF = [(0, 6, 1), (1, 9, .5), (1.5, 11, .5), (2, 14, 1.5), (3.5, 13, .5)]   # semitones above D5 (74): F#5 A5 B5 D6 C#6
def bed(b): return 2 <= b <= 6 or 8 <= b <= 10
for b, ch in enumerate(CH):
    t0 = b * BAR; tones = TONES[ch]
    # pad under everything except the held breath (bar 7 after 14.0) and the gap before the title
    if b != 7: add(mus, pad([hz(m + 12) for m in tones], BAR + .3, .06 if b < 11 else .1), t0, 1, 0)
    else: add(mus, pad([hz(m + 12) for m in tones], 1.2, .035, rel=.9), t0, 1, 0)   # fades out by 14.0
    if b in (0, 1, 8, 9):   # the theme: alone at the top, in full after the booking
        for bt, s, d in MOTIF: add(mus, marimba(hz(74 + s - (2 if b in (1, 9) and s > 12 else 0)), max(.25, d * BEAT + .2), .3), t0 + bt * BEAT, 1, .1)
    elif bed(b):
        up = sorted(m + 24 for m in tones); add(mus, marimba(hz(up[2]), .5, .17), t0, 1, .15); add(mus, marimba(hz(up[1]), .5, .14), t0 + 2 * BEAT, 1, .15)
        if b in (4, 5, 6): add(mus, marimba(hz(up[0]), .4, .1), t0 + 3.5 * BEAT, 1, -.15)
    if bed(b) and b != 6 or b == 6:
        if b <= 10: add(mus, bass(hz(ROOTS[ch]), .45, .5), t0, 1, 0); add(mus, bass(hz(ROOTS[ch]), .4, .36), t0 + 2 * BEAT, 1, 0)
    for k in range(8):   # shaker on 8ths in the bed, quarters in the intro
        t = t0 + k * BEAT / 2
        if bed(b) and not (b == 10 and t >= 21.5): add(mus, shaker(.05 if k % 2 else .075), t, 1, .35)
        elif b in (0, 1) and k % 2 == 0: add(mus, shaker(.04), t, 1, .35)
    if bed(b):
        for k in (0, 2):
            t = t0 + k * BEAT
            if not (b == 10 and t >= 21.5): add(mus, kick(.32 if k == 0 else .24), t, 1, 0)
# accents
add(mus, kick(.45), 4.0, 1, 0)                                     # Send
for k, m in enumerate([86, 90, 93]): add(mus, glock(hz(m), 1.0, .1), 16.0 + k * .125, 1, -.2 + .2 * k)   # the booking (bar 9 downbeat), rolled up
add(mus, kick(.5), 16.0, 1, 0)
add(mus, glock(hz(93), 1.0, .1), 19.0, 1, .25)                     # the banner
# the end: the title lands on 22.0 into a held D chord to 25.5
for m in [50, 57, 62, 66, 69]: add(mus, pad([hz(m)], 3.6, .08, att=.05, rel=1.4), 22.0, 1, 0)
for m in [74, 78, 81, 86]: add(mus, marimba(hz(m), 1.6, .22), 22.0, 1, 0)
add(mus, bass(hz(38), 1.6, .45), 22.0, 1, 0); add(mus, kick(.55), 22.0, 1, 0)
for k, m in enumerate([81, 86, 90, 93, 98]): add(mus, glock(hz(m), .9, .07), 20.75 + k * .25, 1, -.4 + .2 * k)   # the stops hop
# a small room
ir = noise(.9) * env_exp(.9, .18); ir = lp(ir, 5000); ir /= np.sqrt((ir ** 2).sum())
wet = np.stack([fftconvolve(mus[:, c], ir)[:N] for c in range(2)], 1)
mus = mus + .18 * wet
fade = int(.5 * SR); mus[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 2
mus *= .5 / max(1e-9, np.abs(mus).max())
os.makedirs(os.path.join(ROOT, 'music'), exist_ok=True)
sf.write(os.path.join(ROOT, 'music/score.wav'), mus, SR, subtype='PCM_24')
json.dump([{'bar': b, 't0': b * BAR, 'chord': ch, 'notes': TONES[ch], 'root': ROOTS[ch]} for b, ch in enumerate(CH)], open(os.path.join(ROOT, 'music/harmony.json'), 'w'))
print('score', mus.shape, 'peak', round(float(np.abs(mus).max()), 3))
