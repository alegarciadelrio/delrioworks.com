"""Composes background music for the "clients" video and mixes it under the narration.
   ~/.cache/dw-voice/venv/bin/python video/music_clients.py [en|es] [--check]
The piece is original (written below, note by note) and follows clients.<lang>.json: one energetic beat all
the way through, in minor while the business is down, in major from "We're DelrioWorks" to the end.
Reads delrioworks-clients-<lang>-voice.mp4, writes ...-voice-music.mp4.
Setup: narrate.py's venv plus scipy and `tinysoundfont` (installed with --no-deps), and FluidR3_GM.sf2
(MIT licence; Ubuntu package fluid-soundfont-gm) in ~/.cache/dw-voice."""
import json, subprocess, sys
from pathlib import Path
import numpy as np, tinysoundfont
from scipy.signal import butter, fftconvolve, sosfilt

HERE, SR = Path(__file__).parent, 48000
SF2 = Path.home() / '.cache/dw-voice/FluidR3_GM.sf2'
MUSIC_LUFS, DUCK_DB = -21.0, 7.0                           # level in the gaps; how much it drops under speech
# instrument: (General MIDI preset, level in dB, pan -1..1)
BAND = {'piano': (0, -5, -.15), 'strings': (48, -10, .1), 'guitar': (27, -8, -.45), 'muted': (28, -7, .45), 'bass': (38, -4, 0),
        'brass': (61, -11, .15), 'bells': (9, -14, .25), 'kick': (16, -2, 0), 'snare': (16, -6, 0), 'hats': (16, -13, .2), 'crash': (16, -14, -.2)}
DRUMS = ('kick', 'snare', 'hats', 'crash')
CHORDS = {'C': (48, 52, 55), 'G': (43, 47, 50), 'Am': (45, 48, 52), 'F': (41, 45, 48)}
KICK, SNARE, CLAP, HAT, OPEN, CRASH = 36, 38, 39, 42, 46, 49

def compose(S):
    """One steady beat for the whole video, about 118 a minute. Bar lines land on "We're DelrioWorks" and on
    the closing "DelrioWorks"; the bars before that are counted backwards from there."""
    cue, rng = [s['cues'] for s in S], np.random.default_rng(7)
    score = {k: [] for k in BAND}
    def play(who, t, dur, notes, vel, loose=.004):
        if t < -.01: return
        for note in np.atleast_1d(notes):
            score[who].append((max(0, t + rng.normal(0, loose)), dur, int(note), int(np.clip(vel + rng.normal(0, 4), 8, 124))))
    hello, name, last = cue[4][0], cue[7][0], cue[7][2]
    bar = (name - hello) / 8

    def groove(t, chord, e, length=8, bright=False, claps=True, kicks=True):
        """One bar of eighth notes, each lasting e. bright = the happy half of the story."""
        ch = np.array(CHORDS[chord]); root = ch[0] - 12 if ch[0] > 40 else ch[0]
        play('strings', t, length*e, ch + (24 if bright else 12), 70 if bright else 62)
        for i in range(length):
            off = i % 2
            if kicks and not off: play('kick', t + i*e, .2, KICK, 104, .001)
            if claps and i in (2, 6): play('snare', t + i*e, .2, [SNARE, CLAP], 92, .001)
            for h in (0, .5): play('hats', t + (i + h)*e, .08, HAT, (72 if not h else 46) + off*14, .002)
            if off and bright: play('hats', t + i*e, e*.6, OPEN, 66, .002)
            play('bass', t + i*e, e*.8, root + (12 if off else 0), 96 - off*12)
            play('muted', t + i*e, e*.5, [ch[0] + 12, ch[2] + 12], 84 - off*16)
            play('muted', t + (i + .5)*e, e*.35, ch[0] + 12, 54)
            if bright: play('guitar', t + i*e, e*1.6, ch[[0, 2, 1, 2, 0, 2, 1, 2][i]] + 24, 78 - off*8)
            if i in (0, 3, 6): play('piano', t + i*e, e*(2.4 if bright else 1.2), np.r_[ch + 12, ch[0]], 88 if bright else 78)
        if bright:
            for i in (0, 3): 
                if i < length: play('brass', t + i*e, e*.9, ch + 12, 80)

    # the problem: same drive, minor chords; claps join as the troubles pile up, a drum roll leads out
    minor = ['Am', 'F', 'C', 'G']
    before = int(np.ceil(hello / bar))
    play('crash', 0, 2, CRASH, 80)
    for b in range(-before, 0):
        t = hello + b*bar
        groove(t, minor[b % 4], bar/8, claps=t > cue[0][1] - 1.2, kicks=b < -1)
        if b % 4 == 0: play('crash', t, 2, CRASH, 70)
    for i in range(16): play('snare', hello - bar + i*bar/16, .1, SNARE, 44 + i*4.5, .001)
    for i in range(4): play('kick', hello - bar + i*bar/4, .2, KICK, 96, .001)

    # the answer: major, everyone in
    major = ['C', 'G', 'Am', 'F', 'C', 'G', 'F', 'G']
    tune = [[(0, 76), (3, 79), (6, 84)], [(0, 83), (3, 79), (6, 74)], [(0, 76), (3, 81), (6, 84)], [(0, 81), (4, 77), (6, 79)],
            [(0, 79), (3, 84), (6, 88)], [(0, 86), (3, 83), (6, 79)], [(0, 81), (2, 84), (4, 89), (6, 88)], [(0, 86), (4, 83), (6, 86)]]
    for b, chord in enumerate(major):
        t = hello + b*bar; groove(t, chord, bar/8, bright=True)
        if b % 4 == 0: play('crash', t, 2, CRASH, 92)
        for i, n in tune[b]: play('bells', t + i*bar/8, bar/4, n, 84)
    for i in range(8): play('snare', name - bar/2 + i*bar/16, .1, SNARE, 60 + i*6, .001)

    # closing: F on the name, G on the promise, home to C on "Let's talk"
    play('crash', name, 2, CRASH, 92)
    for start, stop, chord in ((name, cue[7][1], 'F'), (cue[7][1], last, 'G')):
        n = max(1, round((stop - start) / (bar/8))); e = (stop - start) / n
        for k in range(0, n, 8): groove(start + k*e, chord, e, min(8, n - k), bright=True)
    e = bar/8                                              # two more beats of drive, then the last hit rings out
    groove(last, 'C', e, 4, bright=True); play('crash', last, 2, CRASH, 90)
    final = last + 4*e
    play('crash', final, 2.5, CRASH, 100); play('kick', final, .3, KICK, 112); play('snare', final, .2, [SNARE, CLAP], 100)
    for who, notes, vel in (('piano', [36, 48, 60, 64, 67, 72], 100), ('strings', [60, 67, 72, 76], 84), ('brass', [60, 64, 67], 84), ('bass', [36], 104), ('guitar', [60, 64, 67, 72], 86), ('bells', [84, 88], 84)):
        play(who, final, 2.4, notes, vel, .003)
    return score

def render(who, events, length):
    synth = tinysoundfont.Synth(gain=-6, samplerate=SR); drums = who in DRUMS
    synth.program_select(0, synth.sfload(str(SF2)), 128 if drums else 0, BAND[who][0], drums)
    todo = sorted([(t, 1, n, v) for t, d, n, v in events] + [(t + d, 0, n, 0) for t, d, n, v in events])
    audio, pos = [], 0
    for t, on, note, vel in todo + [(length, 0, 0, 0)]:
        k = int(min(t, length) * SR) - pos
        if k > 0: audio.append(np.frombuffer(bytes(synth.generate(k)), np.float32).reshape(-1, 2).copy()); pos += k
        synth.noteon(0, note, vel) if on else synth.noteoff(0, note)
    a = np.concatenate(audio)
    active = np.abs(a).max(1) > 1e-4                       # same starting loudness for every instrument, then BAND's level
    a = a.mean(1) / np.sqrt((a[active] ** 2).mean()) * 10 ** ((BAND[who][1] - 20) / 20)
    pan = (BAND[who][2] + 1) * np.pi / 4
    return np.stack([a * np.cos(pan), a * np.sin(pan)], 1) * 1.414

def loudness(a):
    log = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-af', 'ebur128', '-f', 'null', '-'], input=a.astype(np.float32).tobytes(), capture_output=True, check=True).stderr.decode()
    return float(log[log.rindex('I:') + 2:].split()[0])

for lang in [a for a in sys.argv[1:] if not a.startswith('--')] or ['en', 'es']:
    plan = json.loads((HERE / f'clients.{lang}.json').read_text()); name = HERE / 'out' / f'delrioworks-clients-{lang}-voice'
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', f'{name}.mp4', '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    size = int(plan['duration'] * SR); voice = np.zeros((size, 2)); v = np.frombuffer(raw, np.float32).reshape(-1, 2)[:size]; voice[:len(v)] = v
    stems = {who: render(who, ev, plan['duration']) for who, ev in compose(plan['scenes']).items()}
    music = sum(s[:size] for s in stems.values())
    # room: short noise tail, no lows in it; bass and drums stay dry
    wet = sum(s[:size] for w, s in stems.items() if w not in ('bass', *DRUMS)); rng = np.random.default_rng(1); n = int(1.6 * SR)
    tail = rng.normal(size=(n, 2)) * np.exp(-np.arange(n) / SR * 4.2)[:, None]; tail /= np.sqrt((tail ** 2).sum(0))
    room = np.stack([fftconvolve(wet[:, c], tail[:, c])[:size] for c in (0, 1)], 1)
    music = music + .16 * sosfilt(butter(2, 250, 'high', fs=SR, output='sos'), room, axis=0)
    music = sosfilt(butter(2, 45, 'high', fs=SR, output='sos'), music, axis=0)
    music -= .3 * sosfilt(butter(1, (1200, 3800), 'band', fs=SR, output='sos'), music, axis=0)   # space for the voice
    music *= 10 ** ((MUSIC_LUFS - loudness(music)) / 20)
    # dip under speech: quick down, slow back up
    hop = SR // 100; level = np.sqrt(np.add.reduceat(voice[:, 0] ** 2, np.arange(0, size, hop)) / hop); talk = (level > .012).astype(float)
    env = np.zeros(len(talk)); x = 0.0
    for i in range(len(talk)):
        ahead = talk[i:i + 12].max(); x += (ahead - x) * (.12 if ahead > x else .02); env[i] = x
    gain = 10 ** (-DUCK_DB * np.interp(np.arange(size) / hop, np.arange(len(env)), env) / 20)
    fade = np.interp(np.arange(size) / SR, [0, plan['duration'] - 1.6, plan['duration'] - .05], [1, 1, 0])
    music *= (gain * fade)[:, None]
    mix = voice + music
    mix *= 10 ** ((-16 - loudness(mix)) / 20)
    speaking = np.repeat(talk, hop)[:size] > 0
    db = lambda a: 20 * np.log10(np.sqrt((a ** 2).mean()))
    print(f'{lang}: voice over music while speaking {db(voice[speaking]) - db(music[speaking]):.1f} dB, peak {20*np.log10(np.abs(mix).max()):.1f} dBFS')
    for s, sc in enumerate(plan['scenes']):
        a, b = int(sc['cues'][0] * SR), int((plan['scenes'][s + 1]['cues'][0] if s < 7 else plan['duration']) * SR); print(f'   scene {s+1} music {db(music[a:b]):.1f} dB')
    if '--stems' in sys.argv: np.save(f'/tmp/music-{lang}.npy', music.astype(np.float32))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'{name}.mp4', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-af', 'alimiter=limit=0.84:level=false', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', f'{name}-music.mp4'], input=mix.astype(np.float32).tobytes(), check=True)
    if '--check' in sys.argv:
        from narrate import check
        check(f'{name}-music.mp4', lang)
