# ESP32 Healthcare Monitoring Dashboard

Real-time healthcare monitoring system with ESP32 sensors and web dashboard.

## Features

- Real-time ECG waveform visualization (high-frequency updates)
- Heart Rate (HR) and SpO2 monitoring from MAX30102
- Temperature monitoring from DS18B20
- Advanced sci-fi themed UI with dark theme and neon accents
- Mobile responsive design
- WebSocket-based real-time updates
- Dual-axis trends visualization

## Setup

### Quick Start (Windows)

1. **Install dependencies:**
   ```bash
   py -m pip install -r requirements.txt
   ```
   Or use the installation script:
   ```bash
   install.bat
   ```

2. **Configure environment variables:**
   
   The `.env` file is automatically created with default values:
   ```
   ESP32_TCP_PORT=8080
   WEBSOCKET_PORT=8000
   FRONTEND_PORT=8000
   DATA_BUFFER_SIZE=3000
   HOST=0.0.0.0
   ```

3. **Run the server:**
   ```bash
   py run.py
   ```
   Or use the start script:
   ```bash
   start.bat
   ```

4. **Open browser:**
   Navigate to `http://localhost:8000`

### Manual Setup

1. Install Python 3.8 or higher
2. Install dependencies: `pip install -r requirements.txt`
3. Run: `python run.py`
4. Access dashboard at `http://localhost:8000`

## ESP32 Configuration

The ESP32 code sends data in CSV format: `ECG,IR,Red,Temperature`

**Important:** Make sure your ESP32 is configured to connect to your laptop's IP address on port 8080. Update the `laptopIP` variable in `esp32code.ino` to match your computer's IP address.

### Data Format
- **ECG**: ADC value from AD8232 (Pin 34)
- **IR**: Infrared value from MAX30102
- **Red**: Red LED value from MAX30102
- **Temperature**: Celsius from DS18B20 (Pin 4)

## Dashboard Features

### ECG Waveform
- Real-time high-frequency ECG visualization
- Zoom and pan controls
- Auto-scrolling time axis

### Vitals Panel
- **Heart Rate**: Calculated from MAX30102 IR signal using peak detection
- **SpO2**: Calculated using ratio-of-ratios method
- **Skin/Body Temperature**: Direct sensor readings
- Color-coded status indicators (Normal/Low/High)

### Vitals Trend
- Dual-axis graph showing BPM and SpO2 over time
- Last few minutes of historical data
- Interactive hover tooltips

## Troubleshooting

- **ESP32 not connecting**: Check that your laptop's IP matches the ESP32 code and firewall allows port 8080
- **No data displayed**: Verify ESP32 is sending data and check browser console for WebSocket errors
- **Dependencies error**: Make sure Python 3.8+ is installed and pip is up to date

## Project Structure

```
Esp_Healthcare_monitoring/
├── esp32code.ino          # ESP32 Arduino code
├── .env                   # Configuration file
├── requirements.txt       # Python dependencies
├── run.py                 # Main entry point
├── backend/
│   ├── main.py           # FastAPI server & TCP handler
│   ├── processors.py     # Data processing (SpO2, HR)
│   └── config.py         # Configuration loader
└── frontend/
    ├── index.html        # Dashboard page
    └── static/
        ├── css/
        │   └── style.css # Sci-fi theme styling
        └── js/
            └── dashboard.js # Real-time visualization
```
