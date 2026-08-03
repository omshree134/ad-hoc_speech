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
from acoular_processing import generate_acoular_heatmap

app = Flask(__name__)

# Ensure the audio directory exists
AUDIO_DIR = os.path.join(app.static_folder, 'audio')
if not os.path.exists(AUDIO_DIR):
    os.makedirs(AUDIO_DIR)

import time

# ---- Live Recording State ----
recording_threads = []
recording_data = {}
live_levels = {}
recording_start_time = 0
is_recording = False
selected_devices = []

SAMPLE_RATE = 16000

def _record_worker(device_id, device_name, channels):
    """Thread worker: records audio from a single device until is_recording becomes False."""
    global is_recording, live_levels
    chunks = []
    
    def callback(indata, frames, time_info, status):
        if status:
            print(f"  [{device_name}] status: {status}")
        chunks.append(indata.copy())
        # Calculate real-time level
        rms = float(np.sqrt(np.mean(indata**2)))
        peak = float(np.max(np.abs(indata)))
        live_levels[device_name] = {'rms': rms, 'peak': peak}
    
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

@app.route('/api/recording_status', methods=['GET'])
def recording_status():
    """Get live audio levels and elapsed time during recording."""
    global is_recording, live_levels, recording_start_time
    duration = time.time() - recording_start_time if is_recording and recording_start_time > 0 else 0
    return jsonify({
        'is_recording': is_recording,
        'duration': round(duration, 1),
        'levels': live_levels
    })

@app.route('/api/start_recording', methods=['POST'])
def start_recording():
    """Start recording from selected devices."""
    global is_recording, recording_threads, recording_data, selected_devices, live_levels, recording_start_time
    
    if is_recording:
        return jsonify({'success': False, 'error': 'Already recording'}), 400
    
    data = request.get_json()
    selected_devices = data.get('devices', [])
    
    if len(selected_devices) < 2:
        return jsonify({'success': False, 'error': 'Select at least 2 devices'}), 400
    
    recording_data = {}
    live_levels = {dev['name']: {'rms': 0.0, 'peak': 0.0} for dev in selected_devices}
    recording_threads = []
    recording_start_time = time.time()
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

def _compute_spectrum_data(signals, enhanced_signal, sr=16000, num_bins=40):
    """Computes downsampled FFT magnitude spectrums for channels and enhanced output."""
    try:
        min_l = min(min(len(s) for s in signals), len(enhanced_signal))
        freqs = np.fft.rfftfreq(min_l, 1.0 / sr)
        enh_fft = np.abs(np.fft.rfft(enhanced_signal[:min_l]))
        
        step = max(1, len(freqs) // num_bins)
        sampled_freqs = [int(f) for f in freqs[::step][:num_bins]]
        sampled_enh = [round(float(v), 4) for v in enh_fft[::step][:num_bins]]
        
        mic_spectrums = {}
        for i, sig in enumerate(signals):
            s_fft = np.abs(np.fft.rfft(sig[:min_l]))
            mic_spectrums[f'mic{i}'] = [round(float(v), 4) for v in s_fft[::step][:num_bins]]
            
        return {
            'freqs': sampled_freqs,
            'enhanced': sampled_enh,
            'mics': mic_spectrums
        }
    except Exception as e:
        print(f"Spectrum compute error: {e}")
        return {}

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
            
            # Strip initial warmup lead-in (0.5s) if signal is long enough to bypass driver startup lag
            warmup_samples = int(SAMPLE_RATE * 0.5)
            if len(audio) > warmup_samples * 2:
                audio = audio[warmup_samples:]
            
            # Save individual mic file
            filepath = os.path.join(AUDIO_DIR, f'mic{len(signals)}.wav')
            sf.write(filepath, audio, SAMPLE_RATE)
            print(f"  Saved {dev_name} -> {filepath} ({len(audio)} samples)")
            
            signals.append(audio)
            device_names.append(dev_name)
    
    if len(signals) < 2:
        return jsonify({'success': False, 'error': 'Less than 2 devices captured audio. Check device permissions.'}), 400
    
    try:
        print(f"  Synchronizing {len(signals)} signals using bounded GCC-PHAT...")
        aligned_signals, delays = align_signals(signals, sr=SAMPLE_RATE, max_delay_ms=100)
        delays = [int(d) for d in delays]
        
        print(f"  Delays: {delays}")
        
        print("  Applying Delay-and-Sum Beamforming...")
        enhanced_signal = delay_and_sum(aligned_signals)
        
        output_path = os.path.join(AUDIO_DIR, 'enhanced_output.wav')
        sf.write(output_path, enhanced_signal, SAMPLE_RATE)
        print(f"  Saved enhanced output -> {output_path}")
        
        # Compute Spectrum Analysis data
        spectrum_data = _compute_spectrum_data(signals, enhanced_signal, sr=SAMPLE_RATE)
        
        # Run Acoular 2D Acoustic Source Mapping
        acoular_res = {}
        try:
            print("  Generating Acoular 2D Acoustic Heatmap...")
            mic_files = [os.path.join(AUDIO_DIR, f'mic{i}.wav') for i in range(len(signals))]
            heatmap_path = os.path.join(AUDIO_DIR, 'acoular_heatmap.png')
            ok, info = generate_acoular_heatmap(mic_files, heatmap_path, sr=SAMPLE_RATE)
            if ok:
                acoular_res = info
                acoular_res['image_url'] = '/static/audio/acoular_heatmap.png'
                print(f"  Acoular Map generated: SPL={info.get('peak_spl_db')} dB @ ({info.get('source_x')}, {info.get('source_y')})m")
        except Exception as ac_err:
            print(f"  Acoular map generation warning: {ac_err}")
        
        return jsonify({
            'success': True,
            'delays': delays,
            'num_mics': len(signals),
            'device_names': device_names,
            'acoular': acoular_res,
            'spectrum': spectrum_data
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
                
        print("3. Synchronizing signals using bounded GCC-PHAT...")
        aligned_signals, delays = align_signals(signals, sr=sr, max_delay_ms=100)
        delays = [int(d) for d in delays]
        
        print("4. Applying Delay-and-Sum Beamforming...")
        enhanced_signal = delay_and_sum(aligned_signals)
        
        print("5. Saving enhanced output...")
        output_path = os.path.join(AUDIO_DIR, 'enhanced_output.wav')
        sf.write(output_path, enhanced_signal, sr)
        
        # Compute Spectrum Analysis data
        spectrum_data = _compute_spectrum_data(signals, enhanced_signal, sr=sr)
        
        # Run Acoular 2D Acoustic Source Mapping
        acoular_res = {}
        try:
            print("6. Generating Acoular 2D Acoustic Heatmap...")
            mic_files = [os.path.join(AUDIO_DIR, f'mic{i}.wav') for i in range(3)]
            heatmap_path = os.path.join(AUDIO_DIR, 'acoular_heatmap.png')
            ok, info = generate_acoular_heatmap(mic_files, heatmap_path, sr=sr)
            if ok:
                acoular_res = info
                acoular_res['image_url'] = '/static/audio/acoular_heatmap.png'
                print(f"  Acoular Map generated: SPL={info.get('peak_spl_db')} dB")
        except Exception as ac_err:
            print(f"  Acoular map generation warning: {ac_err}")
        
        return jsonify({
            'success': True,
            'delays': delays,
            'num_mics': 3,
            'device_names': ['Simulated Mic A', 'Simulated Mic B', 'Simulated Mic C'],
            'acoular': acoular_res,
            'spectrum': spectrum_data,
            'message': 'Simulation completed successfully'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000, host='0.0.0.0')
