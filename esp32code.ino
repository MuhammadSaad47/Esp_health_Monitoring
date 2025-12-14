// -----------------------------------------------------------
//   ESP32 HEALTH MONITORING - MEDICAL GRADE OPTIMIZED VERSION
//   MAX30102 + DS18B20 + AD8232 + WiFi TCP Sender
//   Independent sampling rates with edge case detection
//   ECG: 250-500 Hz | MAX30102: 100 Hz | Temp: 1-2 Hz
// -----------------------------------------------------------

#include <WiFi.h>
#include <Wire.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include "MAX30105.h"
#include "driver/timer.h"

// -----------------------------
// WiFi CONFIG
// -----------------------------
const char* ssid     = "Tenda_1DF6A8";
const char* password = "netronix";

WiFiClient client;
const char* laptopIP = "10.1.146.157";
int port = 8080;

// -----------------------------
// DS18B20 Temperature (Pin 4)
// -----------------------------
#define DS_PIN 4
OneWire oneWire(DS_PIN);
DallasTemperature tempSensor(&oneWire);

float tempC = 0.0;
unsigned long lastTempRead = 0;
const unsigned long TEMP_READ_INTERVAL = 1000; // Read temp every 1000ms (1 Hz)

// -----------------------------
// AD8232 ECG (Pin 34)
// -----------------------------
#define ECG_PIN 34

// ECG sampling configuration
#define ECG_SAMPLE_RATE_HZ 250  // 250 Hz for smooth waveform
#define ECG_SAMPLE_INTERVAL_US (1000000 / ECG_SAMPLE_RATE_HZ)  // 4000 microseconds

volatile int ecgVal = 0;
volatile unsigned long ecgTimestamp = 0;
volatile bool ecgDataReady = false;
volatile int ecgBuffer[10];  // Buffer for batch sending
volatile int ecgBufferIndex = 0;

// ECG edge case detection
int ecgBaseline = 0;
int ecgMin = 4095;
int ecgMax = 0;
unsigned long lastEcgVariationCheck = 0;
bool ecgElectrodesConnected = true;

// -----------------------------
// MAX30102
// -----------------------------
MAX30105 sensor;

uint32_t irRaw = 0;
uint32_t redRaw = 0;
bool sensorDataReady = false;

// MAX30102 edge case detection thresholds
#define MAX30102_IR_THRESHOLD 50000   // Below this = no finger
#define MAX30102_RED_THRESHOLD 50000
bool max30102FingerDetected = false;

// -----------------------------
// ECG TIMER INTERRUPT HANDLER
// -----------------------------
void IRAM_ATTR onECGTimer() {
  ecgVal = analogRead(ECG_PIN);
  ecgTimestamp = micros();
  ecgBuffer[ecgBufferIndex] = ecgVal;
  ecgBufferIndex++;
  
  if (ecgBufferIndex >= 10) {
    ecgDataReady = true;
    ecgBufferIndex = 0;
  }
}

// -----------------------------
// SETUP
// -----------------------------
void setup() {
  Serial.begin(921600);

  WiFi.begin(ssid, password);
  int wifiTimeout = 0;
  while (WiFi.status() != WL_CONNECTED && wifiTimeout < 30) {
    delay(200);
    Serial.print(".");
    wifiTimeout++;
  }

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("\nWiFi Connection Failed!");
    while(1) delay(1000);
  }

  Serial.println("\nWiFi Connected!");
  Serial.print("ESP32 IP: ");
  Serial.println(WiFi.localIP());

  tempSensor.begin();
  tempSensor.setWaitForConversion(false);

  analogReadResolution(12);
  
  // Initialize ECG baseline
  for (int i = 0; i < 100; i++) {
    ecgBaseline += analogRead(ECG_PIN);
    delay(1);
  }
  ecgBaseline /= 100;

  // Setup ECG timer interrupt for 250 Hz sampling
  hw_timer_t * timer = NULL;
  timer = timerBegin(0, 80, true);  // Timer 0, prescaler 80 (1MHz), count up
  timerAttachInterrupt(timer, &onECGTimer, true);
  timerAlarmWrite(timer, ECG_SAMPLE_INTERVAL_US, true);  // 4000 microseconds = 250 Hz
  timerAlarmEnable(timer);

  if (!sensor.begin(Wire, I2C_SPEED_FAST)) {
    Serial.println("MAX30102 NOT FOUND!");
    while (1) delay(1000);
  }

  // ----------- OPTIMIZED SAMPLE RATE FOR HEART RATE DETECTION -----------
  // 100 Hz is optimal for HR/SpO2 (1000 Hz is too fast and causes fluctuations)
  // Parameters: LED_PA, sampleAverage, ledMode, sampleRate, pulseWidth, adcRange
  sensor.setup(0xFF, 4, 2, 100, 411, 16384);   // 100 Hz sample speed (optimal for HR)
  // --------------------------------------------------------

  // ----------- OPTIMIZED LED BRIGHTNESS FOR BETTER SIGNAL -----------
  sensor.setPulseAmplitudeRed(0x1F);  // Slightly increased for better signal
  sensor.setPulseAmplitudeIR(0x1F);   // Slightly increased for better signal
  // -------------------------------------------------------

  // Request initial temperature reading
  tempSensor.requestTemperatures();
  tempC = tempSensor.getTempCByIndex(0);

  Serial.println("System Ready - Medical Grade Real-Time Mode!");
  Serial.println("ECG: 250 Hz | MAX30102: 100 Hz | Temp: 1 Hz");
  Serial.println("Sending data to laptop and Serial...");
}

// -----------------------------
// EDGE CASE DETECTION FUNCTIONS
// -----------------------------
void checkECGStatus() {
  unsigned long currentMillis = millis();
  if (currentMillis - lastEcgVariationCheck >= 2000) {  // Check every 2 seconds
    int variation = ecgMax - ecgMin;
    
    // If variation is very low (< 100 ADC units), likely no electrodes
    if (variation < 100) {
      ecgElectrodesConnected = false;
    } else {
      ecgElectrodesConnected = true;
    }
    
    // Reset min/max for next check
    ecgMin = 4095;
    ecgMax = 0;
    lastEcgVariationCheck = currentMillis;
  }
  
  // Update min/max for variation detection
  if (ecgVal < ecgMin) ecgMin = ecgVal;
  if (ecgVal > ecgMax) ecgMax = ecgVal;
}

void checkMAX30102Status() {
  // Check if finger is present based on IR and Red values
  if (irRaw < MAX30102_IR_THRESHOLD || redRaw < MAX30102_RED_THRESHOLD) {
    max30102FingerDetected = false;
  } else {
    max30102FingerDetected = true;
  }
}

// -----------------------------
// SEND DATA PACKET
// -----------------------------
void sendPacket(String packetType, String data) {
  // Maintain TCP connection
  if (!client.connected()) {
    client.connect(laptopIP, port);
  }

  if (client.connected()) {
    client.print(packetType + "," + data + "\n");
  }
  Serial.print(packetType + "," + data + "\n");
}

// -----------------------------
// MAIN LOOP - OPTIMIZED FOR REAL-TIME PARALLEL SAMPLING
// -----------------------------
void loop() {
  unsigned long currentMillis = millis();
  
  // Send ECG data independently when buffer is ready (250 Hz)
  if (ecgDataReady) {
    noInterrupts();
    String ecgData = String(millis()) + ",";  // Timestamp
    for (int i = 0; i < 10; i++) {
      ecgData += String(ecgBuffer[i]);
      if (i < 9) ecgData += ",";
    }
    ecgData += "," + String(ecgElectrodesConnected ? "1" : "0");  // Status flag
    interrupts();
    
    sendPacket("ECG", ecgData);
    ecgDataReady = false;
    
    // Check ECG status for edge cases
    checkECGStatus();
  }

  // Check MAX30102 sensor (100 Hz - controlled by sensor.available())
  sensor.check();
  if (sensor.available()) {
    irRaw = sensor.getIR();
    redRaw = sensor.getRed();
    sensor.nextSample();
    sensorDataReady = true;
    
    // Check MAX30102 status for edge cases
    checkMAX30102Status();
  }

  // Send MAX30102 data packet when ready
  if (sensorDataReady) {
    String max30102Data = String(millis()) + "," +  // Timestamp
                          String(irRaw) + "," +
                          String(redRaw) + "," +
                          String(max30102FingerDetected ? "1" : "0");  // Status flag
    
    sendPacket("MAX30102", max30102Data);
    sensorDataReady = false;
  }

  // Read temperature less frequently (every 1000ms = 1 Hz)
  if (currentMillis - lastTempRead >= TEMP_READ_INTERVAL) {
    tempSensor.requestTemperatures();
    tempC = tempSensor.getTempCByIndex(0);
    
    // Send temperature data
    String tempData = String(millis()) + "," +  // Timestamp
                      String(tempC, 2) + "," +
                      String(tempC, 2);  // Both skin and body temp (same sensor)
    
    sendPacket("TEMP", tempData);
    lastTempRead = currentMillis;
  }
  
  // Small delay to prevent watchdog issues
  delay(1);
}
