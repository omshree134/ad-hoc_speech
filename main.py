import numpy as np
import soundfile as sf
import os
from data_generation import generate_test_data
from synchronization import align_signals
from beamformer import delay_and_sum

def run_pipeline():
    print("1. Generating synthetic test data...")
    generate_test_data(num_mics=3)
    
    print("\n2. Loading microphone signals...")
    signals = []
    sr = None
    for i in range(3):
        sig, rate = sf.read(f'mic{i}.wav')
        signals.append(sig)
        if sr is None:
            sr = rate
            
    print("\n3. Synchronizing signals using GCC-PHAT...")
    aligned_signals, delays = align_signals(signals)
    for i, delay in enumerate(delays):
        print(f"  Mic {i} was delayed by {delay} samples relative to reference.")
        
    print("\n4. Applying Delay-and-Sum Beamforming...")
    enhanced_signal = delay_and_sum(aligned_signals)
    
    print("\n5. Saving enhanced output...")
    sf.write('enhanced_output.wav', enhanced_signal, sr)
    print("Done! Check 'enhanced_output.wav'")

if __name__ == "__main__":
    run_pipeline()
