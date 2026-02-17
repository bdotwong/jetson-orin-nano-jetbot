"""
JetBot Camera Module - JetPack 6 Compatible
Supports CSI cameras (IMX219, IMX477) and USB cameras
Optimized for Jetson Orin Nano
"""

import cv2
import numpy as np
import threading
import atexit
from typing import Optional, Tuple


class Camera:
    """
    Camera interface for JetBot
    
    Features:
    - CSI camera support (via GStreamer)
    - USB camera fallback
    - Threaded capture for better performance
    - Automatic format conversion
    """
    
    def __init__(self, 
                 width: int = 224, 
                 height: int = 224,
                 fps: int = 30,
                 capture_width: int = 1280,
                 capture_height: int = 720,
                 flip_method: int = 0,
                 camera_type: str = 'csi'):
        """
        Initialize camera
        
        Args:
            width: Output frame width
            height: Output frame height
            fps: Frames per second
            capture_width: Native capture width
            capture_height: Native capture height
            flip_method: Image rotation (0=none, 2=180°, etc.)
            camera_type: 'csi' or 'usb'
        """
        self.width = width
        self.height = height
        self.fps = fps
        self.capture_width = capture_width
        self.capture_height = capture_height
        self.flip_method = flip_method
        self.camera_type = camera_type
        
        # Capture state
        self.cap = None
        self.frame = None
        self.running = False
        self._lock = threading.Lock()
        self._thread = None
        
        # Initialize camera
        self._initialize_camera()
        
        # Start capture thread
        self._start_capture_thread()
        
        # Register cleanup
        atexit.register(self.release)
        
        print(f"✓ Camera initialized ({camera_type.upper()}, {width}x{height} @ {fps}fps)")
    
    def _gstreamer_pipeline(self) -> str:
        """
        Build GStreamer pipeline for CSI camera (JetPack 6)
        
        Returns:
            GStreamer pipeline string
        """
        return (
            f'nvarguscamerasrc ! '
            f'video/x-raw(memory:NVMM), '
            f'width=(int){self.capture_width}, '
            f'height=(int){self.capture_height}, '
            f'format=(string)NV12, '
            f'framerate=(fraction){self.fps}/1 ! '
            f'nvvidconv flip-method={self.flip_method} ! '
            f'video/x-raw, '
            f'width=(int){self.width}, '
            f'height=(int){self.height}, '
            f'format=(string)BGRx ! '
            f'videoconvert ! '
            f'video/x-raw, format=(string)BGR ! '
            f'appsink drop=1'
        )
    
    def _initialize_camera(self) -> None:
        """Initialize camera capture"""
        if self.camera_type.lower() == 'csi':
            # Try CSI camera with GStreamer
            gst_pipeline = self._gstreamer_pipeline()
            self.cap = cv2.VideoCapture(gst_pipeline, cv2.CAP_GSTREAMER)
            
            if not self.cap.isOpened():
                print("⚠ CSI camera failed, falling back to USB...")
                self.camera_type = 'usb'
                self._initialize_usb_camera()
        else:
            # Use USB camera
            self._initialize_usb_camera()
        
        if not self.cap or not self.cap.isOpened():
            raise RuntimeError("Failed to open camera")
    
    def _initialize_usb_camera(self) -> None:
        """Initialize USB camera"""
        self.cap = cv2.VideoCapture(0)
        if self.cap.isOpened():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.capture_width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.capture_height)
            self.cap.set(cv2.CAP_PROP_FPS, self.fps)
    
    def _start_capture_thread(self) -> None:
        """Start background capture thread"""
        self.running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
    
    def _capture_loop(self) -> None:
        """Background thread for continuous capture"""
        while self.running:
            ret, frame = self.cap.read()
            if ret:
                # Resize if using USB camera
                if frame.shape[:2] != (self.height, self.width):
                    frame = cv2.resize(frame, (self.width, self.height))
                
                with self._lock:
                    self.frame = frame
            else:
                # Brief pause on failed read
                threading.Event().wait(0.01)
    
    def read(self) -> Optional[np.ndarray]:
        """
        Get latest frame
        
        Returns:
            Frame as numpy array (BGR format) or None if not available
        """
        with self._lock:
            if self.frame is not None:
                return self.frame.copy()
        return None
    
    def read_rgb(self) -> Optional[np.ndarray]:
        """
        Get latest frame in RGB format
        
        Returns:
            Frame as numpy array (RGB format) or None if not available
        """
        frame = self.read()
        if frame is not None:
            return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return None
    
    def capture(self) -> Optional[np.ndarray]:
        """
        Capture a single frame (blocking)
        
        Returns:
            Frame as numpy array (BGR format)
        """
        if self.cap and self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret:
                if frame.shape[:2] != (self.height, self.width):
                    frame = cv2.resize(frame, (self.width, self.height))
                return frame
        return None
    
    def release(self) -> None:
        """Release camera resources"""
        self.running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        
        if self.cap:
            self.cap.release()
            self.cap = None
        
        print("Camera released")
    
    def get_resolution(self) -> Tuple[int, int]:
        """
        Get output resolution
        
        Returns:
            Tuple of (width, height)
        """
        return self.width, self.height
    
    def __del__(self):
        """Cleanup on deletion"""
        self.release()
    
    def __repr__(self):
        return f"Camera({self.camera_type.upper()}, {self.width}x{self.height})"


class CameraViewer:
    """
    Simple camera viewer for testing
    """
    
    def __init__(self, camera: Camera, window_name: str = "JetBot Camera"):
        """
        Initialize viewer
        
        Args:
            camera: Camera instance
            window_name: OpenCV window name
        """
        self.camera = camera
        self.window_name = window_name
    
    def show(self, max_fps: int = 30) -> None:
        """
        Display camera feed in window
        
        Args:
            max_fps: Maximum display framerate
        """
        print(f"Showing camera feed (press 'q' to quit)...")
        
        frame_time = 1.0 / max_fps
        
        try:
            while True:
                start_time = cv2.getTickCount()
                
                frame = self.camera.read()
                if frame is not None:
                    # Add FPS counter
                    fps = cv2.getTickFrequency() / (cv2.getTickCount() - start_time)
                    cv2.putText(frame, f"FPS: {fps:.1f}", (10, 30),
                               cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                    
                    cv2.imshow(self.window_name, frame)
                
                # Check for quit
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
                
                # Limit framerate
                elapsed = (cv2.getTickCount() - start_time) / cv2.getTickFrequency()
                if elapsed < frame_time:
                    threading.Event().wait(frame_time - elapsed)
                    
        except KeyboardInterrupt:
            print("\nViewer interrupted")
        finally:
            cv2.destroyAllWindows()


def test_camera():
    """Test camera functionality"""
    print("Testing camera...")
    
    # Try CSI camera first
    try:
        camera = Camera(width=640, height=480, camera_type='csi')
    except:
        print("CSI camera not available, trying USB...")
        camera = Camera(width=640, height=480, camera_type='usb')
    
    try:
        # Read a few frames
        print("Capturing test frames...")
        for i in range(10):
            frame = camera.read()
            if frame is not None:
                print(f"Frame {i+1}: {frame.shape}")
            else:
                print(f"Frame {i+1}: None")
        
        # Show live feed
        viewer = CameraViewer(camera)
        viewer.show(max_fps=30)
        
    finally:
        camera.release()


if __name__ == "__main__":
    test_camera()
