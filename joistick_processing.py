import json
import os

# Constants for axis ranges
AXIS_MIN = 0
AXIS_MAX = 1023

def load_config(config_file):
    """Load joystick calibration configuration from a file"""
    # Default config
    config = {
        "min": [0, 0, 0, 0],
        "max": [1023, 1023, 1023, 1023],
        "invert": [False, False, False, False],
        "center": [None, None, None, None],
        "center_enabled": [False, False, False, False]
    }
    
    try:
        if os.path.exists(config_file):
            with open(config_file, "r") as f:
                loaded_config = json.load(f)
                # Update default with loaded values
                for key in config:
                    if key in loaded_config:
                        config[key] = loaded_config[key]
    except Exception as e:
        print(f"Failed to load configuration: {e}")
    
    return config

def save_config(config, config_file):
    """Save joystick calibration configuration to a file"""
    try:
        with open(config_file, "w") as f:
            json.dump(config, f)
        return True
    except Exception as e:
        print(f"Failed to save configuration: {e}")
        return False

def process_joystick(raw_values, config, normalize=False):
    """
    Process raw joystick values using calibration settings
    
    Args:
        raw_values: List of 4 raw axis values (0-1023)
        config: Dictionary with calibration settings:
               - min: List of 4 minimum values
               - max: List of 4 maximum values
               - invert: List of 4 boolean flags for axis inversion
               - center: List of 4 center values (None if not set)
               - center_enabled: List of 4 boolean flags for center correction
        normalize: If True, return values in -1 to 1 range, otherwise 0-1023
        
    Returns:
        List of 4 processed axis values
    """
    # Get calibration values from config
    cal_min = config["min"]
    cal_max = config["max"]
    invert = config["invert"]
    cal_center = config["center"]
    center_enabled = config["center_enabled"]
    
    # Process each axis
    mapped = []
    for i, v in enumerate(raw_values):
        # Step 1: Map from raw to full range based on min/max calibration
        mn = cal_min[i]
        mx = cal_max[i]
        if mx == mn:
            val = int((AXIS_MAX + AXIS_MIN) / 2)
        else:
            val = int((v - mn) / (mx - mn) * AXIS_MAX)
        
        # Clamp to valid range
        if val < AXIS_MIN:
            val = AXIS_MIN
        if val > AXIS_MAX:
            val = AXIS_MAX
            
        # Step 2: Apply center correction if enabled
        if center_enabled[i] and cal_center[i] is not None:
            try:
                if mx != mn:
                    # Calculate where the center point maps to
                    center_mapped = int((cal_center[i] - mn) / (mx - mn) * AXIS_MAX)
                    mid = (AXIS_MAX + AXIS_MIN) // 2
                    offset = center_mapped - mid
                    val = val - offset
            except Exception:
                pass
                
        # Step 3: Apply axis inversion if needed
        if invert[i]:
            val = AXIS_MAX + AXIS_MIN - val
            
        # Final clamp after all processing
        if val < AXIS_MIN:
            val = AXIS_MIN
        if val > AXIS_MAX:
            val = AXIS_MAX
        
        # Step 4: Normalize to -1 to 1 range if requested
        if normalize:
            mid = (AXIS_MAX + AXIS_MIN) / 2
            max_range = (AXIS_MAX - AXIS_MIN) / 2
            val = (val - mid) / max_range  # This will give a value between -1 and 1
            
        mapped.append(val)
        
    return mapped

def create_default_config():
    """Create a default configuration dictionary"""
    return {
        "min": [0, 0, 0, 0],
        "max": [1023, 1023, 1023, 1023],
        "invert": [False, False, False, False],
        "center": [None, None, None, None],
        "center_enabled": [False, False, False, False]
    }
