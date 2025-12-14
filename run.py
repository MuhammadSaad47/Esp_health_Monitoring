"""Main entry point for the Healthcare Monitoring Dashboard."""
import uvicorn
from backend.config import Config

if __name__ == "__main__":
    print("=" * 60)
    print("Healthcare Monitoring Dashboard")
    print("=" * 60)
    print(f"TCP Server: Listening on {Config.HOST}:{Config.ESP32_TCP_PORT}")
    print(f"Web Dashboard: http://localhost:{Config.WEBSOCKET_PORT}")
    print(f"WebSocket: ws://localhost:{Config.WEBSOCKET_PORT}/ws")
    print("=" * 60)
    print("\nWaiting for ESP32 connection...")
    print("Open your browser to view the dashboard.\n")
    
    uvicorn.run(
        "backend.main:app",
        host=Config.HOST,
        port=Config.WEBSOCKET_PORT,
        reload=False,
        log_level="info"
    )



