import tkinter

import cv2 as cv
from chorus import Proxy, me
from numpy.typing import NDArray
from PIL import Image, ImageTk

from puck.programs.ppitw.slide import Slide
from puck.programs.ppitw.slide_detection import transform_point, transform_shape

from ..geometry import Polygon


def corners(spatial: Proxy):
    return spatial.ask.corners(me())


def create_polygon(canvas: Proxy, polygon: Polygon) -> int:
    points = polygon.flat_unwrap()
    return canvas.ask.create_polygon(points, fill="white")


def update_polygon(canvas: Proxy, graphical_id: int, polygon: Polygon):
    points = polygon.flat_unwrap()
    canvas.tell.coords(graphical_id, points)


def create_image(
    main_thread: Proxy, image: Image.Image, scale: float
) -> tuple[int, int]:
    return main_thread.ask.set_image(image, scale)


def update_image(main_thread: Proxy, scale: float, tk_id: int, canvas_idx: int):
    main_thread.tell.update_image(scale, tk_id, canvas_idx)


def remove_image(main_thread: Proxy, tk_id: int, idx: int):
    main_thread.tell.remove_image(tk_id, idx)


def create_slide(canvas: Proxy, slide: Slide) -> tuple[int, int]:
    image_id = canvas.ask.set_slide(slide)
    return image_id


def update_slide(main_thread: Proxy, slide: Slide, id: int, idx: int):
    main_thread.tell.update_slide(slide, id, idx)


def remove_slide(main_thread: Proxy, id: int, idx: int):
    main_thread.tell.remove_slide(id, idx)


def draw_overlay(
    main_thread: Proxy, slide: Slide, area_camera: Polygon, h_mat: NDArray
) -> int:
    print("DRAWING OVERLAY!! \n\n\n\n\n")
    print(f"{slide.area_camera}")
    print(f"{slide.unscaled_content}")

    area_projector = transform_shape(area_camera, h_mat)
    tl, tr, br, bl = area_projector.points
    width = tr - tl
    height = br - tr
    width = int((width.x**2 + width.y**2) ** (1 / 2))
    height = int((height.x**2 + height.y**2) ** (1 / 2))

    unscaled = slide.unscaled_content
    assert unscaled is not None
    unscaled_scaled = cv.resize(unscaled, (width, height))

    slide.unscaled_content_tk = ImageTk.PhotoImage(Image.fromarray(unscaled_scaled))

    return main_thread.ask.create_image(
        tl.x,
        tl.y,
        image=slide.unscaled_content_tk,
        anchor=tkinter.NW,
    )
