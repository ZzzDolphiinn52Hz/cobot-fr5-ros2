"""Inspect live ROS graph/QoS and camera parameters without the ROS CLI daemon."""
import argparse
import json
import time
from pathlib import Path
import rclpy
from rclpy.node import Node
from rcl_interfaces.srv import ListParameters


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output',required=True)
    parser.add_argument('--camera-node',default='/camera/camera')
    args = parser.parse_args()
    rclpy.init()
    node = Node('vision_graph_inspector')
    try:
        deadline = time.monotonic()+5
        while time.monotonic() < deadline:
            rclpy.spin_once(node,timeout_sec=0.2)
        topics = []
        for topic,types in node.get_topic_names_and_types():
            publishers = [{'node':entry.node_namespace+'/'+entry.node_name,
                           'type':entry.topic_type,'qos':str(entry.qos_profile)}
                          for entry in node.get_publishers_info_by_topic(topic)]
            topics.append({'topic':topic,'types':types,'publishers':publishers})
        result = {'nodes':node.get_node_names_and_namespaces(),'topics':topics,'camera_parameters':None}
        client = node.create_client(ListParameters,args.camera_node+'/list_parameters')
        if client.wait_for_service(timeout_sec=5):
            request = ListParameters.Request()
            request.depth = 0
            future = client.call_async(request)
            rclpy.spin_until_future_complete(node,future,timeout_sec=10)
            if future.done() and future.result() is not None:
                result['camera_parameters'] = list(future.result().result.names)
        target = Path(args.output)
        with target.open('x') as stream:
            json.dump(result,stream,indent=2)
        print(json.dumps(result,indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
