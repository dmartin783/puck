# Standard packages
import logging
from datetime import datetime
from pickle import UnpicklingError

# External Packages
import cv2 as cv
import numpy as np
from numpy.typing import NDArray

from .calibration.calibrate import CalibrationInfo, calibrate

# Local packages and modules
from .geometry import Point, Polygon, ordered_rectangle

# Global Variables
logger = logging.getLogger(__name__)
DICT = cv.aruco.getPredefinedDictionary(cv.aruco.DICT_APRILTAG_16H5)
APRIL_LIMIT = 4

CAMERA_PERSPECTIVE_WINDOW_NAME = "Camera perspective"


def camera_perspective_window_setup(window_name: str) -> None:
    """Set up a window that will show you what the camera is seeing."""
    cv.namedWindow(
        window_name,
        cv.WINDOW_FREERATIO,
    )
    cv.moveWindow(window_name, 0, 300)
    cv.resizeWindow(window_name, 600, 500)


def show_camera_pov(frame):
    cv.imshow(CAMERA_PERSPECTIVE_WINDOW_NAME, frame)


def camera_setup(
    camera_id: int, camera_calibration: str = "data/camera_cal.npy"
) -> tuple[NDArray, cv.VideoCapture]:
    """Set up your camera to get a videofeed input.

        Args:
            camera_id (int): camera id, typically 0 or 1
    s
        Returns:
            cv.VideoCapture: video feed
    """
    cam = cv.VideoCapture(camera_id)

    # Get one frame to verify camera is working (will throw if broken)
    _, frame = cam.read()
    cv.cvtColor(frame, cv.COLOR_BGR2RGB)

    bounds_detector = cv.aruco.ArucoDetector(dictionary=DICT)
    tags, ids, _ = bounds_detector.detectMarkers(frame)
    tags = [tag for id, tag in zip(ids, tags) if id > 4]
    ids = [id for id in ids if id > 4]
    logger.info(f"{tags}\n{ids}")
    ids = list(ids)
    # Tags in order from id 0 -> id 3 clockwise
    t_dict = [(id, tag) for id, tag in zip(ids, tags)]

    ordered_tags = [tag for _id, tag in sorted(t_dict, key=lambda v: v[0])]

    logger.info(ordered_tags)

    projector_corners = [average_pt(Polygon.from_array(tag[0])) for tag in ordered_tags]

    logger.info(f"{projector_corners = }")
    # INFO :: I now have a clockwise list of the corners of the projectable space in *camera space* coordinates.
    # These should map to (0, 0), (1920, 0), (1920, 1080), (0, 1080)
    # Or whatever the width/height of the projector is.
    cv_projector_corners: NDArray = np.float32(
        [[[p.x, p.y] for p in projector_corners]]
    )
    logger.info(f"{cv_projector_corners}")
    trans = cv.getPerspectiveTransform(
        cv_projector_corners,
        np.float32([[0, 0], [1920, 0], [1920, 1080], [0, 1080]]),
    )
    logger.info(trans)
    top_left = cv_projector_corners[0][0]
    bottom_left = cv_projector_corners[0][3]
    top_right = cv_projector_corners[0][1]
    bottom_right = cv_projector_corners[0][2]

    logger.info(f"{top_left} {bottom_left} {top_right} {bottom_right}")

    testptinside = np.array([[[top_left[0] + 10, top_left[1] + 10, 0]]])
    p_in = Point.from_numpy(testptinside[0][0][0:2])
    testptoutside = np.array([[[10, 10, 0]]])
    logger.info(testptinside)
    logger.info(Polygon(projector_corners).is_point_in(p_in))
    test_pt_in_trans = cv.transform(testptinside, trans)
    logger.info(test_pt_in_trans)
    test_pt_out_trans = cv.transform(testptoutside, trans)
    p_out = Point.from_numpy(testptoutside[0][0][0:2])
    logger.info(test_pt_out_trans)
    logger.info(Polygon(projector_corners).is_point_in(p_out))
    logger.info(cv_projector_corners)
    projector_total = cv.perspectiveTransform(cv_projector_corners, trans)
    logger.info(projector_total)

    camera_perspective_window_setup(CAMERA_PERSPECTIVE_WINDOW_NAME)
    try:
        calibration_info = CalibrationInfo.load(camera_calibration)
    except OSError:
        calibration_info = calibrate(camera=cam)
        calibration_info.save(camera_calibration)
    except UnpicklingError:
        logger.fatal(f"{camera_calibration} does not contain a calibration matrix.\
            Terminating.")
        return
    homography_matrix = calibration_info.camera_to_projector_homography
    if homography_matrix.all() == None:
        logger.fatal("Homography Matrix failed to generate. Terminating.")

    return trans, cam
    return homography_matrix, cam


def average_pt(tag: Polygon) -> Point:
    """Takes the AprilTag shape and finds a point in the middle of it."""
    sum_x = 0
    sum_y = 0
    for x, y in tag:
        sum_x += x
        sum_y += y
    return Point(int(sum_x / 4), int(sum_y / 4))


def detect_paper_tags(
    frame: np.ndarray, homography_matrix: np.ndarray
) -> list[tuple[Polygon, list[int]]]:
    """Determines what papers are within a frame of video.

    Currently we are just looking for one paper at a time.
    This needs to be increased in newer implementations.

    Args:
        frame: a frame of the video feed.
        homography_matrix: a matrix to account for image distortion

    Returns:
        A list of papers and their associated list of four tags
    """
    april_tag_detector = cv.aruco.ArucoDetector(dictionary=DICT)
    tags, ids, _ = april_tag_detector.detectMarkers(frame)
    if ids is None:
        return []
    else:
        # Check for invalid/bad ids
        tags = [tag for id, tag in zip(ids, tags) if id <= 4]
        ids = [id for id in ids if id <= 4]
        logger.info(ids)
        bad_indices = [i for i in range(len(ids)) if ids[i] > APRIL_LIMIT]
        if len(bad_indices) > 0:
            # Save problematic frame
            bad_ids = [ids[i] for i in bad_indices]
            logger.warning(f"Invalid AprilTag Value(s): {bad_ids} detected")
            copy = cv.aruco.drawDetectedMarkers(frame, tags, ids)
            cv.imwrite(f"invalid_AprilTag_{datetime.now().isoformat()}.png", copy)

        # Assemble required data in lists, filtering out any bad IDs
        ids_list = [int(ids[i]) for i in range(len(ids)) if i not in bad_indices]
        logger.info(ids_list)
        tag_shapes: list[Polygon] = [
            Polygon.from_array(tags[i][0])
            for i in range(len(tags))
            if i not in bad_indices
        ]
        transformed_tag_shapes = [
            transform_shape(shape, homography_matrix) for shape in tag_shapes
        ]
        assert len(ids_list) == len(transformed_tag_shapes)

        if len(ids_list) == 4:
            average_to_shape = {}
            average_paper_list = []
            for shape in transformed_tag_shapes:
                avg = average_pt(shape)
                average_paper_list.append(avg)
                average_to_shape.update({avg: shape})
            averaged_paper = Polygon(average_paper_list)

            logger.info(averaged_paper)

            try:
                ordered_averaged_paper, indices = ordered_rectangle(
                    averaged_paper, averaged_paper[0]
                )
            except AssertionError:
                return []

            average_point_list = [
                Point(x, y) for (x, y) in ordered_averaged_paper.unwrap()
            ]

            ordered_shape_list = [None] * 4
            for avg, shape in average_to_shape.items():
                i = average_point_list.index(avg)
                ordered_shape_list[i] = shape

            # TODO: Allow for multiple papers.
            ids_list = [int(i) for i in list(ids)]
            ordered_ids_list = [ids_list[i] for i in indices]
            return [(ordered_shape_list, ordered_ids_list)]
        else:
            return []


def transform_point(point: Point, homography_matrix: np.ndarray) -> Point:
    """Transforms point from a detected point to a point in projection space."""
    assert homography_matrix.shape == (3, 3)

    arr = np.array([[[point.x, point.y]]], dtype=np.float32)
    assert arr.shape == (1, 1, 2)

    transformed = cv.perspectiveTransform(arr, homography_matrix)
    assert transformed.shape == (1, 1, 2)

    transformed_coords = [int(c) for c in list(transformed[0, 0])]
    return Point(transformed_coords[0], transformed_coords[1])


def transform_shape(shape: Polygon, homography_matrix: np.ndarray) -> Polygon:
    """Transforms a shapes points from detected to projected."""
    points = []
    for point in shape:
        points.append(transform_point(point, homography_matrix))
    return Polygon(points)


def tags_to_paper_encoding(tags: list[int]) -> int | None:
    """Transforms the 4 AprilTags IDs on a paper into that paper's encoding.

    Args:
        tags list[int]: a list of the April Tag ids given

    Returns:
        int: the program encoding as an integer

    """
    if len(tags) != 4:
        logger.warning(f"{tags} length is not 4")
        return None

    if APRIL_LIMIT not in tags:
        logger.warning(f"{APRIL_LIMIT} not found in {tags}")
        return None

    for t in tags:
        if t > APRIL_LIMIT:
            logger.warning(f"{t} is greater than the april limit")
            return None

    # Reorder based on the position of the APRIL_LIMIT tag
    pos = tags.index(APRIL_LIMIT)
    ordered_tags = tags[pos + 1 :] + tags[:pos]
    logger.debug(f"Unordered Tags: {tags}")
    logger.debug(f"Ordered Tags: {ordered_tags}")

    # Convert into int by using tags as base-APRIL_LIMIT digits
    program_encoding = sum(tag * APRIL_LIMIT**i for i, tag in enumerate(ordered_tags))
    assert type(program_encoding) is int

    logger.debug(f"Raw id: {tags} to interpreted id: {program_encoding}")
    return program_encoding


def process_frame(frame, homography_matrix) -> list[tuple[Polygon, int | None]]:
    frame = cv.cvtColor(frame, cv.COLOR_BGR2RGB)
    return [
        (ordered_shape_list, tags_to_paper_encoding(tags))
        for ordered_shape_list, tags in detect_paper_tags(frame, homography_matrix)
    ]
