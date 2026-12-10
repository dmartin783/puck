import os
import tkinter as tk
from tkinter import ttk

from PIL import Image

# TODO :: relative file paths are kinda dookie


def generateSlides(root: tk.Tk):
    window = tk.Toplevel(root)

    n_slides_text = tk.Label(window, text="How many slides?")
    n_slides_text.grid(column=0, row=0)
    n_slides_entry = tk.Entry(window)
    n_slides_entry.grid(column=1, row=0)

    submit_button = tk.Button(
        window, text="Generate", command=lambda: makeSlides(window, n_slides_entry)
    )
    submit_button.grid(column=0, row=1, columnspan=2)


def makeSlides(window: tk.Toplevel, n_slides_entry: tk.Entry):
    progress_bar = ttk.Progressbar(
        window, orient=tk.HORIZONTAL, length=200, mode="determinate"
    )
    progress_bar.grid(column=0, row=3, columnspan=2)

    # TODO :: Some kind of input validation...
    n_slides = int(n_slides_entry.get())

    # 25h9 tag set provides 35 unique tags, we reserve tag 0 for corner stuff.
    assert n_slides <= 34
    print(n_slides)

    path = "./src/authoringSystem/media/tags/25h9/"
    files = os.listdir(path)
    part_paths = [file for file in files if file.startswith("tag25_09")]
    full_paths = [f"{path}{part}" for part in part_paths]

    tags = {
        int(tag_path[-8:-4]): Image.open(tag_path).resize(
            (140, 140), resample=Image.Resampling.NEAREST
        )
        for tag_path in full_paths
    }

    # Shift start and end by 1 since we reserve 0
    for id in range(1, n_slides + 1):
        print(id)
        progress_bar["value"] = 100 * id / n_slides
        a4 = Image.new(
            "RGB",
            (595, 842),
            (255, 255, 255),
        )

        a4.paste(tags[0])  # Top Right corner
        a4.paste(tags[0], (595 - 140, 842 - 140))  # Bottom Left
        a4.paste(tags[id], (0, 842 - 140))  # Top Left

        a4.save(f"./src/authoringSystem/out/slides/slide_{id}.pdf", "PDF")

    progress_bar.destroy()

    # TODO :: Better info abt where stuff is saved and so on.
    done_label = tk.Label(window, text="Done")
    done_label.grid(column=0, row=3)

    quit_to_menu_button = tk.Button(window, text="Quit to Menu", command=window.destroy)
    quit_to_menu_button.grid(column=1, row=3)
