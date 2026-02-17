"""
JetBot Camera Module - JetPack 6 Compatible
Supports OAK-D (DepthAI), CSI cameras (IMX219), and USB cameras
Optimized for Jetson Orin Nano

CAMERA TYPE SELECTION:
  'oakd'  - Luxonis OAK-D via DepthAI SDK (USB3, depth + colour + stereo)
  'csi'   - CSI camera via GStreamer/nvarguscamerasrc (e.g. IMX219)
  'usb'   - Standard USB webcam via OpenCV/V4L2

INSTALL DEPS:
  OAK-D:  sudo wget -qO- https://docs.luxonis.com/install_dependencies.sh | bash
          pip3 install depthai
          echo 'export OPENBLAS_CORETYPE=ARMV8' >> ~/.bashrc
  CSI/USB: pip3 install opencv-python  (included in JetPack 6)
"""

import cv2
import numpy as np
import threading
import atexit
from typing import Optional, Tuple


# ─────────────────────────────────────────────────────────────
# OAK-D Camera  (Luxonis DepthAI)
# ─────────────────────────────────────────────────────────────

class OakDCamera:
    """
    Luxonis OAK-D camera using the DepthAI Python SDK.

    Key differences vs the original CSI camera:
      - Uses 'depthai' package  — NOT OpenCV VideoCapture / GStreamer
      - Connects via USB3 (auto-falls back to USB2 if needed)
      - Provides colour RGB, left/right mono, AND stereo depth frames
      - Intel Myriad X VPU runs neural nets ON the camera device itself,
        offloading inference from the Orin Nano CPU/GPU entirely
      - No kernel driver or V4L2 device node required

    Power note:
      The Orin Nano USB port can usually power the OAK-D directly.
      If you see random disconnects under motor load, use a powered
      USB hub or the Luxonis Y-Adapter cable.
    """

    def __init__(self,
                 width: int = 300,
                 height: int = 300,
                 fps: int = 30,
                 enable_depth: bool = False):
        """
        Args:
            width:        Output colour frame width in pixels
            height:       Output colour frame height in pixels
            fps:          Requested frames per second (colour max ~60)
            enable_depth: Also open the stereo depth stream
        """
        try:
            import depthai as dai
        except ImportError:
            raise ImportError(
                "depthai package not found.\n"
                "Install with:\n"
                "  sudo wget -qO- https://docs.luxonis.com/install_dependencies.sh | bash\n"
                "  pip3 install depthai\n"
                "  echo 'export OPENBLAS_CORETYPE=ARMV8' >> ~/.bashrc\n"
                "  source ~/.bashrc"
            )

        self.dai = dai
        self.width = width
        self.height = height
        self.fps = fps
        self.enable_depth = enable_depth

        self.frame_color = None
        self.frame_depth = None
        self._lock = threading.Lock()
        self.running = False
        self._thread = None
        self._device = None

        self._pipeline = self._build_pipeline()
        self._start()
        atexit.register(self.release)
        print(f"✓ OAK-D initialized ({width}x{height} @ {fps}fps, "
              f"depth={'on' if enable_depth else 'off'})")

    def _build_pipeline(self):
        """Construct the DepthAI processing pipeline."""
        dai = self.dai
        pipeline = dai.Pipeline()

        # ── Colour camera ──────────────────────────────────────
        cam_rgb = pipeline.create(dai.node.ColorCamera)
        cam_rgb.setPreviewSize(self.width, self.height)
        cam_rgb.setInterleaved(False)
        cam_rgb.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)
        cam_rgb.setFps(self.fps)
        cam_rgb.setResolution(
            dai.ColorCameraProperties.SensorResolution.THE_1080_P
        )
        xout_rgb = pipeline.create(dai.node.XLinkOut)
        xout_rgb.setStreamName("rgb")
        cam_rgb.preview.link(xout_rgb.input)

        # ── Optional stereo depth ──────────────────────────────
        if self.enable_depth:
            mono_left = pipeline.create(dai.node.MonoCamera)
            mono_right = pipeline.create(dai.node.MonoCamera)
            mono_left.setResolution(
                dai.MonoCameraProperties.SensorResolution.THE_400_P
            )
            mono_right.setResolution(
                dai.MonoCameraProperties.SensorResolution.THE_400_P
            )
            mono_left.setBoardSocket(dai.CameraBoardSocket.CAM_B)
            mono_right.setBoardSocket(dai.CameraBoardSocket.CAM_C)

            stereo = pipeline.create(dai.node.StereoDepth)
            stereo.setDefaultProfilePreset(
                dai.node.StereoDepth.PresetMode.HIGH_DENSITY
            )
            stereo.setLeftRightCheck(True)
            stereo.setSubpixel(False)
            mono_left.out.link(stereo.left)
            mono_right.out.link(stereo.right)

            xout_depth = pipeline.create(dai.node.XLinkOut)
            xout_depth.setStreamName("depth")
            stereo.depth.link(xout_depth.input)

        return pipeline

    def _start(self):
        self._device = self.dai.Device(self._pipeline)
        self._rgb_queue = self._device.getOutputQueue(
            name="rgb", maxSize=4, blocking=False
        )
        if self.enable_depth:
            self._depth_queue = self._device.getOutputQueue(
                name="depth", maxSize=4, blocking=False
            )
        self.running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def _capture_loop(self):
        while self.running:
            rgb_data = self._rgb_queue.tryGet()
            if rgb_data is not None:
                with self._lock:
                    self.frame_color = rgb_data.getCvFrame()   # BGR ndarray

            if self.enable_depth:
                depth_data = self._depth_queue.tryGet()
                if depth_data is not None:
                    with self._lock:
                        self.frame_depth = depth_data.getCvFrame()  # uint16 mm

            threading.Event().wait(0.005)

    # ── Public API ──────────────────────────────────────────────

    def read(self) -> Optional[np.ndarray]:
        """Latest BGR colour frame, or None if not yet received."""
        with self._lock:
            return self.frame_color.copy() if self.frame_color is not None else None

    def read_rgb(self) -> Optional[np.ndarray]:
        """Latest RGB colour frame."""
        frame = self.read()
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if frame is not None else None

    def read_depth(self) -> Optional[np.ndarray]:
        """
        Latest stereo depth frame (uint16, millimetres).
        Requires enable_depth=True at construction.
        """
        if not self.enable_depth:
            raise RuntimeError("Re-init OakDCamera with enable_depth=True")
        with self._lock:
            return self.frame_depth.copy() if self.frame_depth is not None else None

    def get_resolution(self) -> Tuple[int, int]:
        return self.width, self.height

    def release(self):
        self.running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        if self._device:
            self._device.close()
            self._device = None
        print("OAK-D camera released")

    def __repr__(self):
        return f"OakDCamera({self.width}x{self.height}, depth={self.enable_depth})"


# ─────────────────────────────────────────────────────────────
# CSI Camera  (original JetBot camera, IMX219)
# ─────────────────────────────────────────────────────────────

class CsiCamera:
    """
    CSI ribbon-cable camera via GStreamer nvarguscamerasrc.
    This is what the original JetBot used on Jetson Nano.
    Still works on Orin Nano with JetPack 6.
    """

    def __init__(self, width=224, height=224, fps=30,
                 capture_width=1280, capture_height=720, flip_method=0):
        self.width = width
        self.height = height
        gst = (
            f'nvarguscamerasrc ! '
            f'video/x-raw(memory:NVMM), width={capture_width}, '
            f'height={capture_height}, format=NV12, framerate={fps}/1 ! '
            f'nvvidconv flip-method={flip_method} ! '
            f'video/x-raw, width={width}, height={height}, format=BGRx ! '
            f'videoconvert ! video/x-raw, format=BGR ! appsink drop=1'
        )
        self.cap = cv2.VideoCapture(gst, cv2.CAP_GSTREAMER)
        if not self.cap.isOpened():
            raise RuntimeError(
                "CSI camera failed. Check cable and run:\n"
                "  gst-launch-1.0 nvarguscamerasrc num-buffers=1 ! fakesink"
            )
        self.frame = None
        self.running = True
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        atexit.register(self.release)
        print(f"✓ CSI camera initialized ({width}x{height} @ {fps}fps)")

    def _loop(self):
        while self.running:
            ret, f = self.cap.read()
            if ret:
                with self._lock:
                    self.frame = f

    def read(self):
        with self._lock:
            return self.frame.copy() if self.frame is not None else None

    def read_rgb(self):
        f = self.read()
        return cv2.cvtColor(f, cv2.COLOR_BGR2RGB) if f is not None else None

    def get_resolution(self):
        return self.width, self.height

    def release(self):
        self.running = False
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.cap.release()
        print("CSI camera released")


# ─────────────────────────────────────────────────────────────
# USB Camera
# ─────────────────────────────────────────────────────────────

class UsbCamera:
    """Standard USB webcam via V4L2."""

    def __init__(self, width=224, height=224, fps=30, device_id=0):
        self.width = width
        self.height = height
        self.cap = cv2.VideoCapture(device_id)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        if not self.cap.isOpened():
            raise RuntimeError(f"USB camera /dev/video{device_id} not found")
        self.frame = None
        self.running = True
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        atexit.register(self.release)
        print(f"✓ USB camera initialized ({width}x{height} @ {fps}fps)")

    def _loop(self):
        while self.running:
            ret, f = self.cap.read()
            if ret:
                with self._lock:
                    self.frame = cv2.resize(f, (self.width, self.height))

    def read(self):
        with self._lock:
            return self.frame.copy() if self.frame is not None else None

    def read_rgb(self):
        f = self.read()
        return cv2.cvtColor(f, cv2.COLOR_BGR2RGB) if f is not None else None

    def get_resolution(self):
        return self.width, self.height

    def release(self):
        self.running = False
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.cap.release()
        print("USB camera released")


# ─────────────────────────────────────────────────────────────
# Factory helper
# ─────────────────────────────────────────────────────────────

def Camera(camera_type: str = 'oakd', **kwargs):
    """
    Return the right camera object by type string.

    Usage:
        cam = Camera('oakd', width=300, height=300, enable_depth=True)
        cam = Camera('csi',  width=224, height=224)
        cam = Camera('usb',  device_id=0)
    """
    t = camera_type.lower()
    if t == 'oakd':
        return OakDCamera(**kwargs)
    elif t == 'csi':
        return CsiCamera(**kwargs)
    elif t == 'usb':
        return UsbCamera(**kwargs)
    else:
        raise ValueError(f"Unknown camera_type '{camera_type}'. Choose 'oakd', 'csi', or 'usb'.")


# ─────────────────────────────────────────────────────────────
# Quick test
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import time
    print("Testing OAK-D camera…")
    cam = Camera('oakd', width=300, height=300, enable_depth=True)
    time.sleep(1.0)
    for i in range(5):
        f = cam.read()
        d = cam.read_depth()
        print(f"  Frame {i+1}: colour={f.shape if f is not None else None}, "
              f"depth={d.shape if d is not None else None}")
    cam.release()
