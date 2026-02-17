"""
JetBot Robot Class - JetPack 6 Compatible
Modernized for Jetson Orin Nano with Python 3.10

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠  MOTOR HAT DRIVER ON ORIN NANO + JETPACK 6  ⚠
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Old library (JetPack 4):  pip install Adafruit-MotorHAT
  → DEPRECATED. Do NOT use.

New library (JetPack 6):
  pip3 install adafruit-blinka adafruit-circuitpython-motorkit

Blinka / Orin Nano detection issue (as of early 2025):
  adafruit-platformdetect may not auto-detect the Orin Nano board,
  causing a RuntimeError on import. GitHub issue #951 / #387.

  WORKAROUND: set the environment variable before running:
    export BLINKA_JETSON_IGGPU=1
  Or set it permanently in ~/.bashrc.

  If Blinka still fails, check that your platformdetect version is
  current:  pip3 install --upgrade adafruit-blinka adafruit-platformdetect

I2C BUS:
  Orin Nano I2C bus 7 (Motor HAT at 0x60).
  Check with:  sudo i2cdetect -y -r 7
  You MUST pass i2c=board.I2C() explicitly — MotorKit() with no
  arguments will default to the wrong bus on Orin Nano.

  Correct usage:
    import board
    from adafruit_motorkit import MotorKit
    kit = MotorKit(i2c=board.I2C())

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import time
import atexit
import threading
from typing import Tuple, Optional

try:
    import board
    from adafruit_motorkit import MotorKit
    from adafruit_motor import motor
    _MOTORKIT_AVAILABLE = True
except ImportError:
    _MOTORKIT_AVAILABLE = False
    print("⚠  adafruit-circuitpython-motorkit / adafruit-blinka not installed.")
    print("   Install with:")
    print("     pip3 install adafruit-blinka adafruit-circuitpython-motorkit")
    print("   Then add to ~/.bashrc:  export BLINKA_JETSON_IGGPU=1")
except RuntimeError as e:
    _MOTORKIT_AVAILABLE = False
    print(f"⚠  Blinka failed to detect Orin Nano board: {e}")
    print("   Try:  export BLINKA_JETSON_IGGPU=1  (add to ~/.bashrc)")
    print("   Or upgrade:  pip3 install --upgrade adafruit-blinka adafruit-platformdetect")


class Robot:
    """
    JetBot Robot Controller
    
    Compatible with:
    - JetPack 6.x
    - Python 3.10+
    - Adafruit Motor HAT v2
    """
    
    def __init__(self, 
                 i2c_address: int = 0x60,
                 left_motor_channel: int = 1,
                 right_motor_channel: int = 2,
                 left_trim: float = 0.0,
                 right_trim: float = 0.0):
        """
        Initialize JetBot robot controller
        
        Args:
            i2c_address: I2C address of motor controller (default 0x60)
            left_motor_channel: Motor channel for left motor (1-4)
            right_motor_channel: Motor channel for right motor (1-4)
            left_trim: Speed adjustment for left motor (-1.0 to 1.0)
            right_trim: Speed adjustment for right motor (-1.0 to 1.0)
        """
        if not _MOTORKIT_AVAILABLE:
            raise RuntimeError(
                "MotorKit not available. Install adafruit-blinka and "
                "adafruit-circuitpython-motorkit, then set BLINKA_JETSON_IGGPU=1."
            )

        # Initialize motor controller
        # IMPORTANT: pass i2c=board.I2C() explicitly.
        # On Orin Nano, MotorKit() with no i2c arg selects the wrong bus.
        try:
            self.motor_kit = MotorKit(address=i2c_address, i2c=board.I2C())
        except Exception as e:
            raise RuntimeError(
                f"Failed to initialize Motor HAT at 0x{i2c_address:02x}: {e}\n"
                f"Check: sudo i2cdetect -y -r 7  (Orin Nano uses bus 7)\n"
                f"Check: export BLINKA_JETSON_IGGPU=1"
            )
        
        # Select motor channels
        self.left_motor = getattr(self.motor_kit, f'motor{left_motor_channel}')
        self.right_motor = getattr(self.motor_kit, f'motor{right_motor_channel}')
        
        # Motor trim values
        self.left_trim = max(min(left_trim, 1.0), -1.0)
        self.right_trim = max(min(right_trim, 1.0), -1.0)
        
        # State tracking
        self._left_speed = 0.0
        self._right_speed = 0.0
        self._lock = threading.Lock()
        
        # Register cleanup
        atexit.register(self.stop)
        
        print(f"✓ Robot initialized (I2C: 0x{i2c_address:02x})")
    
    def _apply_trim(self, left_speed: float, right_speed: float) -> Tuple[float, float]:
        """Apply trim values to motor speeds"""
        left_adjusted = left_speed + (left_speed * self.left_trim)
        right_adjusted = right_speed + (right_speed * self.right_trim)
        return left_adjusted, right_adjusted
    
    def set_motors(self, left_speed: float, right_speed: float) -> None:
        """
        Set motor speeds directly
        
        Args:
            left_speed: Speed for left motor (-1.0 to 1.0)
            right_speed: Speed for right motor (-1.0 to 1.0)
        """
        with self._lock:
            # Clamp speeds
            left_speed = max(min(left_speed, 1.0), -1.0)
            right_speed = max(min(right_speed, 1.0), -1.0)
            
            # Apply trim
            left_speed, right_speed = self._apply_trim(left_speed, right_speed)
            
            # Clamp again after trim
            left_speed = max(min(left_speed, 1.0), -1.0)
            right_speed = max(min(right_speed, 1.0), -1.0)
            
            # Set motor throttle
            self.left_motor.throttle = left_speed
            self.right_motor.throttle = right_speed
            
            # Update state
            self._left_speed = left_speed
            self._right_speed = right_speed
    
    def forward(self, speed: float = 0.5, duration: Optional[float] = None) -> None:
        """
        Drive forward
        
        Args:
            speed: Speed value (0.0 to 1.0)
            duration: Optional duration in seconds (None = continuous)
        """
        self.set_motors(speed, speed)
        if duration:
            time.sleep(duration)
            self.stop()
    
    def backward(self, speed: float = 0.5, duration: Optional[float] = None) -> None:
        """
        Drive backward
        
        Args:
            speed: Speed value (0.0 to 1.0)
            duration: Optional duration in seconds (None = continuous)
        """
        self.set_motors(-speed, -speed)
        if duration:
            time.sleep(duration)
            self.stop()
    
    def left(self, speed: float = 0.5, duration: Optional[float] = None) -> None:
        """
        Turn left (rotate in place)
        
        Args:
            speed: Speed value (0.0 to 1.0)
            duration: Optional duration in seconds (None = continuous)
        """
        self.set_motors(-speed, speed)
        if duration:
            time.sleep(duration)
            self.stop()
    
    def right(self, speed: float = 0.5, duration: Optional[float] = None) -> None:
        """
        Turn right (rotate in place)
        
        Args:
            speed: Speed value (0.0 to 1.0)
            duration: Optional duration in seconds (None = continuous)
        """
        self.set_motors(speed, -speed)
        if duration:
            time.sleep(duration)
            self.stop()
    
    def arc_left(self, speed: float = 0.5, radius: float = 0.5) -> None:
        """
        Arc turn left (differential steering)
        
        Args:
            speed: Forward speed (0.0 to 1.0)
            radius: Turn radius factor (0.0 = sharp, 1.0 = gentle)
        """
        left_speed = speed * radius
        right_speed = speed
        self.set_motors(left_speed, right_speed)
    
    def arc_right(self, speed: float = 0.5, radius: float = 0.5) -> None:
        """
        Arc turn right (differential steering)
        
        Args:
            speed: Forward speed (0.0 to 1.0)
            radius: Turn radius factor (0.0 = sharp, 1.0 = gentle)
        """
        left_speed = speed
        right_speed = speed * radius
        self.set_motors(left_speed, right_speed)
    
    def stop(self) -> None:
        """Stop all motors"""
        self.set_motors(0.0, 0.0)
    
    def get_motor_speeds(self) -> Tuple[float, float]:
        """
        Get current motor speeds
        
        Returns:
            Tuple of (left_speed, right_speed)
        """
        with self._lock:
            return self._left_speed, self._right_speed
    
    def __del__(self):
        """Cleanup on deletion"""
        self.stop()
    
    def __repr__(self):
        left, right = self.get_motor_speeds()
        return f"Robot(left={left:.2f}, right={right:.2f})"


# Test/Demo function
def demo():
    """Run a quick demo of robot movements"""
    print("Starting JetBot demo...")
    robot = Robot()
    
    try:
        print("Forward...")
        robot.forward(speed=0.3, duration=1.0)
        
        print("Backward...")
        robot.backward(speed=0.3, duration=1.0)
        
        print("Left turn...")
        robot.left(speed=0.3, duration=0.5)
        
        print("Right turn...")
        robot.right(speed=0.3, duration=0.5)
        
        print("Arc left...")
        robot.arc_left(speed=0.3, radius=0.5)
        time.sleep(1.0)
        
        print("Arc right...")
        robot.arc_right(speed=0.3, radius=0.5)
        time.sleep(1.0)
        
        print("Stop!")
        robot.stop()
        
        print("Demo complete!")
        
    except KeyboardInterrupt:
        print("\nDemo interrupted")
    finally:
        robot.stop()


if __name__ == "__main__":
    demo()
