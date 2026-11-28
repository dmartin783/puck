import json
import logging
import time

import chorus
import cv2 as cv
import numpy as np
from cv2.typing import MatLike
from numpy.typing import NDArray
from PIL import Image, ImageTk
from PIL.ExifTags import TAGS

from puck.camera_processor import transform_shape
from puck.geometry import Point, Polygon, ordered_rectangle

from ...spatial.api import (
    corners,
    create_image,
    create_polygon,
    create_slide,
    remove_image,
    update_image,
    update_polygon,
    update_slide,
)
from . import images
from .slide import Slide
from .slide_detection import detect_active_area_tags, get_slides

logger = logging.getLogger(__name__)

# TODO ::Look at the below to see if it can be used for how you want to pack images.
# https://github.com/secnot/rectpack/tree/master


def show_images(
    tags_to_tkinter: dict[int, int],  # tag id to tkinter image object id
    frame: MatLike,
    registered_image_paths: list[str],
    main_thread: chorus.Proxy,
) -> dict[int, int]:
    """
    returns dictionary mapping image ids (i.e. index in all images) to tkinter object ids as found on the last run
            this dictionary should be passed in for the next run.
    """
    logger.info("Detecting Images")
    img_tags = detect_active_area_tags(
        frame, awful_overload_function_boolean=True
    )  # images that should be displayed this loop (tag id + tag shape)
    # logger.info(type(img_tags))
    assert type(img_tags) == list
    # logger.info(img_tags)
    # TODO :: refactor this to allow showing multiple different images
    # TODO :: Maybe some shenanagins if to_add is empty
    if len(img_tags) == 0:
        # i shouldnt show any iamges; delete all active_image_ids
        for tkinter_id in tags_to_tkinter.values():
            remove_image(main_thread, tkinter_id)

        logger.info("No Images, Removed all")
        return {}

    # if there are images that should be displayed this loop
    # There are images that I should show
    img_ids = [v[0] for v in img_tags]  # get the tag id

    to_add = [
        img_id for img_id in img_ids if img_id not in tags_to_tkinter
    ]  # if an image was shown last time, and should still be shown, do nothing with it (i.e. do not schedule it to be added)
    to_remove = [
        tkinter_id
        for img_id, tkinter_id in tags_to_tkinter.items()
        if img_id not in img_ids
    ]  # if an image was shown last time, and should not be now, get its tkinter_id to remove later
    to_keep = {
        img_id: tkinter_id
        for img_id, tkinter_id in tags_to_tkinter.items()
        if img_id in img_ids
    }  # which images am I keeping, will be used later to return all active images

    logger.info(f"{to_add = }")
    logger.info(f"{to_keep = }")
    logger.info(f"{to_remove = }")

    images_2 = [
        Image.open(registered_image_paths[id]) for id in to_add
    ]  # get the image
    images_2_exif = [image.getexif() for image in images_2]
    logger.info(f"{images_2_exif = }")
    # -- TAGS[274] == Orientation
    # for k, v in images_2_exif[0].items():
    #    logger.info(f"{TAGS[k] = } {k}")
    # TODO :: tidy this
    images_2_angles = []
    for exif in images_2_exif:
        angle = 0
        match exif[274]:
            case 1:
                ...  # No rotation
            case 2:
                ...  # Horizontal flip TODO :: Implement
            case 3:
                angle = 180
            case 4:
                angle = 180  # Horizontal flip TODO :: Implement
            case 5:
                angle = 270
            case 6:
                angle = 270  # Horizontal flip TODO :: Implement
            case 7:
                angle = 90
            case 8:
                angle = 90  # Horizontal flip TODO :: Implement

        images_2_angles.append(angle)

    images_2_rotated = [
        image.rotate(angle, expand=1) for image, angle in zip(images_2, images_2_angles)
    ]

    for img in images_2_rotated:
        img.thumbnail((1080, 1080))

    active_images = [
        ImageTk.PhotoImage(img) for img in images_2_rotated
    ]  # these are the images i need to show
    logger.info(f"{active_images = }")

    # if there are images to add.
    if len(active_images) > 0:
        ...
        # then we need to place them on the presentation
        # we need to figure out where they belong
        # we should also new start doing % based sizes

    just_added_ids = {
        img_id: create_image(main_thread, image)
        for image, img_id in zip(active_images, to_add)
    }  # create mapping from image id to tkinter id for new images

    all_active = {**just_added_ids, **to_keep}

    for tkinter_id in to_remove:
        remove_image(main_thread, tkinter_id)

    return all_active


def run(spatial: chorus.Proxy, main_thread):
    """
    Main thread in PPitW program, will look for slides
        (identified with two tags), and extra functionaity

    If program 3 is seen, the below will run.
    """

    logger.info("Running PPitW")

    # spawn thread to handle processing auxilliary image display
    # images_id = chorus.spawn(images.images_main, chorus.me())

    pres_slide_img_id = None
    active_id = None

    height = main_thread.ask.winfo_reqheight()
    width = main_thread.ask.winfo_reqwidth()

    # active_slide_area, _indicies = ordered_rectangle(
    #     Polygon(
    #         [
    #             Point(width // 2, height // 2),
    #             Point(width, height // 2),
    #             Point(width, height),
    #             Point(width // 2, height),
    #         ]
    #     ),
    #     Point(width // 2, height // 2),
    # )

    _, homography_matrix = chorus.receive(lambda m: m[0] == "h_mat")
    logger.info(homography_matrix)
    logger.info(homography_matrix.T)
    h_inv = homography_matrix.T

    frame = None

    active_slide_area = None
    while type(active_slide_area) != Polygon:
        frame = main_thread.ask.get_frame()
        active_slide_area = detect_active_area_tags(frame)

    assert type(active_slide_area) == Polygon
    assert type(frame) is not None

    with open("data/linked_images.json") as f:
        registered_image_paths = json.load(f)
        assert type(registered_image_paths) == list

    active_image_ids: dict[int, int] = {}

    # Handle messages
    while True:
        logger.info("Drawing Active Area")
        if active_id is None:
            active_id = create_polygon(main_thread, active_slide_area)

        logger.info(f"{registered_image_paths = }")
        logger.info("Detecting slides")

        # _, frame = chorus.receive(lambda m: m[0] == "frame")
        frame = main_thread.ask.get_frame()
        # chorus.send(images_id, frame)

        if frame is None:
            continue

        slides = get_slides(frame)

        if slides == False:
            logger.warning("Error in get_slides")
            continue

        assert type(slides) == list
        if len(slides) == 0:
            logger.info("no slides")

        logger.info(slides)

        logger.info(f"{active_image_ids = }")

        active_image_ids = show_images(
            active_image_ids, frame, registered_image_paths, main_thread
        )

        #         img_tags = detect_active_area_tags(frame, awful_overload_function_boolean=True)
        #         logger.info(type(img_tags))
        #         assert type(img_tags) == list
        #         logger.info(img_tags)
        #         # TODO :: refactor this to allow showing multiple different images
        #         if len(img_tags) != 0:
        #             img_ids = [v[0] for v in img_tags]
        #             images_2 = [Image.open(registered_image_paths[id]) for id in img_ids]
        #             images_2_exif = [image.getexif() for image in images_2]
        #             logger.info(f"{list(images_2_exif[0].items()) = }")
        #             # -- TAGS[274] == Orientation
        #             # for k, v in images_2_exif[0].items():
        #             #    logger.info(f"{TAGS[k] = } {k}")
        #             angle = 0
        #             match images_2_exif[0][274]:
        #                 case 1:
        #                     ...  # No rotation
        #                 case 2:
        #                     ...  # Horizontal flip TODO :: Implement
        #                 case 3:
        #                     angle = 180
        #                 case 4:
        #                     angle = 180  # Horizontal flip TODO :: Implement
        #                 case 5:
        #                     angle = 270
        #                 case 6:
        #                     angle = 270  # Horizontal flip TODO :: Implement
        #                 case 7:
        #                     angle = 90
        #                 case 8:
        #                     angle = 90  # Horizontal flip TODO :: Implement
        #
        #             images_2_rotated = [
        #                 image.rotate(angle) for image, exif in zip(images_2, images_2_exif)
        #             ]
        #
        #             for img in images_2_rotated:
        #                 img.thumbnail((1920, 1080))
        #             active_images = [ImageTk.PhotoImage(img) for img in images_2_rotated]
        #             logger.info(active_images)
        #             if active_image_id is None:
        #                 active_image_id = create_image(main_thread, active_images[0])
        #             else:
        #                 update_image(main_thread, active_images[0], active_image_id)
        #         elif active_image_id is not None:
        #             # -- There was an image, and now there are no images, should clear current image
        #             remove_image(main_thread, active_image_id)
        #             active_image_id = None
        #         else:
        #             ...  # -- There was never an image
        #
        logger.info("Drawing Slide")

        for slide in slides:
            if slide.area_camera.is_in(active_slide_area):
                logger.info(f"Showing new slide {slide.id}")
                if pres_slide_img_id is None:
                    pres_slide_img_id = create_slide(main_thread, slide)
                else:
                    ret = update_slide(main_thread, slide, pres_slide_img_id)
                    logger.info(f"{ret = }")

        # for slide in slides:
        #     assert slide.slide_content is not None
        #     cv.imwrite(f"content_{slide.id}.png", slide.slide_content)
