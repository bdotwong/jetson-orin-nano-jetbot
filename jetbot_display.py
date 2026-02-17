"""
JetBot PiOLED Display Module - JetPack 6 / Jetson Orin Nano
SSD1306 128×32 OLED via I2C

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠  DRIVER SITUATION ON ORIN NANO + JETPACK 6  ⚠
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Old library (JetPack 4):  pip install Adafruit-SSD1306
  → DEPRECATED and no longer maintained. Do NOT use.

New library (JetPack 6):  pip3 install adafruit-circuitpython-ssd1306
  → This is the correct library. It depends on Adafruit Blinka
    (the CircuitPython-on-Linux compatibility layer).

BLINKA ON ORIN NANO — KNOWN ISSUE (as of early 2025):
  Adafruit_Blinka / adafruit-platformdetect do not yet fully detect
  the Jetson Orin Nano board automatically (GitHub issue #951 / #387).
  Symptom: "RuntimeError: Unsupported platform" or board detection error.

  WORKAROUND — use smbus2 directly (no Blinka needed):
    pip3 install smbus2 pillow
  This is what this module does. It drives the SSD1306 over raw
  I2C using smbus2, with no dependency on Blinka at all.

I2C BUS:
  Orin Nano exposes I2C on bus 7 by default (not bus 1 like Nano).
  Check with:  sudo i2cdetect -y -r 7
  PiOLED default address: 0x3C (some boards use 0x3D)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import time
import threading
import socket
import atexit
from typing import Optional


# ─────────────────────────────────────────────────────────────
# SSD1306 low-level driver via smbus2  (no Blinka required)
# ─────────────────────────────────────────────────────────────

# SSD1306 command constants
_DISPLAYOFF          = 0xAE
_DISPLAYON           = 0xAF
_SETDISPLAYCLOCKDIV  = 0xD5
_SETMULTIPLEX        = 0xA8
_SETDISPLAYOFFSET    = 0xD3
_SETSTARTLINE        = 0x40
_CHARGEPUMP          = 0x8D
_MEMORYMODE          = 0x20
_SEGREMAP            = 0xA1
_COMSCANDEC          = 0xC8
_SETCOMPINS          = 0xDA
_SETCONTRAST         = 0x81
_SETPRECHARGE        = 0xD9
_SETVCOMDETECT       = 0xDB
_DISPLAYALLON_RESUME = 0xA4
_NORMALDISPLAY       = 0xA6
_COLUMNADDR          = 0x21
_PAGEADDR            = 0x22


class SSD1306Display:
    """
    SSD1306 128×32 OLED driver using smbus2 (raw I2C).
    Works on Jetson Orin Nano / JetPack 6 without Blinka.

    Install:
        pip3 install smbus2 pillow
        sudo usermod -aG i2c $USER  # then reboot
    """

    WIDTH  = 128
    HEIGHT = 32

    def __init__(self, i2c_bus: int = 7, i2c_address: int = 0x3C):
        """
        Args:
            i2c_bus:     I2C bus number. Orin Nano = 7, original Nano = 1.
                         Find yours with: sudo i2cdetect -y -r 7
            i2c_address: I2C address. PiOLED default = 0x3C (some use 0x3D)
        """
        try:
            from smbus2 import SMBus
        except ImportError:
            raise ImportError(
                "smbus2 not found. Install with:  pip3 install smbus2\n"
                "Also ensure your user is in the i2c group:\n"
                "  sudo usermod -aG i2c $USER   (then reboot)"
            )

        try:
            from PIL import Image, ImageDraw, ImageFont
            self._Image = Image
            self._ImageDraw = ImageDraw
            self._ImageFont = ImageFont
        except ImportError:
            raise ImportError("pillow not found. Install with:  pip3 install pillow")

        self._bus = SMBus(i2c_bus)
        self._addr = i2c_address
        self._buf = [0x00] * (self.WIDTH * self.HEIGHT // 8)

        self._init_display()
        atexit.register(self.clear)
        print(f"✓ PiOLED initialized (I2C bus {i2c_bus}, addr 0x{i2c_address:02X})")

    # ── Internal I2C helpers ────────────────────────────────────

    def _cmd(self, *cmds):
        """Send one or more commands to the display."""
        for c in cmds:
            self._bus.write_byte_data(self._addr, 0x00, c)

    def _data(self, data: list):
        """Write pixel data in 32-byte chunks."""
        for i in range(0, len(data), 32):
            chunk = data[i:i+32]
            self._bus.write_i2c_block_data(self._addr, 0x40, chunk)

    # ── Initialisation sequence (SSD1306 128×32) ───────────────

    def _init_display(self):
        self._cmd(
            _DISPLAYOFF,
            _SETDISPLAYCLOCKDIV, 0x80,
            _SETMULTIPLEX,       0x1F,   # 32-1 for 128x32
            _SETDISPLAYOFFSET,   0x00,
            _SETSTARTLINE | 0x00,
            _CHARGEPUMP,         0x14,   # internal Vcc
            _MEMORYMODE,         0x00,   # horizontal addressing
            _SEGREMAP,
            _COMSCANDEC,
            _SETCOMPINS,         0x02,   # 128x32 specific
            _SETCONTRAST,        0x8F,
            _SETPRECHARGE,       0xF1,
            _SETVCOMDETECT,      0x40,
            _DISPLAYALLON_RESUME,
            _NORMALDISPLAY,
            _DISPLAYON,
        )

    # ── Public drawing API ──────────────────────────────────────

    def clear(self):
        """Blank the display."""
        self._buf = [0x00] * (self.WIDTH * self.HEIGHT // 8)
        self._flush()

    def _flush(self):
        """Push buffer to display hardware."""
        self._cmd(
            _COLUMNADDR, 0, self.WIDTH - 1,
            _PAGEADDR, 0, (self.HEIGHT // 8) - 1,
        )
        self._data(self._buf)

    def display_image(self, image):
        """
        Render a PIL Image (mode '1', 128×32) to the display.

        Args:
            image: PIL Image object (mode='1', size=(128,32))
        """
        if image.mode != '1':
            image = image.convert('1')
        pixels = list(image.getdata())
        buf = []
        for page in range(self.HEIGHT // 8):
            for col in range(self.WIDTH):
                byte = 0
                for bit in range(8):
                    row = page * 8 + bit
                    if pixels[row * self.WIDTH + col]:
                        byte |= (1 << bit)
                buf.append(byte)
        self._buf = buf
        self._flush()

    def write_text(self, lines: list, font_size: int = 10):
        """
        Convenience: render up to 3 lines of text.

        Args:
            lines:     List of strings, e.g. ['IP: 192.168.1.5', 'CPU 45%']
            font_size: Pixel height (default 10 fits ~3 lines on 32px display)
        """
        image = self._Image.new('1', (self.WIDTH, self.HEIGHT), 0)
        draw = self._ImageDraw.Draw(image)
        try:
            font = self._ImageFont.truetype(
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', font_size
            )
        except (IOError, OSError):
            font = self._ImageFont.load_default()

        y = 0
        for line in lines[:4]:
            draw.text((0, y), str(line), font=font, fill=255)
            y += font_size + 1
            if y >= self.HEIGHT:
                break

        self.display_image(image)


# ─────────────────────────────────────────────────────────────
# High-level JetBot stats display
# ─────────────────────────────────────────────────────────────

class PiOLED:
    """
    JetBot-style PiOLED stats display.

    Shows IP address, CPU usage, and memory — just like the original
    JetBot but rewritten for JetPack 6 / Orin Nano.

    Usage:
        display = PiOLED()
        display.start()      # begin auto-updating stats
        display.stop()       # stop updates
        display.show('Hello', 'World')   # show custom text
    """

    def __init__(self, i2c_bus: int = 7, i2c_address: int = 0x3C,
                 update_interval: float = 2.0):
        """
        Args:
            i2c_bus:         I2C bus. Orin Nano default = 7
            i2c_address:     SSD1306 I2C address (0x3C or 0x3D)
            update_interval: Seconds between stats refreshes
        """
        self._display = SSD1306Display(i2c_bus=i2c_bus, i2c_address=i2c_address)
        self._interval = update_interval
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        """Begin showing live stats (non-blocking)."""
        self._running = True
        self._thread = threading.Thread(target=self._stats_loop, daemon=True)
        self._thread.start()
        print("PiOLED stats started")

    def stop(self):
        """Stop stats loop and clear display."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._display.clear()
        print("PiOLED stats stopped")

    def show(self, *lines):
        """Show arbitrary text lines immediately."""
        self._display.write_text(list(lines))

    def _stats_loop(self):
        while self._running:
            lines = self._build_stats()
            self._display.write_text(lines)
            time.sleep(self._interval)

    @staticmethod
    def _get_ip() -> str:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('8.8.8.8', 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return 'No network'

    @staticmethod
    def _get_cpu() -> str:
        try:
            import psutil
            return f'CPU: {psutil.cpu_percent(interval=None):.0f}%'
        except ImportError:
            try:
                with open('/proc/loadavg') as f:
                    load = f.read().split()[0]
                return f'Load: {load}'
            except Exception:
                return 'CPU: n/a'

    @staticmethod
    def _get_mem() -> str:
        try:
            import psutil
            m = psutil.virtual_memory()
            used_mb = m.used // (1024 * 1024)
            total_mb = m.total // (1024 * 1024)
            return f'Mem: {used_mb}/{total_mb}MB'
        except ImportError:
            try:
                with open('/proc/meminfo') as f:
                    lines = f.readlines()
                total = int(lines[0].split()[1]) // 1024
                free  = int(lines[1].split()[1]) // 1024
                return f'Mem: {total-free}/{total}MB'
            except Exception:
                return 'Mem: n/a'

    def _build_stats(self) -> list:
        return [
            f'IP: {self._get_ip()}',
            self._get_cpu(),
            self._get_mem(),
        ]


# ─────────────────────────────────────────────────────────────
# Installation helper
# ─────────────────────────────────────────────────────────────

INSTALL_NOTES = """
PiOLED Setup for Jetson Orin Nano / JetPack 6
═══════════════════════════════════════════════

1. Install Python dependencies:
   pip3 install smbus2 pillow psutil

2. Add your user to the i2c group:
   sudo groupadd -f i2c
   sudo usermod -aG i2c $USER
   sudo reboot

3. Find your I2C bus and address:
   sudo i2cdetect -y -r 7    # Orin Nano uses bus 7 (not bus 1)
   # Look for 3c (= 0x3C) or 3d (= 0x3D)

4. Optional: install fonts for nicer text:
   sudo apt install fonts-dejavu-core

WHY NOT BLINKA?
  Adafruit Blinka (adafruit-circuitpython-ssd1306) is the "proper"
  new driver, but as of early 2025 adafruit-platformdetect does not
  reliably auto-detect Jetson Orin Nano (GitHub issue #951).
  The smbus2-based driver used here has no such dependency.
  If Adafruit fixes the detection issue, you can switch to:
    pip3 install adafruit-blinka adafruit-circuitpython-ssd1306
  and use board.I2C() instead of smbus2.

WIRING (40-pin header):
  PiOLED mounts directly on GPIO header pins 1-6:
    Pin 1  → 3.3V
    Pin 3  → SDA  (I2C data)
    Pin 5  → SCL  (I2C clock)
    Pin 6  → GND
"""


# ─────────────────────────────────────────────────────────────
# Quick test
# ─────────────────────────────────────────────────────────────

if __name__ == '__main__':
    print(INSTALL_NOTES)
    print("Testing PiOLED display…")
    disp = PiOLED(i2c_bus=7)     # change to i2c_bus=1 for original Jetson Nano
    disp.show('JetBot', 'Orin Nano', 'JetPack 6')
    time.sleep(3)
    disp.start()
    print("Showing live stats for 10 seconds…")
    time.sleep(10)
    disp.stop()
    print("Done.")
