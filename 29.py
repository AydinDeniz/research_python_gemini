# drone_control.py (conceptual)
from dronekit import connect, VehicleMode, LocationGlobalRelative
import time

# Connection string for SITL (Software In The Loop) simulation
# For a real drone, it might be '/dev/ttyACM0' or '/dev/ttyUSB0'
# or a network address if using a companion computer over Ethernet/WiFi
CONNECTION_STRING = "tcp:127.0.0.1:5760" # Example for SITL

def connect_drone():
    """Connects to the drone and returns the Vehicle object."""
    print(f"Connecting to drone on: {CONNECTION_STRING}")
    vehicle = connect(CONNECTION_STRING, wait_ready=True, timeout=60)
    print("Drone connected!")
    return vehicle

def arm_and_takeoff(vehicle, target_altitude):
    """Arms the drone and takes off to a specified altitude."""
    print("Basic pre-arm checks")
    # Wait for GPS fix if needed, or disable it for indoor testing (carefully!)
    # while not vehicle.gps_0.fix_type > 1:
    #     print("Waiting for GPS fix...")
    #     time.sleep(1)

    print("Arming motors")
    vehicle.mode = VehicleMode("GUIDED")
    vehicle.armed = True
    while not vehicle.armed:
        print(" Waiting for arming...")
        time.sleep(1)

    print(f"Taking off to {target_altitude} meters!")
    vehicle.simple_takeoff(target_altitude)

    while True:
        print(f" Altitude: {vehicle.location.global_relative_frame.alt:.2f}")
        if vehicle.location.global_relative_frame.alt >= target_altitude * 0.95:
            print("Reached target altitude")
            break
        time.sleep(1)

def send_velocity_command(vehicle, velocity_x, velocity_y, velocity_z, duration):
    """
    Move vehicle in direction based on specified velocity vectors.
    velocity_x: North (positive) / South (negative)
    velocity_y: East (positive) / West (negative)
    velocity_z: Down (positive) / Up (negative)
    """
    msg = vehicle.message_factory.set_position_target_local_ned_encode(
        0,       # time_boot_ms (not used)
        0, 0,    # target system, target component
        mavutil.mavlink.MAV_FRAME_BODY_OFFSET_NED, # frame
        0b0000111111000111, # type_mask (only speeds enabled)
        0, 0, 0, # x, y, z positions (not used)
        velocity_x, velocity_y, velocity_z, # x, y, z velocity in m/s
        0, 0, 0, # x, y, z acceleration (not supported yet, ignored in ArduCopter)
        0, 0)    # yaw, yaw_rate (not used)

    # Send command for specified duration
    for _ in range(0, duration):
        vehicle.send_mavlink(msg)
        time.sleep(1)

# Example usage (will be integrated into main loop)
# if __name__ == "__main__":
#     vehicle = connect_drone()
#     arm_and_takeoff(vehicle, 5) # Take off to 5 meters
#     send_velocity_command(vehicle, 0, 0, -0.5, 5) # Move up for 5 seconds
#     print("Landing...")
#     vehicle.mode = VehicleMode("LAND")
#     vehicle.close()
#     print("Drone disconnected.")
# camera_handler.py (conceptual)
import cv2
import time

class CameraHandler:
    def __init__(self, camera_index=0):
        self.cap = cv2.VideoCapture(camera_index) # 0 for default camera
        if not self.cap.isOpened():
            raise IOError(f"Cannot open webcam at index {camera_index}")
        print(f"Camera {camera_index} initialized.")
        
        # Set resolution (optional, might vary by camera)
        # self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        # self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    def get_frame(self):
        """Captures a single frame from the camera."""
        ret, frame = self.cap.read()
        if not ret:
            print("Failed to grab frame.")
            return None
        return frame

    def release(self):
        """Releases the camera resource."""
        self.cap.release()
        print("Camera released.")

# Example usage (will be integrated into main loop)
# if __name__ == "__main__":
#     camera = CameraHandler(0)
#     try:
#         while True:
#             frame = camera.get_frame()
#             if frame is not None:
#                 cv2.imshow('Camera Feed', frame)
#                 if cv2.waitKey(1) & 0xFF == ord('q'):
#                     break
#             time.sleep(0.01) # Small delay
#     finally:
#         camera.release()
#         cv2.destroyAllWindows()
# yolo_detector.py (conceptual)
# Requires 'ultralytics' package and PyTorch
from ultralytics import YOLO
import cv2
import numpy as np

class YOLODetector:
    def __init__(self, model_path='yolov8n.pt', confidence_threshold=0.5):
        """
        Initializes the YOLO model.
        model_path: Path to the YOLO model weights (e.g., 'yolov8n.pt' for nano, 'yolov8s.pt' for small).
                    These will be downloaded automatically if not found locally.
        confidence_threshold: Minimum confidence to consider a detection valid.
        """
        print(f"Loading YOLO model: {model_path}")
        self.model = YOLO(model_path)
        self.confidence_threshold = confidence_threshold
        print("YOLO model loaded.")

    def detect(self, frame):
        """
        Performs object detection on a single frame.
        Returns a list of detected objects, each with bounding box and class.
        """
        if frame is None:
            return []

        results = self.model(frame, verbose=False) # verbose=False suppresses console output per frame

        detections = []
        for r in results:
            boxes = r.boxes
            for box in boxes:
                conf = box.conf.item() # Confidence score
                if conf >= self.confidence_threshold:
                    xyxy = box.xyxy.cpu().numpy().astype(int)[0] # Bounding box coordinates [x1, y1, x2, y2]
                    cls = int(box.cls.item()) # Class ID
                    name = self.model.names[cls] # Class name

                    detections.append({
                        "box": xyxy,
                        "confidence": conf,
                        "class_id": cls,
                        "class_name": name
                    })
        return detections

    def draw_detections(self, frame, detections):
        """Draws bounding boxes and labels on the frame."""
        for det in detections:
            x1, y1, x2, y2 = det['box']
            label = f"{det['class_name']} {det['confidence']:.2f}"
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
        return frame

# Example usage (will be integrated into main loop)
# if __name__ == "__main__":
#     detector = YOLODetector()
#     camera = CameraHandler(0)
#     try:
#         while True:
#             frame = camera.get_frame()
#             if frame is not None:
#                 detections = detector.detect(frame)
#                 frame_with_detections = detector.draw_detections(frame.copy(), detections)
#                 cv2.imshow('YOLO Detection', frame_with_detections)
#                 if cv2.waitKey(1) & 0xFF == ord('q'):
#                     break
#             time.sleep(0.01)
#     finally:
#         camera.release()
#         cv2.destroyAllWindows()
# avoidance_logic.py (conceptual)
import numpy as np

# --- Obstacle Avoidance Parameters ---
# Threshold for considering an object "too close" based on its bounding box area
# This is a very rough estimate; real systems use depth sensors or stereo vision.
PROXIMITY_THRESHOLD_AREA = 0.15 # If object takes up >15% of frame area, it's "close"
PROXIMITY_THRESHOLD_HEIGHT = 0.6 # If object takes up >60% of frame height, it's "close"

AVOID_SPEED = 0.5 # m/s - how fast to move to avoid
FORWARD_SPEED = 0.3 # m/s - normal cruising speed

def calculate_avoidance_vector(detections, frame_width, frame_height):
    """
    Calculates a velocity vector to avoid detected obstacles.
    This is a simplified reactive avoidance strategy.
    
    Returns (velocity_x, velocity_y, velocity_z)
    """
    
    # Default: move forward slowly
    velocity_x = FORWARD_SPEED # North (forward)
    velocity_y = 0.0 # East/West
    velocity_z = 0.0 # Up/Down

    if not detections:
        return velocity_x, velocity_y, velocity_z # No obstacles, just move forward

    # Prioritize the closest/largest obstacle
    closest_obstacle = None
    max_obstacle_area = 0
    
    for det in detections:
        x1, y1, x2, y2 = det['box']
        box_width = x2 - x1
        box_height = y2 - y1
        box_area = box_width * box_height
        
        # Normalize area by frame size
        normalized_area = box_area / (frame_width * frame_height)

        if normalized_area > max_obstacle_area:
            max_obstacle_area = normalized_area
            closest_obstacle = det
            
    if closest_obstacle:
        x1, y1, x2, y2 = closest_obstacle['box']
        box_center_x = (x1 + x2) / 2
        box_center_y = (y1 + y2) / 2
        box_height = y2 - y1

        normalized_box_height = box_height / frame_height

        print(f"Detected obstacle: {closest_obstacle['class_name']} at ({box_center_x}, {box_center_y}), norm_area={normalized_area:.2f}, norm_height={normalized_box_height:.2f}")

        # If obstacle is too close (large in frame), initiate avoidance
        if normalized_area > PROXIMITY_THRESHOLD_AREA or normalized_box_height > PROXIMITY_THRESHOLD_HEIGHT:
            print(f"Obstacle '{closest_obstacle['class_name']}' is too close! Initiating avoidance.")
            
            # Stop forward movement
            velocity_x = 0.0 

            # Determine horizontal avoidance
            if box_center_x < frame_width / 2: # Obstacle is on the left
                velocity_y = AVOID_SPEED # Move right (positive Y)
            else: # Obstacle is on the right
                velocity_y = -AVOID_SPEED # Move left (negative Y)
            
            # Determine vertical avoidance (if obstacle is very tall)
            if normalized_box_height > PROXIMITY_THRESHOLD_HEIGHT:
                # If obstacle is low, move up; if high, move down (simplified)
                if box_center_y > frame_height / 2: # Obstacle is in lower half
                    velocity_z = -AVOID_SPEED # Move up (negative Z)
                else: # Obstacle is in upper half
                    velocity_z = AVOID_SPEED # Move down (positive Z)
            
            print(f"Avoidance vector: Vx={velocity_x:.2f}, Vy={velocity_y:.2f}, Vz={velocity_z:.2f}")
            return velocity_x, velocity_y, velocity_z
            
    # If no "too close" obstacle, but some are detected, still move forward
    return velocity_x, velocity_y, velocity_z
# drone_navigation_system.py
import time
import cv2
from dronekit import VehicleMode, LocationGlobalRelative
from pymavlink import mavutil # Needed for MAV_FRAME_BODY_OFFSET_NED

# Import our conceptual modules
from drone_control import connect_drone, arm_and_takeoff, send_velocity_command
from camera_handler import CameraHandler
from yolo_detector import YOLODetector
from avoidance_logic import calculate_avoidance_vector, FORWARD_SPEED

# --- Configuration ---
TARGET_ALTITUDE = 5         # meters
VELOCITY_COMMAND_DURATION = 1 # seconds - how long each velocity command is sent
CAMERA_INDEX = 0            # Typically 0 or 1 for USB cameras
YOLO_MODEL_PATH = 'yolov8n.pt' # 'yolov8n.pt' (nano) or 'yolov8s.pt' (small)
CONFIDENCE_THRESHOLD = 0.5  # Minimum confidence for YOLO detections
DISPLAY_VIDEO = True        # Set to False on headless systems or for performance

def main():
    vehicle = None
    camera = None
    detector = None

    try:
        # 1. Connect to the drone
        vehicle = connect_drone()

        # 2. Initialize camera
        camera = CameraHandler(CAMERA_INDEX)
        
        # Get frame dimensions for avoidance logic
        test_frame = camera.get_frame()
        if test_frame is None:
            raise IOError("Could not get initial frame from camera. Exiting.")
        FRAME_HEIGHT, FRAME_WIDTH, _ = test_frame.shape
        print(f"Camera frame dimensions: {FRAME_WIDTH}x{FRAME_HEIGHT}")

        # 3. Load YOLO model
        detector = YOLODetector(YOLO_MODEL_PATH, CONFIDENCE_THRESHOLD)

        # 4. Arm and Takeoff
        arm_and_takeoff(vehicle, TARGET_ALTITUDE)
        print("Drone is now in autonomous navigation mode.")
        
        # Set initial velocity to just hover or move slightly forward
        current_velocity_x = FORWARD_SPEED
        current_velocity_y = 0.0
        current_velocity_z = 0.0

        # 5. Main Flight Loop
        while True:
            # Check for manual override or mission complete
            if vehicle.mode.name != "GUIDED":
                print(f"Mode changed to {vehicle.mode.name}. Exiting autonomous control.")
                break
            
            # Get camera frame
            frame = camera.get_frame()
            if frame is None:
                print("Failed to get frame, continuing...")
                time.sleep(0.1)
                continue

            # Perform object detection
            detections = detector.detect(frame)
            
            # Calculate avoidance vector
            new_velocity_x, new_velocity_y, new_velocity_z = calculate_avoidance_vector(
                detections, FRAME_WIDTH, FRAME_HEIGHT
            )

            # Only send command if velocity needs to change or to maintain current
            if (new_velocity_x != current_velocity_x or
                new_velocity_y != current_velocity_y or
                new_velocity_z != current_velocity_z):
                
                print(f"Sending new velocity command: Vx={new_velocity_x:.2f}, Vy={new_velocity_y:.2f}, Vz={new_velocity_z:.2f}")
                send_velocity_command(vehicle, new_velocity_x, new_velocity_y, new_velocity_z, VELOCITY_COMMAND_DURATION)
                current_velocity_x, current_velocity_y, current_velocity_z = new_velocity_x, new_velocity_y, new_velocity_z
            else:
                # If velocity is unchanged, keep sending the command to maintain it
                send_velocity_command(vehicle, current_velocity_x, current_velocity_y, current_velocity_z, VELOCITY_COMMAND_DURATION)


            # Display video feed with detections (optional)
            if DISPLAY_VIDEO:
                frame_with_detections = detector.draw_detections(frame.copy(), detections)
                cv2.imshow('Drone Vision', frame_with_detections)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    print("User pressed 'q', exiting autonomous control.")
                    break
            
            # Small delay to control loop frequency
            time.sleep(0.1) # Adjust based on processing speed and desired responsiveness

    except Exception as e:
        print(f"An error occurred: {e}")
        import traceback
        traceback.print_exc() # Print full traceback for debugging

    finally:
        print("\nAutonomous navigation system shutting down.")
        if vehicle:
            print("Setting drone mode to LAND...")
            vehicle.mode = VehicleMode("LAND")
            # Give drone time to land
            time.sleep(10) # Adjust as needed
            vehicle.close()
            print("Drone disconnected.")
        if camera:
            camera.release()
        if DISPLAY_VIDEO:
            cv2.destroyAllWindows()
        print("Cleanup complete.")

if __name__ == "__main__":
    main()