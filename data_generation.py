import numpy as np
import soundfile as sf
import os
import tempfile
import pyttsx3
from scipy.signal import resample

# The sentence the simulated "speaker" will say
SPEECH_TEXT = (
    "This is a demonstration of the ad-hoc microphone array system. "
    "Multiple unsynchronized devices are recording this speech simultaneously. "
    "The system will now synchronize and enhance the audio."
)

def _generate_clean_speech(sr=16000):
    """
    Generate real human speech using Windows SAPI text-to-speech engine.
    Returns a 1D numpy array of the speech signal resampled to the target sample rate.
    """
    engine = pyttsx3.init()
    engine.setProperty('rate', 140)  # Slightly slow for clarity
    
    tmp_path = os.path.join(tempfile.gettempdir(), '_adhoc_tts_temp.wav')
    engine.save_to_file(SPEECH_TEXT, tmp_path)
    engine.runAndWait()
    
    data, native_sr = sf.read(tmp_path)
    
    # Convert to mono if stereo
    if data.ndim > 1:
        data = data[:, 0]
    
    # Resample to target sample rate
    if native_sr != sr:
        num_samples = int(len(data) * sr / native_sr)
        data = resample(data, num_samples)
    
    # Normalize to peak amplitude of 0.8
    peak = np.max(np.abs(data))
    if peak > 0:
        data = data * (0.8 / peak)
    
    # Clean up temp file
    try:
        os.remove(tmp_path)
    except:
        pass
    
    return data

def generate_test_data(duration=None, sr=16000, num_mics=3, output_dir='.'):
    """
    Generates realistic synthetic audio data for testing the microphone array.
    Uses real TTS speech as the clean signal, adds realistic delays and moderate noise.
    """
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    print("  Generating speech via Text-to-Speech...")
    clean_signal = _generate_clean_speech(sr)
    
    # Add a small pad of silence at the end so delays don't wrap speech around
    pad = np.zeros(int(sr * 0.5))  # 0.5s padding
    clean_signal = np.concatenate([clean_signal, pad])
    
    # Random delays: mic 0 = reference (0 delay), others get 50-500 sample delays
    delays_samples = [0] + [np.random.randint(50, 500) for _ in range(num_mics - 1)]
    
    for i, delay in enumerate(delays_samples):
        # Shift signal to simulate different arrival times
        shifted_signal = np.roll(clean_signal, delay)
        
        # Add moderate background noise (σ=0.02 — audible but doesn't drown speech)
        noise = np.random.normal(0, 0.02, len(clean_signal))
        noisy_signal = shifted_signal + noise
        
        # Clip to [-1, 1] range
        noisy_signal = np.clip(noisy_signal, -1.0, 1.0)
        
        # Save file
        filepath = os.path.join(output_dir, f'mic{i}.wav')
        sf.write(filepath, noisy_signal, sr)
        print(f"  Generated {filepath} with delay {delay} samples ({delay/sr*1000:.1f}ms)")

if __name__ == "__main__":
    np.random.seed(42)
    generate_test_data()
