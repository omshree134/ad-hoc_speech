import os
import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def generate_acoular_heatmap(mic_files, output_image_path, sr=16000, target_freq=2000):
    """
    Processes multi-microphone WAV files using Acoular acoustic beamforming
    and generates a 2D Sound Pressure Level (SPL) spatial heatmap.
    """
    try:
        import acoular as ac
        
        num_mics = len(mic_files)
        if num_mics < 2:
            return False, "At least 2 microphones required for Acoular beamforming."
        
        # Load audio signals
        signals = []
        min_samples = float('inf')
        for fpath in mic_files:
            data, rate = sf.read(fpath)
            if data.ndim > 1:
                data = data[:, 0]
            signals.append(data)
            min_samples = min(min_samples, len(data))
        
        min_samples = int(min_samples)
        signal_matrix = np.column_stack([s[:min_samples] for s in signals])
        
        # Create HDF5 temporary file for Acoular TimeSamples intake
        h5_path = output_image_path.replace('.png', '_temp.h5')
        if os.path.exists(h5_path):
            try:
                os.remove(h5_path)
            except Exception:
                pass
                
        import h5py
        with h5py.File(h5_path, 'w') as h5f:
            dset = h5f.create_dataset('time_data', data=signal_matrix)
            dset.attrs['sample_freq'] = float(sr)
        
        # Define synthetic/estimated 2D microphone array geometry
        # Coordinates in meters: center mic at (0,0,0), others spaced 10-20cm apart
        mic_coords = np.zeros((3, num_mics))
        if num_mics == 2:
            mic_coords[0, :] = [-0.15, 0.15] # x-coords
        elif num_mics == 3:
            mic_coords[0, :] = [-0.15, 0.0, 0.15]
            mic_coords[1, :] = [-0.05, 0.10, -0.05]
        else:
            angles = np.linspace(0, 2*np.pi, num_mics, endpoint=False)
            mic_coords[0, :] = 0.15 * np.cos(angles)
            mic_coords[1, :] = 0.15 * np.sin(angles)
            
        mg = ac.MicGeom(pos_total=mic_coords)
        
        # Setup Acoular pipeline
        ts = ac.TimeSamples(file=h5_path)
        ps = ac.PowerSpectra(source=ts, block_size=1024, window='Hanning')
        
        # Define spatial scanning grid (1m x 1m plane at z=0.5m distance)
        rg = ac.RectGrid(x_min=-0.5, x_max=0.5, y_min=-0.5, y_max=0.5, z=0.5, increment=0.02)
        st = ac.SteeringVector(grid=rg, mics=mg)
        
        # Delay & Sum Beamformer in Frequency Domain
        bb = ac.BeamformerBase(freq_data=ps, steer=st)
        
        # Synthesize sound map at target frequency (default 2 kHz)
        pm = bb.synthetic(target_freq, 3) # 1/3 octave band
        Lm = ac.L_p(pm)
        
        # Plot heatmap
        plt.figure(figsize=(6, 5), dpi=150)
        plt.style.use('dark_background')
        fig, ax = plt.subplots(figsize=(6, 5), facecolor='#0b0f19')
        ax.set_facecolor('#0b0f19')
        
        im = ax.imshow(
            Lm.T, 
            origin='lower', 
            extent=rg.extent, 
            interpolation='bicubic',
            cmap='inferno',
            vmin=max(0, Lm.max() - 15),
            vmax=Lm.max()
        )
        
        # Overlay mic positions
        ax.scatter(mic_coords[0, :], mic_coords[1, :], color='#00e5ff', marker='o', s=60, label='Mics', zorder=5)
        
        ax.set_title(f'Acoular Sound Map ({target_freq} Hz)', color='#f1f5f9', fontsize=11, pad=10)
        ax.set_xlabel('X position (m)', color='#94a3b8', fontsize=9)
        ax.set_ylabel('Y position (m)', color='#94a3b8', fontsize=9)
        ax.tick_params(colors='#64748b', labelsize=8)
        
        cbar = plt.colorbar(im, ax=ax)
        cbar.set_label('Sound Pressure Level dB ($L_p$)', color='#94a3b8', fontsize=9)
        cbar.ax.tick_params(colors='#64748b', labelsize=8)
        
        plt.tight_layout()
        plt.savefig(output_image_path, facecolor='#0b0f19', edgecolor='none')
        plt.close(fig)
        
        # Cleanup temp file
        try:
            os.remove(h5_path)
        except Exception:
            pass
            
        peak_spl = float(Lm.max())
        max_idx = np.unravel_index(np.argmax(Lm), Lm.shape)
        grid_x = np.linspace(rg.x_min, rg.x_max, Lm.shape[0])
        grid_y = np.linspace(rg.y_min, rg.y_max, Lm.shape[1])
        peak_x = float(grid_x[max_idx[0]])
        peak_y = float(grid_y[max_idx[1]])
        
        return True, {
            'peak_spl_db': round(peak_spl, 1),
            'source_x': round(peak_x, 2),
            'source_y': round(peak_y, 2),
            'target_freq': target_freq
        }
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return False, str(e)
