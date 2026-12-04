import logging

from chorus import Proxy
from cv2.typing import MatLike
from PIL import Image
from rectpack import PackingMode, newPacker

from puck.programs.ppitw.slide import Slide
from puck.programs.ppitw.slide_detection import detect_active_area_tags
from puck.spatial.api import remove_image

logger = logging.getLogger(__name__)

CANVAS_WIDTH, CANVAS_HEIGHT = 1920, 1080

image_mapping_pre = dict[int, Image.Image]
image_mapping_post = dict[int, tuple[int, Image.Image]]


def get_imgs(frame: MatLike, registered_image_paths: list[str]) -> image_mapping_pre:
    img_tags = detect_active_area_tags(frame, awful_overload_function_boolean=True)

    assert type(img_tags) == list

    if len(img_tags) == 0:
        # shouldnt show any images, return empty dict
        return {}

    # there are images to be displayed

    img_ids = [v[0] for v in img_tags]  # get the tag id

    pil_images = [Image.open(registered_image_paths[id]) for id in img_ids]
    # logger.info(f"{pil_images = }")
    exif_data = [img.getexif() for img in pil_images]
    # logger.info(f"{len(exif_data) = }")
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

    rotated = [img.rotate(angle, expand=1) for img, angle in zip(pil_images, angles)]
    # logger.info(f"{len(rotated) = }")

    # inplace operation
    [img.thumbnail((CANVAS_WIDTH, CANVAS_HEIGHT)) for img in rotated]

    return {id: img for id, img in zip(img_ids, rotated)}


def filter_img_ids(
    old: image_mapping_post, new: image_mapping_pre
) -> tuple[image_mapping_post, list[int]]:
    """
    Splits tag ids into tags I want to keep, and tags I want rid of.
    """

    remove = [tkid for id, (tkid, img) in old.items() if id not in new]
    add = {id: (None, img) for id, img in new.items() if id not in old}
    keep = {id: (tkid, img) for id, (tkid, img) in old.items() if id not in new}
    want = {**add, **keep}

    return (want, remove)


def remove_imgs(to_remove: list[int], main_thread: Proxy):
    for tkid in to_remove:
        remove_image(main_thread, tkid)


def pack_the_things(
    imgs: image_mapping_post, is_slide: bool
) -> dict[int, tuple[int, int]]:

    if len(imgs) == 0:
        return {}

    if not is_slide and len(imgs) == 1:
        id = next(iter(imgs.keys()))
        return {id: (0, 0)}

    if len(imgs) > 4 or len(imgs) > 3 and is_slide:
        raise ValueError("Can only pack 4 things")

    packer = newPacker(PackingMode.Online, rotation=False)

    # INFO :: Attempt with one bin, there could be an elegant way im overlooking
    packer.add_bin(*[CANVAS_WIDTH, CANVAS_HEIGHT])

    # Make rects from imgs
    scale_factor = (
        1 if len(imgs) == 1 and not is_slide or len(imgs) == 0 and is_slide else 2
    )

    logger.info(f"{scale_factor = }")

    rects = []

    if is_slide:
        rects.append(
            [
                CANVAS_WIDTH // scale_factor,
                CANVAS_HEIGHT // scale_factor,
                0,
            ]
        )

    for id, (tkid, img) in imgs.items():
        rects.append(
            [
                img.width // scale_factor,
                img.height // scale_factor,
                id,
            ]
        )

        if tkid is None:
            # Image has not been resized, and we must do so
            ratio = img.height / img.width
            new_height = int(ratio * (CANVAS_WIDTH // 2))
            imgs[id] = (tkid, img.resize((CANVAS_WIDTH // 2, new_height)))

    for rect in rects:
        packer.add_rect(*rect)

    packing = packer.rect_list()

    out = {}

    for e in packing:
        bidx, x, y, w, h, rid = e
        out[rid] = (x, y)

    return out


def compose(
    old_img_ids: image_mapping_post,
    is_slide: bool,
    main_thread: Proxy,
    frame: MatLike,
    registered_image_paths: list[str],
) -> dict[int, tuple[tuple[int, Image.Image], tuple[int, int]]]:
    """
    Takes in [SOMETHING], spits out a mapping from tag ids to images and their positions
    """

    imgs: dict[int, Image.Image] = get_imgs(frame, registered_image_paths)

    keep, remove = filter_img_ids(old_img_ids, imgs)

    logger.info(f"{remove = }")

    remove_imgs(remove, main_thread)

    packed = pack_the_things(keep, is_slide)

    out = {}
    for k in keep:
        out[k] = (keep[k], packed[k])

    logger.info(out)

    return out
