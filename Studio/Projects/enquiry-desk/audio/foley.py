"""Foley for "Booked While You Work": every on-screen action gets a sound, pitched ones take their notes from music/harmony.json;
camera whips get whooshes sized by the measured camera speed. The booking click is NOT made here: it is Earshot's click, placed on its exact
sample by mix.py, so it can be measured on its own. Usage: foley.py <events.json> <camspeed.json> <harmony.json> <out.wav>"""
import sys, os, json
import numpy as np
sys.path.insert(0, os.path.join(os.environ['LIB'], 'core/audio'))
from sfx import SR, t_, env_exp, bp, lp, hp, noise, norm, whoosh, thump, click, step, add

ev = json.load(open(sys.argv[1]))['ev']; cam = json.load(open(sys.argv[2])); HAR = json.load(open(sys.argv[3]))
DUR = 26.0; N = int(DUR * SR); out = np.zeros((N, 2))
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
def note(t, deg, octv=1):
    b = max(0, min(len(HAR) - 1, int(t // 2))); ns = sorted(n % 12 + 60 for n in HAR[b]['notes']); return ns[deg % len(ns)] + 12 * (octv + deg // len(ns))
def marimba(f, d=.5, v=1.0):
    tt = t_(d); return norm(np.sin(2 * np.pi * f * tt) * env_exp(d, .25) + .3 * np.sin(2 * np.pi * f * 3.93 * tt) * env_exp(d, .04)) * v
def bell(f, d=1.2, v=1.0):
    tt = t_(d); return norm(sum(a * np.sin(2 * np.pi * f * r * tt) * env_exp(d, tau) for r, a, tau in [(1, 1, .5), (2.01, .45, .3), (3.0, .25, .18), (4.2, .15, .1)])) * v
def blip(f, d=.1, v=1.0):
    tt = t_(d); return norm(np.sin(2 * np.pi * f * tt) * env_exp(d, .025) * (1 - np.exp(-tt / .002))) * v
def poppy(f0=500, f1=1400, d=.14, v=1.0):
    tt = t_(d); f = f0 + (f1 - f0) * tt / d; return norm(np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(d, .045)) * v
def swish(d=.3, v=1.0): return norm(bp(noise(d), 2000, 8000) * np.sin(np.pi * t_(d) / d) ** 2) * v
def key(v=1.0):
    d = .04; tt = t_(d); return norm(hp(noise(d), 2500) * env_exp(d, .004) + np.sin(2 * np.pi * 3100 * tt) * env_exp(d, .003) * .4) * v
def fall(d=.25, v=1.0):
    tt = t_(d); f = 1600 * (1 - .65 * tt / d); return norm(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / d) ** 2) * v
def buzz(d=.5, v=1.0):   # a phone on a desk: 175 Hz motor, two pulses
    tt = t_(d); m = ((tt % .25) < .16).astype(float); return norm(lp(np.sign(np.sin(2 * np.pi * 175 * tt)), 700) * m * env_exp(d, .5)) * v
def stampS(v=1.0):
    d = .35; tt = t_(d); return norm(lp(noise(d), 800) * env_exp(d, .025) + np.sin(2 * np.pi * 95 * tt) * env_exp(d, .06)) * v
R = np.random.default_rng(5); q16 = lambda t: round(t * 8) / 8
for e in sorted(ev, key=lambda e: e['t']):
    t, ty, k = e['t'], e['type'], e.get('k', 0); pan = float(R.uniform(-.25, .25))
    if ty == 'buzz': add(out, buzz(.5, .1), t, 1, -.2)
    elif ty == 'key': add(out, key(.05 + .02 * R.random()), t, 1, -.25)
    elif ty == 'type': add(out, key(.045), t, 1, -.15)
    elif ty == 'press': add(out, click(1.0, .2), t, 1, -.2); add(out, thump(.18, 110), t, 1)
    elif ty == 'pop': add(out, marimba(hz(note(q16(t), k % 3, 0)), .45, .22), q16(t), 1, pan); add(out, poppy(400, 1300, .12, .1), t, 1, pan)
    elif ty == 'rpop': add(out, poppy(1300, 420, .22, .1), t, 1, .15)   # the pop run backwards: a falling sweep into the click
    elif ty == 'hop': add(out, swish(.12, .045), t, 1, pan); add(out, blip(hz(note(q16(t), k % 3, 1)), .08, .05), q16(t), 1, pan)
    elif ty == 'land': add(out, thump(.28 * e.get('v', 1), 105), t, 1); add(out, step(.09 * e.get('v', 1)), t, 1, pan)
    elif ty == 'badge': add(out, poppy(500, 1300, .1, .07), t, 1, .2); add(out, blip(hz(note(t, k % 3, 2)), .1, .05), q16(t), 1, .2)
    elif ty == 'card': add(out, blip(hz(note(t, 0, 2)), .12, .05), t, 1, .2)
    elif ty == 'stamp': add(out, stampS(.22), t, 1, .2)
    elif ty == 'fly': add(out, swish(.5, .06), t, 1, -.2)
    elif ty == 'tap': add(out, click(1.1, .14), t, 1, .2)
    elif ty == 'bubble': add(out, poppy(600, 1100, .1, .06), t, 1, -.2)
    elif ty == 'thump': add(out, thump(.4, 70), t, 1)          # the felt thump under the booking click
    elif ty == 'ding': add(out, bell(hz(note(t, 2, 2)), 1.2, .16), t, 1, .2); add(out, bell(hz(note(t, 0, 2)), 1.2, .11), t + .1, 1, .2)
    elif ty == 'drop': add(out, fall(.25, .06), t, 1)
    elif ty == 'titleLand': add(out, thump(.5, 72), t, 1); add(out, step(.15), t, 1)
sp = np.array([c[1] + .25 * c[2] for c in cam]); ts = np.array([c[0] for c in cam]); i = 0
while i < len(sp):
    if sp[i] > .9:
        j = i
        while j < len(sp) and sp[j] > .5: j += 1
        a = max(0, i - 4); pk = sp[i:j].max(); d = max(.25, (j - a) / 30 + .1)
        if not (15.7 < ts[a] + d and ts[a] < 16.1): add(out, whoosh(d, min(.5, .14 + pk * .1)), ts[a], 1, float(R.uniform(-.4, .4)))   # keep the booking click clean
        i = j + 3
    else: i += 1
peak = np.abs(out).max(); out *= min(1, .9 / max(peak, 1e-9))
import soundfile as sf; sf.write(sys.argv[4], out, SR, subtype='PCM_24'); print('sfx peak', round(peak, 3), '->', sys.argv[4])
