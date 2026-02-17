# JetBot for Jetson Orin Nano - JetPack 6 Migration Package

> **Modernized JetBot code for Jetson Orin Nano with JetPack 5/6 support**

This package provides updated, user-friendly code to run JetBot on Jetson Orin Nano with JetPack 5.x or 6.x, since the official repository only supports JetPack 4.x.

## 📦 What's Included

- **Complete Migration Guide** (`jetbot-orin-migration-guide.md`) - Comprehensive documentation
- **Modernized Robot Class** (`jetbot_robot.py`) - Python 3.10 compatible motor control
- **Updated Camera Module** (`jetbot_camera.py`) - CSI and USB camera support for JetPack 6
- **Installation Script** (`install_jetbot.sh`) - Automated setup for all dependencies
- **Quick Start Notebook** (`jetbot_quickstart.ipynb`) - Interactive Jupyter tutorial

## 🚀 Quick Start

### 1. Flash JetPack 6

Download and flash JetPack 6.x to your Orin Nano:
- **SD Card Image**: https://developer.nvidia.com/embedded/jetpack
- Use Balena Etcher or `dd` command

### 2. Run Installation Script

```bash
# Copy this package to your Jetson Orin Nano
# Then run:
chmod +x install_jetbot.sh
./install_jetbot.sh
```

The script will:
- Install all system dependencies
- Set up Python environment
- Install PyTorch for JetPack 6
- Configure I2C and GPIO permissions
- Set up Jupyter Lab
- Test installations

### 3. Reboot

```bash
sudo reboot
```

### 4. Start Using JetBot

```bash
# Test motor control
python3 jetbot_robot.py

# Test camera
python3 jetbot_camera.py

# Or start Jupyter Lab for interactive control
jupyter lab --ip=0.0.0.0 --port=8888 --no-browser
```

Access Jupyter at: `http://<jetson-ip>:8888`

## 📚 Documentation

### Key Files

| File | Description |
|------|-------------|
| `jetbot-orin-migration-guide.md` | Complete migration guide with troubleshooting |
| `jetbot_robot.py` | Robot control class with motor functions |
| `jetbot_camera.py` | Camera interface with threading support |
| `install_jetbot.sh` | Automated installation script |
| `jetbot_quickstart.ipynb` | Interactive tutorial notebook |

### Hardware Requirements

- **Jetson Orin Nano Developer Kit** (4GB or 8GB)
- **Motor Driver**: Adafruit Motor HAT v2 (I2C address 0x60)
- **Camera**: IMX219 CSI camera or USB webcam
- **Power**: 5V/4A power supply
- **Wheels & Chassis**: Compatible with original JetBot design

### Software Requirements

- **JetPack**: 6.0 or later (recommended: 6.2+)
- **Python**: 3.10+
- **CUDA**: 12.2+ (included in JetPack)
- **PyTorch**: 2.0+ (installed by script)

## 🎯 Usage Examples

### Basic Motor Control

```python
from jetbot_robot import Robot
import time

# Initialize robot
robot = Robot()

# Drive forward for 2 seconds
robot.forward(speed=0.5, duration=2.0)

# Turn left
robot.left(speed=0.4, duration=0.5)

# Stop
robot.stop()
```

### Camera Capture

```python
from jetbot_camera import Camera
import cv2

# Initialize camera
camera = Camera(width=224, height=224)

# Capture frame
frame = camera.read()

# Save image
cv2.imwrite('capture.jpg', frame)

# Cleanup
camera.release()
```

### Combined Robot + Camera

```python
from jetbot_robot import Robot
from jetbot_camera import Camera
import time

robot = Robot()
camera = Camera()

# Simple obstacle avoidance (placeholder logic)
for _ in range(100):
    frame = camera.read()
    
    # Add your AI/CV logic here
    # For now, just drive forward
    robot.forward(speed=0.3)
    time.sleep(0.1)

robot.stop()
camera.release()
```

## 🔧 Troubleshooting

### Motor HAT Not Detected

```bash
# Check I2C connection
sudo i2cdetect -y -r 1

# Should show device at 0x60
# If not, check wiring and connections
```

### Camera Not Working

```bash
# For CSI camera
gst-launch-1.0 nvarguscamerasrc ! fakesink

# For USB camera
v4l2-ctl --list-devices

# Check permissions
sudo usermod -aG video $USER
```

### GPIO Permission Denied

```bash
# Add user to gpio group
sudo groupadd -f gpio
sudo usermod -aG gpio $USER
sudo reboot
```

### Import Errors

```bash
# Reinstall dependencies
pip3 install --upgrade --force-reinstall \
    adafruit-circuitpython-motorkit \
    Jetson.GPIO
```

## 🎓 Next Steps

1. **Follow the Quick Start Notebook** - Run `jetbot_quickstart.ipynb` in Jupyter
2. **Read the Migration Guide** - Full details in `jetbot-orin-migration-guide.md`
3. **Explore Examples** - Check the original JetBot repo for inspiration
4. **Build AI Models** - Use PyTorch/TensorRT for autonomous navigation

## 📝 Key Differences from JetPack 4

| Aspect | JetPack 4 | JetPack 6 |
|--------|-----------|-----------|
| Ubuntu | 18.04 | 22.04 |
| Python | 3.6 | 3.10 |
| CUDA | 10.2 | 12.6 |
| PyTorch | 1.10 | 2.0+ |
| Camera API | Legacy | GStreamer-based |
| GPIO | jetbot.GPIO | Jetson.GPIO |

## 🤝 Contributing

This is a community migration package. Improvements welcome! Common contributions:
- Additional example notebooks
- Hardware compatibility updates
- Performance optimizations
- Bug fixes

## 📖 Resources

- **Official JetBot**: https://github.com/NVIDIA-AI-IOT/jetbot
- **JetPack Documentation**: https://developer.nvidia.com/embedded/jetpack
- **NVIDIA Forums**: https://forums.developer.nvidia.com/c/agx-autonomous-machines/jetson-embedded-systems/
- **JetsonHacks**: https://jetsonhacks.com/

## ⚙️ Performance Tips

```bash
# Enable maximum performance mode
sudo nvpmodel -m 0
sudo jetson_clocks

# Monitor resources
sudo pip3 install jetson-stats
jtop

# Check temperatures
tegrastats
```

## 🐛 Known Issues

1. **No Official SD Card Image**: Unlike Jetson Nano, Orin Nano requires manual setup
2. **TensorRT Models**: Need to be re-exported for new TensorRT version
3. **Some Notebooks**: May need updates for Python 3.10 compatibility

## 📄 License

This migration package follows the MIT license of the original JetBot project.

## 🙏 Acknowledgments

- NVIDIA AI-IOT team for the original JetBot
- Community contributors for JetPack 6 compatibility work
- Dusty-NV for jetson-containers inspiration

---

**Happy Building! 🤖**

For questions, check the migration guide or visit the NVIDIA Developer Forums.
