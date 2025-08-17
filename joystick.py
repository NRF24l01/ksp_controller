import sys
import time
import threading
import signal

try:
    import uinput
except ImportError:
    print("Missing dependency: python-uinput. Install with 'pip install python-uinput' or from Arch repos.")
    sys.exit(1)

# optional serial dependency - non-fatal if not installed
try:
    import serial
    import serial.serialutil
except Exception:
    serial = None

MIN_AXIS = -32768
MAX_AXIS = 32767
DEFAULT_NAME = "py4axis_joystick"

class VirtualJoystick:
    # replaced/extended to add a lock for thread-safe emits
    def __init__(self, name=DEFAULT_NAME, minv=MIN_AXIS, maxv=MAX_AXIS):
        # create device with 4 axes
        self.axes = {
            "x": (uinput.ABS_X, 0),
            "y": (uinput.ABS_Y, 0),
            "rx": (uinput.ABS_RX, 0),
            "ry": (uinput.ABS_RY, 0),
        }
        axis_defs = [
            uinput.ABS_X + (minv, maxv, 0, 0),
            uinput.ABS_Y + (minv, maxv, 0, 0),
            uinput.ABS_RX + (minv, maxv, 0, 0),
            uinput.ABS_RY + (minv, maxv, 0, 0),
        ]
        self.dev = uinput.Device(axis_defs, name=name)
        # allow device to settle
        time.sleep(0.1)
        # init center
        self.lock = threading.Lock()  # ensure thread-safe emits
        for k in self.axes:
            self.axes[k] = (self.axes[k][0], 0)
            self.set_axis(k, 0)

    def clamp(self, v):
        return max(MIN_AXIS, min(MAX_AXIS, int(v)))

    def set_axis(self, name, value):
        if name not in self.axes:
            raise KeyError("Unknown axis: " + name)
        evt = self.axes[name][0]
        val = self.clamp(value)
        # emit synchronously with locking for thread-safety
        with self.lock:
            self.dev.emit(evt, val)
        self.axes[name] = (evt, val)

    def get_axis(self, name):
        return self.axes[name][1]

    def center(self):
        for k in list(self.axes.keys()):
            self.set_axis(k, 0)

# New: SerialHandler reads serial lines and updates VirtualJoystick
class SerialHandler:
    def __init__(self, vj, port="/dev/ttyACM0", baud=115200, timeout=1.0, mapping=None):
        """
        vj: VirtualJoystick instance
        port: serial device path
        baud: baudrate
        mapping: list/tuple of length 4 mapping input order to (x,y,rx,ry)
                 default None means [0,1,2,3] -> x,y,rx,ry
        """
        self.vj = vj
        self.port = port
        self.baud = int(baud)
        self.timeout = timeout
        self._stop = threading.Event()
        self.thread = None
        self.mapping = mapping if mapping is not None else [0,1,2,3]
        self.running = False
        # packet counter for PPS
        self.packets = 0
        self.packets_lock = threading.Lock()

    def _map_raw_to_axis(self, raw):
        # raw expected 0..1023 -> map to MIN_AXIS..MAX_AXIS
        try:
            r = int(raw)
        except Exception:
            return None
        # clamp raw first
        if r < 0: r = 0
        if r > 1023: r = 1023
        scaled = MIN_AXIS + int((r / 1023.0) * (MAX_AXIS - MIN_AXIS))
        return scaled

    def _worker(self):
        if serial is None:
            print("pyserial not available; cannot start serial reader.")
            self.running = False
            return
        try:
            ser = serial.Serial(self.port, self.baud, timeout=self.timeout)
        except Exception as e:
            print(f"Cannot open serial port {self.port}: {e}")
            self.running = False
            return

        print(f"SerialHandler: started reading from {self.port} @ {self.baud}")
        self.running = True
        try:
            while not self._stop.is_set():
                try:
                    line = ser.readline().decode(errors="ignore").strip()
                except Exception as e:
                    print(f"Serial read error: {e}")
                    time.sleep(0.1)
                    continue
                if not line:
                    continue
                # Accept whitespace-separated integers. Ignore extra tokens.
                parts = line.replace(",", " ").split()
                if len(parts) < 4:
                    # try to skip invalid lines
                    continue
                try:
                    vals = [int(parts[i]) for i in range(4)]
                except Exception:
                    continue
                names = ["x","y","rx","ry"]
                ok = False
                for out_idx, src_idx in enumerate(self.mapping):
                    axis_name = names[out_idx]
                    raw_val = vals[src_idx] if 0 <= src_idx < len(vals) else 0
                    scaled = self._map_raw_to_axis(raw_val)
                    if scaled is not None:
                        try:
                            self.vj.set_axis(axis_name, scaled)
                            ok = True
                        except Exception as e:
                            print(f"Error setting axis {axis_name}: {e}")
                if ok:
                    with self.packets_lock:
                        self.packets += 1
                time.sleep(0.001)
        finally:
            try:
                ser.close()
            except Exception:
                pass
            self.running = False
            print("SerialHandler: stopped")

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()
        if self.thread:
            self.thread.join(timeout=1.0)

    def is_running(self):
        return self.running

    def pop_packet_count(self):
        """Atomically get and reset packet count (for PPS measurement)."""
        with self.packets_lock:
            cnt = self.packets
            self.packets = 0
            return cnt

def main():
    # must run as root or have access to /dev/uinput
    port = "/dev/ttyACM0"
    baud = 115200
    # simple CLI parsing: --port PORT --baud BAUD
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] in ("--port", "-p") and i+1 < len(args):
            port = args[i+1]; i += 2; continue
        if args[i] in ("--baud", "-b") and i+1 < len(args):
            try:
                baud = int(args[i+1])
            except Exception:
                pass
            i += 2; continue
        i += 1

    vj = VirtualJoystick()
    serial_handler = SerialHandler(vj, port=port, baud=baud)
    serial_handler.start()

    stop_event = threading.Event()
    def _signal_handler(signum, frame):
        stop_event.set()
    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    print(f"Started forwarding serial {port} @ {baud}. Press Ctrl-C to stop.")
    print("PPS: 0")
    try:
        # Print PPS every second until stopped
        while not stop_event.is_set():
            time.sleep(1.0)
            pps = serial_handler.pop_packet_count()
            print(f"\rPPS: {pps}", end="", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        print("Stopping...")
        serial_handler.stop()
        vj.center()
        print("Exited, axes centered.")
        time.sleep(0.1)

if __name__ == "__main__":
    main()
    