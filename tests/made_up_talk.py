"""Made-up conversations with known answers: who speaks when, how far each recorder is off."""
import numpy as np
SR = 48000

def voice(n, seed, pitch):
    """noise shaped like speech: pitch pulses, syllables, short gaps between words"""
    r = np.random.default_rng(seed); t = np.arange(n) / SR; p = np.cumsum(pitch * (1 + .15 * np.interp(t, np.arange(0, n / SR + 1, .3), r.uniform(-1, 1, len(np.arange(0, n / SR + 1, .3)))))) / SR
    x = sum(np.sin(2 * np.pi * k * p + k) / k for k in range(1, 12)) + .4 * r.standard_normal(n)
    k = np.arange(0, n / SR + 1, .11); env = np.interp(t, k, np.where(r.random(len(k)) < .15, .05, r.uniform(.4, 1, len(k)))); return (x * env * .12).astype(np.float32)

def conversation(turns, seconds, persons=2, seed=1):
    """turns: [(start, end, person)] -> clean voice of each person"""
    out = np.zeros((persons, round(seconds * SR)), np.float32)
    for i, (a, b, p) in enumerate(turns):
        x = voice(round((b - a) * SR), seed * 100 + i, 110 + 90 * p); s = round(a * SR); out[p, s:s + len(x)] += x[:out.shape[1] - s]
    return out

def record(voices, gains, offset=0., drift=0., seconds=None, noise=.002, seed=0, echo=0):
    """what a microphone hears that was switched on `offset` seconds after the start and whose clock runs `drift` fast"""
    x = sum(g * v for g, v in zip(gains, voices)); n = round((seconds or x.size / SR - offset) * SR)
    t = offset * SR + np.arange(n) / (1 + drift); y = np.interp(t, np.arange(x.size), x, 0, 0)
    if echo: y[echo:] += .4 * y[:-echo].copy()
    return (y + noise * np.random.default_rng(seed).standard_normal(n)).astype(np.float32)
