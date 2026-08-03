import numpy as np

def gcc_phat(sig, refsig, sr=16000, max_delay_ms=100):
    """
    Compute Generalized Cross-Correlation with Phase Transform (GCC-PHAT)
    to find the physical delay between two signals, bounded within a plausible delay range.
    """
    n = len(sig) + len(refsig)
    
    # Pad to next power of 2 for faster FFT
    n = 1 << (n - 1).bit_length()
    
    SIG = np.fft.rfft(sig, n=n)
    REFSIG = np.fft.rfft(refsig, n=n)
    
    # Compute cross-spectrum
    R = SIG * np.conj(REFSIG)
    
    # Phase transform with epsilon to prevent division by zero
    denom = np.abs(R)
    denom[denom < 1e-12] = 1e-12
    cc = np.fft.irfft(R / denom, n=n)
    
    # Center cross-correlation around 0 delay
    max_shift = int(n / 2)
    cc = np.concatenate((cc[-max_shift:], cc[:max_shift+1]))
    
    # Restrict search range to plausible acoustic physical limits (e.g. max_delay_ms)
    max_delay_samples = int(sr * max_delay_ms / 1000)
    
    # Range of indices corresponding to [-max_delay_samples, +max_delay_samples]
    center_idx = max_shift
    start_search = max(0, center_idx - max_delay_samples)
    end_search = min(len(cc), center_idx + max_delay_samples + 1)
    
    sub_cc = cc[start_search:end_search]
    best_sub_idx = np.argmax(np.abs(sub_cc))
    
    # Convert index back to delay in samples
    delay = (start_search + best_sub_idx) - center_idx
    return delay

def shift_signal_linear(sig, delay):
    """
    Shifts signal linearly by 'delay' samples using zero-padding (avoids circular wrapping).
    Positive delay: signal was delayed relative to reference, shift left (advance).
    Negative delay: signal was earlier relative to reference, shift right (delay).
    """
    if delay == 0:
        return sig.copy()
    elif delay > 0:
        # Signal arrived later; advance it by cutting front and padding end
        if delay >= len(sig):
            return np.zeros_like(sig)
        return np.pad(sig[delay:], (0, delay), mode='constant')
    else:
        # Signal arrived earlier; delay it by padding front and cutting end
        abs_delay = abs(delay)
        if abs_delay >= len(sig):
            return np.zeros_like(sig)
        return np.pad(sig[:-abs_delay], (abs_delay, 0), mode='constant')

def align_signals(signals, sr=16000, max_delay_ms=100):
    """
    Aligns a list of signals to the first signal (reference).
    Returns the linearly aligned signals and the calculated delays.
    """
    if not signals:
        return [], []

    # Force all signals to equal length
    min_len = min(len(s) for s in signals)
    truncated_signals = [s[:min_len] for s in signals]
    
    ref_sig = truncated_signals[0]
    aligned_signals = [ref_sig]
    delays = [0]
    
    for i in range(1, len(truncated_signals)):
        sig = truncated_signals[i]
        delay = gcc_phat(sig, ref_sig, sr=sr, max_delay_ms=max_delay_ms)
        delays.append(int(delay))
        
        # Linearly shift signal to align with reference
        aligned_sig = shift_signal_linear(sig, delay)
        aligned_signals.append(aligned_sig)
        
    return aligned_signals, delays

