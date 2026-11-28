import logging
import tkinter as tk
from dataclasses import dataclass
from tkinter import Canvas

from PIL import ImageTk

from puck.programs.ppitw.slide import Slide

logger = logging.getLogger(__name__)


@dataclass
class PresView:
    canvas: Canvas

    def set_slide(self, slide: Slide) -> int:
        logger.info("called set_slide")
        assert slide.slide_content is not None
        logger.info(f"{slide.slide_content_tk = }")
        img_id = self.canvas.create_image(
            500,
            500,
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

    def set_image(self, image: ImageTk) -> int:
        # should place the image in an "intelligent place", perhaps downscaling the slide
        id = self.canvas.create_image(
            0,
            0,
            anchor=tk.NW,
            image=image,
        )
        # when i set an image, i should downsize the slide, meaning i need the slide id.
        # maybe have to do this a level up.
        # have to do this a level up.
        self.canvas.image = image
        return id

    def update_iamge(self, image: ImageTk, id: int):
        self.canvas.itemconfig(id, image=image)
        self.canvas.image = image

    def remove_image(self, id: int):
        self.canvas.delete(id)
