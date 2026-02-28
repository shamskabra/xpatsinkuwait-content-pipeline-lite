import sys
import os
import json
import subprocess
import threading
import time
import logging
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from pathlib import Path

# Add scripts directory to path to import local modules if needed
ROOT_DIR = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(ROOT_DIR / "scripts"))

app = Flask(__name__, static_folder=str(ROOT_DIR))
CORS(app)

# Global state
PIPELINE_PROCESS = None
PIPELINE_LOGS = []
PIPELINE_STATUS = "idle" # idle, running
PIPELINE_MODE = ""
PIPELINE_PROGRESS = 0
PIPELINE_PROGRESS_LABEL = ""

CONFIG_PATH = ROOT_DIR / "references" / "config.json"

def run_pipeline_thread(mode, dry_run, stage="full", candidates=None):
    global PIPELINE_PROCESS, PIPELINE_STATUS, PIPELINE_LOGS, PIPELINE_PROGRESS, PIPELINE_PROGRESS_LABEL
    
    PIPELINE_STATUS = "running"
    PIPELINE_PROGRESS = 0
    PIPELINE_PROGRESS_LABEL = "Starting..."
    PIPELINE_LOGS = []
    
    cmd = [sys.executable, str(ROOT_DIR / "scripts" / "run_pipeline.py"), "--mode", mode, "--stage", stage]
    if dry_run:
        cmd.append("--dry-run")
        
    if stage == "process" and candidates:
        input_file = ROOT_DIR / "logs" / "selected_candidates.json"
        try:
            with open(input_file, "w", encoding="utf-8") as f:
                json.dump(candidates, f)
            cmd.extend(["--input", str(input_file)])
        except Exception as e:
            PIPELINE_LOGS.append({"timestamp": time.strftime("%H:%M:%S"), "level": "ERROR", "message": f"Failed to save selection: {e}"})
            PIPELINE_STATUS = "idle"
            return

    try:
        # Force UTF-8 output from the subprocess
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"

        # bufsize=0 for unbuffered output doesn't work with text mode, so we use line buffering
        PIPELINE_PROCESS = subprocess.Popen(
            cmd, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.STDOUT, 
            text=True, 
            encoding='utf-8',
            bufsize=1,
            env=env,
            cwd=str(ROOT_DIR) # Execute from root
        )
        
        for line in iter(PIPELINE_PROCESS.stdout.readline, ''):
            line = line.strip()
            if line:
                PIPELINE_LOGS.append({"timestamp": time.strftime("%H:%M:%S"), "level": "INFO", "message": line})
                # Simple heuristic for progress based on log messages
                if "STEP 1" in line: PIPELINE_PROGRESS = 10; PIPELINE_PROGRESS_LABEL = "Scraping Kuwait news..."
                elif "STEP 2" in line: PIPELINE_PROGRESS = 30; PIPELINE_PROGRESS_LABEL = "Scraping GCC news..."
                elif "STEP 3" in line: PIPELINE_PROGRESS = 45; PIPELINE_PROGRESS_LABEL = "Scoring & Selecting..."
                elif "STEP 4" in line: PIPELINE_PROGRESS = 60; PIPELINE_PROGRESS_LABEL = "Rewriting articles..."
                elif "STEP 5" in line: PIPELINE_PROGRESS = 75; PIPELINE_PROGRESS_LABEL = "Posting to WordPress..."
                elif "STEP 6" in line: PIPELINE_PROGRESS = 80; PIPELINE_PROGRESS_LABEL = "Scraping Ads..."
                elif "STEP 7" in line: PIPELINE_PROGRESS = 85; PIPELINE_PROGRESS_LABEL = "Fetching Ad Details..."
                elif "STEP 8" in line: PIPELINE_PROGRESS = 90; PIPELINE_PROGRESS_LABEL = "Rewriting Ads..."
                elif "STEP 9" in line: PIPELINE_PROGRESS = 95; PIPELINE_PROGRESS_LABEL = "Posting Ads..."
                
        PIPELINE_PROCESS.wait()
        return_code = PIPELINE_PROCESS.returncode
        
        if return_code == 0:
            PIPELINE_LOGS.append({"timestamp": time.strftime("%H:%M:%S"), "level": "SUCCESS", "message": "Pipeline completed successfully."})
            PIPELINE_PROGRESS = 100
            PIPELINE_PROGRESS_LABEL = "Completed"
        else:
            PIPELINE_LOGS.append({"timestamp": time.strftime("%H:%M:%S"), "level": "ERROR", "message": f"Pipeline failed with exit code {return_code}"})
            PIPELINE_PROGRESS_LABEL = "Failed"

    except Exception as e:
        PIPELINE_LOGS.append({"timestamp": time.strftime("%H:%M:%S"), "level": "ERROR", "message": str(e)})
        PIPELINE_PROGRESS_LABEL = "Error"
    finally:
        PIPELINE_STATUS = "idle"
        PIPELINE_PROCESS = None

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'pipeline.html')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory(app.static_folder, path)

@app.route('/api/config', methods=['GET'])
def get_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                return jsonify(json.load(f))
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    return jsonify({})

@app.route('/api/config', methods=['POST'])
def save_config():
    try:
        data = request.json
        # Ensure directory exists
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        return jsonify({"status": "saved"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/run', methods=['POST'])
def run_pipeline():
    global PIPELINE_STATUS
    if PIPELINE_STATUS == "running":
        return jsonify({"error": "Pipeline is already running"}), 400
        
    data = request.json
    mode = data.get('mode', 'full')
    dry_run = data.get('dry_run', False)
    stage = data.get('stage', 'full')
    candidates = data.get('candidates', None)
    
    thread = threading.Thread(target=run_pipeline_thread, args=(mode, dry_run, stage, candidates))
    thread.daemon = True
    thread.start()
    
    return jsonify({"status": "started"})

@app.route('/api/stop', methods=['POST'])
def stop_pipeline():
    global PIPELINE_PROCESS
    if PIPELINE_PROCESS:
        PIPELINE_PROCESS.terminate()
        return jsonify({"status": "stopping"})
    return jsonify({"status": "not running"})

@app.route('/api/status', methods=['GET'])
def get_status():
    return jsonify({
        "status": PIPELINE_STATUS,
        "progress": PIPELINE_PROGRESS,
        "progress_label": PIPELINE_PROGRESS_LABEL,
        "logs": PIPELINE_LOGS
    })

@app.route('/api/results', methods=['GET'])
def get_results():
    results_path = ROOT_DIR / "logs" / "latest_results.json"
    if results_path.exists():
        try:
            with open(results_path, 'r', encoding='utf-8') as f:
                return jsonify(json.load(f))
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    return jsonify({})

if __name__ == '__main__':
    print("Starting server on http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)
