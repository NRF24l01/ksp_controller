import threading
import serial
import json
import os

import dearpygui.dearpygui as dpg

# Import the joystick processing module with error handling
try:
    import joistick_processing as jp
except ImportError as e:
    print(f"Error importing joistick_processing: {e}")
    # Create a minimal fallback module if import fails
    class FallbackModule:
        AXIS_MIN = 0
        AXIS_MAX = 1023
        
        @staticmethod
        def create_default_config():
            return {
                "min": [0, 0, 0, 0],
                "max": [1023, 1023, 1023, 1023],
                "invert": [False, False, False, False],
                "center": [None, None, None, None],
                "center_enabled": [False, False, False, False]
            }
            
        @staticmethod
        def load_config(file_path):
            return FallbackModule.create_default_config()
            
        @staticmethod
        def save_config(config, file_path):
            return False
            
        @staticmethod
        def process_joystick(raw_values, config, normalize=False):
            if normalize:
                return [0.0, 0.0, 0.0, 0.0]
            return raw_values.copy()
    
    jp = FallbackModule

# Serial port settings
SERIAL_PORT = "/dev/ttyACM0"
BAUDRATE = 115200

# Axis ranges
AXIS_MIN = 0
AXIS_MAX = 1023
SQUARE_SIZE = 300

# Shared axis values
axes = [512, 512, 512, 512]  # Default values

# Calibration state
CAL_FILE = os.path.join(os.path.dirname(__file__), "calibration.json")
# Use a calibration config dictionary
calibration = jp.create_default_config()

# Flag to indicate if GUI is initialized
gui_initialized = False

def load_calibration():
    global calibration
    try:
        # Load calibration using joistick_processing module
        calibration = jp.load_config(CAL_FILE)
        
        # Only update UI widgets if GUI is initialized
        if gui_initialized:
            try:
                for i in range(4):
                    tag = f"invert_{i}"
                    if dpg.does_item_exist(tag):
                        dpg.set_value(tag, bool(calibration["invert"][i]))
                    cent_tag = f"center_enable_{i}"
                    if dpg.does_item_exist(cent_tag):
                        dpg.set_value(cent_tag, bool(calibration["center_enabled"][i]))
            except Exception as e:
                print(f"Error updating UI after loading calibration: {e}")
    except Exception as e:
        print("Failed to load calibration:", e)

def save_calibration():
    try:
        # Save calibration using joistick_processing module
        jp.save_config(calibration, CAL_FILE)
    except Exception as e:
        print("Failed to save calibration:", e)

def reset_calibration():
    global calibration
    calibration = jp.create_default_config()
    # Update UI if checkboxes exist
    try:
        for i in range(4):
            tag = f"invert_{i}"
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, False)
            cent_tag = f"center_enable_{i}"
            if dpg.does_item_exist(cent_tag):
                dpg.set_value(cent_tag, False)
    except Exception:
        pass

def set_cal_min():
    # set min from current raw axes (user should move sticks left-down and click)
    global calibration
    calibration["min"] = axes.copy()

def set_cal_max():
    # set max from current raw axes (user should move sticks right-up and click)
    global calibration
    calibration["max"] = axes.copy()

# Replace map_raw and apply_calibration with calls to joistick_processing
def apply_calibration(raw, normalize=False):
    return jp.process_joystick(raw, calibration, normalize=normalize)

# Updated: generic drawer used for Raw and Processed views - now with (0,0) at bottom-left
def draw_stick_generic(idx, draw_tag, src_axes):
    # idx: axis index for X (X = idx, Y = idx+1)
    # src_axes: list of 4 axis values (already in raw or processed space 0..AXIS_MAX)
    x = int((src_axes[idx] - AXIS_MIN) / (AXIS_MAX - AXIS_MIN) * SQUARE_SIZE)
    # Invert Y so 0 is at the bottom, making (0,0) the bottom-left corner
    y = int(SQUARE_SIZE - (src_axes[idx+1] - AXIS_MIN) / (AXIS_MAX - AXIS_MIN) * SQUARE_SIZE)
    # clear previous children (keep drawlist item)
    try:
        dpg.delete_item(draw_tag, children_only=True)
    except Exception:
        pass
    # Draw square background
    dpg.draw_rectangle((0, 0), (SQUARE_SIZE, SQUARE_SIZE), color=(200,200,200,255), parent=draw_tag)
    
    # Draw coordinate system indicators
    # X-axis
    dpg.draw_line((0, SQUARE_SIZE), (SQUARE_SIZE, SQUARE_SIZE), color=(100,100,100,150), parent=draw_tag)
    # Y-axis
    dpg.draw_line((0, SQUARE_SIZE), (0, 0), color=(100,100,100,150), parent=draw_tag)
    # Origin point
    dpg.draw_circle((0, SQUARE_SIZE), 3, color=(200,50,50,255), fill=(200,50,50,200), parent=draw_tag)
    
    # Draw stick position
    dpg.draw_circle((x, y), 10, color=(0, 150, 255, 255), fill=(0, 150, 255, 100), parent=draw_tag)
    # Draw axes values beneath
    dpg.draw_text((10, SQUARE_SIZE+10), f"X: {src_axes[idx]}  Y: {src_axes[idx+1]}", size=16, parent=draw_tag)

# update: draw centered view (shows coordinates in -1 to 1 range) - (0,0) already at center
def draw_center_generic(idx, draw_tag, raw_axes):
    # compute mapped values WITH center and inversion applied and normalized to -1..1
    mapped_centered = jp.process_joystick(raw_axes, calibration, normalize=True)
    
    # compute where cal_center maps to (should be 0,0 when center_enabled)
    center_mapped = [None]*4
    for i in range(4):
        if calibration["center"][i] is not None:
            try:
                mn = calibration["min"][i]
                mx = calibration["max"][i]
                if mx != mn and calibration["center"][i] is not None:
                    # apply same mapping rules (including invert) to the stored center value
                    val = int((calibration["center"][i] - mn) / (mx - mn) * AXIS_MAX)
                    if calibration["invert"][i]:
                        val = AXIS_MAX + AXIS_MIN - val
                    center_mapped[i] = max(AXIS_MIN, min(AXIS_MAX, val))
            except Exception:
                center_mapped[i] = None

    # Get normalized X and Y values (-1 to 1)
    rel_x = mapped_centered[idx]
    rel_y = mapped_centered[idx+1]
    
    # convert to pixels: center of square is 0,0 in the -1 to 1 space
    pixel_x = int(SQUARE_SIZE/2 + rel_x * (SQUARE_SIZE/2))
    pixel_y = int(SQUARE_SIZE/2 - rel_y * (SQUARE_SIZE/2))  # invert Y for screen coords

    # draw
    try:
        dpg.delete_item(draw_tag, children_only=True)
    except Exception:
        pass
    dpg.draw_rectangle((0, 0), (SQUARE_SIZE, SQUARE_SIZE), color=(230,230,230,255), parent=draw_tag)
    
    # Draw coordinate system - X and Y axes through center
    dpg.draw_line((0, SQUARE_SIZE/2), (SQUARE_SIZE, SQUARE_SIZE/2), color=(100,100,100,150), parent=draw_tag)
    dpg.draw_line((SQUARE_SIZE/2, 0), (SQUARE_SIZE/2, SQUARE_SIZE), color=(100,100,100,150), parent=draw_tag)
    
    # center cross (center of square)
    dpg.draw_line((SQUARE_SIZE/2 - 6, SQUARE_SIZE/2), (SQUARE_SIZE/2 + 6, SQUARE_SIZE/2), color=(150,150,150,255), parent=draw_tag)
    dpg.draw_line((SQUARE_SIZE/2, SQUARE_SIZE/2 - 6), (SQUARE_SIZE/2, SQUARE_SIZE/2 + 6), color=(150,150,150,255), parent=draw_tag)
    # center marker (always drawn at square center if a center is set)
    if center_mapped[idx] is not None or center_mapped[idx+1] is not None:
        dpg.draw_circle((SQUARE_SIZE/2, SQUARE_SIZE/2), 4, color=(200,80,80,255), fill=(200,80,80,120), parent=draw_tag)
    # draw relative position
    dpg.draw_circle((pixel_x, pixel_y), 8, color=(0, 150, 255, 255), fill=(0, 150, 255, 120), parent=draw_tag)
    # draw text: relative and center info
    txt = f"Rel X: {rel_x:.2f}  Rel Y: {rel_y:.2f}\nCenter raw X: {calibration['center'][idx]} Y: {calibration['center'][idx+1]}"
    dpg.draw_text((6, SQUARE_SIZE+10), txt, size=14, parent=draw_tag)

def update_gui():
    # Raw
    draw_stick_generic(0, "raw_draw_0", axes)
    draw_stick_generic(2, "raw_draw_1", axes)
    # Processed - range 0-1023
    processed = jp.process_joystick(axes, calibration, normalize=False)
    draw_stick_generic(0, "proc_draw_0", processed)
    draw_stick_generic(2, "proc_draw_1", processed)
    # Centered (normalized -1 to 1)
    draw_center_generic(0, "center_draw_0", axes)
    draw_center_generic(2, "center_draw_1", axes)
    # Update text fields
    dpg.set_value("axes_text_raw", f"Raw axes: {axes}")
    processed_norm = jp.process_joystick(axes, calibration, normalize=True)
    norm_text = [f"{val:.2f}" for val in processed_norm]
    dpg.set_value("axes_text_proc", f"Processed axes: {processed}\nNormalized (-1 to 1): {norm_text}")
    dpg.set_value("cal_text", f"Min: {calibration['min']}\nMax: {calibration['max']}\nCenters: {calibration['center']}")
    dpg.set_frame_callback(dpg.get_frame_count()+1, update_gui)

def on_invert_changed(sender, app_data, user_data):
    # user_data is axis index
    idx = int(user_data)
    calibration["invert"][idx] = bool(app_data)

def on_center_enable_changed(sender, app_data, user_data):
    idx = int(user_data)
    calibration["center_enabled"][idx] = bool(app_data)

def set_center_selected():
    global calibration
    for i in range(4):
        if calibration["center_enabled"][i]:
            calibration["center"][i] = axes[i]

def clear_centers():
    global calibration
    calibration["center"] = [None]*4
    calibration["center_enabled"] = [False]*4
    # update UI checkboxes if present
    try:
        for i in range(4):
            tag = f"center_enable_{i}"
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, False)
    except Exception:
        pass

# Modified: ensure thread safety for serial reader
def read_serial():
    global axes
    try:
        try:
            with serial.Serial(SERIAL_PORT, BAUDRATE, timeout=1) as ser:
                while True:
                    try:
                        line = ser.readline().decode().strip()
                    except Exception as e:
                        print(f"Error reading serial line: {e}")
                        continue
                        
                    if line:
                        parts = line.split()
                        if len(parts) == 4:
                            try:
                                raw_vals = [int(p) for p in parts]
                                # Make a local copy to avoid race conditions
                                new_axes = [raw_vals[2], raw_vals[3], raw_vals[1], raw_vals[0]]
                                # Thread-safe update of global variable
                                axes = new_axes
                            except ValueError as e:
                                print(f"Error parsing values: {e}")
                                continue
        except serial.SerialException as e:
            print(f"Serial port error: {e}")
            # Keep the thread running even if serial fails - use default values
            while True:
                import time
                time.sleep(1)
    except Exception as e:
        print(f"Unhandled exception in serial thread: {e}")

def main():
    global gui_initialized
    
    try:
        dpg.create_context()
        # Load calibration only after UI setup is complete
        calibration = jp.create_default_config()
        
        # increase viewport width to fit the new Centered window
        dpg.create_viewport(title='Joystick Preview', width=1500, height=500)

        # Raw window (top-level)
        with dpg.window(label="Raw", tag="win_raw", width=360, height=840, pos=(10, 10)):
            dpg.add_text("Raw (0,0 at bottom-left)", bullet=False)
            dpg.add_text("Raw axes below", tag="axes_text_raw")
            with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="raw_draw_0"):
                pass
            with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="raw_draw_1"):
                pass

        # Calibration window (top-level)
        with dpg.window(label="Calibration", tag="win_cal", width=380, height=420, pos=(380, 10)):
            dpg.add_text("Calibration", bullet=False)
            dpg.add_text("Move sticks to corners and press buttons to set limits.", wrap=360)
            dpg.add_text("", tag="cal_text")
            dpg.add_separator()
            with dpg.group(horizontal=True):
                dpg.add_button(label="Set Min (Left-Down)", callback=lambda s,a,u: set_cal_min())
                dpg.add_button(label="Set Max (Right-Up)", callback=lambda s,a,u: set_cal_max())
            with dpg.group(horizontal=True):
                dpg.add_button(label="Reset Calibration", callback=lambda s,a,u: reset_calibration())
                dpg.add_button(label="Save Calibration", callback=lambda s,a,u: save_calibration())
                dpg.add_button(label="Load Calibration", callback=lambda s,a,u: load_calibration())
            dpg.add_separator()
            dpg.add_text("Invert axes:", bullet=False)
            with dpg.group(horizontal=True):
                dpg.add_checkbox(label="Invert 0", tag="invert_0", default_value=calibration["invert"][0], callback=on_invert_changed, user_data=0)
                dpg.add_checkbox(label="Invert 1", tag="invert_1", default_value=calibration["invert"][1], callback=on_invert_changed, user_data=1)
            with dpg.group(horizontal=True):
                dpg.add_checkbox(label="Invert 2", tag="invert_2", default_value=calibration["invert"][2], callback=on_invert_changed, user_data=2)
                dpg.add_checkbox(label="Invert 3", tag="invert_3", default_value=calibration["invert"][3], callback=on_invert_changed, user_data=3)
            dpg.add_separator()
            dpg.add_text("Center calibration (enable axes and press Set Center):", bullet=False)
            with dpg.group(horizontal=True):
                dpg.add_checkbox(label="Center 0", tag="center_enable_0", default_value=calibration["center_enabled"][0], callback=on_center_enable_changed, user_data=0)
                dpg.add_checkbox(label="Center 1", tag="center_enable_1", default_value=calibration["center_enabled"][1], callback=on_center_enable_changed, user_data=1)
            with dpg.group(horizontal=True):
                dpg.add_checkbox(label="Center 2", tag="center_enable_2", default_value=calibration["center_enabled"][2], callback=on_center_enable_changed, user_data=2)
                dpg.add_checkbox(label="Center 3", tag="center_enable_3", default_value=calibration["center_enabled"][3], callback=on_center_enable_changed, user_data=3)
            with dpg.group(horizontal=True):
                dpg.add_button(label="Set Center (for selected axes)", callback=lambda s,a,u: set_center_selected())
                dpg.add_button(label="Clear Centers", callback=lambda s,a,u: clear_centers())

        # Processed window (top-level)
        with dpg.window(label="Processed", tag="win_proc", width=340, height=840, pos=(770, 10)):
            dpg.add_text("Processed (0,0 at bottom-left)", bullet=False)
            dpg.add_text("Processed axes below", tag="axes_text_proc")
            with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="proc_draw_0"):
                pass
            with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="proc_draw_1"):
                pass

        # Centered window (top-level) - shows centers and relative coordinates in -1 to 1 range
        with dpg.window(label="Centered (-1 to 1)", tag="win_center", width=360, height=840, pos=(1120, 10)):
            dpg.add_text("Centered view (0,0 at center, range -1 to 1)", bullet=False)
            dpg.add_text("", tag="center_text")  # used if you want textual summary later
            with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="center_draw_0"):
                pass
            with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="center_draw_1"):
                pass

        # Now that all UI elements are created, mark GUI as initialized
        gui_initialized = True
        
        # AFTER UI is created, THEN load calibration
        load_calibration()
        
        # Start serial reading thread
        threading.Thread(target=read_serial, daemon=True).start()

        dpg.setup_dearpygui()
        dpg.show_viewport()
        
        # register frame-callback after setup/show to avoid crashes
        update_gui()
        
        dpg.start_dearpygui()
        dpg.destroy_context()
    except Exception as e:
        print(f"Error in main function: {e}")
        # Clean up in case of failure
        try:
            dpg.destroy_context()
        except:
            pass

if __name__ == "__main__":
    main()