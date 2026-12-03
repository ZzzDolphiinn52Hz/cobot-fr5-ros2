"""Send the shared mock fixture to a running Gateway."""
import argparse
import json
import socket
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--socket', required=True)
    parser.add_argument('--fixture', required=True)
    parser.add_argument('--count', type=int, default=50)
    args = parser.parse_args()
    payload = json.loads(Path(args.fixture).read_text())
    payload['source'] = 'mock'
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
        for _ in range(args.count):
            payload['timestamp'] = time.time()
            sender.sendto(json.dumps(payload).encode(), args.socket)
            time.sleep(0.2)


if __name__ == '__main__':
    main()
