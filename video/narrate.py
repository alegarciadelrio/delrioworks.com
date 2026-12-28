"""Voice tools shared by narrate_clients.py and music_clients.py: speak a line, check it, put it on a video.
Setup: a Python 3.10+ venv in ~/.cache/dw-voice/venv with kokoro-onnx, soundfile and faster-whisper, plus
kokoro.onnx and voices.bin (kokoro-onnx release model-files-v1.0) in ~/.cache/dw-voice."""
import json, re, subprocess
from pathlib import Path
import numpy as np
from kokoro_onnx import Kokoro

MODELS, OUT, SR = Path.home() / '.cache/dw-voice', Path(__file__).parent / 'out', 24000
# words the voice needs spelled the way they sound
SAY = {'es': {'AWS': 'a doble ve ese', 'datacenter': 'data sénter', 'Works': 'Uorks'}, 'en': {}}

MODELS_READY = None

def say(text, lang):
    for word, sound in SAY[lang].items(): text = re.sub(rf'\b{word}\b', sound, text)
    return text

def speak(text, voice, lang, speed=1.0):
    global MODELS_READY
    MODELS_READY = MODELS_READY or Kokoro(str(MODELS / 'kokoro.onnx'), str(MODELS / 'voices.bin'))
    a, _ = MODELS_READY.create(text, voice=voice, speed=speed, lang=lang)
    loud = np.flatnonzero(np.abs(a) > 0.01)
    a = a[max(0, loud[0] - 480):loud[-1] + 1920].copy()
    a[-960:] *= np.linspace(1, 0, 960)
    return a

def mux(name, wav):
    """Puts the narration on NAME.mp4 as NAME-voice.mp4, at -16 LUFS (usual for web and social)."""
    norm = 'loudnorm=I=-16:TP=-1.5:LRA=11'
    log = subprocess.run(['ffmpeg', '-hide_banner', '-i', wav, '-af', norm + ':print_format=json', '-f', 'null', '-'], capture_output=True, text=True, check=True).stderr
    m = json.loads(log[log.rindex('{'):])
    norm += f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}"
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'{name}.mp4', '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', norm,
                    '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2', '-movflags', '+faststart', f'{name}-voice.mp4'], check=True)

def check(file, lang):
    from faster_whisper import WhisperModel
    pcm = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', file, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    for s in WhisperModel('small', device='cpu', compute_type='int8').transcribe(np.frombuffer(pcm, dtype=np.float32), language=lang)[0]:
        print(f'   heard {s.start:5.1f}-{s.end:5.1f} {s.text}')
