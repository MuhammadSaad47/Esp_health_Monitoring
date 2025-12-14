# Healthcare Monitoring System - Analysis & Fix Plan

## Data Analysis from Serial Monitor

### ECG Data Analysis:
- **Without electrodes**: Values are erratic (0, 4095, random) - expected behavior
- **With electrodes**: Many packets show all zeros (0,0,0,0,0,0,0,0,0,0,0,0) - **PROBLEM**
- **Valid ECG packets**: Some show realistic values (845,157,1110,2038,4095,1011,410,685,1829,4095)
- **Issue**: ECG data is being sent but contains invalid samples (all zeros or all 4095)

### MAX30102 Data Analysis:


- **Without finger**: IR ~1100-1160, Red ~727-774 (status=0) ✅ Correct
- **With finger**: IR ~245000-247740, Red ~222000-227965 (status=1) ✅ Correct
- **Pulse variations**: Very small (5-50 units) - this is realistic for this sensor
- **Issue**: Small variations make peak detection challenging

### Temperature Data:
- Values ~20.88°C - seems reasonable for room temperature ✅

---

## Root Causes Identified

### 1. ECG Not Plotting
**Problems:**
- ESP32 sends timestamps as `millis()` (milliseconds since boot), not Unix timestamps
- Backend converts to seconds but doesn't convert to absolute time
- Frontend expects Unix timestamps in seconds
- Invalid ECG data (all zeros) is being sent to frontend
- ECG samples are sent individually but chart might not be updating properly

**Fix:**
- Convert ESP32 `millis()` timestamps to absolute Unix timestamps on backend
- Filter out invalid ECG packets (all zeros or all 4095)
- Ensure ECG data is properly formatted for Chart.js

### 2. BPM Fluctuating
**Problems:**
- MAX30102 shows very stable values with tiny pulse variations (5-50 units)
- Peak detection algorithm might be too sensitive to noise
- Not enough smoothing between HR calculations
- HR history validation might be rejecting valid values

**Fix:**
- Improve peak detection sensitivity for small variations
- Increase smoothing factor for HR stability
- Better validation of peak intervals
- Use median filtering more aggressively

### 3. SpO2 Off
**Problems:**
- AC component is very small compared to DC (5-50 units vs 245000)
- AC/DC ratio calculation might be inaccurate with such small variations
- Formula might need calibration for this specific sensor
- Signal quality check might be too strict

**Fix:**
- Improve AC component calculation (better smoothing)
- Calibrate SpO2 formula for this sensor's characteristics
- Ensure minimum AC variation threshold is appropriate
- Better DC baseline tracking

---

## Implementation Plan

### Phase 1: Fix Timestamp Handling
1. **Backend (`main.py`)**:
   - Track ESP32 connection time to convert `millis()` to Unix timestamps
   - Store connection start time when ESP32 connects
   - Convert all timestamps: `unix_timestamp = connection_start_time + (esp32_millis / 1000.0)`

### Phase 2: Fix ECG Data Processing
1. **Backend (`main.py`)**:
   - Add validation to filter invalid ECG packets:
     - Reject if all samples are 0
     - Reject if all samples are 4095 (max ADC value)
     - Reject if variation is too low (< 50 ADC units)
   - Only send valid ECG data to frontend
   - Ensure proper timestamp conversion for each sample

2. **Frontend (`dashboard.js`)**:
   - Handle missing/invalid ECG data gracefully
   - Show "No signal" when ECG is invalid
   - Ensure chart updates even with gaps in data

### Phase 3: Fix Heart Rate Detection
1. **Backend (`processors.py`)**:
   - Adjust peak detection for small variations:
     - Lower threshold for peak detection (currently 0.3 * std, might need 0.2)
     - Increase minimum peak interval validation
   - Improve smoothing:
     - Increase smoothing factor from 0.7 to 0.85 for small changes
     - Use longer history for median calculation
   - Better signal quality validation:
     - Check for meaningful pulse variations (not just noise)
     - Require minimum number of valid peaks before reporting HR

### Phase 4: Fix SpO2 Calculation
1. **Backend (`processors.py`)**:
   - Improve AC component calculation:
     - Use longer buffer for AC smoothing (increase from 20 to 30)
     - Better DC baseline tracking (slower adaptation)
   - Calibrate SpO2 formula:
     - Current: `spo2 = 110.0 - 25.0 * R`
     - Test and adjust coefficients based on actual sensor data
   - Improve signal quality check:
     - Ensure AC variation is meaningful before calculating SpO2
     - Better validation of R value range

### Phase 5: Testing & Validation
1. Test with actual sensor data
2. Verify ECG plotting works
3. Verify BPM is stable
4. Verify SpO2 is accurate
5. Test edge cases (no finger, no electrodes)

---

## Files to Modify

1. **`backend/main.py`**:
   - Add ESP32 connection time tracking
   - Fix timestamp conversion
   - Add ECG data validation
   - Filter invalid ECG packets

2. **`backend/processors.py`**:
   - Improve HR detection algorithm
   - Improve SpO2 calculation
   - Better signal quality checks
   - More aggressive smoothing

3. **`frontend/static/js/dashboard.js`**:
   - Handle invalid ECG data
   - Better error handling
   - Ensure chart updates properly

---

## Expected Outcomes

After fixes:
- ✅ ECG waveform displays correctly with valid data
- ✅ BPM shows stable values (fluctuations < 5 BPM)
- ✅ SpO2 shows realistic values (95-100% range)
- ✅ Invalid data is filtered out
- ✅ Timestamps are correct and consistent

---

## Notes

- ESP32 sends data at: ECG 250Hz, MAX30102 100Hz, Temp 1Hz
- MAX30102 values are much higher than typical (245000 vs typical 50000-100000)
- Pulse variations are very small (5-50 units) - this is normal for this sensor
- Need to handle edge cases: no finger, no electrodes, poor signal quality
