"""FastAPI backend for healthcare monitoring dashboard."""
import asyncio
import socket
import threading
import json
import queue
from collections import deque
from typing import List, Dict
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import time

from backend.config import Config
from backend.processors import DataProcessor

app = FastAPI(title="Healthcare Monitoring Dashboard")

# Global data storage
data_buffer = deque(maxlen=Config.DATA_BUFFER_SIZE)
latest_data = {
    "ecg": None,
    "ir": None,
    "red": None,
    "temperature": None,
    "spo2": None,
    "heart_rate": None,
    "timestamp": None,
    "signal_quality": False,
    "ecg_connected": False,
    "max30102_connected": False
}
processor = DataProcessor(buffer_size=100)
connected_clients: List[WebSocket] = []
tcp_server_running = False
data_queue = queue.Queue()

# Separate buffers for each sensor type
ecg_buffer = deque(maxlen=1000)  # Store raw ECG samples
max30102_buffer = deque(maxlen=100)  # Store MAX30102 samples

# ESP32 connection tracking for timestamp conversion
esp32_connection_start_time = None  # Unix timestamp when ESP32 connected
esp32_first_millis = None  # First millis() value received from ESP32

# Mount static files
app.mount("/static", StaticFiles(directory="frontend/static"), name="static")

def validate_ecg_samples(samples: List[int]) -> bool:
    """
    Validate ECG samples - allow noise when disconnected, reject only completely invalid packets.
    When electrodes are disconnected, we want to show rough waveform (noise).
    When connected, we want to show proper ECG signal.
    """
    if not samples or len(samples) == 0:
        return False
    
    # Reject ONLY if ALL samples are exactly the same value (0 or 4095)
    # This indicates a completely dead/floating input
    if all(s == 0 for s in samples):
        return False
    
    if all(s == 4095 for s in samples):
        return False
    
    # Allow packets with ANY variation - even small variations indicate some signal/noise
    # This allows:
    # - Rough waveforms (noise) when electrodes are disconnected
    # - Proper ECG signals when electrodes are connected
    # We only reject completely flat lines (all same value)
    
    return True

def convert_esp32_timestamp(esp32_millis: int) -> float:
    """Convert ESP32 millis() timestamp to Unix timestamp in seconds."""
    global esp32_connection_start_time, esp32_first_millis
    
    current_unix_time = time.time()
    
    # On first packet, establish baseline
    if esp32_connection_start_time is None or esp32_first_millis is None:
        esp32_connection_start_time = current_unix_time
        esp32_first_millis = esp32_millis
        return current_unix_time
    
    # Calculate elapsed time since connection
    elapsed_esp32_ms = esp32_millis - esp32_first_millis
    elapsed_esp32_seconds = elapsed_esp32_ms / 1000.0
    
    # Convert to Unix timestamp
    unix_timestamp = esp32_connection_start_time + elapsed_esp32_seconds
    
    return unix_timestamp

def parse_packet(data_line: str) -> Dict:
    """Parse packet from ESP32: PACKET_TYPE,timestamp,data1,data2,...,status"""
    try:
        parts = data_line.strip().split(',')
        if len(parts) < 2:
            return None
        
        packet_type = parts[0].strip()
        esp32_millis = int(parts[1]) if len(parts) > 1 else int(time.time() * 1000)
        # Convert ESP32 millis() to Unix timestamp
        timestamp = convert_esp32_timestamp(esp32_millis)
        
        if packet_type == "ECG":
            # Format: ECG,timestamp,ecg1,ecg2,...,ecg10,status
            if len(parts) >= 12:  # type + timestamp + 10 samples + status
                ecg_samples = [int(parts[i]) for i in range(2, 12)]
                status = int(parts[12]) if len(parts) > 12 else 1
                
                # Validate ECG samples - only return valid packets
                if validate_ecg_samples(ecg_samples):
                    return {
                        "type": "ECG",
                        "timestamp": timestamp,
                        "samples": ecg_samples,
                        "status": status
                    }
                # Invalid ECG packet - return None to skip it
                return None
        
        elif packet_type == "MAX30102":
            # Format: MAX30102,timestamp,ir,red,status
            if len(parts) >= 5:
                return {
                    "type": "MAX30102",
                    "timestamp": timestamp,  # Already converted to Unix timestamp
                    "ir": int(parts[2]),
                    "red": int(parts[3]),
                    "status": int(parts[4])
                }
        
        elif packet_type == "TEMP":
            # Format: TEMP,timestamp,skin_temp,body_temp
            if len(parts) >= 4:
                return {
                    "type": "TEMP",
                    "timestamp": timestamp,  # Already converted to Unix timestamp
                    "skin_temp": float(parts[2]),
                    "body_temp": float(parts[3])
                }
        
    except (ValueError, IndexError) as e:
        print(f"Error parsing packet: {e}, line: {data_line[:100]}")
    return None

def tcp_server_thread():
    """TCP server thread to receive data from ESP32."""
    global latest_data, data_buffer, tcp_server_running, ecg_buffer, max30102_buffer
    
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        server_socket.bind((Config.HOST, Config.ESP32_TCP_PORT))
        server_socket.listen(1)
        print(f"TCP Server listening on {Config.HOST}:{Config.ESP32_TCP_PORT}")
        tcp_server_running = True
        
        while tcp_server_running:
            try:
                client_socket, address = server_socket.accept()
                print(f"ESP32 connected from {address}")
                
                # Reset connection tracking for new ESP32 connection
                global esp32_connection_start_time, esp32_first_millis
                esp32_connection_start_time = None
                esp32_first_millis = None
                
                buffer = ""
                while tcp_server_running:
                    data = client_socket.recv(1024).decode('utf-8', errors='ignore')
                    if not data:
                        break
                    
                    buffer += data
                    
                    # Process complete lines
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        if line.strip():
                            packet = parse_packet(line)
                            if packet:
                                handle_packet(packet)
                
                print(f"ESP32 disconnected from {address}")
                client_socket.close()
                
            except Exception as e:
                print(f"TCP server error: {e}")
                if 'client_socket' in locals():
                    client_socket.close()
                time.sleep(1)
                
    except Exception as e:
        print(f"Failed to start TCP server: {e}")
    finally:
        server_socket.close()
        tcp_server_running = False

def handle_packet(packet: Dict):
    """Handle different packet types and update latest_data."""
    global latest_data, data_buffer, ecg_buffer, max30102_buffer
    
    current_time = time.time()
    
    if packet["type"] == "ECG":
        # Process ECG batch (10 samples)
        # Timestamp is already in Unix seconds (converted in parse_packet)
        timestamp = packet["timestamp"]
        samples = packet["samples"]
        status = packet["status"]
        
        # Store each ECG sample with timestamp
        sample_interval = 1.0 / 250.0  # 250 Hz = 4ms per sample
        for i, sample in enumerate(samples):
            sample_time = timestamp + (i * sample_interval)
            ecg_buffer.append({
                "ecg": sample,
                "timestamp": sample_time
            })
            
            # Update latest ECG
            latest_data["ecg"] = sample
            latest_data["ecg_connected"] = bool(status)
            latest_data["timestamp"] = sample_time
            
            # Send individual ECG samples for real-time display
            processed = {
                "ecg": sample,
                "timestamp": sample_time,
                "ecg_connected": bool(status),
                "ir": latest_data.get("ir"),
                "red": latest_data.get("red"),
                "temperature": latest_data.get("temperature"),
                "spo2": latest_data.get("spo2"),
                "heart_rate": latest_data.get("heart_rate"),
                "signal_quality": latest_data.get("signal_quality", False)
            }
            
            try:
                data_queue.put_nowait(processed)
            except queue.Full:
                pass
    
    elif packet["type"] == "MAX30102":
        # Process MAX30102 data
        # Timestamp is already in Unix seconds (converted in parse_packet)
        timestamp = packet["timestamp"]
        ir = packet["ir"]
        red = packet["red"]
        status = packet["status"]
        
        # Store in buffer
        max30102_buffer.append({
            "ir": ir,
            "red": red,
            "timestamp": timestamp,
            "status": status
        })
        
        # Process with DataProcessor to get HR and SpO2
        processed = processor.process_data(
            latest_data.get("ecg", 0),  # Use latest ECG if available
            ir,
            red,
            latest_data.get("temperature", 0.0)  # Use latest temp if available
        )
        
        # Update latest data
        latest_data["ir"] = ir
        latest_data["red"] = red
        latest_data["spo2"] = processed.get("spo2")
        latest_data["heart_rate"] = processed.get("heart_rate")
        latest_data["signal_quality"] = processed.get("signal_quality", False)
        latest_data["max30102_connected"] = bool(status)
        latest_data["timestamp"] = timestamp
        
        # Create combined data packet
        combined_data = {
            "ecg": latest_data.get("ecg"),
            "ir": ir,
            "red": red,
            "temperature": latest_data.get("temperature"),
            "spo2": processed.get("spo2"),
            "heart_rate": processed.get("heart_rate"),
            "timestamp": timestamp,
            "signal_quality": processed.get("signal_quality", False),
            "ecg_connected": latest_data.get("ecg_connected", False),
            "max30102_connected": bool(status)
        }
        
        # Add to buffer
        data_buffer.append(combined_data)
        
        # Queue for broadcast
        try:
            data_queue.put_nowait(combined_data)
        except queue.Full:
            pass
    
    elif packet["type"] == "TEMP":
        # Process temperature data
        # Timestamp is already in Unix seconds (converted in parse_packet)
        timestamp = packet["timestamp"]
        temperature = packet["skin_temp"]  # Use skin temp (same as body temp from same sensor)
        
        # Update latest data
        latest_data["temperature"] = temperature
        latest_data["timestamp"] = timestamp
        
        # Create combined data packet
        combined_data = {
            "ecg": latest_data.get("ecg"),
            "ir": latest_data.get("ir"),
            "red": latest_data.get("red"),
            "temperature": temperature,
            "spo2": latest_data.get("spo2"),
            "heart_rate": latest_data.get("heart_rate"),
            "timestamp": timestamp,
            "signal_quality": latest_data.get("signal_quality", False),
            "ecg_connected": latest_data.get("ecg_connected", False),
            "max30102_connected": latest_data.get("max30102_connected", False)
        }
        
        # Queue for broadcast
        try:
            data_queue.put_nowait(combined_data)
        except queue.Full:
            pass

async def broadcast_to_clients(data: Dict):
    """Broadcast data to all connected WebSocket clients."""
    if connected_clients:
        message = json.dumps(data)
        disconnected = []
        
        for client in connected_clients:
            try:
                await client.send_text(message)
            except:
                disconnected.append(client)
        
        # Remove disconnected clients
        for client in disconnected:
            if client in connected_clients:
                connected_clients.remove(client)

async def process_data_queue():
    """Background task to process data queue and broadcast to WebSocket clients."""
    while True:
        try:
            # Get data from queue (non-blocking)
            try:
                data = data_queue.get_nowait()
                await broadcast_to_clients(data)
            except queue.Empty:
                await asyncio.sleep(0.01)  # Small delay if queue is empty
        except Exception as e:
            print(f"Error processing data queue: {e}")
            await asyncio.sleep(0.1)

@app.on_event("startup")
async def startup_event():
    """Start TCP server thread and data queue processor on startup."""
    thread = threading.Thread(target=tcp_server_thread, daemon=True)
    thread.start()
    
    # Start background task to process data queue
    asyncio.create_task(process_data_queue())
    
    print("FastAPI server started. Waiting for ESP32 connection...")

@app.get("/")
async def read_root():
    """Serve the main dashboard page."""
    return FileResponse("frontend/index.html")

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time data streaming."""
    await websocket.accept()
    connected_clients.append(websocket)
    print(f"WebSocket client connected. Total clients: {len(connected_clients)}")
    
    try:
        # Send initial data if available
        if latest_data:
            await websocket.send_text(json.dumps(latest_data))
        
        # Keep connection alive
        while True:
            await asyncio.sleep(1)
            # Connection will be closed if client disconnects
            
    except WebSocketDisconnect:
        if websocket in connected_clients:
            connected_clients.remove(websocket)
        print(f"WebSocket client disconnected. Total clients: {len(connected_clients)}")

@app.get("/api/data")
async def get_latest_data():
    """REST endpoint to get latest vitals data."""
    return latest_data if latest_data else {}

@app.get("/api/trends")
async def get_trends(limit: int = 300):
    """Get trend data for visualization."""
    trends = list(data_buffer)[-limit:] if len(data_buffer) > limit else list(data_buffer)
    return {
        "data": trends,
        "count": len(trends)
    }

@app.get("/api/status")
async def get_status():
    """Get server status."""
    return {
        "tcp_server_running": tcp_server_running,
        "connected_clients": len(connected_clients),
        "data_buffer_size": len(data_buffer),
        "latest_data_available": bool(latest_data)
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=Config.HOST, port=Config.WEBSOCKET_PORT)

