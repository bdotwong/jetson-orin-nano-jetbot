# JetBot Migration Guide: Jetson Nano (JetPack 4) → Orin Nano (JetPack 5/6)

## Overview

This guide helps you migrate your JetBot from Jetson Nano (JetPack 4.x) to Jetson Orin Nano (JetPack 5/6). The official JetBot repository doesn't support Orin Nano yet, so we'll use a modern approach.

## What's Changed

### Hardware Differences
- **Jetson Nano**: 4GB RAM, Maxwell GPU, JetPack 4.x
- **Orin Nano**: 4GB/8GB RAM, Ampere GPU, JetPack 5/6 only

### Software Stack Changes

| Component | JetPack 4.6 | JetPack 5.1 | JetPack 6.x |
|-----------|------------|-------------|-------------|
| Ubuntu | 18.04 | 20.04 | 22.04 |
| Python | 3.6 | 3.8 | 3.10 |
| CUDA | 10.2 | 11.4 | 12.2-12.6 |
| TensorRT | 8.0 | 8.5 | 8.6-10.x |
| PyTorch | 1.10 | 1.13 | 2.0+ |
| OpenCV | 4.1 | 4.5 | 4.8+ |

### Breaking Changes
1. **Camera API**: Some CSI camera drivers changed
2. **GPIO Library**: Jetson.GPIO updated for Orin
3. **Motor Control**: Adafruit libraries updated
4. **PyTorch/TensorFlow**: Model compatibility issues
5. **I2C/SPI**: Pin mappings may differ

---

## Installation Options

### Option 1: Docker Container (Recommended)
**Pros**: Isolated environment, easier updates, matches production setups  
**Cons**: Slightly more complex initial setup

### Option 2: Native Installation
**Pros**: Direct hardware access, simpler for beginners  
**Cons**: Harder to manage dependencies, potential conflicts

---

## Quick Start (Recommended Path)

### Step 1: Flash JetPack 6.x

**Using SD Card (Easiest)**
```bash
# Download JetPack 6.2 SD card image from:
# https://developer.nvidia.com/embedded/jetpack

# Flash with Balena Etcher or:
sudo dd if=jetpack-6.2-image.img of=/dev/sdX bs=4M status=progress
```

**Using SDK Manager (Most Control)**
```bash
# On Ubuntu 20.04/22.04 host PC
# Download from: https://developer.nvidia.com/nvidia-sdk-manager
sudo apt install ./sdkmanager_[version]_amd64.deb
sdkmanager
# Select: Jetson Orin Nano, JetPack 6.x
```

### Step 2: Install System Dependencies

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install essential packages
sudo apt install -y \
    python3-pip \
    python3-dev \
    python3-opencv \
    libopencv-dev \
    cmake \
    git \
    nano \
    i2c-tools \
    python3-smbus

# Install Jupyter Lab
pip3 install jupyterlab

# Install camera dependencies
sudo apt install -y v4l-utils
```

### Step 3: Install JetBot Dependencies

```bash
# Clone the updated repository
git clone https://github.com/NVIDIA-AI-IOT/jetbot
cd jetbot

# Install Python dependencies (updated for Python 3.10)
pip3 install \
    traitlets>=5.0 \
    ipywidgets>=8.0 \
    Adafruit-MotorHAT>=1.4.0 \
    Adafruit-SSD1306>=1.6.2 \
    pyzmq \
    numpy \
    pillow

# Install Jetson GPIO
pip3 install Jetson.GPIO

# Install the jetbot package
sudo python3 setup.py install
```

---

## Hardware Setup

### GPIO Pin Mapping (Orin Nano)

The Orin Nano uses the same 40-pin header as Nano, but double-check:

```python
# Test GPIO access
import Jetson.GPIO as GPIO
GPIO.setmode(GPIO.BOARD)
GPIO.setup(7, GPIO.OUT)
GPIO.output(7, GPIO.HIGH)
GPIO.cleanup()
```

### I2C Configuration

```bash
# Check I2C devices
sudo i2cdetect -y -r 1

# Common JetBot devices:
# 0x60 - Motor Driver (Adafruit Motor HAT)
# 0x3C - OLED Display (optional)
```

### Camera Setup

**For IMX219 CSI Camera:**
```bash
# Test camera
gst-launch-1.0 nvarguscamerasrc ! 'video/x-raw(memory:NVMM),width=1280,height=720,framerate=30/1' ! nvvidconv ! xvimagesink

# Or with v4l2:
v4l2-ctl --list-devices
```

---

## Updated Code Examples

### 1. Basic Motor Control (JetPack 6 Compatible)

```python
import time
from adafruit_motorkit import MotorKit
from adafruit_motor import motor

# Initialize motor controller
kit = MotorKit()

def set_motors(left_speed, right_speed):
    """
    Set motor speeds
    left_speed, right_speed: -1.0 to 1.0
    """
    kit.motor1.throttle = max(min(left_speed, 1.0), -1.0)
    kit.motor2.throttle = max(min(right_speed, 1.0), -1.0)

# Example: Drive forward
set_motors(0.5, 0.5)
time.sleep(2)

# Stop
set_motors(0, 0)
```

### 2. Camera Capture (Updated for JetPack 6)

```python
import cv2
import numpy as np

class Camera:
    def __init__(self, width=224, height=224):
        self.width = width
        self.height = height
        self.cap = None
        self._start()
    
    def _start(self):
        # Try CSI camera first
        gst_str = (
            f'nvarguscamerasrc ! '
            f'video/x-raw(memory:NVMM), width=1280, height=720, '
            f'format=(string)NV12, framerate=(fraction)30/1 ! '
            f'nvvidconv ! video/x-raw, width={self.width}, '
            f'height={self.height}, format=(string)BGRx ! '
            f'videoconvert ! video/x-raw, format=(string)BGR ! '
            f'appsink'
        )
        
        self.cap = cv2.VideoCapture(gst_str, cv2.CAP_GSTREAMER)
        
        # Fallback to USB camera
        if not self.cap.isOpened():
            print("CSI camera failed, trying USB camera...")
            self.cap = cv2.VideoCapture(0)
    
    def read(self):
        ret, frame = self.cap.read()
        if ret:
            return cv2.resize(frame, (self.width, self.height))
        return None
    
    def release(self):
        if self.cap:
            self.cap.release()

# Usage
camera = Camera(width=224, height=224)
frame = camera.read()
camera.release()
```

### 3. Robot Class (Modernized)

```python
import time
import threading
import atexit
from adafruit_motorkit import MotorKit

class Robot:
    def __init__(self):
        self.motor_kit = MotorKit()
        self.left_motor = self.motor_kit.motor1
        self.right_motor = self.motor_kit.motor2
        self._running = False
        atexit.register(self.stop)
    
    def set_motors(self, left_speed, right_speed):
        """Set motor speeds (-1.0 to 1.0)"""
        self.left_motor.throttle = max(min(left_speed, 1.0), -1.0)
        self.right_motor.throttle = max(min(right_speed, 1.0), -1.0)
    
    def forward(self, speed=0.5):
        self.set_motors(speed, speed)
    
    def backward(self, speed=0.5):
        self.set_motors(-speed, -speed)
    
    def left(self, speed=0.5):
        self.set_motors(-speed, speed)
    
    def right(self, speed=0.5):
        self.set_motors(speed, -speed)
    
    def stop(self):
        self.set_motors(0, 0)

# Usage
robot = Robot()
robot.forward(0.3)
time.sleep(1)
robot.stop()
```

---

## Jupyter Notebook Setup

### Start Jupyter Lab

```bash
# Create configuration
jupyter lab --generate-config

# Set password
jupyter lab password

# Start server (accessible from any device on network)
jupyter lab --ip=0.0.0.0 --port=8888 --no-browser --allow-root
```

Access at: `http://<jetson-ip>:8888`

---

## Migrating Existing Notebooks

### Common Issues & Fixes

**1. TensorRT Model Compatibility**
```python
# Old (JetPack 4)
import tensorrt as trt

# New (JetPack 6) - May need to rebuild models
# TensorRT 8.6+ has API changes
import tensorrt as trt
# Re-export your PyTorch/ONNX models for new TensorRT version
```

**2. PyTorch Version**
```bash
# Install PyTorch for JetPack 6
pip3 install torch torchvision torchaudio --index-url https://developer.download.nvidia.com/compute/redist/jp/v60
```

**3. CUDA Version Check**
```python
import torch
print(f"PyTorch version: {torch.__version__}")
print(f"CUDA available: {torch.cuda.is_available()}")
print(f"CUDA version: {torch.version.cuda}")
```

---

## Performance Tips for Orin Nano

### 1. Enable Maximum Performance
```bash
# Set to MAXN mode (maximum performance)
sudo nvpmodel -m 0
sudo jetson_clocks
```

### 2. Monitor Resources
```bash
# Check GPU/CPU usage
tegrastats

# Or use jtop
sudo pip3 install jetson-stats
sudo jtop
```

### 3. Optimize Models
- Use TensorRT for inference
- Enable FP16 precision on Orin's Ampere GPU
- Batch operations when possible

---

## Troubleshooting

### Camera Not Detected
```bash
# Check camera module
v4l2-ctl --list-devices

# For CSI camera issues
dmesg | grep -i camera
```

### I2C Device Not Found
```bash
# Check I2C bus
sudo i2cdetect -y -r 1

# Enable I2C (if needed)
sudo usermod -aG i2c $USER
sudo reboot
```

### Motor HAT Not Working
```bash
# Install Adafruit libraries
pip3 install adafruit-circuitpython-motorkit

# Test I2C connection
sudo i2cdetect -y -r 1
# Should show 0x60 for Motor HAT
```

### GPIO Permission Denied
```bash
# Add user to gpio group
sudo groupadd -f -r gpio
sudo usermod -a -G gpio $USER
sudo reboot
```

---

## Next Steps

1. **Test Basic Functions**: Motors, camera, GPIO
2. **Run Example Notebooks**: Start with basic_motion.ipynb
3. **Update AI Models**: Re-train or convert models for new TensorRT
4. **Optimize Performance**: Use nvpmodel and jetson_clocks

## Resources

- [JetPack 6 Release Notes](https://developer.nvidia.com/embedded/jetpack)
- [Jetson Containers](https://github.com/dusty-nv/jetson-containers)
- [NVIDIA Developer Forums](https://forums.developer.nvidia.com/c/agx-autonomous-machines/jetson-embedded-systems/)
- [JetsonHacks](https://jetsonhacks.com/)

---

## Need Help?

- Check the [official JetBot discussions](https://github.com/NVIDIA-AI-IOT/jetbot/discussions)
- Visit [NVIDIA Developer Forums - Jetson](https://forums.developer.nvidia.com/c/agx-autonomous-machines/jetson-embedded-systems/)
- Review [community projects](https://github.com/topics/jetson-orin)
