"""Rigid calibration from measured correspondences; synthetic data is not calibration."""
from datetime import datetime, timezone
import hashlib
import numpy as np
import yaml


def points(value):
    a = np.asarray(value, dtype=float)
    if a.ndim != 2 or a.shape[1] != 3 or len(a) < 4 or not np.isfinite(a).all():
        raise ValueError('At least four finite 3D points are required')
    singular = np.linalg.svd(a - a.mean(axis=0), compute_uv=False)
    if singular[1] < max(1e-6, singular[0]*1e-3):
        raise ValueError('Correspondences must span at least a plane, not a line')
    return a


def solve(camera, robot):
    a, b = points(camera), points(robot)
    if a.shape != b.shape:
        raise ValueError('Point counts must match')
    u, _, vt = np.linalg.svd((a-a.mean(0)).T @ (b-b.mean(0)))
    rotation = vt.T @ u.T
    if np.linalg.det(rotation) < 0:
        vt[-1] *= -1
        rotation = vt.T @ u.T
    transform = np.eye(4)
    transform[:3, :3] = rotation
    transform[:3, 3] = b.mean(0) - rotation @ a.mean(0)
    return transform


def transform_points(transform, values):
    t = np.asarray(transform, dtype=float)
    a = np.asarray(values, dtype=float)
    if t.shape != (4, 4) or not np.isfinite(t).all() or a.ndim != 2 or a.shape[1] != 3 or not np.isfinite(a).all():
        raise ValueError('Invalid transform or points')
    if not np.allclose(t[3], [0, 0, 0, 1]):
        raise ValueError('Invalid homogeneous transform')
    return a @ t[:3, :3].T + t[:3, 3]


def matrix_to_quaternion(r):
    r = np.asarray(r, dtype=float)
    if r.shape != (3, 3) or not np.isfinite(r).all() or not np.allclose(r.T@r, np.eye(3), atol=1e-6) or not np.isclose(np.linalg.det(r), 1, atol=1e-6):
        raise ValueError('Rotation must be proper and orthonormal')
    # Eigenvector method is stable near a 180-degree rotation (xyzw order).
    k = np.array([[r[0,0]-r[1,1]-r[2,2], r[0,1]+r[1,0], r[0,2]+r[2,0], r[2,1]-r[1,2]],
                  [r[0,1]+r[1,0], r[1,1]-r[0,0]-r[2,2], r[1,2]+r[2,1], r[0,2]-r[2,0]],
                  [r[0,2]+r[2,0], r[1,2]+r[2,1], r[2,2]-r[0,0]-r[1,1], r[1,0]-r[0,1]],
                  [r[2,1]-r[1,2], r[0,2]-r[2,0], r[1,0]-r[0,1], np.trace(r)]]) / 3
    _, vectors = np.linalg.eigh(k)
    q = vectors[:, -1]
    if q[3] < 0:
        q = -q
    return q.tolist()


def quaternion_to_matrix(value):
    q = np.asarray(value, dtype=float)
    if q.shape != (4,) or not np.isfinite(q).all() or not np.isclose(np.linalg.norm(q), 1, atol=1e-6):
        raise ValueError('Quaternion must be finite and normalized (xyzw)')
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def fingerprint(camera, robot):
    a, b = points(camera), points(robot)
    return hashlib.sha256(np.concatenate([a, b], axis=1).astype('<f8').tobytes()).hexdigest()


def candidate(camera, robot, parent, optical, serial, physical=False):
    if not all(isinstance(x, str) and x and not x.startswith('/') for x in [parent, optical]) or parent == optical:
        raise ValueError('Distinct nonempty TF frame names without leading slash required')
    t = solve(camera, robot)
    return {'schema_version': '1.0', 'calibration_id': None, 'parent_frame': parent,
            'optical_frame': optical, 'translation_m': t[:3,3].tolist(),
            'rotation_xyzw': matrix_to_quaternion(t[:3,:3]), 'method': 'measured_3d_correspondences_svd',
            'camera_serial': serial or None, 'timestamp_utc': datetime.now(timezone.utc).isoformat(),
            'physical_measurements': bool(physical), 'valid': False,
            'training_fingerprint': fingerprint(camera, robot),
            'training_camera_points_m': points(camera).tolist(), 'validation': None}


def document_transform(doc):
    t = np.eye(4)
    t[:3, :3] = quaternion_to_matrix(doc['rotation_xyzw'])
    translation = np.asarray(doc['translation_m'], dtype=float)
    if translation.shape != (3,) or not np.isfinite(translation).all():
        raise ValueError('Invalid translation in meters')
    t[:3, 3] = translation
    return t


def validate_heldout(doc, camera, robot, max_rms_m, max_error_m):
    a, b = points(camera), points(robot)
    if a.shape != b.shape or not np.isfinite([max_rms_m, max_error_m]).all() or not 0 < max_rms_m <= max_error_m:
        raise ValueError('Finite positive validation tolerances and matching points required')
    # Disallow reusing any fitted camera point as independent validation.
    training = np.asarray(doc['training_camera_points_m'])
    if np.any(np.linalg.norm(a[:,None,:] - training[None,:,:], axis=2) < 1e-6):
        raise ValueError('Held-out points must not reuse training points')
    residuals = np.linalg.norm(transform_points(document_transform(doc), a) - b, axis=1)
    rms, peak = float(np.sqrt(np.mean(residuals**2))), float(residuals.max())
    result = dict(doc)
    passed = rms <= max_rms_m and peak <= max_error_m
    result['validation'] = {'independent': True, 'point_count': len(a), 'rms_m': rms,
                            'max_error_m': peak, 'max_rms_allowed_m': max_rms_m,
                            'max_error_allowed_m': max_error_m,
                            'fingerprint': fingerprint(a, b), 'passed': passed}
    result['valid'] = bool(passed and doc.get('physical_measurements') is True and doc.get('camera_serial'))
    result['calibration_id'] = fingerprint(a, b)[:16] if result['valid'] else None
    return result


def load_validated(path, expected_serial=''):
    with open(path, encoding='utf-8') as stream:
        doc = yaml.safe_load(stream)
    if not isinstance(doc, dict) or doc.get('schema_version') != '1.0' or doc.get('physical_measurements') is not True or doc.get('valid') is not True:
        raise ValueError('Physical calibration is missing or not validated')
    if not doc.get('calibration_id') or not doc.get('camera_serial') or not doc.get('timestamp_utc'):
        raise ValueError('Calibration metadata is incomplete')
    if expected_serial and expected_serial != doc['camera_serial']:
        raise ValueError('Calibration camera serial mismatch')
    if any(not isinstance(doc.get(k), str) or not doc[k] or doc[k].startswith('/') for k in ['parent_frame', 'optical_frame']) or doc['parent_frame'] == doc['optical_frame']:
        raise ValueError('Invalid calibration frame names')
    v = doc.get('validation') or {}
    if v.get('independent') is not True or v.get('passed') is not True or v.get('point_count', 0) < 4:
        raise ValueError('Independent held-out physical validation required')
    values = [v.get(k, float('nan')) for k in ['rms_m', 'max_error_m', 'max_rms_allowed_m', 'max_error_allowed_m']]
    if not np.isfinite(values).all() or not (0 <= values[0] <= values[2] and 0 <= values[1] <= values[3] and 0 < values[2] <= values[3]):
        raise ValueError('Invalid validation residuals or tolerances')
    document_transform(doc)
    return doc
