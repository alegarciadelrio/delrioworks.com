"""Voice-over for clients.html. The narration sets the pace: this writes clients.<lang>.json,
the times the animation follows.
   P=~/.cache/dw-voice/venv/bin/python        (setup: see narrate.py)
   $P video/narrate_clients.py [en|es] [--check]       1. record, write the timing
   node video/render.mjs                                 2. render the pictures
   $P video/narrate_clients.py [en|es] --mux           3. join them"""
import json, sys
import numpy as np, soundfile as sf
from narrate import OUT, SR, check, mux, say, speak
from difflib import SequenceMatcher
from pathlib import Path

VOICE = {'en': ('af_heart', 'en-us'), 'es': ('ef_dora', 'es')}
# (pause before it, text). Each "|" is a cue: the moment the picture changes within the scene.
SCRIPT = {
    'en': [
        (0.5, "It's Monday morning, and nothing works. | No email. | No sales. | No systems."),
        (0.8, "How long until you're back? | And who is fixing it?"),
        (0.8, "Times have changed. | Cyberattacks keep growing. | Older systems stop getting updates. | And there are more and more tools to manage."),
        (1.2, "You don't have to face it alone."),
        (0.9, "We're Del Rio Works. | We look after the technology behind your business."),
        (0.9, "We keep it up to date, | we watch for problems, | and we keep a safe copy of your data outside your office."),
        (0.9, "So your team can focus on your business, | not on the computers."),
        (0.9, "Del Rio Works. | Your technology, in good hands. | Let's talk."),
    ],
    'es': [
        (0.5, "Es lunes por la mañana y nada funciona. | Sin correo. | Sin ventas. | Sin sistemas."),
        (0.8, "¿Cuánto tardará en volver a trabajar? | ¿Y quién lo está resolviendo?"),
        (0.8, "Los tiempos cambiaron. | Los ciberataques no paran de crecer. | Los sistemas viejos dejan de actualizarse. | Y cada vez hay más herramientas que administrar."),
        (1.2, "No tiene que enfrentarlo solo."),
        (0.9, "Somos Del Río Works. | Cuidamos la tecnología que mueve su empresa."),
        (0.9, "La mantenemos al día, | detectamos problemas a tiempo | y guardamos una copia segura de sus datos fuera de su oficina."),
        (0.9, "Para que su equipo se dedique a su negocio, | y no a las computadoras."),
        (0.9, "Del Río Works. | Su tecnología, en buenas manos. | Hablemos."),
    ],
}
ASR = None
HOLD = 3.0                                                 # closing screen after the last word

def cues(a, parts, lang):
    """Finds when each part starts, by recognising the words and matching them to the script."""
    global ASR
    from faster_whisper import WhisperModel
    ASR = ASR or WhisperModel('small', device='cpu', compute_type='int8')
    pcm = np.interp(np.arange(0, len(a), SR / 16000), np.arange(len(a)), a).astype(np.float32)
    heard = [w for s in ASR.transcribe(pcm, language=lang, word_timestamps=True)[0] for w in s.words]
    # match letter by letter, so "cyberattacks" and "cyber attacks" still line up
    letters = lambda text: [c for c in text.lower() if c.isalnum()]
    script, spoken = [], []
    starts = []
    for part in parts: starts.append(len(script)); script += letters(part)
    for w in heard: spoken += [(c, w.start) for c in letters(w.word)]
    times = [0.0]
    blocks = SequenceMatcher(None, script, [c for c, _ in spoken], autojunk=False).get_matching_blocks()
    for part, k in list(zip(parts, starts))[1:]:
        hit = next((b.b + max(0, k - b.a) for b in blocks if b.size and b.a + b.size > k), None)
        if hit is None or hit >= len(spoken): raise SystemExit(f'Could not find in the recording: {part}')
        times.append(float(spoken[hit][1]))
    # two cues almost together means a mistimed word: place it between its neighbours, by length of text
    for i in range(1, len(times)):
        if times[i] - times[i-1] < .4:
            after = times[i+1] if i + 1 < len(times) else len(a) / SR
            share = len(letters(parts[i-1])) / len(letters(parts[i-1] + parts[i]))
            times[i] = times[i-1] + (after - times[i-1]) * share
    return times

for lang in [a for a in sys.argv[1:] if not a.startswith('--')] or list(SCRIPT):
    wav, name = OUT / f'voice-clients-{lang}.wav', OUT / f'delrioworks-clients-{lang}'
    if '--mux' in sys.argv:
        mux(name, wav); continue
    voice, code = VOICE[lang]
    chunks, scenes, t = [], [], 0.0
    for pause, text in SCRIPT[lang]:
        parts = [p.strip() for p in text.split('|')]
        a = speak(say(' '.join(parts), lang), voice, code)
        t += pause; chunks += [np.zeros(int(pause * SR), dtype=np.float32), a]
        scenes.append({'cues': [round(t + c, 2) for c in cues(a, parts, lang)], 'end': round(t + len(a) / SR, 2)})
        t += len(a) / SR
        print(lang, scenes[-1], ' '.join(parts))
    chunks.append(np.zeros(int(HOLD * SR), dtype=np.float32))
    sf.write(wav, np.concatenate(chunks), SR)
    (Path(__file__).parent / f'clients.{lang}.json').write_text(json.dumps({'duration': round(t + HOLD, 2), 'scenes': scenes}, indent=1) + '\n')
    print(lang, 'duration', round(t + HOLD, 2))
    if '--check' in sys.argv: check(wav, lang)
