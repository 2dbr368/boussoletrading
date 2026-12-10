"""Generate the French voice-over with Piper, one WAV per scene.

Usage: python3 scripts/make_voice.py <voice.onnx>
Writes public/audio/vo_<scene>.wav and src/voice.json (durations and
sentence start times, in seconds) used by the composition timeline.
"""
import json, subprocess, sys, wave, os, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
model = sys.argv[1]
script = json.load(open(os.path.join(ROOT, 'scripts', 'narration.json')))
out_dir = os.path.join(ROOT, 'public', 'audio')
os.makedirs(out_dir, exist_ok=True)
GAP = 0.25  # seconds of silence between sentences

meta = {}
tmp = tempfile.mkdtemp()
for scene, sentences in script.items():
    frames, starts, params = b'', [], None
    for i, s in enumerate(sentences):
        p = os.path.join(tmp, f'{scene}_{i}.wav')
        subprocess.run([sys.executable, '-m', 'piper', '-m', model, '-f', p,
                        '--length-scale', '0.92', '--sentence-silence', '0'],
                       input=s.encode(), check=True, capture_output=True)
        with wave.open(p) as w:
            params = w.getparams()
            rate, width = w.getframerate(), w.getsampwidth()
            if frames:
                frames += b'\x00' * int(GAP * rate) * width
            starts.append(len(frames) / width / rate)
            frames += w.readframes(w.getnframes())
    dst = os.path.join(out_dir, f'vo_{scene}.wav')
    with wave.open(dst, 'wb') as w:
        w.setparams(params)
        w.writeframes(frames)
    meta[scene] = {'duration': round(len(frames) / width / rate, 3),
                   'starts': [round(x, 3) for x in starts]}
    print(scene, meta[scene])

json.dump(meta, open(os.path.join(ROOT, 'src', 'voice.json'), 'w'), indent=2)
