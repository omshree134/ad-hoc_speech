from flask import Flask, render_template, jsonify, request
import os
import threading
import numpy as np
import sounddevice as sd
import soundfile as sf

# Import our prototype modules
from data_generation import generate_test_data
from synchronization import align_signals
from beamformer import delay_and_sum

app = Flask(__name__)

# Ensure the audio directory exists
AUDIO_DIR = os.path.join(app.static_folder, 'audio')
if not os.path.exists(AUDIO_DIR):
    os.makedirs(AUDIO_DIR)

# ---- Live Recording State ----
recording_threads = []
recording_data = {}
is_recording = False
selected_devices = []

SAMPLE_RATE = 16000

def _record_worker(device_id, device_name, channels):
    """Thread worker: records audio from a single device until is_recording becomes False."""
    global is_recording
    chunks = []
    
    def callback(indata, frames, time_info, status):
        if status:
            print(f"  [{device_name}] status: {status}")
        chunks.append(indata.copy())
    
    try:
        with sd.InputStream(device=device_id, samplerate=SAMPLE_RATE,
                            channels=channels, dtype='float32',
                            callback=callback, blocksize=1024):
            while is_recording:
                sd.sleep(50)
    except Exception as e:
        print(f"  [{device_name}] recording error: {e}")
        recording_data[device_name] = {'error': str(e)}
        return
    
    if chunks:
        full_audio = np.concatenate(chunks, axis=0)
        # Convert to mono if multichannel
        if full_audio.ndim > 1:
            full_audio = full_audio[:, 0]
        recording_data[device_name] = {'audio': full_audio, 'sr': SAMPLE_RATE}
        print(f"  [{device_name}] captured {len(full_audio)} samples, max={np.max(np.abs(full_audio)):.6f}")
    else:
        recording_data[device_name] = {'error': 'No audio chunks captured'}

# ---- Routes ----

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/devices', methods=['GET'])
def list_devices():
    """List all available input audio devices."""
    devices = sd.query_devices()
    input_devices = []
    for i, dev in enumerate(devices):
        if dev['max_input_channels'] > 0:
            # Use MME host API (index 0) — most reliable for simultaneous multi-device on Windows
            # Skip generic "Microsoft Sound Mapper" which is just a redirect
            if dev['hostapi'] == 0 and 'Sound Mapper' not in dev['name']:
                input_devices.append({
                    'id': i,
                    'name': dev['name'],
                    'channels': dev['max_input_channels']
                })
    return jsonify({'devices': input_devices})

@app.route('/api/start_recording', methods=['POST'])
def start_recording():
    """Start recording from selected devices."""
    global is_recording, recording_threads, recording_data, selected_devices
    
    if is_recording:
        return jsonify({'success': False, 'error': 'Already recording'}), 400
    
    data = request.get_json()
    selected_devices = data.get('devices', [])
    
    if len(selected_devices) < 2:
        return jsonify({'success': False, 'error': 'Select at least 2 devices'}), 400
    
    recording_data = {}
    recording_threads = []
    is_recording = True
    
    print("=== RECORDING STARTED ===")
    for dev in selected_devices:
        dev_id = dev['id']
        dev_name = dev['name']
        channels = min(dev.get('channels', 1), 1)  # record mono from each
        
        print(f"  Starting thread for device {dev_id}: {dev_name}")
        t = threading.Thread(target=_record_worker, args=(dev_id, dev_name, channels))
        t.start()
        recording_threads.append(t)
    
    return jsonify({'success': True, 'message': f'Recording from {len(selected_devices)} devices'})

@app.route('/api/stop_recording', methods=['POST'])
def stop_recording():
    """Stop recording, process audio, return results."""
    global is_recording, recording_threads
    
    if not is_recording:
        return jsonify({'success': False, 'error': 'Not currently recording'}), 400
    
    is_recording = False
    print("=== STOPPING RECORDING ===")
    
    # Wait for all threads to finish
    for t in recording_threads:
        t.join(timeout=5)
    
    print("=== PROCESSING ===")
    
    # Collect signals
    signals = []
    device_names = []
    
    for i, dev in enumerate(selected_devices):
        dev_name = dev['name']
        if dev_name in recording_data:
            info = recording_data[dev_name]
            if 'error' in info:
                print(f"  Skipping {dev_name}: {info['error']}")
                continue
            audio = info['audio']
            if np.max(np.abs(audio)) < 1e-6:
                print(f"  WARNING: {dev_name} recorded silence (max amp < 1e-6)")
            
            # Save individual mic file
            filepath = os.path.join(AUDIO_DIR, f'mic{len(signals)}.wav')
            sf.write(filepath, audio, SAMPLE_RATE)
            print(f"  Saved {dev_name} -> {filepath} ({len(audio)} samples)")
            
            signals.append(audio)
            device_names.append(dev_name)
    
    if len(signals) < 2:
        return jsonify({'success': False, 'error': 'Less than 2 devices captured audio. Check device permissions.'}), 400
    
    try:
        print(f"  Synchronizing {len(signals)} signals using GCC-PHAT...")
        aligned_signals, delays = align_signals(signals)
        delays = [int(d) for d in delays]
        
        print(f"  Delays: {delays}")
        
        print("  Applying Delay-and-Sum Beamforming...")
        enhanced_signal = delay_and_sum(aligned_signals)
        
        output_path = os.path.join(AUDIO_DIR, 'enhanced_output.wav')
        sf.write(output_path, enhanced_signal, SAMPLE_RATE)
        print(f"  Saved enhanced output -> {output_path}")
        
        return jsonify({
            'success': True,
            'delays': delays,
            'num_mics': len(signals),
            'device_names': device_names
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/simulate', methods=['POST'])
def simulate():
    try:
        print("1. Generating synthetic test data...")
        generate_test_data(num_mics=3, output_dir=AUDIO_DIR)
        
        print("2. Loading microphone signals...")
        signals = []
        sr = None
        for i in range(3):
            filepath = os.path.join(AUDIO_DIR, f'mic{i}.wav')
            sig, rate = sf.read(filepath)
            signals.append(sig)
            if sr is None:
                sr = rate
                
        print("3. Synchronizing signals using GCC-PHAT...")
        aligned_signals, delays = align_signals(signals)
        delays = [int(d) for d in delays]
        
        print("4. Applying Delay-and-Sum Beamforming...")
        enhanced_signal = delay_and_sum(aligned_signals)
        
        print("5. Saving enhanced output...")
        output_path = os.path.join(AUDIO_DIR, 'enhanced_output.wav')
        sf.write(output_path, enhanced_signal, sr)
        
        return jsonify({
            'success': True,
            'delays': delays,
            'num_mics': 3,
            'device_names': ['Simulated Mic A', 'Simulated Mic B', 'Simulated Mic C'],
            'message': 'Simulation completed successfully'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000, host='0.0.0.0')
