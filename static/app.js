document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const emptyState = document.getElementById('empty-state');
    const devicePanel = document.getElementById('device-panel');
    const deviceList = document.getElementById('device-list');
    const recordingIndicator = document.getElementById('recording-indicator');
    const recordingTimer = document.getElementById('recording-timer');
    const liveMicsContainer = document.getElementById('live-mics-container');
    const radialCanvas = document.getElementById('radialVisualizerCanvas');
    const loader = document.getElementById('loader');
    const loaderText = document.getElementById('loader-text');
    const results = document.getElementById('results');
    const micCardsContainer = document.getElementById('mic-cards-container');

    const loadDevicesBtn = document.getElementById('loadDevicesBtn');
    const backToWelcomeBtn = document.getElementById('backToWelcomeBtn');
    const navBackBtn = document.getElementById('navBackBtn');
    const resetArrayBtn = document.getElementById('resetArrayBtn');
    const recordBtn = document.getElementById('recordBtn');
    const stopBtn = document.getElementById('stopBtn');
    const simulateBtn = document.getElementById('simulateBtn');

    const wavesurfers = {};
    const primaryColor = '#00e5ff';
    const secondaryColor = '#a855f7';

    let allDevices = [];
    let statusInterval = null;
    let animFrameId = null;
    let selectedDevicesList = [];

    // Chart.js instances
    let spectrumChartInstance = null;
    let delaysChartInstance = null;

    // Live level buffer for canvas animation engine
    const currentDevicePeaks = {};

    // Canvas Radial Visualizer Engine
    let radialAngle = 0;
    function drawRadialVisualizer() {
        if (!radialCanvas) return;
        const ctx = radialCanvas.getContext('2d');
        const width = radialCanvas.width;
        const height = radialCanvas.height;
        const centerX = width / 2;
        const centerY = height / 2;
        const baseRadius = 65;

        ctx.clearRect(0, 0, width, height);

        // Average current peak across active mics
        const peaks = Object.values(currentDevicePeaks);
        const avgPeak = peaks.length ? (peaks.reduce((a, b) => a + b, 0) / peaks.length) : 0;
        const radiusBoost = Math.min(35, avgPeak * 120);

        radialAngle += 0.03;

        // Outer glowing ring
        ctx.save();
        ctx.beginPath();
        ctx.arc(centerX, centerY, baseRadius + radiusBoost, 0, 2 * Math.PI);
        ctx.strokeStyle = `rgba(0, 229, 255, ${0.3 + avgPeak * 0.7})`;
        ctx.lineWidth = 4 + avgPeak * 6;
        ctx.shadowColor = '#00e5ff';
        ctx.shadowBlur = 15 + avgPeak * 20;
        ctx.stroke();
        ctx.restore();

        // Animated visualizer frequency spikes
        const numSpikes = 40;
        for (let i = 0; i < numSpikes; i++) {
            const angle = (i / numSpikes) * 2 * Math.PI + radialAngle;
            const noise = Math.sin(angle * 4 + radialAngle * 2) * 8 * (0.2 + avgPeak * 2);
            const spikeLen = 10 + Math.max(0, noise) + avgPeak * 45;

            const x1 = centerX + Math.cos(angle) * (baseRadius + 5);
            const y1 = centerY + Math.sin(angle) * (baseRadius + 5);
            const x2 = centerX + Math.cos(angle) * (baseRadius + 5 + spikeLen);
            const y2 = centerY + Math.sin(angle) * (baseRadius + 5 + spikeLen);

            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.strokeStyle = i % 2 === 0 ? '#00e5ff' : '#a855f7';
            ctx.lineWidth = 2;
            ctx.stroke();
        }

        // Draw live canvas oscilloscope for individual mic cards
        selectedDevicesList.forEach(dev => {
            const cleanId = dev.name.replace(/[^a-zA-Z0-9]/g, '_');
            const micCanvas = document.getElementById(`live-canvas-${cleanId}`);
            if (micCanvas) {
                drawMicOscilloscope(micCanvas, currentDevicePeaks[dev.name] || 0);
            }
        });

        if (!recordingIndicator.classList.contains('hidden')) {
            animFrameId = requestAnimationFrame(drawRadialVisualizer);
        }
    }

    // Live Oscilloscope per Mic Card
    function drawMicOscilloscope(canvas, peak) {
        const ctx = canvas.getContext('2d');
        const width = canvas.width;
        const height = canvas.height;
        const centerY = height / 2;

        ctx.clearRect(0, 0, width, height);

        // Draw subtle grid line
        ctx.beginPath();
        ctx.moveTo(0, centerY);
        ctx.lineTo(width, centerY);
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
        ctx.lineWidth = 1;
        ctx.stroke();

        // Oscilloscope Sine-Wave
        ctx.beginPath();
        const amp = Math.min(height / 2 - 4, peak * (height / 2) * 2.5);
        const freq = 0.08;
        const speed = Date.now() * 0.01;

        ctx.moveTo(0, centerY);
        for (let x = 0; x < width; x += 2) {
            const y = centerY + Math.sin(x * freq + speed) * amp * Math.sin((x / width) * Math.PI);
            ctx.lineTo(x, y);
        }

        ctx.strokeStyle = peak > 0.1 ? '#00ff9d' : '#00e5ff';
        ctx.lineWidth = 2;
        ctx.shadowColor = '#00e5ff';
        ctx.shadowBlur = peak > 0.1 ? 8 : 2;
        ctx.stroke();
    }

    // WaveSurfer Player Init
    function initWaveSurfer(containerId, audioUrl, isEnhanced = false) {
        if (wavesurfers[containerId]) {
            wavesurfers[containerId].destroy();
        }
        const ws = WaveSurfer.create({
            container: `#${containerId}`,
            waveColor: isEnhanced ? primaryColor : '#475569',
            progressColor: isEnhanced ? secondaryColor : primaryColor,
            barWidth: 2,
            barGap: 1,
            barRadius: 2,
            height: 'auto',
            url: audioUrl,
        });
        wavesurfers[containerId] = ws;
        return ws;
    }

    // Navigation Switcher
    function showSection(section) {
        emptyState.classList.add('hidden');
        devicePanel.classList.add('hidden');
        recordingIndicator.classList.add('hidden');
        loader.classList.add('hidden');
        results.classList.add('hidden');
        navBackBtn.classList.add('hidden');

        if (section === 'empty') {
            emptyState.classList.remove('hidden');
        } else if (section === 'devices') {
            devicePanel.classList.remove('hidden');
            navBackBtn.classList.remove('hidden');
        } else if (section === 'recording') {
            recordingIndicator.classList.remove('hidden');
            navBackBtn.classList.remove('hidden');
            if (animFrameId) cancelAnimationFrame(animFrameId);
            animFrameId = requestAnimationFrame(drawRadialVisualizer);
        } else if (section === 'loader') {
            loader.classList.remove('hidden');
        } else if (section === 'results') {
            results.classList.remove('hidden');
            navBackBtn.classList.remove('hidden');
        }
    }

    // Back Buttons
    backToWelcomeBtn.addEventListener('click', () => showSection('empty'));
    navBackBtn.addEventListener('click', () => {
        if (!recordingIndicator.classList.contains('hidden')) {
            if (confirm('Recording is active. Cancel and return to selection?')) {
                clearInterval(statusInterval);
                if (animFrameId) cancelAnimationFrame(animFrameId);
                fetch('/api/stop_recording', { method: 'POST' });
                showSection('devices');
            }
        } else {
            showSection('devices');
        }
    });
    resetArrayBtn.addEventListener('click', () => showSection('devices'));

    // ---- Detect Devices ----
    loadDevicesBtn.addEventListener('click', async () => {
        loadDevicesBtn.disabled = true;
        loadDevicesBtn.textContent = 'Detecting hardware...';
        try {
            const res = await fetch('/api/devices');
            const data = await res.json();
            allDevices = data.devices || [];
            deviceList.innerHTML = '';

            if (allDevices.length === 0) {
                deviceList.innerHTML = '<p style="color:var(--text-muted);">No hardware input devices found.</p>';
            }

            allDevices.forEach((dev, i) => {
                const row = document.createElement('div');
                row.className = 'device-row';
                row.innerHTML = `
                    <input type="checkbox" id="dev-${i}" data-dev-id="${dev.id}" data-dev-name="${dev.name}" data-dev-channels="${dev.channels}" class="dev-cb device-checkbox" ${i < 2 ? 'checked' : ''}>
                    <label for="dev-${i}" style="cursor:pointer; flex:1; font-weight:500;">
                        ${dev.name} <span style="font-size:0.8rem; color:var(--text-muted); margin-left:8px;">(${dev.channels} ch)</span>
                    </label>
                `;
                row.addEventListener('click', (e) => {
                    if (e.target.tagName !== 'INPUT') {
                        const cb = row.querySelector('.dev-cb');
                        cb.checked = !cb.checked;
                    }
                });
                deviceList.appendChild(row);
            });
            showSection('devices');
        } catch (e) {
            alert('Failed to detect devices: ' + e);
        } finally {
            loadDevicesBtn.disabled = false;
            loadDevicesBtn.innerHTML = '<span class="material-symbols-outlined">search</span> Detect Audio Input Devices';
        }
    });

    // ---- Start Recording ----
    recordBtn.addEventListener('click', async () => {
        const checked = document.querySelectorAll('.dev-cb:checked');
        if (checked.length < 2) {
            alert('Please select at least 2 microphones to form the array.');
            return;
        }
        selectedDevicesList = Array.from(checked).map(cb => ({
            id: parseInt(cb.dataset.devId),
            name: cb.dataset.devName,
            channels: parseInt(cb.dataset.devChannels),
        }));

        recordBtn.disabled = true;
        try {
            const res = await fetch('/api/start_recording', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ devices: selectedDevicesList }),
            });
            const data = await res.json();
            if (!data.success) {
                alert('Error starting recording: ' + data.error);
                recordBtn.disabled = false;
                return;
            }

            // Build Live VU Meter & Oscilloscope Cards for each device
            liveMicsContainer.innerHTML = '';
            selectedDevicesList.forEach((dev) => {
                const cleanId = dev.name.replace(/[^a-zA-Z0-9]/g, '_');
                currentDevicePeaks[dev.name] = 0;

                const card = document.createElement('div');
                card.className = 'live-mic-card';
                card.innerHTML = `
                    <div class="live-mic-header">
                        <h3 title="${dev.name}">${dev.name}</h3>
                        <span class="badge badge-red" style="font-size:0.75rem;">LIVE</span>
                    </div>
                    <canvas id="live-canvas-${cleanId}" class="live-canvas" width="280" height="60"></canvas>
                    <div class="vu-meter-container">
                        <div class="vu-meter-bar" id="vu-bar-${cleanId}"></div>
                    </div>
                    <div style="font-size:0.75rem; color:var(--text-muted); margin-top:0.4rem; display:flex; justify-content:space-between;">
                        <span>Level</span>
                        <span id="vu-val-${cleanId}">0%</span>
                    </div>
                `;
                liveMicsContainer.appendChild(card);
            });

            showSection('recording');

            // Start polling live level status
            if (statusInterval) clearInterval(statusInterval);
            statusInterval = setInterval(pollRecordingStatus, 90);

        } catch (e) {
            alert('Failed to start recording: ' + e);
            recordBtn.disabled = false;
        }
    });

    // Poll live levels during recording
    async function pollRecordingStatus() {
        try {
            const res = await fetch('/api/recording_status');
            const data = await res.json();

            if (data.is_recording) {
                const dur = data.duration || 0;
                const mins = Math.floor(dur / 60).toString().padStart(2, '0');
                const secs = (dur % 60).toFixed(1).padStart(4, '0');
                recordingTimer.textContent = `${mins}:${secs}`;

                const levels = data.levels || {};
                Object.keys(levels).forEach(devName => {
                    const cleanId = devName.replace(/[^a-zA-Z0-9]/g, '_');
                    const bar = document.getElementById(`vu-bar-${cleanId}`);
                    const valText = document.getElementById(`vu-val-${cleanId}`);
                    const peak = levels[devName].peak || 0;

                    currentDevicePeaks[devName] = peak;

                    if (bar && valText) {
                        const pct = Math.min(100, Math.round(peak * 320));
                        bar.style.width = `${pct}%`;
                        valText.textContent = `${pct}%`;
                    }
                });
            }
        } catch (e) {
            console.error('Status poll error:', e);
        }
    }

    // ---- Stop & Process ----
    stopBtn.addEventListener('click', async () => {
        clearInterval(statusInterval);
        if (animFrameId) cancelAnimationFrame(animFrameId);

        stopBtn.disabled = true;
        showSection('loader');
        loaderText.textContent = 'Running GCC-PHAT alignment, Delay-and-Sum beamforming & Acoular 2D mapping...';

        try {
            const res = await fetch('/api/stop_recording', { method: 'POST' });
            const data = await res.json();
            renderResults(data);
        } catch (e) {
            alert('Processing failed: ' + e);
            showSection('devices');
        } finally {
            stopBtn.disabled = false;
            recordBtn.disabled = false;
        }
    });

    // ---- Run Simulation ----
    simulateBtn.addEventListener('click', async () => {
        showSection('loader');
        loaderText.textContent = 'Generating synthetic speech data & running beamformer simulation...';
        simulateBtn.disabled = true;

        try {
            const res = await fetch('/api/simulate', { method: 'POST' });
            const data = await res.json();
            renderResults(data);
        } catch (e) {
            alert('Simulation failed: ' + e);
            showSection('empty');
        } finally {
            simulateBtn.disabled = false;
        }
    });

    // ---- Render Results & Analytics Charts ----
    function renderResults(data) {
        if (!data.success) {
            alert('Processing Error: ' + data.error);
            showSection('devices');
            return;
        }

        const ts = Date.now();
        const numMics = data.num_mics;
        const names = data.device_names || [];

        // Build individual mic cards dynamically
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
                    <h2>${label}${i === 0 ? ' <span style="font-size:0.75rem; opacity:0.7;">(Ref)</span>' : ''}</h2>
                    <div class="badge">${delayText}</div>
                </div>
                <div id="waveform-mic${i}" class="waveform"></div>
                <div style="display:flex; justify-content:space-between; align-items:center; margin-top:1rem;">
                    <button class="icon-btn play-btn" data-ws="waveform-mic${i}">
                        <span class="material-symbols-outlined">play_circle</span>
                    </button>
                    <a href="/static/audio/mic${i}.wav?t=${ts}" download="mic${i}.wav" class="btn btn-secondary" style="font-size:0.8rem; padding:0.4rem 0.8rem;">
                        <span class="material-symbols-outlined" style="font-size:1.1rem;">download</span> Audio
                    </a>
                </div>
            `;
            micCardsContainer.appendChild(card);
            initWaveSurfer(`waveform-mic${i}`, `/static/audio/mic${i}.wav?t=${ts}`);
        }

        // Enhanced Output WaveSurfer
        const enhWs = initWaveSurfer('waveform-enhanced', `/static/audio/enhanced_output.wav?t=${ts}`, true);
        const playEnhBtn = document.getElementById('play-enhanced');
        playEnhBtn.onclick = () => enhWs.playPause();
        enhWs.on('play', () => playEnhBtn.querySelector('.material-symbols-outlined').textContent = 'pause_circle');
        enhWs.on('pause', () => playEnhBtn.querySelector('.material-symbols-outlined').textContent = 'play_circle');
        enhWs.on('finish', () => playEnhBtn.querySelector('.material-symbols-outlined').textContent = 'play_circle');

        // Wire play buttons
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

        // Render Chart.js Analytics (Frequency Spectrum & Delays)
        renderAnalyticsCharts(data);

        // Show Acoular Heatmap if available
        const acoularSection = document.getElementById('acoular-section');
        const acoularImg = document.getElementById('acoularHeatmapImg');
        const acoularSplBadge = document.getElementById('acoularSplBadge');
        const acoularPosBadge = document.getElementById('acoularPosBadge');

        if (data.acoular && data.acoular.image_url) {
            acoularImg.src = `${data.acoular.image_url}?t=${ts}`;
            if (data.acoular.peak_spl_db) {
                acoularSplBadge.textContent = `Peak: ${data.acoular.peak_spl_db} dB`;
            }
            if (data.acoular.source_x !== undefined && data.acoular.source_y !== undefined) {
                acoularPosBadge.textContent = `Pos: (${data.acoular.source_x}, ${data.acoular.source_y})m`;
            }
            acoularSection.classList.remove('hidden');
        } else {
            acoularSection.classList.add('hidden');
        }

        // Show results section
        showSection('results');
        results.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    // Chart.js Spectrum & Delays Renderer
    function renderAnalyticsCharts(data) {
        if (!window.Chart) return;

        // 1. FFT Frequency Spectrum Chart
        const spectrumCtx = document.getElementById('spectrumChart').getContext('2d');
        if (spectrumChartInstance) spectrumChartInstance.destroy();

        const specData = data.spectrum || {};
        const freqs = (specData.freqs || []).map(f => `${f}Hz`);
        const datasets = [];

        // Raw Mics
        const colorPalette = ['#ff3366', '#a855f7', '#ffeb3b', '#ff9800'];
        if (specData.mics) {
            Object.keys(specData.mics).forEach((key, idx) => {
                const name = (data.device_names && data.device_names[idx]) ? data.device_names[idx] : `Mic ${idx}`;
                datasets.push({
                    label: name,
                    data: specData.mics[key] || [],
                    borderColor: colorPalette[idx % colorPalette.length],
                    borderWidth: 1.5,
                    borderDash: [4, 4],
                    pointRadius: 0,
                    fill: false,
                    tension: 0.3
                });
            });
        }

        // Beamformed Enhanced Output
        if (specData.enhanced) {
            datasets.push({
                label: 'Beamformed Output',
                data: specData.enhanced,
                borderColor: '#00e5ff',
                backgroundColor: 'rgba(0, 229, 255, 0.12)',
                borderWidth: 2.5,
                pointRadius: 0,
                fill: true,
                tension: 0.3
            });
        }

        spectrumChartInstance = new Chart(spectrumCtx, {
            type: 'line',
            data: { labels: freqs, datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { labels: { color: '#94a3b8', font: { family: 'Inter', size: 11 } } },
                    tooltip: { mode: 'index', intersect: false }
                },
                scales: {
                    x: { ticks: { color: '#64748b', font: { size: 10 } }, grid: { color: 'rgba(255,255,255,0.05)' } },
                    y: { ticks: { color: '#64748b', font: { size: 10 } }, grid: { color: 'rgba(255,255,255,0.05)' } }
                }
            }
        });

        // 2. Channel Delay Offsets Bar Chart
        const delaysCtx = document.getElementById('delaysChart').getContext('2d');
        if (delaysChartInstance) delaysChartInstance.destroy();

        const labels = data.device_names || [];
        const delaysMs = (data.delays || []).map(d => (d / 16000 * 1000).toFixed(1));

        delaysChartInstance = new Chart(delaysCtx, {
            type: 'bar',
            data: {
                labels,
                datasets: [{
                    label: 'Delay Offset (ms)',
                    data: delaysMs,
                    backgroundColor: ['rgba(0, 229, 255, 0.6)', 'rgba(168, 85, 247, 0.6)', 'rgba(255, 51, 102, 0.6)', 'rgba(0, 255, 157, 0.6)'],
                    borderColor: ['#00e5ff', '#a855f7', '#ff3366', '#00ff9d'],
                    borderWidth: 1,
                    borderRadius: 6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false }
                },
                scales: {
                    x: { ticks: { color: '#94a3b8', font: { family: 'Inter', size: 11 } }, grid: { display: false } },
                    y: { ticks: { color: '#64748b', font: { size: 10 } }, grid: { color: 'rgba(255,255,255,0.05)' }, title: { display: true, text: 'Delay (ms)', color: '#94a3b8' } }
                }
            }
        });
    }
});
