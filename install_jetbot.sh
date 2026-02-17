#!/bin/bash

# JetBot Installation Script for Jetson Orin Nano (JetPack 6)
# This script installs all dependencies for JetBot on JetPack 6.x

set -e  # Exit on error

echo "========================================="
echo "JetBot Setup for Jetson Orin Nano"
echo "JetPack 6.x Compatible"
echo "========================================="
echo ""

# Check if running on Jetson
if [ ! -f /etc/nv_tegra_release ]; then
    echo "Error: This script must be run on a Jetson device"
    exit 1
fi

# Check JetPack version
JETPACK_VERSION=$(cat /etc/nv_tegra_release | grep -oP 'R\K[0-9]+')
if [ "$JETPACK_VERSION" -lt 36 ]; then
    echo "Warning: This script is designed for JetPack 6 (R36+)"
    echo "Detected version: R$JETPACK_VERSION"
    read -p "Continue anyway? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

echo "Step 1: Updating system packages..."
sudo apt update
sudo apt upgrade -y

echo ""
echo "Step 2: Installing system dependencies..."
sudo apt install -y \
    python3-pip \
    python3-dev \
    python3-opencv \
    python3-numpy \
    libopencv-dev \
    cmake \
    git \
    nano \
    i2c-tools \
    python3-smbus \
    libjpeg-dev \
    zlib1g-dev \
    libpython3-dev \
    libavcodec-dev \
    libavformat-dev \
    libswscale-dev \
    v4l-utils

echo ""
echo "Step 3: Setting up Python environment..."

# Upgrade pip
python3 -m pip install --upgrade pip

# Install core Python packages
pip3 install --upgrade \
    setuptools \
    wheel \
    Cython

echo ""
echo "Step 4: Installing JetBot dependencies..."

# Install Jupyter
pip3 install \
    jupyterlab \
    ipywidgets \
    widgetsnbextension

# ── Motor HAT (Adafruit Motor HAT v2) ─────────────────────────────────────
# Old library (JetPack 4): Adafruit-MotorHAT  → DEPRECATED, do not use
# New library: adafruit-blinka + adafruit-circuitpython-motorkit
# NOTE: Blinka may not detect Orin Nano automatically (GitHub #951).
# The BLINKA_JETSON_IGGPU=1 env var is the current workaround.
pip3 install --upgrade adafruit-blinka adafruit-platformdetect
pip3 install adafruit-circuitpython-motorkit

# ── PiOLED display (SSD1306) ───────────────────────────────────────────────
# Old library (JetPack 4): Adafruit-SSD1306  → DEPRECATED, do not use
# New library: adafruit-circuitpython-ssd1306 (requires Blinka)
# HOWEVER: due to Orin Nano Blinka detection issue (#951), we use
# smbus2 for raw I2C access (no Blinka dependency for the display).
pip3 install smbus2

# ── GPIO ──────────────────────────────────────────────────────────────────
pip3 install Jetson.GPIO

# ── Computer vision ───────────────────────────────────────────────────────
pip3 install \
    opencv-python \
    pillow \
    matplotlib \
    psutil

# ── OAK-D (Luxonis DepthAI) ───────────────────────────────────────────────
echo ""
echo "Step 4b: Installing OAK-D (Luxonis DepthAI) dependencies..."
# Official Luxonis dependency installer (sets up udev rules, libusb, etc.)
sudo wget -qO- https://docs.luxonis.com/install_dependencies.sh | bash
# Python SDK
pip3 install depthai
# Required on ARM/Jetson to avoid OpenBLAS CORETYPE errors with DepthAI
echo 'export OPENBLAS_CORETYPE=ARMV8' >> ~/.bashrc

# ── Blinka env var for Orin Nano board detection ───────────────────────────
echo 'export BLINKA_JETSON_IGGPU=1' >> ~/.bashrc

# Install PyTorch (JetPack 6 specific)
echo ""
echo "Step 5: Installing PyTorch for JetPack 6..."
pip3 install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

echo ""
echo "Step 6: Installing additional utilities..."
pip3 install \
    pyzmq \
    numpy \
    traitlets \
    psutil

# Install jetson-stats for monitoring
sudo pip3 install jetson-stats

echo ""
echo "Step 7: Configuring I2C permissions..."
sudo groupadd -f i2c
sudo usermod -aG i2c $USER

echo ""
echo "Step 8: Configuring GPIO permissions..."
sudo groupadd -f gpio
sudo usermod -aG gpio $USER

echo ""
echo "Step 9: Setting up Jupyter configuration..."

# Create Jupyter config directory
mkdir -p ~/.jupyter

# Generate config if it doesn't exist
if [ ! -f ~/.jupyter/jupyter_lab_config.py ]; then
    jupyter lab --generate-config
fi

# Set up password (if not already set)
if [ ! -f ~/.jupyter/jupyter_server_config.json ]; then
    echo ""
    echo "Setting up Jupyter password..."
    jupyter lab password
fi

echo ""
echo "Step 10: Creating JetBot directory structure..."
mkdir -p ~/jetbot
mkdir -p ~/jetbot/notebooks
mkdir -p ~/jetbot/data

echo ""
echo "Step 11: Downloading JetBot code..."
cd ~/jetbot
if [ ! -d "jetbot" ]; then
    git clone https://github.com/NVIDIA-AI-IOT/jetbot.git
else
    echo "JetBot repository already exists, pulling latest changes..."
    cd jetbot
    git pull
    cd ..
fi

echo ""
echo "Step 12: Testing installations..."

# Test Python imports
python3 << EOF
import sys
print("Testing Python imports...")

try:
    import cv2
    print("✓ OpenCV")
except ImportError as e:
    print("✗ OpenCV:", e)

try:
    import numpy
    print("✓ NumPy")
except ImportError as e:
    print("✗ NumPy:", e)

try:
    import torch
    print(f"✓ PyTorch {torch.__version__}")
    if torch.cuda.is_available():
        print(f"  ✓ CUDA available (version {torch.version.cuda})")
    else:
        print("  ✗ CUDA not available")
except ImportError as e:
    print("✗ PyTorch:", e)

try:
    import Jetson.GPIO
    print("✓ Jetson.GPIO")
except ImportError as e:
    print("✗ Jetson.GPIO:", e)

try:
    from adafruit_motorkit import MotorKit
    print("✓ Adafruit MotorKit")
except ImportError as e:
    print("✗ Adafruit MotorKit:", e)

try:
    import jupyterlab
    print("✓ JupyterLab")
except ImportError as e:
    print("✗ JupyterLab:", e)

print("\nPython version:", sys.version)
EOF

# Test I2C
echo ""
echo "Testing I2C bus..."
if command -v i2cdetect &> /dev/null; then
    echo "I2C devices on bus 1:"
    sudo i2cdetect -y -r 1
else
    echo "i2cdetect not found"
fi

# Test camera
echo ""
echo "Testing camera detection..."
echo "CSI cameras (nvarguscamerasrc):"
gst-launch-1.0 nvarguscamerasrc num-buffers=1 ! fakesink 2>&1 | grep -i "error" || echo "  CSI camera may be available"
echo ""
echo "USB cameras (v4l2):"
v4l2-ctl --list-devices 2>&1 || echo "  No USB cameras detected"

echo ""
echo "========================================="
echo "Installation Complete!"
echo "========================================="
echo ""
echo "Next steps:"
echo "1. Reboot your Jetson to apply group permissions:"
echo "   sudo reboot"
echo ""
echo "2. After reboot, start Jupyter Lab:"
echo "   cd ~/jetbot"
echo "   jupyter lab --ip=0.0.0.0 --port=8888 --no-browser"
echo ""
echo "3. Access Jupyter in your browser at:"
echo "   http://$(hostname -I | awk '{print $1}'):8888"
echo ""
echo "4. Test your JetBot with the provided Python scripts:"
echo "   python3 ~/jetbot_robot.py"
echo "   python3 ~/jetbot_camera.py"
echo ""
echo "========================================="
echo "Useful commands:"
echo "  sudo nvpmodel -m 0        # Maximum performance mode"
echo "  sudo jetson_clocks        # Maximize clock speeds"
echo "  jtop                      # Monitor system resources"
echo "  sudo i2cdetect -y -r 1    # Check I2C devices"
echo "========================================="
