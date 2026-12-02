"""Offline ChArUco detector for measured target collection, not robot calibration.
Board dimensions and intrinsics must be supplied; no hardcoded physical target.
"""
import cv2
import numpy as np


def detect_board(bgr, camera_matrix, distortion, squares_x, squares_y, square_m, marker_m, dictionary_name='DICT_4X4_50'):
    if not hasattr(cv2, 'aruco'):
        raise RuntimeError('OpenCV aruco module missing; use compatible opencv-contrib package')
    if not isinstance(bgr, np.ndarray) or bgr.dtype != np.uint8 or bgr.ndim != 3 or bgr.shape[2] != 3:
        raise ValueError('Expected uint8 BGR image')
    if squares_x < 3 or squares_y < 3 or not np.isfinite([square_m, marker_m]).all() or not 0 < marker_m < square_m:
        raise ValueError('Invalid measured ChArUco dimensions')
    k, d = np.asarray(camera_matrix,dtype=float).reshape(3,3), np.asarray(distortion,dtype=float)
    if not np.isfinite(k).all() or not np.isfinite(d).all() or k[0,0] <= 0 or k[1,1] <= 0:
        raise ValueError('Invalid camera intrinsics')
    aruco = cv2.aruco
    if not dictionary_name.startswith('DICT_') or not hasattr(aruco, dictionary_name):
        raise ValueError('Unknown ArUco dictionary')
    dictionary = aruco.getPredefinedDictionary(getattr(aruco,dictionary_name))
    if hasattr(aruco,'CharucoBoard_create'):
        board = aruco.CharucoBoard_create(squares_x,squares_y,square_m,marker_m,dictionary)
    else:
        board = aruco.CharucoBoard((squares_x,squares_y),square_m,marker_m,dictionary)
    gray = cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
    if hasattr(aruco,'ArucoDetector'):
        corners, ids, _ = aruco.ArucoDetector(dictionary).detectMarkers(gray)
    else:
        corners, ids, _ = aruco.detectMarkers(gray,dictionary)
    if ids is None:
        return {'valid':False,'reason':'target_not_visible','camera_points_m':[],'target_pose_valid':False}
    count, charuco_corners, charuco_ids = aruco.interpolateCornersCharuco(corners,ids,gray,board,cameraMatrix=k,distCoeffs=d)
    if count is None or count < 4:
        return {'valid':False,'reason':'insufficient_target_corners','camera_points_m':[],'target_pose_valid':False}
    board_points = board.chessboardCorners if hasattr(board,'chessboardCorners') else board.getChessboardCorners()
    target = np.asarray(board_points)[charuco_ids.reshape(-1)].astype(np.float64)
    valid,rvec,tvec = cv2.solvePnP(target,charuco_corners.astype(np.float64),k,d)
    if not valid or not np.isfinite(rvec).all() or not np.isfinite(tvec).all() or tvec[2,0] <= 0:
        return {'valid':False,'reason':'target_pose_failed','camera_points_m':[],'target_pose_valid':False}
    rotation,_ = cv2.Rodrigues(rvec)
    camera = target@rotation.T+tvec.reshape(3)
    projected,_ = cv2.projectPoints(target,rvec,tvec,k,d)
    rms = float(np.sqrt(np.mean(np.sum((projected.reshape(-1,2)-charuco_corners.reshape(-1,2))**2,axis=1))))
    return {'valid':True,'reason':'target_pose_only_robot_reference_still_required',
            'camera_points_m':camera.tolist(),'corner_ids':charuco_ids.reshape(-1).tolist(),
            'target_points_m':target.tolist(),'reprojection_rms_px':rms,'target_pose_valid':True,
            'robot_calibration_valid':False}
