# Vidéo « Point marché » — Remotion

Format vertical 1080×1920, 30 i/s, ≈ 89 s, avec voix off, musique et bruitages.

```bash
npm install
npm run studio   # aperçu et édition
npm run render   # exporte out/fed-dollar-10-dec.mp4
```

## Changer le texte ou la voix

1. Modifier `scripts/narration.json` (écrire les nombres en toutes lettres).
2. Régénérer la voix (Piper, voix française téléchargée depuis huggingface.co/rhasspy/piper-voices) :
   `pip install piper-tts && python3 scripts/make_voice.py fr_FR-siwis-medium.onnx`
   Cela écrit `public/audio/vo_*.wav` et `src/voice.json` ; la durée des scènes et les animations se recalent automatiquement.
3. Si la durée totale change, régénérer la musique :
   `python3 scripts/make_music.py <secondes> && ffmpeg -y -i public/audio/music.wav -b:a 160k public/audio/music.mp3 && rm public/audio/music.wav`

Musique et bruitages sont synthétisés par le script : pas de droits à gérer.
