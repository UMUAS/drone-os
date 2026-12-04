#TODO wrap aruco code. It should output 3D position

import cv2
import numpy as np

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data

from sensor_msgs.msg import Image, CameraInfo
from geometry_msgs.msg import PoseArray, Pose
from cv_bridge import CvBridge

class ArucoNode(Node):
    def __init__(self) -> None:
        super().__init__("aruco_node")

        #parameters
        self.declare_parameter("show_gui", True)
        self.declare_parameter("image_topic", "/camera/image")
        self.declare_parameter("camera_info_topic", "/camera/camera_info")
        self.declare_parameter("marker_size", 0.15)
        self.declare_parameter("aruco_dictionary", "DICT_4X4_50")

        #retrieve parameters
        self.show_gui = self.get_parameter("show_gui").get_parameter_value().bool_value
        image_topic = self.get_parameter("image_topic").get_parameter_value().string_value
        camera_info_topic = self.get_parameter("camera_info_topic").get_parameter_value().string_value
        self.marker_size = self.get_parameter("marker_size").get_parameter_value().double_value

        dictionary_name = self.get_parameter("aruco_dictionary").get_parameter_value().string_value
        dictionary_id = getattr(cv2.aruco, str(dictionary_name), None)

        #calidation
        if dictionary_id is None:
            raise ValueError(f"Invalid ArUco dictionary (cv2.aruco): {dictionary_name}")

        if self.marker_size <= 0:
            raise ValueError("marker_size must be greater than zero")

        #Aruco Detector
        self.aruco_dict = cv2.aruco.getPredefinedDictionary(dictionary_id)
        self.aruco_params = cv2.aruco.DetectorParameters()
        self.detector = cv2.aruco.ArucoDetector()

        #camera calibration
        self.camera_matrix = None
        self.dist_coeffs = None

        #image conversion
        self.bridge = CvBridge()

        #subscribers & publishers
        self.image_sub = self.create_subscription(Image, image_topic, self.image_callback, qos_profile_sensor_data)
        self.camera_info_sub = self.create_subscription(CameraInfo, camera_info_topic, self.camera_info_callback, qos_profile_sensor_data)
        self.pose_pub = self.create_publisher(PoseArray, "/aruco/poses", 10)

        self.get_logger().info("ArUco node initialized")
        self.get_logger().info(
            f"OpenCV: {cv2.__version__}, "
            f"OpenCV: {cv2.__file__}"
        )
        self.get_logger().info(f"Image topic: {image_topic}")
        self.get_logger().info(f"Camera info topic: {camera_info_topic}")
        self.get_logger().info(f"Dictionary: {dictionary_name}")
        self.get_logger().info(f"Showing GUI: {self.show_gui}")

    def pose_estimation(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        if self.camera_matrix is None or self.dist_coeffs is None:
            return frame, PoseArray(), None

        corners, ids, _ = self.detector.detectMarkers(gray)

        pose_array = PoseArray()
        detections = []

        if ids is None:
            return frame, pose_array, detections

        #draw detected marker boundaries
        cv2.aruco.drawDetectedMarkers(frame, corners, ids)

        half_length = self.marker_size / 2.0

        #marker coordinate system:
        #top-left, top-right, bottom-right, bottom-left
        object_points = np.array([
            [-half_length,  half_length, 0],
            [ half_length,  half_length, 0],
            [ half_length, -half_length, 0],
            [-half_length, -half_length, 0]
        ], dtype=np.float32)

        for i, marker_corners in enumerate(corners):
            image_points = marker_corners.reshape(4, 2)
            success, rvec, tvec = cv2.solvePnP(object_points, image_points, self.camera_matrix, self.dist_coeffs, flags=cv2.SOLVEPNP_IPPE_SQUARE)

            if not success:
                continue

            marker_id = int(ids[i][0])

            #convert rotation vector to rotation matrix
            rotation_matrix, _ = cv2.Rodrigues(rvec)

            #construct ROS pose
            pose = Pose()

            pose.position.x = float(tvec[0][0])
            pose.position.y = float(tvec[1][0])
            pose.position.z = float(tvec[2][0])

            q = self.rotation_matrix_to_quaternion(rotation_matrix)

            pose.orientation.x = q[0]
            pose.orientation.y = q[1]
            pose.orientation.z = q[2]
            pose.orientation.w = q[3]

            pose_array.poses.append(pose) # pyright: ignore[reportAttributeAccessIssue]

            detections.append(marker_id)

            # Draw coordinate axes
            cv2.drawFrameAxes(frame, self.camera_matrix, self.dist_coeffs, rvec, tvec, half_length)

            self.get_logger().debug(
                f"Marker {marker_id}: "
                f"x={pose.position.x:.3f}, "
                f"y={pose.position.y:.3f}, "
                f"z={pose.position.z:.3f}"
            )

        return frame, pose_array, detections

    @staticmethod
    def rotation_matrix_to_quaternion(R: np.ndarray):
        q = np.empty(4)
        trace = np.trace(R)

        if trace > 0:
            s = 2.0 * np.sqrt(trace + 1.0)
            q[3] = 0.25 * s
            q[0] = (R[2, 1] - R[1, 2]) / s
            q[1] = (R[0, 2] - R[2, 0]) / s
            q[2] = (R[1, 0] - R[0, 1]) / s
        elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
            s = 2.0 * np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2])
            q[3] = (R[2, 1] - R[1, 2]) / s
            q[0] = 0.25 * s
            q[1] = (R[0, 1] + R[1, 0]) / s
            q[2] = (R[0, 2] + R[2, 0]) / s
        elif R[1, 1] > R[2, 2]:
            s = 2.0 * np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2])
            q[3] = (R[0, 2] - R[2, 0]) / s
            q[0] = (R[0, 1] + R[1, 0]) / s
            q[1] = 0.25 * s
            q[2] = (R[1, 2] + R[2, 1]) / s
        else:
            s = 2.0 * np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1])
            q[3] = (R[1, 0] - R[0, 1]) / s
            q[0] = (R[0, 2] + R[2, 0]) / s
            q[1] = (R[1, 2] + R[2, 1]) / s
            q[2] = 0.25 * s
        return q

    def image_callback(self, msg: Image) -> None:
        #wait until camera calibration is available
        self.get_logger().info("Received camera frame", once=True)

        if self.camera_matrix is None:
            self.get_logger().warning("Waiting for camera calibration...", throttle_duration_sec=5.0)
            return

        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")

        except Exception as e:
            self.get_logger().error(f"Image conversion failed: {e}")
            return


        #perform pose estimation
        frame, pose_array, marker_ids = self.pose_estimation(frame)

        #preserve camera coordinate frame and timestamp
        pose_array.header = msg.header

        self.pose_pub.publish(pose_array)

        #GUI
        if self.show_gui:
            cv2.imshow("Estimated ArUco Pose", frame)
            cv2.waitKey(1)

    def camera_info_callback(self, msg: CameraInfo) -> None:
        self.camera_matrix = np.array(msg.k).reshape(3, 3)
        self.dist_coeffs = np.array(msg.d).reshape(-1, 1)
        self.get_logger().info("Received camera calibration information", once=True)

def main(args=None):
    rclpy.init(args=args)
    node = ArucoNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == '__main__':
    main()