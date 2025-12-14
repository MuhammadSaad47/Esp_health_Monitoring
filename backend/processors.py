"""Data processing functions for healthcare sensors - Real-time optimized with signal quality validation."""
import numpy as np
from collections import deque
from typing import Optional
import time

class DataProcessor:
    """Processes raw sensor data to extract vitals with real-time responsiveness and signal quality validation."""
    
    def __init__(self, buffer_size: int = 50):  # Reduced buffer for faster response
        self.ir_buffer = deque(maxlen=buffer_size)
        self.red_buffer = deque(maxlen=buffer_size)
        self.ecg_buffer = deque(maxlen=buffer_size)
        self.timestamp_buffer = deque(maxlen=buffer_size)
        
        # Heart rate detection - optimized for real-time
        self.peak_times = deque(maxlen=15)  # Keep more peaks for validation
        self.last_hr = None
        self.hr_stable_count = 0
        self.hr_history = deque(maxlen=20)  # Longer history for better consistency
        self.last_peak_time = 0  # Track last peak time to prevent rapid false peaks
        
        # SpO2 calculation - AC/DC components
        self.ir_dc = None
        self.red_dc = None
        self.ir_ac_buffer = deque(maxlen=30)  # Longer buffer for better AC smoothing
        self.red_ac_buffer = deque(maxlen=30)
        
        # Signal quality thresholds - BASED ON ACTUAL SENSOR DATA
        # No finger: IR ~200, Red ~300
        # With finger: IR ~29500-29600, Red ~26200-26300 (with small pulse variations ~5-50 units)
        self.NO_FINGER_IR_MAX = 1000  # Below this = no finger (much lower than finger values)
        self.NO_FINGER_RED_MAX = 1000  # Below this = no finger
        self.MIN_FINGER_IR = 10000  # Above this = finger likely present (actual values are ~29500)
        self.MIN_AC_VARIATION = 2  # Minimum AC variation for pulse detection (lowered for better sensitivity)
        self.MIN_PEAK_AMPLITUDE = 2  # Minimum peak amplitude (lowered for small variations)
        self.MIN_PEAK_INTERVAL = 0.35  # Minimum time between peaks (0.35s = 171 BPM max, allows higher HR)
        
    def check_signal_quality(self, ir_value: int, red_value: int) -> bool:
        """
        Check if signal quality is good enough for accurate readings.
        Based on actual sensor data patterns:
        - No finger: IR ~200-202, Red ~302-305 (low, stable)
        - With finger: IR ~29500-29600, Red ~26200-26300 (higher, with pulse variations)
        """
        # Clear no-finger detection: very low values
        if ir_value < self.NO_FINGER_IR_MAX and red_value < self.NO_FINGER_RED_MAX:
            return False
        
        # Finger likely present: values are above no-finger threshold
        if ir_value >= self.MIN_FINGER_IR:
            # Check if we have enough samples to evaluate variation
            if len(self.ir_buffer) < 8:
                return True  # Not enough data yet, but values look good
            
            # Calculate signal variation in recent samples
            recent_ir = list(self.ir_buffer)[-8:] + [ir_value]
            recent_red = list(self.red_buffer)[-8:] + [red_value]
            
            if len(recent_ir) >= 5:
                ir_std = np.std(recent_ir)
                red_std = np.std(recent_red)
                
                # For this sensor, need meaningful variation (not just noise)
                # With values ~29500, std should be at least 5-10 for valid pulse
                if ir_std >= self.MIN_AC_VARIATION or red_std >= self.MIN_AC_VARIATION:
                    return True
        
        # Borderline case - might be transitioning
        return False
    
    def calculate_spo2_improved(self, ir_value: int, red_value: int) -> Optional[float]:
        """
        Calculate SpO2 using proper AC/DC component analysis.
        Adapted for actual sensor data patterns (values ~29500 for IR, ~26200 for Red).
        """
        # Signal quality check
        if not self.check_signal_quality(ir_value, red_value):
            return None
            
        if ir_value == 0 or red_value == 0:
            return None
        
        # Update DC components (baseline) using exponential moving average
        if self.ir_dc is None:
            self.ir_dc = float(ir_value)
            self.red_dc = float(red_value)
        else:
            # Smooth DC with alpha = 0.995 (even slower adaptation for very stable baseline)
            self.ir_dc = 0.995 * self.ir_dc + 0.005 * ir_value
            self.red_dc = 0.995 * self.red_dc + 0.005 * red_value
        
        # Calculate AC component (variation from DC)
        ir_ac = abs(ir_value - self.ir_dc)
        red_ac = abs(red_value - self.red_dc)
        
        # Store AC values for smoothing
        self.ir_ac_buffer.append(ir_ac)
        self.red_ac_buffer.append(red_ac)
        
        if len(self.ir_ac_buffer) < 12:  # Need more samples for stable calculation with small variations
            return None
        
        # Calculate average AC components
        avg_ir_ac = np.mean(list(self.ir_ac_buffer))
        avg_red_ac = np.mean(list(self.red_ac_buffer))
        
        # Validate AC components are meaningful (lowered threshold for small variations)
        if avg_ir_ac < (self.MIN_AC_VARIATION * 0.8) or avg_red_ac < (self.MIN_AC_VARIATION * 0.8):
            return None
        
        # Avoid division by zero
        if avg_ir_ac == 0 or self.ir_dc == 0:
            return None
        
        # Calculate ratio of ratios (R value)
        # R = (Red_AC/Red_DC) / (IR_AC/IR_DC)
        red_ratio = avg_red_ac / self.red_dc if self.red_dc > 0 else 0
        ir_ratio = avg_ir_ac / self.ir_dc if self.ir_dc > 0 else 0
        
        if ir_ratio == 0:
            return None
        
        R = red_ratio / ir_ratio
        
        # SpO2 calculation formula for MAX30102
        # Calibrated for this specific sensor with high baseline values (~245000 IR, ~222000 Red)
        # Standard formula: SpO2 = 110 - 25 * R
        # For this sensor, R typically ranges from 0.7-1.3 for normal SpO2 (95-100%)
        # Adjusted coefficients for better accuracy with this sensor's characteristics
        spo2 = 110.0 - 25.0 * R
        
        # Additional calibration adjustment based on R value range
        # For typical R values (0.7-1.3), this should give 95-100% SpO2
        if R < 0.4 or R > 1.6:
            # Out of normal range - might be invalid or poor signal
            return None
        
        # Clamp to valid physiological range (70-100%)
        spo2 = max(70.0, min(100.0, spo2))
        
        return round(spo2, 1)
    
    def detect_heart_rate_fast(self, ir_value: int, red_value: int, timestamp: float) -> Optional[float]:
        """
        Fast, real-time heart rate detection adapted for actual sensor data.
        Sensor shows: IR ~29500-29600 with small variations (5-50 units) when finger present.
        Uses multiple peak validation to prevent outliers.
        """
        # Add data to buffer
        self.ir_buffer.append(ir_value)
        self.red_buffer.append(red_value)  # Track red value for signal quality
        self.timestamp_buffer.append(timestamp)
        
        # Need minimum samples for detection
        if len(self.ir_buffer) < 15:  # Need more samples for stable detection with small variations
            return None
        
        # Check signal quality - if poor, clear last HR and return None
        if not self.check_signal_quality(ir_value, red_value):
            self.last_hr = None  # Clear last HR when signal is lost
            self.peak_times.clear()  # Clear peak history
            return None
        
        # Convert to array for processing
        ir_array = np.array(self.ir_buffer)
        
        # Remove DC component to find peaks more accurately
        ir_mean = np.mean(ir_array)
        ir_normalized = ir_array - ir_mean
        
        # Calculate signal strength (standard deviation)
        signal_std = np.std(ir_normalized)
        
        # For this sensor, std should be at least 1-3 for meaningful pulse
        # Lower threshold to be more sensitive to small variations
        if signal_std < 1.0:  # Further reduced threshold for small pulse variations
            # If we had a valid HR recently, return it
            if self.last_hr is not None:
                time_since_last = timestamp - (self.timestamp_buffer[-1] if self.timestamp_buffer else timestamp)
                if time_since_last < 5.0:  # Keep last HR longer
                    return round(self.last_hr, 0)
            return None
        
        # Use window for peak detection
        window = 3  # Slightly larger window for more stable detection
        
        # Dynamic threshold - lower for better sensitivity to small variations
        threshold = max(signal_std * 0.2, 0.8)  # Even lower threshold (0.2 instead of 0.3, min 0.8)
        
        # Find peaks - more sensitive detection
        peaks = []
        peak_indices = []  # Store peak indices separately from timestamps
        
        for i in range(window, len(ir_normalized) - window):
            # Check if current point is a local maximum
            is_peak = (ir_normalized[i] > ir_normalized[i-1] and 
                      ir_normalized[i] > ir_normalized[i+1])
            
            # Peak must be above threshold
            if is_peak and ir_normalized[i] > threshold:
                # Verify it's a significant peak in the wider context
                if (ir_normalized[i] > ir_normalized[i-window] and
                    ir_normalized[i] > ir_normalized[i+window]):
                    # Check minimum time since last peak using actual timestamps
                    peak_time = self.timestamp_buffer[i] if i < len(self.timestamp_buffer) else timestamp
                    
                    if len(peak_indices) == 0:
                        # First peak, always add
                        peaks.append(i)
                        peak_indices.append(i)
                        self.peak_times.append(peak_time)
                    else:
                        # Check time interval from last peak
                        last_peak_time = self.peak_times[-1] if self.peak_times else 0
                        time_since_last_peak = peak_time - last_peak_time
                        
                        if time_since_last_peak >= self.MIN_PEAK_INTERVAL:
                            peaks.append(i)
                            peak_indices.append(i)
                            self.peak_times.append(peak_time)
        
        # Need at least 2 peaks for reliable detection
        if len(peaks) < 2:
            # If we had a valid HR recently, return it
            if self.last_hr is not None:
                time_since_last = timestamp - (self.timestamp_buffer[-1] if self.timestamp_buffer else timestamp)
                if time_since_last < 5.0:  # Keep last HR longer
                    return round(self.last_hr, 0)
            return None
        
        # Use multiple peak intervals for validation
        # Calculate BPM from multiple intervals and take median (more stable)
        intervals = []
        for i in range(len(peaks) - 1):
            peak1_idx = peaks[i]
            peak2_idx = peaks[i + 1]
            
            if peak2_idx < len(self.timestamp_buffer) and peak1_idx < len(self.timestamp_buffer):
                time_diff = self.timestamp_buffer[peak2_idx] - self.timestamp_buffer[peak1_idx]
                
                # Validate time difference (40-200 BPM range)
                if 0.3 <= time_diff <= 1.5:  # 40 to 200 BPM
                    bpm = 60.0 / time_diff
                    if 40 <= bpm <= 200:  # Additional validation
                        intervals.append(bpm)
        
        if len(intervals) == 0:
            # If we had a valid HR recently, return it
            if self.last_hr is not None:
                time_since_last = timestamp - (self.timestamp_buffer[-1] if self.timestamp_buffer else timestamp)
                if time_since_last < 3.0:
                    return round(self.last_hr, 0)
            return None
        
        # Use median of intervals (more robust than mean, rejects outliers)
        bpm = np.median(intervals)
        
        # Very aggressive smoothing and outlier rejection for stability
        if self.last_hr is not None:
            # Store in history
            self.hr_history.append(bpm)
            
            # If change is too drastic, heavily smooth (more aggressive)
            if abs(bpm - self.last_hr) > 10:  # Large change threshold
                # Large change - heavily weight previous value (97% previous)
                bpm = 0.97 * self.last_hr + 0.03 * bpm
            elif abs(bpm - self.last_hr) > 6:
                # Medium change - moderate smoothing (90% previous)
                bpm = 0.90 * self.last_hr + 0.10 * bpm
            elif abs(bpm - self.last_hr) > 3:
                # Small-medium change - light smoothing (85% previous)
                bpm = 0.85 * self.last_hr + 0.15 * bpm
            else:
                # Small change - minimal smoothing (80% previous)
                bpm = 0.80 * self.last_hr + 0.20 * bpm
            
            # Additional consistency check with history (reject outliers)
            if len(self.hr_history) >= 5:
                hr_median = np.median(list(self.hr_history))
                hr_std = np.std(list(self.hr_history))
                
                # If current BPM is more than 1.2 standard deviations from history median, reject it
                if abs(bpm - hr_median) > 1.2 * hr_std and hr_std > 0:
                    # Outlier detected - use history median instead (very aggressive)
                    bpm = 0.97 * hr_median + 0.03 * bpm
                # Also check if std is too high (too much variation) - use median
                elif hr_std > 8:  # If variation is too high, trust median more
                    bpm = 0.95 * hr_median + 0.05 * bpm
        else:
            self.hr_history.append(bpm)
        
        self.last_hr = bpm
        
        # Final clamp to physiological range
        bpm = max(40, min(200, bpm))
        
        return round(bpm, 0)
    
    def process_data(self, ecg: int, ir: int, red: int, temperature: float) -> dict:
        """
        Process raw sensor data and return calculated vitals.
        Optimized for actual sensor data patterns.
        
        Args:
            ecg: ECG ADC value
            ir: IR sensor value from MAX30102
            red: Red sensor value from MAX30102
            temperature: Temperature in Celsius
            
        Returns:
            Dictionary with processed data
        """
        timestamp = time.time()
        
        # Calculate SpO2 using improved AC/DC method (with signal quality check)
        spo2 = self.calculate_spo2_improved(ir, red)
        
        # Detect heart rate using fast algorithm (with signal quality check)
        hr = self.detect_heart_rate_fast(ir, red, timestamp)
        
        # Store ECG
        self.ecg_buffer.append(ecg)
        
        # Determine signal quality
        signal_quality = self.check_signal_quality(ir, red)
        
        return {
            "ecg": ecg,
            "ir": ir,
            "red": red,
            "temperature": round(temperature, 2),
            "spo2": spo2,
            "heart_rate": hr,
            "timestamp": timestamp,
            "signal_quality": signal_quality  # Add signal quality indicator
        }
    
    def get_status(self, value: float, min_normal: float, max_normal: float) -> str:
        """Get status string for a vital value."""
        if value < min_normal:
            return "Low"
        elif value > max_normal:
            return "High"
        else:
            return "Normal range"
