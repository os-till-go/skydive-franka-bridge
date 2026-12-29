"""Optional local USB RGB camera publisher for panel.py."""
import argparse
import tempfile
import time
from pathlib import Path

import cv2


def publish(index, path):
    camera = cv2.VideoCapture(index)
    try:
        if not camera.isOpened():
            raise RuntimeError("Cannot open camera")
        with tempfile.TemporaryDirectory(dir=path.parent) as directory:
            staging = Path(directory) / 'frame.jpg'
            while True:
                ok, image = camera.read()
                if not ok or not cv2.imwrite(str(staging),image,[cv2.IMWRITE_JPEG_QUALITY,80]):
                    raise RuntimeError("Camera read or JPEG encoding failed")
                staging.replace(path)
                time.sleep(0.05)
    finally:
        camera.release()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=int, default=0)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new JPEG path to avoid overwriting an existing file")
    publish(args.index,args.output)
