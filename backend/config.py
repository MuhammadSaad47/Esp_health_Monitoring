"""Configuration loader for the healthcare monitoring system."""
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Application configuration."""
    
    # TCP Server Configuration (ESP32 connects here)
    ESP32_TCP_PORT = int(os.getenv("ESP32_TCP_PORT", 8080))
    HOST = os.getenv("HOST", "0.0.0.0")
    
    # WebSocket Configuration
    WEBSOCKET_PORT = int(os.getenv("WEBSOCKET_PORT", 8000))
    
    # Data Buffer Configuration
    DATA_BUFFER_SIZE = int(os.getenv("DATA_BUFFER_SIZE", 3000))
    
    # ECG Configuration
    ECG_SAMPLE_RATE = 250  # Hz (from ESP32 setup - timer interrupt based)
    
    # Vitals Ranges
    HR_MIN_NORMAL = 60
    HR_MAX_NORMAL = 100
    SPO2_MIN_NORMAL = 95
    SPO2_MAX_NORMAL = 100
    TEMP_MIN_NORMAL = 36.0
    TEMP_MAX_NORMAL = 37.5



