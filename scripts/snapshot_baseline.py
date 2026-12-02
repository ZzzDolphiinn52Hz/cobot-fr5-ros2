"""Apply baseline to a saved real RGB-D frame; NOT physical accuracy validation."""
import argparse
import json
import sys
from pathlib import Path
import cv2
import numpy as np
root = Path(__file__).resolve().parents[1]
for package in (root/'src').iterdir():
    sys.path.insert(0,str(package))
from fr5_object_detection.detector import OpenCVColorDetector, DEFAULT_COLORS
from fr5_depth_localization.geometry import localize


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--snapshot',required=True)
    p.add_argument('--output',required=True)
    args = p.parse_args()
    source, output = Path(args.snapshot), Path(args.output)
    output.mkdir(parents=True,exist_ok=False)
    image = cv2.imread(str(source/'color.png'))
    depth = np.load(source/'aligned_depth.npy',allow_pickle=False)
    metadata = json.loads((source/'camera_probe.json').read_text())
    info = metadata['streams']['color_info']
    # Snapshots were saved independently on each stream's 30th message. Treat results
    # as offline algorithm evidence only, not verified synchronized grasp coordinates.
    objects = []
    annotated = image.copy()
    for index,detection in enumerate(OpenCVColorDetector(DEFAULT_COLORS).detect(image)):
        result = localize(depth,'16UC1',detection.mask != 0,info['k'],info['distortion_model'],info['d'])
        objects.append({'class_name':detection.class_name,'detection_quality':detection.quality,
                        'position_m_unverified_snapshot':result.position,'valid_depth':result.valid,
                        'samples':result.samples,'quality':result.quality,'reason':result.reason,
                        'orientation_valid':False,'grasp_candidate_valid':False})
        ys,xs = np.where(detection.mask != 0)
        cv2.rectangle(annotated,(int(xs.min()),int(ys.min())),(int(xs.max()),int(ys.max())),(255,255,255),1)
        cv2.putText(annotated,f'{detection.class_name} #{index}',(int(xs.min()),max(15,int(ys.min()))),cv2.FONT_HERSHEY_SIMPLEX,0.45,(255,255,255),1)
    cv2.imwrite(str(output/'annotated_snapshot.png'),annotated)
    report = {'source':'real_camera_snapshot','synchronization_verified':False,
              'physical_accuracy_measured':False,'calibration_valid':False,'objects':objects}
    (output/'snapshot_results.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
