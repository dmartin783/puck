import logging
import tkinter as tk
from dataclasses import dataclass
from tkinter import Canvas

from PIL import ImageTk

from puck.programs.ppitw.slide import Slide

logger = logging.getLogger(__name__)


class PresView:
    def __init__(self, canvas: Canvas):
        self.canvas: Canvas = canvas
        self.canvas.imgs = {}

    def set_slide(self, slide: Slide, pos: tuple[int, int]) -> int:
        logger.info("called set_slide")
        assert slide.slide_content is not None
        logger.info(f"{slide.slide_content_tk = }")
        img_id = self.canvas.create_image(
            pos[0],
            pos[1],
            anchor=tk.NW,
            image=slide.slide_content_tk,
        )
        self.canvas.slide = slide.slide_content_tk

        # logger.info(f"{img_id = }")
        return img_id

    def update_slide(self, slide: Slide, id: int) -> int:
        self.canvas.itemconfig(id, image=slide.slide_content_tk)
        self.canvas.slide = slide.slide_content_tk
        return id

    def remove_slide(self, id: int):
        self.canvas.delete(id)

    def set_image(self, image: ImageTk, pos: tuple[int, int]) -> int:
        # should place the image in an "intelligent place", perhaps downscaling the slide
        id = self.canvas.create_image(
            pos[0],
            pos[1],
            anchor=tk.NW,  # WARN :: Maybe this has to be changed to SW
            image=image,
        )
        logger.info(f"SET IMAGE {id}")
        self.canvas.imgs[id] = image
        # logger.info(self.canvas.imgs)
        # Use setattr here rather than just setting a variable normally as many images
        # can be displayed and each one overrites the last with no other way to dynamically name variables.
        return id

    def update_image(self, image: ImageTk, id: int, pos: tuple[int, int] | None = None):
        # TODO :: UNUSED
        self.canvas.itemconfig(id, image=image)
        # self.canvas.__setattr__(f"image_{id}", image)

    def remove_image(self, id: int):
        logger.info(f"REMOVE IMAGE INNER {id}")
        self.canvas.delete(id)
        # Clean up after outselves
        # its only polite
        del self.canvas.imgs[id]
        # logger.info(self.canvas.__dict__)
        # self.canvas.__delattr__(f"image_{id}")

    def print_some_bullshit(self):
        print(
            "lorem ipsum dolor sit amet ducimus veniam dignissimos minim excepteur sed minus nihil magna lorem qui odio sint dolor aliquip incididunt ipsum dolore cillum dolor est labore fuga amet nihil laboris reprehenderit voluptatum in cumque qui soluta id qui assumenda imperdiet id et id pariatur officia quod incididunt aliqua omnis et sunt id voluptate nisi aliqua nulla omnis minus eu occaecat irure quidem culpa laboris et incididunt placeat dolor quod"
        )
