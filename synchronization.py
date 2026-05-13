import numpy as np

def gcc_phat(sig, refsig, sr=16000):
    """
    Compute the Generalized Cross-Correlation with Phase Transform (GCC-PHAT)
    to find the delay between two signals.
    """
    n = len(sig) + len(refsig)
    
    # Pad to next power of 2 for faster FFT
    n = 1 << (n - 1).bit_length()
    
    SIG = np.fft.rfft(sig, n=n)
    REFSIG = np.fft.rfft(refsig, n=n)
    
    # Compute cross-spectrum
    R = SIG * np.conj(REFSIG)
    
    # Phase transform
    cc = np.fft.irfft(R / np.abs(R), n=n)
    
    # Find max cross-correlation
    max_shift = int(n / 2)
    cc = np.concatenate((cc[-max_shift:], cc[:max_shift+1]))
    
    shift = np.argmax(np.abs(cc)) - max_shift
    return shift

def align_signals(signals):
    """
    Aligns a list of signals to the first signal (reference).
    Returns the aligned signals and the calculated delays.
    """
    # Force all signals to be exactly the same length to avoid numpy array errors
    min_len = min(len(s) for s in signals)
    truncated_signals = [s[:min_len] for s in signals]
    
    ref_sig = truncated_signals[0]
    aligned_signals = [ref_sig]
    delays = [0]
    
    for i in range(1, len(truncated_signals)):
        sig = truncated_signals[i]
        delay = gcc_phat(sig, ref_sig)
        delays.append(delay)
        
        # Shift the signal back by 'delay' to align with reference
        aligned_sig = np.roll(sig, -delay)
        aligned_signals.append(aligned_sig)
        
    return aligned_signals, delays
