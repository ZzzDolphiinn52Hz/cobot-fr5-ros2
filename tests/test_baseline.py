"""Synthetic tests: no claim of physical accuracy or real object recognition."""
import json
import numpy as np
import cv2
import pytest
import yaml
from fr5_object_detection.detector import OpenCVColorDetector, DEFAULT_COLORS
from fr5_depth_localization.geometry import depth_meters, deproject, localize, timestamps_valid
from fr5_camera_calibration.core import (solve, transform_points, matrix_to_quaternion,
    quaternion_to_matrix, candidate, validate_heldout, load_validated)

K = [100., 0, 32., 0, 100., 24., 0, 0, 1.]


def test_detect_three_colors():
    image = np.zeros((120, 240, 3), np.uint8)
    for i, color in enumerate([(0,0,255), (0,255,0), (255,0,0)]):
        image[30:80, i*80+10:i*80+60] = color
    found = OpenCVColorDetector(DEFAULT_COLORS).detect(image)
    assert {d.class_name for d in found} == {'red', 'green', 'blue'}
    assert all(0 < d.quality <= 1 and np.isfinite(d.angle) for d in found)


@pytest.mark.parametrize('image', [None, np.zeros((4,4), np.uint8), np.zeros((0,0,3), np.uint8), np.zeros((4,4,3), np.float32)])
def test_invalid_image(image):
    with pytest.raises(ValueError):
        OpenCVColorDetector(DEFAULT_COLORS).detect(image)


def test_noise_and_roi():
    image = np.zeros((100,100,3), np.uint8)
    image[5:7,5:7] = [0,0,255]
    image[30:70,30:70] = [0,0,255]
    assert len(OpenCVColorDetector(DEFAULT_COLORS).detect(image)) == 1
    assert not OpenCVColorDetector(DEFAULT_COLORS, roi=[0,0,20,20]).detect(image)


def test_mask_hole_not_background():
    image = np.zeros((100,100,3), np.uint8)
    image[10:90,10:90] = [0,0,255]
    image[30:70,30:70] = 0
    result = OpenCVColorDetector(DEFAULT_COLORS).detect(image)[0]
    assert result.mask[50,50] == 0


@pytest.mark.parametrize('lower,upper', [([0,0,0],[180,255,255]), ([20,0,0],[10,255,255]), ([-1,0,0],[10,255,255])])
def test_invalid_hsv(lower, upper):
    with pytest.raises(ValueError):
        OpenCVColorDetector([{'name': 'bad', 'ranges': [[lower,upper]]}])


def test_depth_units():
    assert depth_meters(np.array([[1000]], np.uint16), '16UC1')[0,0] == 1
    assert depth_meters(np.array([[1.0]], np.float32), '32FC1')[0,0] == 1
    with pytest.raises(ValueError):
        depth_meters(np.array([[1000]], np.uint16), 'mono16')


@pytest.mark.parametrize('u,v,z,expected', [(32,24,1,[0,0,1]), (42,34,2,[0.2,0.2,2]), (22,14,1,[-0.1,-0.1,1])])
def test_deprojection(u,v,z,expected):
    assert np.allclose(deproject(u,v,z,K), expected)


def test_distortion():
    k = np.array(K).reshape(3,3)
    xyz = np.array([[0.1,0.1,1.0]])
    d = np.array([0.1,0.01,0,0,0.0])
    pixel, _ = cv2.projectPoints(xyz, np.zeros(3), np.zeros(3), k, d)
    u,v = pixel.reshape(2)
    assert np.allclose(deproject(u,v,1,K,'plumb_bob',d), xyz[0], atol=1e-6)
    with pytest.raises(ValueError):
        deproject(u,v,1,K,'unknown',d)


def test_robust_depth():
    depth = np.ones((48,64), np.uint16)*1000
    depth[:10] = 2000
    mask = np.ones(depth.shape, bool)
    result = localize(depth, '16UC1', mask, K)
    assert result.valid and result.samples > 100 and result.position[2] == 1.0


@pytest.mark.parametrize('value', [0, float('nan'), float('inf')])
def test_invalid_depth(value):
    depth = np.ones((48,64), np.float32)*value
    result = localize(depth, '32FC1', np.ones(depth.shape,bool), K)
    assert not result.valid and result.position is None


def test_partial_occlusion():
    depth = np.ones((48,64),np.uint16)*1000
    depth[:, :40] = 0
    result = localize(depth,'16UC1',np.ones(depth.shape,bool),K,min_fraction=0.5)
    assert not result.valid


@pytest.mark.parametrize('stamps,now,valid', [([10,10.01],10.1,True), ([10,10.1],10.2,False), ([10,10],11,False), ([0,0],0.1,False), ([10,10],9,False), ([10,float('nan')],10.1,False), ([10,10.04],10.53,False)])
def test_timestamps(stamps,now,valid):
    assert timestamps_valid(stamps,now) is valid


def sample_transform():
    theta = 0.4
    t = np.eye(4)
    t[:3,:3] = [[np.cos(theta),-np.sin(theta),0],[np.sin(theta),np.cos(theta),0],[0,0,1]]
    t[:3,3] = [0.2,0.3,0.4]
    return t


def training_points():
    return np.array([[0,0,0.8],[0.1,0,0.8],[0,0.1,0.8],[0.1,0.1,0.8],[0.05,0.05,0.9]])


def test_rigid_solve_and_composition():
    a = training_points()
    t = sample_transform()
    assert np.allclose(solve(a,transform_points(t,a)),t)
    link_optical = np.eye(4)
    link_optical[:3,:3] = [[0,0,1],[-1,0,0],[0,-1,0]]
    link_optical[:3,3] = [0.02,0,0]
    base_link = t @ np.linalg.inv(link_optical)
    assert np.allclose(base_link @ link_optical,t)


@pytest.mark.parametrize('angle',[0,0.4,np.pi,np.pi-1e-8])
def test_quaternion_roundtrip(angle):
    r = np.array([[np.cos(angle),-np.sin(angle),0],[np.sin(angle),np.cos(angle),0],[0,0,1]])
    assert np.allclose(quaternion_to_matrix(matrix_to_quaternion(r)),r,atol=1e-7)


def test_collinear_calibration_rejected():
    a = np.array([[0,0,0],[1,0,0],[2,0,0],[3,0,0]])
    with pytest.raises(ValueError):
        solve(a,a)


def test_synthetic_never_physically_valid(tmp_path):
    a = training_points()
    t = sample_transform()
    doc = candidate(a,transform_points(t,a),'robot_base','camera_color_optical_frame','synthetic-only')
    held = a + [0.02,0.03,0.1]
    validated = validate_heldout(doc,held,transform_points(t,held),0.01,0.02)
    assert validated['validation']['passed'] and not validated['valid']
    path = tmp_path/'synthetic.yaml'
    path.write_text(yaml.safe_dump(validated))
    with pytest.raises(ValueError):
        load_validated(path)


def test_training_reuse_rejected():
    a = training_points()
    doc = candidate(a,a,'base','optical','synthetic-only')
    with pytest.raises(ValueError):
        validate_heldout(doc,a,a,0.01,0.02)


@pytest.mark.parametrize('threshold',[0,-1,float('nan'),float('inf')])
def test_bad_validation_threshold(threshold):
    a = training_points()
    doc = candidate(a,a,'base','optical','synthetic-only')
    with pytest.raises(ValueError):
        validate_heldout(doc,a+[0.1,0.2,0.3],a+[0.1,0.2,0.3],threshold,0.02)


def test_invalid_calibration_file(tmp_path):
    path = tmp_path/'pending.yaml'
    path.write_text('valid: false\nphysical_measurements: false\n')
    with pytest.raises(ValueError):
        load_validated(path)


def test_strict_json_unknown_values():
    result = localize(np.zeros((20,20),np.uint16),'16UC1',np.ones((20,20),bool),K)
    data = {'position_m': result.position, 'orientation': None, 'depth_valid': result.valid}
    assert json.loads(json.dumps(data,allow_nan=False))['position_m'] is None
