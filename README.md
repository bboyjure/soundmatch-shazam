# SoundMatch — a Shazam-style song recognizer from scratch

Play a song near your laptop, press a button, and this app tells you what's playing, plus where in the song you are.

It's a from-scratch implementation of the **audio fingerprinting** technique behind Shazam (Avery Wang, *"An Industrial-Strength Audio Search Algorithm"*, 2003). It uses no recognition APIs or ML models, only NumPy, SciPy, SQLite and some signal processing.

## Why

I wanted to understand how Shazam can pick out a song from a few seconds of noisy phone audio in a bar. The idea turns out to be simple, and building it is a good way to learn:

- how sound becomes numbers (sampling, FFT, spectrograms)
- why you can't just compare waveforms, and what you compare instead
- how a hash-plus-voting scheme makes matching fast and robust to noise

The `steps/` folder is that learning path, one notebook per concept. The `app/` folder is the working result.

## How it works

```
audio ──► spectrogram ──► peaks ("constellation map") ──► peak pairs ──► hashes ──► SQLite
                                                                                       │
mic clip ──► same pipeline ──► hashes ──► look up matches ──► vote on (song, time offset) ┘──► best match
```

1. **Load & clean.** Audio is resampled to mono 11,025 Hz and band-pass filtered (150–5000 Hz), where most of the musical information is.
2. **Spectrogram.** A Short-Time Fourier Transform (1024-sample Hamming window, hop 256) shows which frequencies are loud at each moment.
3. **Peaks.** In each time frame, the strongest frequency is kept per frequency band. Peaks that are weak, quiet (< −55 dB) or not a local maximum are discarded. What survives is a sparse "constellation map" that holds up well against noise and EQ.
4. **Fingerprints.** Each peak (the *anchor*) is paired with up to 10 strong peaks in a target zone 0.1–1.0 s after it. Each pair becomes `(f_anchor, f_target, Δt)`.
5. **Hashes.** The frequencies and Δt are quantized and packed into one integer. The hash is stored along with the anchor's time in the song.
6. **Matching.** The recording's hashes are looked up in the database. For every hit, the app computes `offset = song_time − recording_time` and casts a vote for `(song, offset)`. The real song gets many votes at the *same* offset, while random collisions scatter. The top vote wins, and its offset tells you where in the song the clip came from.

## Project structure

```
app/
  app.py                     Flask web app: record in browser → /recognize
  templates/index.html       UI (records mic via MediaRecorder)
  fingerprint_generator.ipynb  spectrogram → peaks → fingerprints → hashes
  database.ipynb             SQLite schema + add_song()
  indexer.ipynb              fingerprints every MP3 in songs/ into the DB
  matcher.ipynb              recognize_song(): lookup + offset voting
  recognize.ipynb            CLI-style wrapper around recognize_song()
  test.ipynb                 debugging / sanity checks
steps/                       learning notebooks, step 1 (recording) → step 8 (database)
songs/                       the indexed library (3 CDs of 80s hits)
```

> The core modules are Jupyter notebooks, imported as Python modules with [`import_ipynb`](https://pypi.org/project/import-ipynb/).

## Try it yourself

### Requirements

- Python 3.11+
- **FFmpeg** on your `PATH` (the web app uses it to convert browser recordings)
- Python packages: `numpy scipy librosa soundfile flask import_ipynb jupyterlab matplotlib`

```bash
python -m venv .venv
source .venv/bin/activate
pip install numpy scipy librosa soundfile flask import_ipynb jupyterlab matplotlib
```

### 1. Build the fingerprint database

The database (`app/music_fingerprints_DB.db`) is git-ignored, so you need to build it first.

1. Put some `.mp3` files in `songs/` (subfolders are fine).
2. Open `app/indexer.ipynb` and set `SONGS_DIRECTORY` to the absolute path of your `songs/` folder. It's currently hard-coded to my machine.
3. Run the indexer **from inside `app/`**, because the database path is relative:

```bash
cd app
jupyter nbconvert --to notebook --execute indexer.ipynb --stdout > /dev/null
```

Or just open it in JupyterLab and run all cells. Each song prints how many fingerprints it produced. Re-running is safe, since existing songs are re-indexed rather than duplicated.

### 2. Recognize a song in the browser

```bash
cd app
python app.py
```

Open <http://127.0.0.1:5000>, allow microphone access, play one of the indexed songs out loud and hit record. About 10 seconds is plenty. You'll get the song name, the estimated position in the song, and the match score (the number of aligned votes).

### 3. Recognize a file directly

From inside `app/`:

```bash
python -c "import import_ipynb; from matcher import recognize_song; print(recognize_song('path/to/clip.mp3'))"
```

It prints the top 10 candidates and returns `{'song': ..., 'offset': ..., 'score': ...}`. Things worth testing:

- a full song from the library, which should match at offset ≈ 0
- a 10 s clip cut from the middle (`ffmpeg -ss 60 -t 10 -i song.mp3 clip.mp3`), which should report offset ≈ 60
- a clip recorded on your phone in a noisy room
- a song that is **not** in the library, whose score should be low and scattered

### Explore the learning notebooks

```bash
jupyter lab steps/
```

Work through them in order. Some steps load a sample file from `../audio/ed.mp3`, so point them at any MP3 you have.

## Limitations

- It's a learning project. Matching runs one SQL query per hash, which is fine for a few dozen songs but would need batching or an in-memory index to scale.
- No minimum-score threshold: it always returns the best guess, even if that guess is weak. Check the score.
- Exact matching on quantized hashes means heavy pitch or tempo changes (remixes, covers, live versions) won't match.
