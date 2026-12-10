import tkinter as tk
from tkinter import Tk

import generateSlides
import linkImgs

root = Tk()

button_make_slides = tk.Button(
    root,
    text="Generate Blank Slides",
    command=lambda: generateSlides.generateSlides(root),
)
button_make_slides.grid(column=0, row=0)

button_attach_img = tk.Button(
    root,
    text="Generate Image Representation",
    command=lambda: linkImgs.linkImgs(root),
)
button_attach_img.grid(column=1, row=0)

button_delete_imgs = tk.Button(
    root,
    text="Reset images",
    command=lambda: linkImgs.confirmReset(root),
)
button_delete_imgs.grid(column=0, row=1)

button_quit = tk.Button(root, text="Quit", command=root.destroy)
button_quit.grid(column=1, row=1)


root.mainloop()
