from pathlib import Path
import subprocess
import tempfile
from flask import Flask, render_template, request, jsonify
import import_ipynb
from matcher import recognize_song

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024

@app.get('/')
def index():
    return render_template('index.html')

@app.post('/recognize')
def recognize():
    audio = request.files.get('audio')
    if audio is None:
        return jsonify(error='No audio received.'), 400
    try:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'recording'
            wav = Path(folder) / 'recording.wav'
            audio.save(source)
            subprocess.run(['ffmpeg', '-nostdin', '-y', '-i', str(source), '-t', '12', '-ac', '1', '-ar', '11025', str(wav)], check=True, capture_output=True, timeout=30)
            result = recognize_song(str(wav))
        if result is None:
            return jsonify(found=False)
        return jsonify(found=True, song=result['song'], offset=float(result['offset']), score=int(result['score']))
    except FileNotFoundError:
        return jsonify(error='FFmpeg or a required file was not found.'), 500
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return jsonify(error='Could not convert the recording.'), 400
    except Exception:
        app.logger.exception('Recognition failed')
        return jsonify(error='Recognition failed. Check the Python terminal.'), 500

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000)
