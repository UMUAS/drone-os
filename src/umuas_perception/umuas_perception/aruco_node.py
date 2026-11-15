#!/usr/bin/env python3

#TODO wrap aruco code. It should output 3D position

from typing import List

import rclpy
import cv2

from rclpy.node import Node

def main(args=None):
    rclpy.init(args=args)

    node = ArucoNode()

    rclpy.spin(node)

    rclpy.shutdown()

class ArucoNode(Node):
    def __init__(self) -> None:
        super().__init__("aruco_node")
        self.get_logger().info('Hi from aruco_node.')

if __name__ == '__main__':
    main()