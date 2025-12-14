# ECG Real-time Plotting Fix

## Problem
ECG waveform was not plotting in real-time:
- When electrodes disconnected: Should show rough waveform (noise) but wasn't showing anything
- When electrodes connected: Should show proper ECG signal but wasn't displaying

## Root Causes

1. **Backend validation too strict**: Rejected packets with variation < 50 ADC units, filtering out noise when disconnected
2. **Frontend validation too strict**: Rejected values of 0 or 4095, which can be part of noise
3. **Frontend connection check**: Only processed ECG when `ecg_connected === true`, hiding disconnected noise

## Fixes Applied

### 1. Backend Validation (`backend/main.py`)
**Changed**: `validate_ecg_samples()` function

**Before**: Rejected packets with variation < 50 ADC units
**After**: Only rejects completely flat lines (all 0 or all 4095)

**Result**: 
- Allows noise waveforms when electrodes are disconnected
- Allows proper ECG signals when electrodes are connected
- Only filters out completely dead/floating inputs

### 2. Frontend Processing (`frontend/static/js/dashboard.js`)
**Changed**: `processData()` function

**Before**: 
- Only processed ECG if `ecg_connected === true`
- Rejected values of 0 or 4095

**After**:
- Processes ECG data regardless of connection status
- Accepts all ECG values (0-4095) to show both noise and signal

**Result**: 
- Shows rough waveform (noise) when disconnected
- Shows proper ECG signal when connected

### 3. Frontend Chart Update (`frontend/static/js/dashboard.js`)
**Changed**: `updateECG()` function

**Before**: Rejected values <= 0 or >= 4095
**After**: Accepts all values (0-4095)

**Result**: Chart displays all valid ECG data, including noise

## Expected Behavior Now

### When Electrodes Disconnected:
- ✅ Shows rough waveform (noise) with random variations
- ✅ Values may include 0, 4095, and everything in between
- ✅ Displays in real-time at 250 Hz

### When Electrodes Connected:
- ✅ Shows proper ECG waveform with realistic heart rhythm
- ✅ Values typically in middle range (not all 0 or 4095)
- ✅ Displays in real-time at 250 Hz

## Testing

1. **Disconnect electrodes**: Should see rough/noisy waveform
2. **Connect electrodes to body**: Should see proper ECG waveform
3. **Verify real-time updates**: Chart should update smoothly at 250 Hz

## Files Modified

1. `backend/main.py` - Relaxed ECG validation
2. `frontend/static/js/dashboard.js` - Removed connection check and value restrictions
