import numpy as np

def delay_and_sum(aligned_signals):
    """
    A simple Delay-and-Sum beamformer.
    Since the signals are already aligned temporally by the synchronization module, 
    we just average them. This increases the signal-to-noise ratio because the target 
    signal adds coherently, while the uncorrelated noise adds incoherently.
    """
    # Convert list of arrays to a 2D numpy array: shape (num_mics, num_samples)
    sig_matrix = np.array(aligned_signals)
    
    # Average across the microphones (axis 0)
    enhanced_signal = np.mean(sig_matrix, axis=0)
    return enhanced_signal
