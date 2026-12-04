import json
import logging
import time
from tkinter import PhotoImage
from typing import Any

import chorus
import cv2 as cv
import numpy as np
from cv2.typing import MatLike
from numpy.typing import NDArray
from PIL import Image, ImageTk
from PIL.ExifTags import TAGS
from rectpack import PackingMode, newPacker

from puck.geometry import Point, Polygon, ordered_rectangle

from ...spatial.api import (
    corners,
    create_image,
    create_polygon,
    create_slide,
    remove_image,
    remove_slide,
    update_image,
    update_polygon,
    update_slide,
)
from . import composition, images
from .slide import Slide
from .slide_detection import detect_active_area_tags, get_slides

logger = logging.getLogger(__name__)

# TODO ::Look at the below to see if it can be used for how you want to pack images.
# https://github.com/secnot/rectpack/tree/master

CANVAS_HEIGHT, CANVAS_WIDTH = 1080, 1920


def get_images(
    tags_to_image: dict[int, tuple[Image.Image, int]],
    frame: MatLike,
    registered_image_paths: list[str],
) -> dict[int, tuple[Image.Image, int | None]]:
    """
    takes in all current image ids and their (tkinter inter ids and images), finds new ones, and returns the updated images
    does not display anything.
    """

    # TODO :: should this also return a list of tkids that need removed?
    #         Will end up returning something to the effect of:
    #         tuple[dict[int, Image.Image], list[int]]
    #         Which is rather ugly.
    #         But amounts to images to add/keep and images to remove.
    #         To know tkids to remove, we need to know which images are being shown, which requires taking in tkids.
    #         We should be doing this a layer up.
    #
    #         This returns images we should display this frame, regardless of if they are currently showing or not, can then compare that to the currently showing imgs a layer up to filter out those we should remove.

    img_tags = detect_active_area_tags(frame, awful_overload_function_boolean=True)

    assert type(img_tags) == list

    if len(img_tags) == 0:
        # shouldnt show any images, return empty dict
        return {}

    # there are images to be displayed

    img_ids = [v[0] for v in img_tags]  # get the tag id

    to_add = [
        img_id for img_id in img_ids if img_id not in tags_to_image
    ]  # if an image was shown last time, and should still be shown, do nothing with it (i.e. do not schedule it to be added)
    # to_remove = [
    #     tkinter for img_id, tkinter in tags_to_tkinter.items() if img_id not in img_ids
    # ]  # if an image was shown last time, and should not be now, get its tkinter_id to remove later
    to_keep = {
        img_id: (image, tkid)
        for img_id, (image, tkid) in tags_to_image.items()
        if img_id in img_ids
    }  # which images am I keeping, will be used later to return all active images

    logger.info(f"{to_add = }")
    logger.info(f"{to_keep = }")
    # logger.info(f"{to_remove = }")

    pil_images = [Image.open(registered_image_paths[id]) for id in to_add]
    logger.info(f"{pil_images = }")
    exif_data = [img.getexif() for img in pil_images]
    logger.info(f"{len(exif_data) = }")
    angles = []
    for e in exif_data:
        match e[274]:
            case 1:
                angles.append(0)
                # No rotation
            case 2:
                angles.append(0)
                # Horizontal flip TODO :: Implement
            case 3:
                angles.append(180)
            case 4:
                angles.append(180)
                # Horizontal flip TODO :: Implement
            case 5:
                angles.append(270)
            case 6:
                angles.append(270)
                # Horizontal flip TODO :: Implement
            case 7:
                angles.append(90)
            case 8:
                angles.append(90)
                # Horizontal flip TODO :: Implement

    for img, angle in zip(pil_images, angles):
        # img.rotate(angle, expand=1)
        logger.info(f"{angle = }")

    rotated = [img.rotate(angle, expand=1) for img, angle in zip(pil_images, angles)]
    logger.info(f"{len(rotated) = }")
    [img.thumbnail((CANVAS_WIDTH, CANVAS_HEIGHT)) for img in rotated]
    # new_tkinter_imgs = [ImageTk.PhotoImage(img) for img in rotated]

    just_made = {id: (img, None) for id, img in zip(to_add, rotated)}

    logger.info(f"{just_made = }")

    # Resize the images that we keep back to their original size after they may have been
    # sized down by the composition *stuff*
    # WARN :: This step was leaving orphaned images perchance

    # for id, (img, tkid) in to_keep.items():
    #     logger.info(f"{img.size = }")
    #     ratio = img.width / img.height
    #     logger.info(f"{id = } {ratio = }")
    #     new_size = (int(ratio * CANVAS_HEIGHT), CANVAS_HEIGHT)
    #     resized_img = img.resize(new_size)

    #     to_keep[id] = (resized_img, tkid)

    # new_tkinter_imgs = [ImageTk.PhotoImage(img) for img in rotated]
    return {**to_keep, **just_made}


# TODO :: When a horizontal image and a vertical image are being shown,
#         the vertical image overlaps with the horizontal image.
#         Seems to be overlapping by the horizontal height (ie it thinks
#         the horizontal image is a square)


def compose_view(
    slide: Slide | None,
    imgs: dict[int, tuple[Image.Image, int | None]],
) -> tuple[
    tuple[Slide, int, int] | None,
    dict[int, tuple[tuple[Image.Image, int | None], int, int]],
]:
    """
    Shrink Images amd Slide ready for display on the presentation canvas
    returns the shrunk slide (if any) and the shrunk images (if any) in a tuple with their x and y coords of top left corner to be placed
    """

    if len(imgs) > 4:
        raise ValueError("Can only display up to 4 images at a time")

    if slide is None:
        logger.info("Composing Images, no slide present")
        imgs_composed = compose_images(imgs, slide_dimentions=(0, 0))
        logger.info(f"{imgs_composed = }")
        # we now have images, and their positions
        return (None, imgs_composed)

    assert slide.slide_content is not None

    # INFO :: Slide will never be None here, do not care for this case.
    slide_width, slide_height, _channels = slide.slide_content.shape

    if len(imgs) > 3:
        raise ValueError("Can only display up to 3 images and a slide at a time")

    # there are no images, we can just show the slide as is
    if len(imgs) == 0:
        return ((slide, 0, 0), {})

    # There are images, we need them composed, and return them and the slide (positioned at 0 0)
    assert slide.slide_content is not None
    slide_img = slide.slide_content
    slide_height, slide_width, _channels = slide.slide_content.shape
    new_slide_size = (slide_width // 2, slide_height // 2)
    slide_new = cv.resize(slide_img, new_slide_size)
    slide.slide_content = slide_new
    return ((slide, 0, 0), compose_images(imgs, slide_dimentions=new_slide_size))


def compose_images(
    imgs: dict[int, tuple[Image.Image, int | None]],
    *,
    slide_dimentions: tuple[int, int],
) -> dict[int, tuple[tuple[Image.Image, int | None], int, int]]:
    """
    packs images into bins based on rectpack implementation, best effort approach
    returns mapping from tag id to (tk id, image, and position of top left corner)
    """

    rects = []
    n_ids_in = len(imgs)

    # If there is a slide, scale down by 2, otherwise no scaling
    # Should also scale if n_ids_in > 1 (there are more than 1 imgs), will have to fit many imgs
    scale_factor: int = 2 if any(slide_dimentions) or n_ids_in > 1 else 1

    for id, (img, tkid) in imgs.items():
        logger.info(f"image_compose {id = } {tkid = }")
        rects.append(
            [
                # if tkid has been set, we know the image has already been shrunk, and we should not re-shrink
                img.width // (scale_factor if tkid is None else 1),
                img.height // (scale_factor if tkid is None else 1),
                int(id),  # Convert from numpy int to python int
            ]
        )

        logger.info(f"{id = } {img.width = } {img.height = }")

    logger.info(f"{rects = }")

    # We now have a list of all photos but just their dimentions for simple ingestion by the packer, their rid is also the associated tag id

    # If there is a slide, we have to add a packer, and 2 sets of bins
    packers = [newPacker(PackingMode.Online, rotation=False)]

    # INFO :: Packer 0 is the long case, Packer 1 is the tall case !!!

    if any(slide_dimentions):  # If the slide is not 0 by 0 (i.e. if it exists)
        packers.append(newPacker(PackingMode.Online, rotation=False))
        # Slide takes up slide_dimentions[0] // 2 by slide_dimentions[1] // 2, so we have 2 cases:
        #   Long bin below, and extra small bin, best if we have landscape imgs
        #   Tall bin up the right, and extra small bin, best if we have portrait imgs

        # Add larger bins first, bin index 0
        packers[0].add_bin(
            CANVAS_WIDTH,
            CANVAS_HEIGHT - slide_dimentions[1] // 2,
        )
        packers[1].add_bin(
            CANVAS_WIDTH - slide_dimentions[0] // 2,
            CANVAS_HEIGHT,
        )

        # then add smaller bins, bin index 1
        packers[0].add_bin(
            CANVAS_WIDTH - slide_dimentions[0] // 2,
            slide_dimentions[1] // 2,
        )
        packers[1].add_bin(
            slide_dimentions[0] // 2,
            CANVAS_HEIGHT - slide_dimentions[1] // 2,
        )

    else:
        # Only bin
        logger.info("no slide case, adding one bin")
        packers[0].add_bin(
            CANVAS_WIDTH,
            CANVAS_HEIGHT,
        )

    # packers are now initiallised, and we can start sorting rectangles

    for packer in packers:
        for rect in rects:
            logger.info(f"{rect = }")
            ret = packer.add_rect(*rect)
            if not ret:
                # THis is where it would flash
                raise RuntimeError("Cannot pack rectangles, no room")
            logger.info(f"{ret = }")

    logger.info(f"{len(packers[0]) = }")

    # Add all rects to each packer, will then rank results by how many of our input rect ids made it in and return the best match
    # TODO :: If you have time, when you have time make the surface flash red if a rect fails to be entered into either packer

    n_ids_out = [len(packer.rect_list()) for packer in packers]
    best_packer = n_ids_out.index(max(n_ids_out))

    best_fit = packers[best_packer].rect_list()
    logger.info(f"{best_fit = }")
    out = {}
    for rect in best_fit:
        bidx, x, y, _w, _h, rid = rect
        # Use rid to access entry in imgs and provide updated info
        curr_img, tkid = imgs[rid]
        logger.info(f"{curr_img.size}")
        # Only resize images if should be resized per prior rules
        if tkid is None:
            resized = curr_img.resize(
                (
                    # As above
                    curr_img.width // scale_factor,
                    curr_img.height // scale_factor,
                )
            )
        else:
            # Didnt actually resize, a small white lie keeps the mind sharp
            resized = curr_img

        # Simple case when we have 1 packer / any(slide_dimentions) == False / No slide
        if not any(slide_dimentions):
            # Translate packed x, y (bottom, left)
            out[rid] = ((resized, tkid), x, y)
        else:
            logger.info(f"{best_packer = } {bidx = }")
            # There is a slide, we have 2 bins
            slide_width, slide_height = slide_dimentions
            if best_packer == 0:
                if bidx == 0:
                    # We are in the long bin, under the slide, therefore x coord is correct, y coord lives slide_height lower
                    # WARN :: Unless bins are (0, 0) in the bottom left, then its a translate into top left (0, 0) too
                    #         If this is the case, need to adjust values for simple case as well.
                    out_y = y + slide_height
                    out[rid] = ((resized, tkid), x, out_y)
                elif bidx == 1:
                    # We are in the smaller box to the right of the slide
                    out_x = x + slide_width  # Simmilar to before
                    out[rid] = ((resized, tkid), out_x, y)
                    # WARN :: y is either correct, or needs adjusting to top left (0, 0)
                else:
                    raise RuntimeError(f"Shouldnt be here, {bidx = }")
            elif best_packer == 1:
                if bidx == 0:
                    # We are in the tall bin, right of the slide, therefore y coord is correct, x coord lives slide_width to the right
                    out_x = x + slide_width
                    out[rid] = ((resized, tkid), out_x, y)
                elif bidx == 1:
                    # As above
                    # WARN :: As above
                    out_y = y + slide_height
                    out[rid] = ((resized, tkid), x, out_y)
                else:
                    raise RuntimeError(f"Shouldnt be here, {bidx = }")
            else:
                raise RuntimeError(f"Shouldnt be here, {best_packer = }")

        logger.info(f"{out = }")

    return out


def show_images(
    tags_to_img_mess: dict[int, tuple[Image.Image, int]],
    visible_slide: Slide | None,
    frame: MatLike,
    registered_image_paths: list[str],
    main_thread: chorus.Proxy,
) -> dict[int, tuple[Image.Image, int]]:
    # TODO :: There has to be a better way to do that
    """
    tags_to_img_mess is a mapping from tag id to image with optionally a tkinter object id, its late, ok...

    returns dictionary mapping image ids (i.e. index in all images) to tkinter object ids as found on the last run
            this dictionary should be passed in for the next run.
    """

    logger.info("inslide show images")

    # TODO :: Im not keeping proper track of the tkid associated with each image.
    #         I think its being dropped somewhere in get_images, should take in tkids
    #         as well, and can just pass them through with the to_keep jazz

    # WARN :: Passthrough soln not working as to kep the images from shrinking I must copy them,
    #         so the tkid and image move out of phase, no longer refer to the same thing.
    #         Try the have_shrunk flag thing.
    # TODO :: Once an image is resized, flag it as such, and never resize it / scale_factor is 1
    #         and so on. Only when something should happen to require resize should that be done.
    #         TKID is a kind of flag.

    # tags_to_img = {tag_id: img for tag_id, (img, _) in tags_to_img_mess.items()}

    logger.info("getting imgs")
    imgs = get_images(tags_to_img_mess, frame, registered_image_paths)
    # imgs is now all images that will be shown this frame, without position

    logger.info(f"{tags_to_img_mess = }")
    logger.info(f"{imgs = }")

    # get a list of tkinter object ids for all iamges that are being removed this frame
    # TODO :: To remove possibly ends up looking slightly more complicated, looking at flags and such.
    to_remove = [
        (id, tkid)
        for id, (_img, tkid) in tags_to_img_mess.items()
        if id not in imgs and tkid is not None
        # TODO :: tkid not none possibly redundant
    ]

    logger.info(f"{to_remove = }")

    logger.info("removing imgs")
    for id, tkid in to_remove:
        logger.info(f"removing {id = } {tkid = }")
        main_thread.tell.print_some_bullshit()
        remove_image(main_thread, tkid)
        # remove_image(main_thread, tkid)

    logger.info(f"{imgs = }")

    logger.info("Composing")
    slide_composed, imgs_composed = compose_view(visible_slide, imgs)
    logger.info(f"{slide_composed = }")
    logger.info(f"{imgs_composed = }")
    # And just like magic everything has a postition
    if slide_composed is not None:
        logger.info("Displaying slide")
        new_slide, slide_x, slide_y = slide_composed
        # TODO :: slide id shenanagins
        create_slide(main_thread, new_slide, (slide_x, slide_y))

    # INFO :: If tk image id is present, the image has already been placed. We still probably have to update its position though...
    #         Chungus
    # TODO :: Yeahh..

    out = {}
    for id, ((img, _tkid), x, y) in imgs_composed.items():
        # TODO :: do smn proper with tkid already existing
        #         probably ok to just skip all those images
        #         that are already displayed? Given that you
        #         delete them when they vanish

        if _tkid is not None:
            continue
        img_tk = ImageTk.PhotoImage(img)
        logger.info(f"Showing img {id}")
        tkid = create_image(main_thread, img_tk, (x, y))
        out[id] = (img, tkid)

    logger.info(out)
    return out


# def show_images(
#     tags_to_tkinter: dict[int, int],  # tag id to tkinter image object id
#     frame: MatLike,
#     registered_image_paths: list[str],
#     main_thread: chorus.Proxy,
# ) -> dict[int, int]:
#     """
#     returns dictionary mapping image ids (i.e. index in all images) to tkinter object ids as found on the last run
#             this dictionary should be passed in for the next run.
#     """
#
#     logger.info("Detecting Images")
#     img_tags = detect_active_area_tags(
#         frame, awful_overload_function_boolean=True
#     )  # images that should be displayed this loop (tag id + tag shape)
#     # logger.info(type(img_tags))
#     assert type(img_tags) == list
#     # logger.info(img_tags)
#     # TODO :: refactor this to allow showing multiple different images
#     # TODO :: Maybe some shenanagins if to_add is empty
#     if len(img_tags) == 0:
#         # i shouldnt show any iamges; delete all active_image_ids
#         for tkinter_id in tags_to_tkinter.values():
#             remove_image(main_thread, tkinter_id)
#
#         logger.info("No Images, Removed all")
#         return {}  # removed image
#
#     # if there are images that should be displayed this loop
#     # There are images that I should show
#     img_ids = [v[0] for v in img_tags]  # get the tag id
#
#     to_add = [
#         img_id for img_id in img_ids if img_id not in tags_to_tkinter
#     ]  # if an image was shown last time, and should still be shown, do nothing with it (i.e. do not schedule it to be added)
#     to_remove = [
#         tkinter_id
#         for img_id, tkinter_id in tags_to_tkinter.items()
#         if img_id not in img_ids
#     ]  # if an image was shown last time, and should not be now, get its tkinter_id to remove later
#     to_keep = {
#         img_id: tkinter_id
#         for img_id, tkinter_id in tags_to_tkinter.items()
#         if img_id in img_ids
#     }  # which images am I keeping, will be used later to return all active images
#
#     logger.info(f"{to_add = }")
#     logger.info(f"{to_keep = }")
#     logger.info(f"{to_remove = }")
#
#     images_2 = [
#         Image.open(registered_image_paths[id]) for id in to_add
#     ]  # get the image
#     images_2_exif = [image.getexif() for image in images_2]
#     logger.info(f"{images_2_exif = }")
#     # -- TAGS[274] == Orientation
#     # for k, v in images_2_exif[0].items():
#     #    logger.info(f"{TAGS[k] = } {k}")
#     # TODO :: tidy this
#     images_2_angles = []
#     for exif in images_2_exif:
#         angle = 0
#         match exif[274]:
#             case 1:
#                 ...  # No rotation
#             case 2:
#                 ...  # Horizontal flip TODO :: Implement
#             case 3:
#                 angle = 180
#             case 4:
#                 angle = 180  # Horizontal flip TODO :: Implement
#             case 5:
#                 angle = 270
#             case 6:
#                 angle = 270  # Horizontal flip TODO :: Implement
#             case 7:
#                 angle = 90
#             case 8:
#                 angle = 90  # Horizontal flip TODO :: Implement
#
#         images_2_angles.append(angle)
#
#     images_2_rotated = [
#         image.rotate(angle, expand=1) for image, angle in zip(images_2, images_2_angles)
#     ]
#
#     for img in images_2_rotated:
#         img.thumbnail((1080, 1080))
#
#     active_images = [
#         ImageTk.PhotoImage(img) for img in images_2_rotated
#     ]  # these are the images i need to show
#     logger.info(f"{active_images = }")
#
#     just_added_ids = {}
#     # if there are images to add.
#     # if len(active_images) > 0:
#     #     # then we need to place them on the presentation
#     #     # we need to figure out where they belong
#     #     # we should also new start doing % based sizes
#     #     # we only need to reset the packer if the image doesnt fit
#     #     for id, img in zip(to_add, images_2_rotated):
#     #         x, y = img.size
#     #         ret = packer.add_rect(x, y, id)
#     #         logger.info(ret)
#     #         # TODO :: Flash surface red if false
#
#     just_added_ids = {
#         img_id: create_image(main_thread, image)
#         for image, img_id in zip(active_images, to_add)
#     }  # create mapping from image id to tkinter id for new images
#
#     all_active = {**just_added_ids, **to_keep}
#
#     for tkinter_id in to_remove:
#         remove_image(main_thread, tkinter_id)
#
#     return all_active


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

    active_image_ids: dict[int, tuple[int, Image.Image]] = {}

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

        logger.info(f"line 558: {slides = }")
        if slides == False:
            logger.warning("Error in get_slides")
            continue

        assert type(slides) == list
        if len(slides) == 0:
            logger.info("no slides")

        logger.info(f"{active_image_ids = }")

        active_slide = None
        for slide in slides:
            if slide.area_camera.is_in(active_slide_area):
                active_slide = slide

        # active_image_ids = show_images(  # type: ignore
        #     active_image_ids, active_slide, frame, registered_image_paths, main_thread  # type: ignore
        # )

        composed = composition.compose(
            active_image_ids,
            active_slide is not None,
            main_thread,
            frame,
            registered_image_paths,
        )

        for id, ((_tkid, img), (x, y)) in composed.items():
            img_tk = ImageTk.PhotoImage(img)
            # dict[int, tuple[int, Image.Image]]

            tkid = create_image(main_thread, img_tk, (x, y))
            # TODO :: If this is the tkid i can save a little time maybe?
            active_image_ids[id] = (tkid, img)

        logger.info("Drawing Slide")

        # for slide in slides:
        #     if slide.area_camera.is_in(active_slide_area):
        #         logger.info(f"Showing new slide {slide.id}")
        #         if pres_slide_img_id is None:
        #             pres_slide_img_id = create_slide(main_thread, slide)
        #         else:
        #             update_slide(main_thread, slide, pres_slide_img_id)

        # if (
        #     # If all slides are outisde of the active area
        #     all(not slide.area_camera.is_in(active_slide_area) for slide in slides)
        #     # And there is a slide being shown
        #     and pres_slide_img_id is not None
        # ):
        #     remove_slide(main_thread, pres_slide_img_id)
        #     pres_slide_img_id = None

        # for slide in slides:
        #     assert slide.slide_content is not None
        #     cv.imwrite(f"content_{slide.id}.png", slide.slide_content)
