import json
import logging

import chorus
import cv2 as cv
import numpy as np
from cv2.typing import MatLike
from numpy.typing import NDArray
from PIL import Image, ImageOps, ImageTk

from puck.geometry import Polygon
from puck.programs.ppitw.slide import Slide

from ...spatial.api import (
    create_image,
    create_polygon,
    create_slide,
    draw_overlay,
    remove_image,
    remove_overlay,
    remove_slide,
    update_image,
    update_overlay,
    update_slide,
)
from .slide_detection import detect_active_area_tags, get_slides, transform_shape

logger = logging.getLogger(__name__)

# TODO ::Look at the below to see if it can be used for how you want to pack images.
# https://github.com/secnot/rectpack/tree/master


def show_images(
    # tag id to tkinter image object id and canvas index on pres screen
    tags_to_tkinter: dict[int, tuple[int, int]],
    frame: MatLike,
    is_slide: bool,
    registered_image_paths: list[str],
    dimentions: tuple[int, int],  # Dimentions of pres_view
    main_thread: chorus.Proxy,
) -> dict[int, tuple[int, int]]:
    """
    returns dictionary mapping image ids (i.e. index in all images) to tkinter object ids as found on the last run
            this dictionary should be passed in for the next run.
    """

    logger.info("Detecting Images")
    img_tags = detect_active_area_tags(
        frame, awful_overload_function_boolean=True
    )  # images that should be displayed this loop (tag id + tag shape)
    assert type(img_tags) == list
    if len(img_tags) == 0:
        # i shouldnt show any images; delete all active_image_ids
        for tkinter_id, canvas in tags_to_tkinter.values():
            remove_image(main_thread, tkinter_id, canvas)

        logger.info("No Images, Removed all")
        return {}  # removed image

    # if there are images that should be displayed this loop
    # There are images that I should show
    img_ids = [v[0] for v in img_tags]  # get the tag id

    to_add = [
        img_id for img_id in img_ids if img_id not in tags_to_tkinter
    ]  # if an image was shown last time, and should still be shown, do nothing with it (i.e. do not schedule it to be added)
    logger.info(f"{tags_to_tkinter = }")
    to_remove = [
        (tkinter_id, canvas)
        for img_id, (tkinter_id, canvas) in tags_to_tkinter.items()
        if img_id not in img_ids
    ]  # if an image was shown last time, and should not be now, get its tkinter_id to remove later
    to_keep = {
        img_id: (tkinter_id, canvas)
        for img_id, (tkinter_id, canvas) in tags_to_tkinter.items()
        if img_id in img_ids
    }  # which images am I keeping, will be used later to return all active images

    # TODO :: if an image has been added, its tkid will be not None
    #         if an image has been scaled down, there will be more than one image
    #         if an image that was scaled should now be scaled up (back to original size)
    #           then to_add + to_keep == 1
    #         the easy route here is to just add all ids to to_add if
    #           len(tags_to_tkinter) == 1
    #           and
    #           len(to_add) >= 1
    #         or if
    #           len(to_keep) + len(to_add) == 1
    #           and
    #           len(tags_to_tkinter) > 1

    # WARN :: This is a fair amount of overhead
    #         Probably doesn't matter in practice as the amount of images being reset at once is 1(?)
    #         When there is 1 image already, and 1+ are being added, reset the 1 image.
    #         When there are 2+ images already, and we remove so there is only 1, reset the 1 image remaining.
    #         Its fine.

    # If we will have more than 1 image after this fn executes
    scale_down = len(tags_to_tkinter) == 1 and len(to_add) + is_slide >= 1
    # If we will have exactly 1 image after this fn executes
    scale_up = len(tags_to_tkinter) > 1 and len(to_keep) + len(to_add) + is_slide == 1

    # INFO :: Removes all images that were shown previous lap,
    #         and rebuilds changes array.
    if scale_down or scale_up:
        for img_id, (tk_id, canvas_idx) in tags_to_tkinter.items():
            # TODO :: Update this to use update_image?
            # I know which images im keeping (to_keep), and can therefore
            # update those images, and remove the rest?
            logger.info(f"{to_keep = }\n{img_id = }\n\n\n")
            if img_id in to_keep:
                update_image(
                    main_thread,
                    2 if scale_up else 0.5 if scale_down else 1,
                    tk_id,
                    canvas_idx,
                )
            else:
                ...
    images = [Image.open(registered_image_paths[id]) for id in to_add]  # get the image
    images_exif = [image.getexif() for image in images]
    logger.info(f"{images_exif = }")
    # -- TAGS[274] == Orientation
    # for k, v in images_2_exif[0].items():
    #    logger.info(f"{TAGS[k] = } {k}")
    # TODO :: tidy this
    images_angles = []
    for exif in images_exif:
        angle = 0
        flip = False
        match exif[274]:
            case 1:
                ...  # No rotation
            case 2:
                ...  # Horizontal flip TODO :: Implement
                flip = True
            case 3:
                angle = 180
            case 4:
                angle = 180  # Horizontal flip TODO :: Implement
                flip = True
            case 5:
                angle = 270
            case 6:
                angle = 270  # Horizontal flip TODO :: Implement
                flip = True
            case 7:
                angle = 90
            case 8:
                angle = 90  # Horizontal flip TODO :: Implement
                flip = True

        images_angles.append((angle, flip))

    images_rotated = [
        (
            ImageOps.mirror(image.rotate(angle, expand=1))
            if flip
            else image.rotate(angle, expand=1)
        )
        for image, (angle, flip) in zip(images, images_angles)
    ]

    for img in images_rotated:
        img.thumbnail(dimentions)

    just_added_ids = {}

    for id, image in zip(to_add, images_rotated):
        if len(to_add) + len(to_keep) == 1:
            scale = 1
        elif scale_up:
            scale = 2
        else:
            scale = 0.5
        ret = create_image(main_thread, image, scale)
        logger.info(f"create_image {ret = }")
        just_added_ids[id] = ret

    all_active = {**just_added_ids, **to_keep}

    for tkinter_id, canvas in to_remove:
        remove_image(main_thread, tkinter_id, canvas)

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

    pres_slide_img_id: tuple[int, int] | None = None
    active_id = None

    # TODO :: Should be dimentions of pres_view
    #         In reality these are probably the same.

    # Dimentions of authoring canvas
    HEIGHT = main_thread.ask.winfo_reqheight()
    WIDTH = main_thread.ask.winfo_reqwidth()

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
    homography_matrix: NDArray
    logger.info(homography_matrix)
    logger.info(homography_matrix.T)
    h_inv = homography_matrix.T

    overlay_img_id = None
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

    active_image_ids: dict[int, tuple[int, int]] = {}

    active_slide_area_numpy = np.float32([active_slide_area.unwrap()])
    active_slide_area_trans_cv = cv.perspectiveTransform(
        active_slide_area_numpy, homography_matrix
    )
    active_slide_area_trans = Polygon.from_array(active_slide_area_trans_cv[0])

    # Handle messages
    while True:
        # logger.info("Drawing Active Area")
        # if active_id is None:
        #     active_id = create_polygon(main_thread, active_slide_area_trans)

        logger.info(f"{registered_image_paths = }")
        logger.info("Detecting slides")

        frame = main_thread.ask.get_frame()
        # chorus.send(images_id, frame)

        logger.info("GOT FRAME")

        if frame is None:
            continue

        slides = get_slides(frame, homography_matrix)

        if slides == False:
            logger.warning("Error in get_slides")
            slides = []

        assert type(slides) == list

        if len(slides) == 0:
            logger.info("no slides")

        # We now for sure have a list of slides that exist.
        annotation_slide = None
        for slide in slides:
            if slide.id == 1:
                annotation_slide = slide

        logger.info(f"{annotation_slide = }")

        slides = [slide for slide in slides if slide.id != 1]

        logger.info(slides)

        logger.info(f"{active_image_ids = }")

        active_image_ids: dict[int, tuple[int, int]] = show_images(
            active_image_ids,
            frame,
            True if pres_slide_img_id is not None else False,
            registered_image_paths,
            (WIDTH, HEIGHT),
            main_thread,
        )

        logger.info(f"outer {active_image_ids = }")

        logger.info("Drawing Slide")

        for slide in slides:
            if slide.area_camera.is_in(active_slide_area):
                logger.info(f"{slide = }")
                if annotation_slide is not None:
                    logger.info("INSIDE ANNOTATION SLIDE")
                    assert annotation_slide.slide_content is not None
                    assert annotation_slide.rot_mat is not None
                    assert slide.slide_content is not None
                    # poly_trans = transform_shape(
                    #     annotation_slide.area_camera, homography_matrix
                    # )
                    # create_polygon(main_thread, poly_trans)
                    # TODO :: Need a warpAffine in here somewhere i think

                    # TODO ::  Have area in camera space the image was captured at.
                    # Want to transform from unscaled image to that area
                    # Then from that area to projector is solved

                    # TODO :: When I say transform from unscaled image to camera space
                    # what I mean is find a translation and rotation that puts the slide image there.
                    # Translation vector is just the annotation_slide.topleft
                    # rotation is annotation_slide.rotation_angle

                    # TODO :: Scale content to correct size first?
                    # correct size is the width and height of the annotation slide

                    annotation_slide_width_proj = int(
                        annotation_slide.area_projector.points[0].dist_to(
                            annotation_slide.area_projector.points[1]
                        )
                    )
                    annotation_slide_height_proj = int(
                        annotation_slide.area_projector.points[0].dist_to(
                            annotation_slide.area_projector.points[3]
                        )
                    )

                    # scaled_content = cv.resize(
                    #     slide.unscaled_content,
                    #     (annotation_slide_width_proj, annotation_slide_height_proj),
                    # )

                    dsize = (1920, 1080)

                    translation_matrix = np.float32(
                        [
                            [1, 0, annotation_slide.top_left.x],
                            [0, 1, annotation_slide.top_left.y],
                        ]
                    )
                    logger.info(translation_matrix)
                    warped_content = cv.warpAffine(
                        slide.unscaled_content, translation_matrix, dsize
                    )
                    center = annotation_slide.top_left.to_numpy().astype(np.float32)[
                        0:2
                    ]
                    logger.info(center)
                    rotation_matrix = cv.getRotationMatrix2D(
                        center,
                        np.rad2deg(-annotation_slide.rotation_angle),
                        1.0,
                    )
                    warped_content = cv.warpAffine(
                        warped_content, rotation_matrix, dsize
                    )
                    logger.info(homography_matrix[:2, :])
                    warped_content = cv.warpAffine(
                        warped_content, homography_matrix[:2, :], dsize
                    )

                    # logger.info(np.rad2deg(-annotation_slide.rotation_angle))
                    # rot_mat = cv.getRotationMatrix2D(
                    #     [0, 0], np.rad2deg(-annotation_slide.rotation_angle), 1
                    # )
                    # # TODO :: Rotationg about top left corner, so also want to translate right by the difference in x between topmsot and leftmost

                    # # INFO:: width of an image is its leftmost point minus its rightmost point.
                    # # simmilarly for height
                    # sorted_left_right = sorted(
                    #     annotation_slide.area_projector.points, key=lambda p: p.x
                    # )
                    # leftmost = sorted_left_right[0]
                    # rightmost = sorted_left_right[-1]
                    # sorted_top_bottom = sorted(
                    #     annotation_slide.area_projector.points, key=lambda p: p.y
                    # )
                    # topmost = sorted_top_bottom[0]
                    # bottommost = sorted_top_bottom[-1]
                    # logger.info((leftmost, rightmost))
                    # logger.info((topmost, bottommost))
                    # width = rightmost.x - leftmost.x
                    # height = bottommost.y - topmost.y
                    # right_translate_dist: int = topmost.x - leftmost.x
                    # trans_mat = np.float32([[1, 0, right_translate_dist], [0, 1, 0]])

                    # logger.info(rot_mat)
                    # logger.info(trans_mat)
                    # warped_content = cv.warpAffine(
                    #     slide.unscaled_content, trans_mat, (width, height)
                    # )
                    # warped_content = cv.warpAffine(
                    #     warped_content, rot_mat, (width, height)
                    # )

                    # logger.info((width, height))
                    # logger.info(f"{warped_content.shape = }")

                    global overlay_slide
                    overlay_slide = Slide(
                        id=-1,
                        area_camera=annotation_slide.area_camera,
                        area_projector=annotation_slide.area_projector,
                        slide_content=warped_content,
                    )

                    if overlay_img_id is None:
                        overlay_img_id = draw_overlay(main_thread, overlay_slide)
                    else:
                        update_overlay(main_thread, overlay_img_id, overlay_slide)
                    # assert projected_slide is not None
                    # draw_overlay(main_thread, projected_slide)
                    slide = slide.overlay(annotation_slide)
                    # logger.info(slide)
                elif overlay_img_id is not None:
                    remove_overlay(main_thread, overlay_img_id)

                if len(active_image_ids) > 0 and not slide.is_small:
                    assert slide.slide_content is not None
                    w, h, _d = slide.slide_content.shape
                    aspect_ratio = w / h
                    new_width = WIDTH // 2
                    new_height = int(new_width * aspect_ratio)
                    slide.slide_content = cv.resize(
                        slide.slide_content, (new_width, new_height)
                    )
                    slide.is_small = True

                logger.info(f"Showing new slide {slide.id}")
                if pres_slide_img_id is None:
                    pres_slide_img_id = create_slide(main_thread, slide)
                    logger.info(f"{pres_slide_img_id = } !!!!!!!!!!!!!")
                else:
                    update_slide(
                        main_thread,
                        slide,
                        pres_slide_img_id[0],
                        pres_slide_img_id[1],
                    )

        if (
            # If all slides are outisde of the active area
            (
                all(not slide.area_camera.is_in(active_slide_area) for slide in slides)
                or len(slides) == 0
            )
            # And there is a slide being shown
            and pres_slide_img_id is not None
        ):
            logger.info("removing slide")
            remove_slide(main_thread, *pres_slide_img_id)
            pres_slide_img_id = None

        # for slide in slides:
        #     assert slide.slide_content is not None
        #     cv.imwrite(f"content_{slide.id}.png", slide.slide_content)
