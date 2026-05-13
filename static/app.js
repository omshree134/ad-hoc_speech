document.addEventListener('DOMContentLoaded', () => {
    const emptyState = document.getElementById('empty-state');
    const devicePanel = document.getElementById('device-panel');
    const deviceList = document.getElementById('device-list');
    const recordingIndicator = document.getElementById('recording-indicator');
    const loader = document.getElementById('loader');
    const loaderText = document.getElementById('loader-text');
    const results = document.getElementById('results');
    const micCardsContainer = document.getElementById('mic-cards-container');

    const loadDevicesBtn = document.getElementById('loadDevicesBtn');
    const recordBtn = document.getElementById('recordBtn');
    const stopBtn = document.getElementById('stopBtn');
    const simulateBtn = document.getElementById('simulateBtn');

    const wavesurfers = {};
    const primaryColor = '#006494';
    const secondaryColor = '#001e30';

    let allDevices = [];

    function initWaveSurfer(containerId, audioUrl, isEnhanced = false) {
        if (wavesurfers[containerId]) {
            wavesurfers[containerId].destroy();
        }
        const ws = WaveSurfer.create({
            container: `#${containerId}`,
            waveColor: isEnhanced ? primaryColor : '#b3b3b3',
            progressColor: isEnhanced ? secondaryColor : primaryColor,
            barWidth: 2, barGap: 1, barRadius: 2,
            height: 'auto',
            url: audioUrl,
        });
        wavesurfers[containerId] = ws;
        return ws;
    }

    // ---- Detect Devices ----
    loadDevicesBtn.addEventListener('click', async () => {
        loadDevicesBtn.disabled = true;
        loadDevicesBtn.textContent = 'Detecting...';
        try {
            const res = await fetch('/api/devices');
            const data = await res.json();
            allDevices = data.devices;
            deviceList.innerHTML = '';
            allDevices.forEach((dev, i) => {
                const row = document.createElement('div');
                row.style.cssText = 'display:flex; align-items:center; margin-bottom:8px;';
                const cb = document.createElement('input');
                cb.type = 'checkbox';
                cb.id = `dev-${i}`;
                cb.dataset.devId = dev.id;
                cb.dataset.devName = dev.name;
                cb.dataset.devChannels = dev.channels;
                cb.className = 'dev-cb';
                cb.style.cssText = 'transform:scale(1.4); margin-right:12px; cursor:pointer;';
                if (i < 2) cb.checked = true;
                const label = document.createElement('label');
                label.htmlFor = `dev-${i}`;
                label.textContent = dev.name;
                label.style.cssText = 'font-size:1.05rem; cursor:pointer;';
                row.appendChild(cb);
                row.appendChild(label);
                deviceList.appendChild(row);
            });
            emptyState.classList.add('hidden');
            devicePanel.classList.remove('hidden');
        } catch (e) {
            alert('Failed to fetch devices: ' + e);
        } finally {
            loadDevicesBtn.disabled = false;
            loadDevicesBtn.innerHTML = '<span class="material-symbols-outlined">search</span> Detect Audio Devices (for Live Recording)';
        }
    });

    // ---- Start Recording ----
    recordBtn.addEventListener('click', async () => {
        const checked = document.querySelectorAll('.dev-cb:checked');
        if (checked.length < 2) { alert('Select at least 2 microphones.'); return; }
        const devices = Array.from(checked).map(cb => ({
            id: parseInt(cb.dataset.devId),
            name: cb.dataset.devName,
            channels: parseInt(cb.dataset.devChannels),
        }));
        recordBtn.disabled = true;
        try {
            const res = await fetch('/api/start_recording', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ devices }),
            });
            const data = await res.json();
            if (!data.success) { alert('Error: ' + data.error); recordBtn.disabled = false; return; }
            devicePanel.classList.add('hidden');
            results.classList.add('hidden');
            recordingIndicator.classList.remove('hidden');
        } catch (e) {
            alert('Failed to start: ' + e);
            recordBtn.disabled = false;
        }
    });

    // ---- Stop & Process ----
    stopBtn.addEventListener('click', async () => {
        stopBtn.disabled = true;
        recordingIndicator.classList.add('hidden');
        loader.classList.remove('hidden');
        loaderText.textContent = 'Stopping recording & running GCC-PHAT + Beamforming...';
        try {
            const res = await fetch('/api/stop_recording', { method: 'POST' });
            const data = await res.json();
            renderResults(data);
        } catch (e) {
            alert('Processing failed: ' + e);
            loader.classList.add('hidden');
            devicePanel.classList.remove('hidden');
        } finally {
            stopBtn.disabled = false;
            recordBtn.disabled = false;
        }
    });

    // ---- Simulate (always available from header) ----
    simulateBtn.addEventListener('click', async () => {
        // Hide everything, show loader
        emptyState.classList.add('hidden');
        devicePanel.classList.add('hidden');
        results.classList.add('hidden');
        loader.classList.remove('hidden');
        loaderText.textContent = 'Generating speech & running simulation (please wait ~3 seconds)...';
        simulateBtn.disabled = true;

        try {
            const res = await fetch('/api/simulate', { method: 'POST' });
            const data = await res.json();
            console.log('Simulation response:', data);
            renderResults(data);
        } catch (e) {
            alert('Simulation failed: ' + e);
            loader.classList.add('hidden');
            emptyState.classList.remove('hidden');
        } finally {
            simulateBtn.disabled = false;
        }
    });

    // ---- Render Results ----
    function renderResults(data) {
        loader.classList.add('hidden');

        if (!data.success) {
            alert('Error: ' + data.error);
            emptyState.classList.remove('hidden');
            return;
        }

        const ts = Date.now();
        const numMics = data.num_mics;
        const names = data.device_names || [];

        // Build mic cards dynamically
        micCardsContainer.innerHTML = '';
        for (let i = 0; i < numMics; i++) {
            const label = names[i] || `Mic ${i}`;
            const delayVal = (data.delays && data.delays[i] !== undefined) ? data.delays[i] : 0;
            const delayMs = (delayVal / 16000 * 1000).toFixed(1);
            const delayText = i === 0 ? 'Reference (0ms)' : `Delay: ${delayVal} samples (${delayMs}ms)`;

            const card = document.createElement('div');
            card.className = 'card mic-card';
            card.innerHTML = `
                <div class="card-header">
                    <h2>${label}${i === 0 ? ' (Reference)' : ''}</h2>
                    <div class="badge delay-badge">${delayText}</div>
                </div>
                <div id="waveform-mic${i}" class="waveform"></div>
                <div class="controls">
                    <button class="icon-btn play-btn" data-ws="waveform-mic${i}">
                        <span class="material-symbols-outlined">play_circle</span>
                    </button>
                </div>
            `;
            micCardsContainer.appendChild(card);
            initWaveSurfer(`waveform-mic${i}`, `/static/audio/mic${i}.wav?t=${ts}`);
        }

        // Enhanced output
        const enhWs = initWaveSurfer('waveform-enhanced', `/static/audio/enhanced_output.wav?t=${ts}`, true);
        const playEnhBtn = document.getElementById('play-enhanced');
        playEnhBtn.onclick = () => enhWs.playPause();
        enhWs.on('play', () => playEnhBtn.querySelector('.material-symbols-outlined').textContent = 'pause_circle');
        enhWs.on('pause', () => playEnhBtn.querySelector('.material-symbols-outlined').textContent = 'play_circle');
        enhWs.on('finish', () => playEnhBtn.querySelector('.material-symbols-outlined').textContent = 'play_circle');

        // Wire up play buttons for mic cards
        document.querySelectorAll('.play-btn[data-ws]').forEach(btn => {
            const wsId = btn.dataset.ws;
            const ws = wavesurfers[wsId];
            if (ws) {
                btn.addEventListener('click', () => ws.playPause());
                ws.on('play', () => btn.querySelector('.material-symbols-outlined').textContent = 'pause_circle');
                ws.on('pause', () => btn.querySelector('.material-symbols-outlined').textContent = 'play_circle');
                ws.on('finish', () => btn.querySelector('.material-symbols-outlined').textContent = 'play_circle');
            }
        });

        // Show results section
        results.classList.remove('hidden');
        
        // Scroll to results
        results.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
});
