// Healthcare Monitoring Dashboard - Real-time Data Visualization

// Configuration
const CONFIG = {
    wsUrl: `ws://${window.location.host}/ws`,
    ecgBufferSize: 1000,
    trendsBufferSize: 300,
    updateInterval: 50, // ms
    hrNormalRange: { min: 60, max: 100 },
    spo2NormalRange: { min: 95, max: 100 },
    tempNormalRange: { min: 36.0, max: 37.5 }
};

// Global state
let ws = null;
let ecgChart = null;
let trendsData = {
    timestamps: [],
    hr: [],
    spo2: []
};
let lastUpdateTime = Date.now();

// Initialize WebSocket connection
function initWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws`;
    
    ws = new WebSocket(wsUrl);
    
    ws.onopen = () => {
        console.log('WebSocket connected');
        updateConnectionStatus(true);
    };
    
    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            processData(data);
        } catch (error) {
            console.error('Error parsing WebSocket data:', error);
        }
    };
    
    ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        updateConnectionStatus(false);
    };
    
    ws.onclose = () => {
        console.log('WebSocket disconnected');
        updateConnectionStatus(false);
        // Reconnect after 3 seconds
        setTimeout(initWebSocket, 3000);
    };
}

// Update connection status indicator
function updateConnectionStatus(connected) {
    const indicator = document.getElementById('statusIndicator');
    const statusText = document.getElementById('statusText');
    
    if (connected) {
        indicator.classList.add('connected');
        statusText.textContent = 'Connected';
    } else {
        indicator.classList.remove('connected');
        statusText.textContent = 'Disconnected';
    }
}

// Process incoming data
function processData(data) {
    lastUpdateTime = Date.now();
    
    // Update ECG independently - show data regardless of connection status
    // When disconnected: show rough waveform (noise)
    // When connected: show proper ECG signal
    if (data.ecg !== undefined && data.ecg !== null) {
        // Accept all ECG values (0-4095) to show both noise and signal
        // Backend validation already filters out completely invalid packets
        const ecgTimestamp = data.timestamp || (Date.now() / 1000);
        updateECG(data.ecg, ecgTimestamp);
    }
    
    // Check signal quality - if poor, show "No signal" or clear values
    const hasSignal = data.signal_quality !== false; // Default to true if not provided
    const max30102Connected = data.max30102_connected !== false; // Check MAX30102 connection status
    
    // Update Vitals - only update if we have valid values and good signal
    if (max30102Connected && hasSignal && data.heart_rate !== undefined && data.heart_rate !== null && data.heart_rate > 0) {
        updateVital('heartRate', data.heart_rate, CONFIG.hrNormalRange, 'bpm');
    } else {
        // No signal or invalid - show placeholder
        const hrElement = document.getElementById('heartRateValue');
        const hrStatus = document.getElementById('heartRateStatus');
        if (hrElement) hrElement.textContent = '--';
        if (hrStatus) {
            hrStatus.textContent = max30102Connected ? 'No signal' : 'No finger';
            hrStatus.className = 'vital-status low';
        }
    }
    
    if (max30102Connected && hasSignal && data.spo2 !== undefined && data.spo2 !== null && data.spo2 > 0) {
        updateVital('spo2', data.spo2, CONFIG.spo2NormalRange, '%');
    } else {
        // No signal or invalid - show placeholder
        const spo2Element = document.getElementById('spo2Value');
        const spo2Status = document.getElementById('spo2Status');
        if (spo2Element) spo2Element.textContent = '--';
        if (spo2Status) {
            spo2Status.textContent = max30102Connected ? 'No signal' : 'No finger';
            spo2Status.className = 'vital-status low';
        }
    }
    
    if (data.temperature !== undefined && data.temperature !== null) {
        // Using same temperature for both skin and body temp
        updateVital('skinTemp', data.temperature, CONFIG.tempNormalRange, '°C');
        updateVital('bodyTemp', data.temperature + 4.5, CONFIG.tempNormalRange, '°C');
    }
    
    // Update Trends - only if we have valid data
    if (max30102Connected && hasSignal && data.heart_rate !== undefined && data.heart_rate !== null && data.heart_rate > 0) {
        const trendTimestamp = data.timestamp || (Date.now() / 1000);
        updateTrends(trendTimestamp, data.heart_rate, data.spo2);
    }
}

// Initialize ECG Chart - Real-time scrolling display
function initECGChart() {
    const ctx = document.getElementById('ecgChart').getContext('2d');
    
    ecgChart = new Chart(ctx, {
        type: 'line',
        data: {
            datasets: [{
                label: 'ECG',
                data: [],
                borderColor: '#00ff88',
                backgroundColor: 'rgba(0, 255, 136, 0.1)',
                borderWidth: 2,
                pointRadius: 0,
                pointHoverRadius: 3,
                tension: 0,
                fill: false,
                segment: {
                    borderColor: ctx => '#00ff88'
                }
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: {
                duration: 0  // No animation for real-time updates
            },
            interaction: {
                intersect: false,
                mode: 'index'
            },
            plugins: {
                legend: {
                    display: false
                },
                tooltip: {
                    enabled: true,
                    callbacks: {
                        label: function(context) {
                            return 'ECG: ' + context.parsed.y.toFixed(0);
                        }
                    }
                }
            },
            scales: {
                x: {
                    type: 'linear',
                    position: 'bottom',
                    title: {
                        display: true,
                        text: 'Time (s)',
                        color: '#b0b8d0'
                    },
                    grid: {
                        color: 'rgba(0, 255, 136, 0.1)'
                    },
                    ticks: {
                        color: '#b0b8d0',
                        stepSize: 1
                    },
                    min: 0,
                    max: 10  // Show 10 seconds window
                },
                y: {
                    title: {
                        display: true,
                        text: 'ECG (ADC)',
                        color: '#b0b8d0'
                    },
                    grid: {
                        color: 'rgba(0, 255, 136, 0.1)'
                    },
                    ticks: {
                        color: '#b0b8d0'
                    },
                    min: 0,
                    max: 4095
                }
            }
        }
    });
}

// ECG Chart State - Real-time scrolling implementation
let ecgDataPoints = [];
let ecgReferenceTime = null;  // Reference time for relative display
const ECG_WINDOW_SECONDS = 10;  // Show last 10 seconds
const ECG_MAX_GAP_SECONDS = 2.0;  // Max gap before reset
let lastEcgTimestamp = null;
let lastChartUpdate = 0;
const CHART_UPDATE_INTERVAL = 33;  // Update chart at ~30 FPS (33ms) for smooth scrolling

function updateECG(ecgValue, timestamp) {
    if (!ecgChart) return;
    
    // Accept all ECG values (0-4095) to display both:
    // - Rough waveforms (noise) when electrodes are disconnected
    // - Proper ECG signals when electrodes are connected
    
    const currentTime = Date.now() / 1000;  // Current time in seconds
    
    // Initialize reference time on first sample
    if (ecgReferenceTime === null) {
        ecgReferenceTime = timestamp;
        lastEcgTimestamp = timestamp;
    }
    
    // Check for large gaps (sensor disconnected/reconnected)
    if (lastEcgTimestamp !== null && (timestamp - lastEcgTimestamp) > ECG_MAX_GAP_SECONDS) {
        // Large gap detected - reset to prevent time jumps
        ecgReferenceTime = timestamp;
        ecgDataPoints = [];  // Clear old data
    }
    
    lastEcgTimestamp = timestamp;
    
    // Calculate relative time from reference (for display)
    const relativeTime = timestamp - ecgReferenceTime;
    
    // Add new data point
    ecgDataPoints.push({ x: relativeTime, y: ecgValue });
    
    // Remove data points outside the window (older than 10 seconds)
    const windowStart = relativeTime - ECG_WINDOW_SECONDS;
    ecgDataPoints = ecgDataPoints.filter(point => point.x >= windowStart);
    
    // Throttle chart updates for smooth scrolling (update at ~30 FPS instead of 250 Hz)
    const now = Date.now();
    if (now - lastChartUpdate >= CHART_UPDATE_INTERVAL) {
        // Update chart data
        ecgChart.data.datasets[0].data = ecgDataPoints;
        
        // Only auto-scroll if not manually zoomed
        if (isAutoScrolling) {
            // Update x-axis to show sliding window (always show last 10 seconds)
            const maxTime = relativeTime;
            const minTime = Math.max(0, maxTime - ECG_WINDOW_SECONDS);
            
            ecgChart.options.scales.x.min = minTime;
            ecgChart.options.scales.x.max = maxTime;
        }
        
        // Update chart without animation for smooth real-time scrolling
        ecgChart.update('none');
        
        lastChartUpdate = now;
    }
}

// Update vital display
function updateVital(vitalName, value, normalRange, unit) {
    const valueElement = document.getElementById(`${vitalName}Value`);
    const statusElement = document.getElementById(`${vitalName}Status`);
    const barElement = document.getElementById(`${vitalName}Bar`);
    
    if (valueElement) {
        valueElement.textContent = value.toFixed(vitalName.includes('Temp') ? 2 : 0);
    }
    
    if (statusElement) {
        let status = 'normal';
        let statusText = 'Normal range';
        
        if (value < normalRange.min) {
            status = 'low';
            statusText = 'Low';
        } else if (value > normalRange.max) {
            status = 'high';
            statusText = 'High';
        }
        
        statusElement.textContent = statusText;
        statusElement.className = `vital-status ${status}`;
    }
    
    if (barElement && (vitalName === 'heartRate' || vitalName === 'spo2')) {
        // Calculate bar width based on normal range
        const range = normalRange.max - normalRange.min;
        const center = (normalRange.min + normalRange.max) / 2;
        const normalizedValue = Math.max(0, Math.min(100, ((value - center) / range) * 100 + 50));
        barElement.style.width = `${normalizedValue}%`;
    }
}

// Initialize Trends Chart
function initTrendsChart() {
    const data = [
        {
            x: [],
            y: [],
            type: 'scatter',
            mode: 'lines',
            name: 'BPM',
            line: { color: '#00d4ff', width: 2 },
            yaxis: 'y'
        },
        {
            x: [],
            y: [],
            type: 'scatter',
            mode: 'lines',
            name: 'SpO2',
            line: { color: '#ff6b35', width: 2 },
            yaxis: 'y2'
        }
    ];
    
    const layout = {
        autosize: true,
        margin: { l: 50, r: 50, t: 20, b: 50 },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: '#b0b8d0', size: 12 },
        xaxis: {
            title: 'Time',
            gridcolor: 'rgba(0, 255, 136, 0.1)',
            showgrid: true
        },
        yaxis: {
            title: 'BPM',
            side: 'left',
            range: [50, 150],
            gridcolor: 'rgba(0, 255, 136, 0.1)',
            showgrid: true
        },
        yaxis2: {
            title: 'SpO2',
            side: 'right',
            overlaying: 'y',
            range: [75, 100],
            gridcolor: 'rgba(255, 107, 53, 0.1)',
            showgrid: false
        },
        legend: {
            x: 0,
            y: 1,
            bgcolor: 'rgba(0,0,0,0)',
            bordercolor: 'rgba(0, 255, 136, 0.2)'
        },
        hovermode: 'x unified'
    };
    
    const config = {
        responsive: true,
        displayModeBar: false
    };
    
    Plotly.newPlot('trendsChart', data, layout, config);
}

// Update trends chart
function updateTrends(timestamp, hr, spo2) {
    if (!timestamp) timestamp = Date.now() / 1000;
    
    const time = new Date(timestamp * 1000);
    
    trendsData.timestamps.push(time);
    trendsData.hr.push(hr !== null && hr !== undefined ? hr : null);
    trendsData.spo2.push(spo2 !== null && spo2 !== undefined ? spo2 : null);
    
    // Keep only last N points
    if (trendsData.timestamps.length > CONFIG.trendsBufferSize) {
        trendsData.timestamps.shift();
        trendsData.hr.shift();
        trendsData.spo2.shift();
    }
    
    // Update Plotly chart only if we have data
    if (trendsData.timestamps.length > 0) {
        Plotly.update('trendsChart', {
            x: [trendsData.timestamps, trendsData.timestamps],
            y: [trendsData.hr, trendsData.spo2]
        }, {}, 0);
    }
}

// Chart controls - Zoom and reset
let isAutoScrolling = true;  // Track if auto-scrolling is enabled

document.getElementById('ecgZoomIn')?.addEventListener('click', () => {
    if (ecgChart) {
        isAutoScrolling = false;  // Disable auto-scroll when zooming
        const currentRange = ecgChart.options.scales.x.max - ecgChart.options.scales.x.min;
        const center = (ecgChart.options.scales.x.max + ecgChart.options.scales.x.min) / 2;
        const newRange = Math.max(0.5, currentRange * 0.8);  // Min 0.5 seconds
        ecgChart.options.scales.x.min = center - newRange / 2;
        ecgChart.options.scales.x.max = center + newRange / 2;
        ecgChart.update();
    }
});

document.getElementById('ecgZoomOut')?.addEventListener('click', () => {
    if (ecgChart) {
        isAutoScrolling = false;  // Disable auto-scroll when zooming
        const currentRange = ecgChart.options.scales.x.max - ecgChart.options.scales.x.min;
        const center = (ecgChart.options.scales.x.max + ecgChart.options.scales.x.min) / 2;
        const newRange = Math.min(30, currentRange * 1.25);  // Max 30 seconds
        ecgChart.options.scales.x.min = center - newRange / 2;
        ecgChart.options.scales.x.max = center + newRange / 2;
        ecgChart.update();
    }
});

document.getElementById('ecgReset')?.addEventListener('click', () => {
    if (ecgChart) {
        isAutoScrolling = true;  // Re-enable auto-scroll
        if (ecgDataPoints.length > 0) {
            const maxTime = Math.max(...ecgDataPoints.map(p => p.x));
            ecgChart.options.scales.x.min = Math.max(0, maxTime - ECG_WINDOW_SECONDS);
            ecgChart.options.scales.x.max = maxTime;
        } else {
            // Reset view to default if no data
            ecgChart.options.scales.x.min = 0;
            ecgChart.options.scales.x.max = ECG_WINDOW_SECONDS;
        }
        ecgChart.update();
    }
});

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    initECGChart();
    initTrendsChart();
    initWebSocket();
    
    // Check connection status periodically
    setInterval(() => {
        const timeSinceUpdate = Date.now() - lastUpdateTime;
        if (timeSinceUpdate > 5000 && ws && ws.readyState === WebSocket.OPEN) {
            updateConnectionStatus(false);
        }
    }, 1000);
});



