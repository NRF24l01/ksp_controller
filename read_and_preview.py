import threading
import serial
import json
import os

import dearpygui.dearpygui as dpg

# Serial port settings
SERIAL_PORT = "/dev/ttyACM0"
BAUDRATE = 115200

# Axis ranges (adjust as needed)
AXIS_MIN = 0
AXIS_MAX = 1023
SQUARE_SIZE = 300

# Shared axis values
axes = [512, 512, 512, 512]  # Default values

# Calibration state
CAL_FILE = os.path.join(os.path.dirname(__file__), "calibration.json")
cal_min = [0, 0, 0, 0]
cal_max = [1023, 1023, 1023, 1023]
invert = [False, False, False, False]  # new: per-axis inversion flags
# new: per-axis center raw value (None = no center set) and enable flags
cal_center = [None, None, None, None]
center_enabled = [False, False, False, False]

def load_calibration():
    global cal_min, cal_max, invert, cal_center, center_enabled
    try:
        if os.path.exists(CAL_FILE):
            with open(CAL_FILE, "r") as f:
                data = json.load(f)
                cal_min = data.get("min", cal_min)
                cal_max = data.get("max", cal_max)
                invert = data.get("invert", invert)
                cal_center = data.get("center", cal_center)
                center_enabled = data.get("center_enabled", center_enabled)
                # try to update GUI widgets if they exist
                try:
                    for i in range(4):
                        tag = f"invert_{i}"
                        if dpg.does_item_exist(tag):
                            dpg.set_value(tag, bool(invert[i]))
                        cent_tag = f"center_enable_{i}"
                        if dpg.does_item_exist(cent_tag):
                            dpg.set_value(cent_tag, bool(center_enabled[i]))
                except Exception:
                    pass
    except Exception as e:
        print("Failed to load calibration:", e)

def save_calibration():
    try:
        with open(CAL_FILE, "w") as f:
            json.dump({"min": cal_min, "max": cal_max, "invert": invert, "center": cal_center, "center_enabled": center_enabled}, f)
    except Exception as e:
        print("Failed to save calibration:", e)

def reset_calibration():
    global cal_min, cal_max, invert, cal_center, center_enabled
    cal_min = [AXIS_MIN]*4
    cal_max = [AXIS_MAX]*4
    invert = [False]*4
    cal_center = [None]*4
    center_enabled = [False]*4

def set_cal_min():
    # set min from current raw axes (user should move sticks left-down and click)
    global cal_min
    cal_min = axes.copy()

def set_cal_max():
    # set max from current raw axes (user should move sticks right-up and click)
    global cal_max
    cal_max = axes.copy()

# add: map_raw helper to produce mapped values with options
def map_raw(raw, apply_center=False, apply_invert=True):
	# raw: list of 4 ints
	# returns list of 4 ints in [AXIS_MIN..AXIS_MAX]
	mapped = []
	for i, v in enumerate(raw):
		mn = cal_min[i]
		mx = cal_max[i]
		if mx == mn:
			val = int((AXIS_MAX + AXIS_MIN) / 2)
		else:
			val = int((v - mn) / (mx - mn) * AXIS_MAX)
		# clamp
		if val < AXIS_MIN:
			val = AXIS_MIN
		if val > AXIS_MAX:
			val = AXIS_MAX
		# apply center shift only if requested (shifts mapping such that cal_center maps to midpoint)
		if apply_center and center_enabled[i] and cal_center[i] is not None:
			try:
				if mx != mn:
					center_mapped = int((cal_center[i] - mn) / (mx - mn) * AXIS_MAX)
					mid = (AXIS_MAX + AXIS_MIN) // 2
					offset = center_mapped - mid
					val = val - offset
			except Exception:
				pass
		# apply inversion optionally
		if apply_invert and invert[i]:
			val = AXIS_MAX + AXIS_MIN - val
		# final clamp
		if val < AXIS_MIN:
			val = AXIS_MIN
		if val > AXIS_MAX:
			val = AXIS_MAX
		mapped.append(val)
	return mapped

# modify apply_calibration to use map_raw with center + inversion enabled
def apply_calibration(raw):
	return map_raw(raw, apply_center=True, apply_invert=True)

# add: draw centered view (shows coordinates relative to center)
def draw_center_generic(idx, draw_tag, raw_axes):
	# compute mapped values WITH center and inversion applied so calibrated center maps to midpoint
	mapped_centered = map_raw(raw_axes, apply_center=True, apply_invert=True)
	# compute where cal_center maps to (should be midpoint when center_enabled)
	center_mapped = [None]*4
	for i in range(4):
		if cal_center[i] is not None:
			try:
				mn = cal_min[i]
				mx = cal_max[i]
				if mx != mn and cal_center[i] is not None:
					# apply same mapping rules (including invert) to the stored center value
					val = int((cal_center[i] - mn) / (mx - mn) * AXIS_MAX)
					if invert[i]:
						val = AXIS_MAX + AXIS_MIN - val
					center_mapped[i] = max(AXIS_MIN, min(AXIS_MAX, val))
			except Exception:
				center_mapped[i] = None

	# midpoint in mapped space
	mid = (AXIS_MAX + AXIS_MIN)//2
	# relative values are simply mapped_centered minus midpoint (center will be at midpoint when enabled)
	rel_x = mapped_centered[idx] - mid
	rel_y = mapped_centered[idx+1] - mid
	# convert to pixels: rel normalized by half range
	half_range = (AXIS_MAX - AXIS_MIN) / 2.0
	pixel_x = int(SQUARE_SIZE/2 + (rel_x / half_range) * (SQUARE_SIZE/2))
	pixel_y = int(SQUARE_SIZE/2 - (rel_y / half_range) * (SQUARE_SIZE/2))  # invert Y for screen coords

	# draw
	try:
		dpg.delete_item(draw_tag, children_only=True)
	except Exception:
		pass
	dpg.draw_rectangle((0, 0), (SQUARE_SIZE, SQUARE_SIZE), color=(230,230,230,255), parent=draw_tag)
	# center cross (center of square)
	dpg.draw_line((SQUARE_SIZE/2 - 6, SQUARE_SIZE/2), (SQUARE_SIZE/2 + 6, SQUARE_SIZE/2), color=(150,150,150,255), parent=draw_tag)
	dpg.draw_line((SQUARE_SIZE/2, SQUARE_SIZE/2 - 6), (SQUARE_SIZE/2, SQUARE_SIZE/2 + 6), color=(150,150,150,255), parent=draw_tag)
	# center marker (always drawn at square center if a center is set)
	if center_mapped[idx] is not None or center_mapped[idx+1] is not None:
		dpg.draw_circle((SQUARE_SIZE/2, SQUARE_SIZE/2), 4, color=(200,80,80,255), fill=(200,80,80,120), parent=draw_tag)
	# draw relative position
	dpg.draw_circle((pixel_x, pixel_y), 8, color=(0, 150, 255, 255), fill=(0, 150, 255, 120), parent=draw_tag)
	# draw text: relative and center info
	txt = f"Rel X: {rel_x}  Rel Y: {rel_y}\nCenter raw X: {cal_center[idx]} Y: {cal_center[idx+1]}\nCenter mapped X: {center_mapped[idx]} Y: {center_mapped[idx+1]}"
	dpg.draw_text((6, SQUARE_SIZE+10), txt, size=14, parent=draw_tag)

# Inserted: generic drawer used for Raw and Processed views
def draw_stick_generic(idx, draw_tag, src_axes):
	# idx: axis index for X (X = idx, Y = idx+1)
	# src_axes: list of 4 axis values (already in raw or processed space 0..AXIS_MAX)
	x = int((src_axes[idx] - AXIS_MIN) / (AXIS_MAX - AXIS_MIN) * SQUARE_SIZE)
	y = int((src_axes[idx+1] - AXIS_MIN) / (AXIS_MAX - AXIS_MIN) * SQUARE_SIZE)
	# clear previous children (keep drawlist item)
	try:
		dpg.delete_item(draw_tag, children_only=True)
	except Exception:
		pass
	# Draw square background
	dpg.draw_rectangle((0, 0), (SQUARE_SIZE, SQUARE_SIZE), color=(200,200,200,255), parent=draw_tag)
	# Draw stick position
	dpg.draw_circle((x, y), 10, color=(0, 150, 255, 255), fill=(0, 150, 255, 100), parent=draw_tag)
	# Draw axes values beneath
	dpg.draw_text((10, SQUARE_SIZE+10), f"X: {src_axes[idx]}  Y: {src_axes[idx+1]}", size=16, parent=draw_tag)

def update_gui():
    # Raw
    draw_stick_generic(0, "raw_draw_0", axes)
    draw_stick_generic(2, "raw_draw_1", axes)
    # Processed
    processed = apply_calibration(axes)
    draw_stick_generic(0, "proc_draw_0", processed)
    draw_stick_generic(2, "proc_draw_1", processed)
    # Centered (new)
    draw_center_generic(0, "center_draw_0", axes)
    draw_center_generic(2, "center_draw_1", axes)
    # Update text fields
    dpg.set_value("axes_text_raw", f"Raw axes: {axes}")
    dpg.set_value("axes_text_proc", f"Processed axes: {processed}")
    dpg.set_value("cal_text", f"Min: {cal_min}\nMax: {cal_max}\nCenters: {cal_center}")
    dpg.set_frame_callback(dpg.get_frame_count()+1, update_gui)

def on_invert_changed(sender, app_data, user_data):
    # user_data is axis index
    idx = int(user_data)
    invert[idx] = bool(app_data)

def on_center_enable_changed(sender, app_data, user_data):
    idx = int(user_data)
    center_enabled[idx] = bool(app_data)

def set_center_selected():
    global cal_center
    for i in range(4):
        if center_enabled[i]:
            cal_center[i] = axes[i]

def clear_centers():
    global cal_center, center_enabled
    cal_center = [None]*4
    center_enabled = [False]*4
    # update UI checkboxes if present
    try:
        for i in range(4):
            tag = f"center_enable_{i}"
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, False)
    except Exception:
        pass

# Re-add missing serial reader so main() can call it
def read_serial():
    global axes
    try:
        with serial.Serial(SERIAL_PORT, BAUDRATE, timeout=1) as ser:
            while True:
                try:
                    line = ser.readline().decode().strip()
                except Exception:
                    continue
                if line:
                    parts = line.split()
                    if len(parts) == 4:
                        try:
                            raw_vals = [int(p) for p in parts]
                        except ValueError:
                            continue
                        # reorder/invert as in original logic
                        axes = [1024 - raw_vals[2], 1024 - raw_vals[3], raw_vals[1], raw_vals[0]]
    except Exception as e:
        print(f"Serial error: {e}")

def main():
	load_calibration()
	dpg.create_context()
	# increase viewport width to fit the new Centered window
	dpg.create_viewport(title='Joystick Preview', width=1500, height=500)

	# Raw window (top-level)
	with dpg.window(label="Raw", tag="win_raw", width=360, height=840, pos=(10, 10)):
		dpg.add_text("Raw", bullet=False)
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
			dpg.add_checkbox(label="Invert 0", tag="invert_0", default_value=invert[0], callback=on_invert_changed, user_data=0)
			dpg.add_checkbox(label="Invert 1", tag="invert_1", default_value=invert[1], callback=on_invert_changed, user_data=1)
		with dpg.group(horizontal=True):
			dpg.add_checkbox(label="Invert 2", tag="invert_2", default_value=invert[2], callback=on_invert_changed, user_data=2)
			dpg.add_checkbox(label="Invert 3", tag="invert_3", default_value=invert[3], callback=on_invert_changed, user_data=3)
		dpg.add_separator()
		dpg.add_text("Center calibration (enable axes and press Set Center):", bullet=False)
		with dpg.group(horizontal=True):
			dpg.add_checkbox(label="Center 0", tag="center_enable_0", default_value=center_enabled[0], callback=on_center_enable_changed, user_data=0)
			dpg.add_checkbox(label="Center 1", tag="center_enable_1", default_value=center_enabled[1], callback=on_center_enable_changed, user_data=1)
		with dpg.group(horizontal=True):
			dpg.add_checkbox(label="Center 2", tag="center_enable_2", default_value=center_enabled[2], callback=on_center_enable_changed, user_data=2)
			dpg.add_checkbox(label="Center 3", tag="center_enable_3", default_value=center_enabled[3], callback=on_center_enable_changed, user_data=3)
		with dpg.group(horizontal=True):
			dpg.add_button(label="Set Center (for selected axes)", callback=lambda s,a,u: set_center_selected())
			dpg.add_button(label="Clear Centers", callback=lambda s,a,u: clear_centers())

	# Processed window (top-level)
	with dpg.window(label="Processed", tag="win_proc", width=340, height=840, pos=(770, 10)):
		dpg.add_text("Processed", bullet=False)
		dpg.add_text("Processed axes below", tag="axes_text_proc")
		with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="proc_draw_0"):
			pass
		with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="proc_draw_1"):
			pass

	# Centered window (top-level) - shows centers and relative coordinates
	with dpg.window(label="Centered", tag="win_center", width=360, height=840, pos=(1120, 10)):
		dpg.add_text("Centered view (relative to selected centers)", bullet=False)
		dpg.add_text("", tag="center_text")  # used if you want textual summary later
		with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="center_draw_0"):
			pass
		with dpg.drawlist(width=SQUARE_SIZE, height=SQUARE_SIZE+40, tag="center_draw_1"):
			pass

	# Start serial reading thread
	threading.Thread(target=read_serial, daemon=True).start()

	dpg.setup_dearpygui()
	dpg.show_viewport()
	# register frame-callback after setup/show to avoid crashes
	update_gui()
	dpg.start_dearpygui()
	dpg.destroy_context()

if __name__ == "__main__":
    main()