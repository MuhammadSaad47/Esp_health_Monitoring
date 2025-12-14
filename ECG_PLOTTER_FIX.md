# ECG Plotter Complete Rewrite - Real-time Scrolling Fix

## Problem
The ECG waveform was not scrolling properly:
- Signal was not moving forward like a normal real-time graph
- After hitting the right side, it would bounce back to the left
- The graph was filling a fixed window instead of scrolling continuously

## Root Causes

1. **Incorrect time axis handling**: Using relative time with incorrect adjustments
2. **Data point management**: Not properly removing old data points
3. **Chart update logic**: Flawed x-axis min/max updates causing resets
4. **No throttling**: Updating chart at 250 Hz causing performance issues

## Complete Rewrite

### 1. Chart Initialization (`initECGChart()`)
**Changes**:
- Removed `labels` array (not needed for linear scale)
- Set `tension: 0` for sharp ECG peaks (no smoothing)
- Fixed x-axis range: 0 to 10 seconds initially
- Fixed y-axis range: 0 to 4095 (full ADC range)
- Disabled animation for real-time performance

### 2. ECG Update Function (`updateECG()`)
**Complete rewrite with proper scrolling logic**:

**Key Features**:
- **Reference time tracking**: Uses `ecgReferenceTime` as anchor point
- **Relative time calculation**: All data points use relative time from reference
- **Sliding window**: Always shows last 10 seconds
- **Automatic cleanup**: Removes data points outside the 10-second window
- **Smooth scrolling**: Updates x-axis min/max to create scrolling effect
- **Gap detection**: Resets on large gaps (>2 seconds) to prevent time jumps
- **Throttled updates**: Updates chart at 30 FPS instead of 250 Hz for smooth performance

**How it works**:
1. New data points are added with relative time (timestamp - referenceTime)
2. Old points outside the 10-second window are automatically removed
3. X-axis min/max are updated to show the sliding window
4. Chart updates smoothly without animation

### 3. Chart Controls
**Enhanced zoom controls**:
- **Auto-scroll tracking**: `isAutoScrolling` flag tracks manual zoom state
- **Zoom In/Out**: Disables auto-scroll when user zooms manually
- **Reset button**: Re-enables auto-scroll and resets to 10-second window
- **Bounds checking**: Prevents zooming beyond reasonable limits (0.5s - 30s)

## Technical Details

### Time Management
```javascript
// Reference time is set on first sample
ecgReferenceTime = timestamp;

// All subsequent times are relative
relativeTime = timestamp - ecgReferenceTime;

// Window shows last 10 seconds
minTime = relativeTime - 10
maxTime = relativeTime
```

### Data Point Management
```javascript
// Add new point
ecgDataPoints.push({ x: relativeTime, y: ecgValue });

// Remove old points outside window
ecgDataPoints = ecgDataPoints.filter(point => 
    point.x >= (relativeTime - 10)
);
```

### Smooth Scrolling
```javascript
// Update x-axis to scroll
ecgChart.options.scales.x.min = minTime;
ecgChart.options.scales.x.max = maxTime;

// Throttle updates to 30 FPS
if (now - lastChartUpdate >= 33ms) {
    ecgChart.update('none');
}
```

## Expected Behavior

### Real-time Scrolling
- ✅ New data enters from the right
- ✅ Old data exits from the left
- ✅ Continuous smooth scrolling
- ✅ Always shows last 10 seconds
- ✅ No bouncing or resetting

### Performance
- ✅ Updates at 30 FPS (smooth)
- ✅ Collects all 250 Hz samples
- ✅ Efficient data point management
- ✅ No animation lag

### User Controls
- ✅ Zoom In/Out works correctly
- ✅ Reset returns to auto-scroll
- ✅ Manual zoom disables auto-scroll
- ✅ Smooth transitions

## Files Modified

1. `frontend/static/js/dashboard.js`
   - Complete rewrite of `initECGChart()`
   - Complete rewrite of `updateECG()`
   - Enhanced chart controls

## Testing Checklist

1. **Basic Scrolling**:
   - [ ] ECG waveform scrolls from right to left
   - [ ] New data appears on the right
   - [ ] Old data disappears on the left
   - [ ] No bouncing or resetting

2. **Data Collection**:
   - [ ] All 250 Hz samples are collected
   - [ ] No data loss
   - [ ] Smooth waveform display

3. **Window Management**:
   - [ ] Always shows last 10 seconds
   - [ ] Old data is properly removed
   - [ ] No memory leaks

4. **Controls**:
   - [ ] Zoom In works
   - [ ] Zoom Out works
   - [ ] Reset returns to auto-scroll
   - [ ] Manual zoom disables auto-scroll

5. **Edge Cases**:
   - [ ] Handles sensor disconnection (gap detection)
   - [ ] Handles reconnection smoothly
   - [ ] No crashes or errors

## Performance

- **Data collection**: 250 Hz (all samples)
- **Chart updates**: 30 FPS (smooth display)
- **Memory**: Automatic cleanup (no accumulation)
- **CPU**: Efficient throttling (no lag)

## Notes

- The chart now properly implements a "sliding window" display
- All data points are collected but only displayed within the window
- The scrolling effect is created by updating x-axis min/max
- Throttling ensures smooth performance without lag
