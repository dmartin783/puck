import json
import logging

import chorus
import cv2 as cv
from cv2.typing import MatLike
from PIL import Image, ImageOps, ImageTk

from puck.geometry import Polygon

from ...spatial.api import (
    create_image,
    create_polygon,
    create_slide,
    remove_image,
    remove_slide,
    update_image,
    update_slide,
)
from .slide_detection import detect_active_area_tags, get_slides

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
    # logger.info(type(img_tags))
    assert type(img_tags) == list
    # logger.info(img_tags)
    # TODO :: refactor this to allow showing multiple different images
    # TODO :: Maybe some shenanagins if to_add is empty
    if len(img_tags) == 0:
        # i shouldnt show any iamges; delete all active_image_ids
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

    post = tags_to_tkinter.copy()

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
                remove_image(main_thread, tk_id, canvas_idx)
                del post[img_id]

    tags_to_tkinter = post.copy()

    # to_add = [
    #     img_id for img_id in img_ids if img_id not in tags_to_tkinter
    # ]  # if an image was shown last time, and should still be shown, do nothing with it (i.e. do not schedule it to be added)
    # to_remove = [
    #     (tkinter_id, canvas)
    #     for img_id, (tkinter_id, canvas) in tags_to_tkinter.items()
    #     if img_id not in img_ids
    # ]  # if an image was shown last time, and should not be now, get its tkinter_id to remove later
    # to_keep = {
    #     img_id: (tkinter_id, canvas)
    #     for img_id, (tkinter_id, canvas) in tags_to_tkinter.items()
    #     if img_id in img_ids
    # }  # which images am I keeping, will be used later to return all active images

    # TODO :: Figure out how to peoperly scale and update old images,
    #   might require adding an image to the dictionary,
    #   might require reloading old images, and somehow keeping old canvas/tkid associated
    #       maybe seperate image loading and rotating and so on from scaling logic.
    #       probably do that

    logger.info(f"{to_add = }")
    logger.info(f"{to_keep = }")
    logger.info(f"{to_remove = }")

    # if len(to_add) + len(to_keep) == 1:
    #     scale = 1
    # else:
    #     scale = 2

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

        images_2_angles.append((angle, flip))

    images_2_rotated = [
        (
            ImageOps.mirror(image.rotate(angle, expand=1))
            if flip
            else image.rotate(angle, expand=1)
        )
        for image, (angle, flip) in zip(images_2, images_2_angles)
    ]
    # for img in images_2_rotated:
    #     img.thumbnail((dimentions[0] // scale, dimentions[1] // scale))

    for img in images_2_rotated:
        img.thumbnail(dimentions)

    # active_images = [
    #     ImageTk.PhotoImage(img) for img in images_2_rotated
    # ]  # these are the images i need to show
    # logger.info(f"{active_images = }")

    just_added_ids = {}
    # if there are images to add.
    # if len(active_images) > 0:
    #     # then we need to place them on the presentation
    #     # we need to figure out where they belong
    #     # we should also new start doing % based sizes
    #     # we only need to reset the packer if the image doesnt fit
    #     for id, img in zip(to_add, images_2_rotated):
    #         x, y = img.size
    #         ret = packer.add_rect(x, y, id)
    #         logger.info(ret)
    #         # TODO :: Flash surface red if false

    for id, image in zip(to_add, images_2_rotated):
        if len(to_add) + len(to_keep) == 1:
            scale = 1
        elif scale_up:
            scale = 2
        else:
            scale = 0.5
        # scale = 0.5 if scale_down else 2.0 if scale_up else 1
        ret = create_image(main_thread, image, scale)
        logger.info(f"create_image {ret = }")
        just_added_ids[id] = ret
    # just_added_ids: dict[int, tuple[int, int]] = {
    #     img_id: create_image(main_thread, image)
    #     for image, img_id in zip(active_images, to_add)
    # }  # create mapping from image id to tkinter id for new images

    logger.info(f"INSIDE {just_added_ids = }")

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

    active_image_ids: dict[int, tuple[int, int]] = {}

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

        logger.info("GOT FRAME")

        if frame is None:
            continue

        slides = get_slides(frame)

        if slides == False:
            logger.warning("Error in get_slides")
            slides = []

        assert type(slides) == list

        if len(slides) == 0:
            logger.info("no slides")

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
                        main_thread, slide, pres_slide_img_id[0], pres_slide_img_id[1]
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
