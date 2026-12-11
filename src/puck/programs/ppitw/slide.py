from dataclasses import dataclass

import cv2 as cv
from cv2.typing import MatLike
from PIL import Image, ImageTk

from puck.geometry import Point, Polygon


class Slide:
    """
    Will hold all information relating to slides, including but by no
        means limited to their position, linked multimedia, and anything
        else I feel like adding
    """

    def __init__(
        self,
        id: int,
        area_camera: Polygon,
        slide_content: MatLike | None = None,
        is_small: bool = False,
    ):
        # tags: Sequence[MatLike]  # Both tags that make up the slide corners
        # ids: MatLike  # Corrosponding ids
        self.id: int = id  # slide id is id of tag in top left corner

        self.area_camera: Polygon = area_camera  # slide area in camera space
        self._slide_content: MatLike | None = slide_content  # slide content image
        self.slide_content_tk: ImageTk | None = (
            slide_content
            if slide_content is None
            else ImageTk.PhotoImage(
                Image.fromarray(cv.cvtColor(slide_content, cv.COLOR_BGR2RGB))
            )
        )
        self.is_small = is_small

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(id: {self.id}, area_camera: {self.area_camera}, has_content: {self._slide_content is not None})"

    @property
    def slide_content(self) -> MatLike | None:
        return self._slide_content

    # TODO :: I think this method is slower than i would like, maybe try testing for a minimum distance change before updating. WIll only matter when live updating slides maybe.
    @slide_content.setter
    def slide_content(self, img: MatLike):
        self._slide_content = img
        self.slide_content_tk = ImageTk.PhotoImage(
            Image.fromarray(cv.cvtColor(img, cv.COLOR_BGR2RGB))
        )

    @property
    def top_left(self):
        return self.area_camera[0]

    @top_left.setter
    def top_left(self, point: Point):
        raise AttributeError("You cannot directly set top_left")

    def overlay(self, image: MatLike) -> Slide:
        print(f"{self.slide_content.shape = }\n{image.shape = }\n\n")
        assert self.slide_content is not None
        overlay = cv.addWeighted(self.slide_content, 0.5, image, 0.5, 0)
        return Slide(self.id, self.area_camera, overlay)
