import logging
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import Canvas

from PIL import ImageTk

from puck.programs.ppitw.slide import Slide

logger = logging.getLogger(__name__)

# TODO :: when we add a slide or an image or anything really, we might have to go and
#   update the sizes of all other camvases
#   There is however, a chance that thiis isnt the case and we can just detect if theres more than one element
#   before we add them and scale accordingly
#   Let's try that.


@dataclass
class PresView:
    window: tk.Toplevel
    canvases: list[Canvas | None] = field(
        default_factory=lambda: [None, None, None, None]
    )

    def _create_canvas(self, width: int, height: int) -> int:
        # INFO :: idx 0 is top left,
        #             1 is top right,
        #             2 is bottom left,
        #             3 is bottom right
        first_empty = -1
        for i, slot in enumerate(self.canvases):
            if slot == None:
                first_empty = i
                break

        if first_empty == -1:
            raise RuntimeError("Handle meeee!!!")

        assert self.canvases[first_empty] == None

        self.canvases[first_empty] = Canvas(
            self.window, height=height, width=width, background="black"
        )

        # TODO :: theres some "fun" here with dynamically adjusting column/row span
        #   to nicely fit in different shapes.

        assert self.canvases[first_empty] is not None
        self.canvases[first_empty].grid(row=first_empty // 2, column=first_empty % 2)  # type: ignore
        return first_empty

    def _update_canvas(self, idx: int, width: int, height: int):
        assert self.canvases[idx] is not None
        self.canvases[idx].config(width=width, height=height)  # type: ignore

    def set_slide(self, slide: Slide) -> tuple[int, int]:
        assert slide.slide_content_tk is not None
        idx = self._create_canvas(
            slide.slide_content_tk.width(),
            slide.slide_content_tk.height(),
        )
        assert self.canvases[idx] is not None
        logger.info("called set_slide")
        logger.info(f"{slide.slide_content_tk = }")
        img_id = self.canvases[idx].create_image(  # type: ignore
            0,
            0,
            anchor=tk.NW,
            image=slide.slide_content_tk,
        )
        self.canvases[idx].slide = slide.slide_content_tk  # type: ignore

        logger.info(f"{idx = }")

        return img_id, idx

    def update_slide(self, slide: Slide, id: int, idx: int):
        assert self.canvases[idx] is not None
        logger.info(f"{self.canvases = }")
        self.canvases[idx].itemconfig(id, image=slide.slide_content_tk)  # type: ignore
        self.canvases[idx].slide = slide.slide_content_tk  # type: ignore

    def remove_slide(self, id: int, idx: int):
        assert self.canvases[idx] is not None
        self.canvases[idx].delete(id)  # type: ignore
        self.canvases[idx] = None

    def set_image(self, image: ImageTk) -> tuple[int, int]:
        # should place the image in an "intelligent place", perhaps downscaling the slide

        logger.info(f"{image.width() = }, {image.height() = }")
        idx = self._create_canvas(image.width(), image.height())

        assert self.canvases[idx] is not None
        id = self.canvases[idx].create_image(  # type: ignore
            0,
            0,
            anchor=tk.NW,
            image=image,
        )
        # when i set an image, i should downsize the slide, meaning i need the slide id.
        # maybe have to do this a level up.
        # have to do this a level up.
        self.canvases[idx].image = image
        return id, idx

    def update_iamge(self, image: ImageTk, id: int, idx: int):
        self.canvases[idx].itemconfig(id, image=image)  # type: ignore
        self.canvases[idx].image = image

    def remove_image(self, id: int, idx: int):
        self.canvases[idx].grid_forget()
        self.canvases[idx].delete(id)  # type: ignore
        self.canvases[idx] = None
