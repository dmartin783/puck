import json
import os
import shutil
import tkinter as tk

from PIL import Image

TAG_SIZE = (140, 140)

# -- Twice the size of a tag... makes sense to me.
THUMB_SIZE = tuple(s * 2 for s in TAG_SIZE)
assert len(THUMB_SIZE) == 2

LINKED_IMGS_PATH = "data/linked_images.json"


def confirmReset(root: tk.Tk):
    window = tk.Toplevel(root)

    label_confirm = tk.Label(
        window,
        text="Are you sure?\nThis action will delete all images, remove all links to images, and you will have to relink all images you wish to add.",
    )
    label_confirm.grid(column=0, row=0, columnspan=2)

    button_confirm = tk.Button(
        window, text="Confirm", command=lambda: resetImgs(window)
    )
    button_confirm.grid(column=0, row=1)

    button_go_back = tk.Button(window, text="Go Back", command=window.destroy)
    button_go_back.grid(column=1, row=1)


def resetImgs(window: tk.Toplevel):
    with open(LINKED_IMGS_PATH, "w") as f:
        json.dump([""], f)

    if os.path.exists("data/images"):
        shutil.rmtree("data/images")

    if os.path.exists("src/authoringSystem/out/imgsLinked"):
        shutil.rmtree("src/authoringSystem/out/imgsLinked")

    window.destroy()


def linkImgs(root: tk.Tk):
    window = tk.Toplevel(root)

    with open(LINKED_IMGS_PATH) as f:
        curr_imgs = json.load(f)

    image_path_label = tk.Label(window, text="Enter Path to Image")
    image_path_label.grid(column=0, row=0)

    image_path_entry = tk.Entry(window)
    image_path_entry.grid(column=1, row=0)

    submit_button = tk.Button(
        window,
        text="Register Image",
        command=lambda: registerImage(window, image_path_entry, curr_imgs),
    )
    submit_button.grid(column=0, row=1)

    button_go_back = tk.Button(window, text="Go Back", command=window.destroy)
    button_go_back.grid(column=1, row=1)


def registerImage(window: tk.Toplevel, path_entry: tk.Entry, curr_imgs: list[str]):
    img_id = len(curr_imgs)
    path = path_entry.get()

    if not os.path.isfile(path):
        raise ValueError(f"No file at {path}")
        # TODO :: Handle this properly

    try:
        img = Image.open(path)
    except:
        raise ValueError(f"No image at {path}")
        # TODO :: Handle this properly

    thumb = img.copy()
    thumb.thumbnail(THUMB_SIZE)

    # TODO :: Only load path of tag we care about, else too many tags and takes too long
    tags_path = "./src/authoringSystem/media/tags/36h11/"
    files = os.listdir(tags_path)
    tags = [file for file in files if file.startswith("tag36_11")]
    tags_paths = [f"{tags_path}{tag}" for tag in tags]
    TAGS = {
        int(tag_path[-8:-4]): Image.open(tag_path).resize(
            TAG_SIZE, resample=Image.Resampling.NEAREST
        )
        for tag_path in tags_paths
        if int(tag_path[-8:-4]) == img_id
    }

    if not os.path.exists("data/images"):
        os.mkdir("data/images")
    if not os.path.exists("src/authoringSystem/out/imgsLinked"):
        os.mkdir("src/authoringSystem/out/imgsLinked")

    # a4 at 72 dpi (from https://stackoverflow.com/questions/27271138/python-pil-pillow-pad-image-to-desired-size-eg-a4)
    a4 = Image.new(
        "RGB",
        (595, 842),
        (255, 255, 255),
    )

    # 595px = 210mm
    # 595px/210mm ~= 2.8px/mm
    # 2.8px/mm * 50mm = 140px in 50mm

    a4.paste(TAGS[img_id], (0, 842 - TAG_SIZE[1]))  # TOP LEFT
    a4.paste(
        thumb, (TAG_SIZE[0], 842 - THUMB_SIZE[1])
    )  # paste thumbnail a tags width from the top left
    if (exif := img.info.get("exif")) is None:
        exif = b""
    img.save(f"./data/images/{img_id}.jpg", exif=exif)
    curr_imgs.append(f"data/images/{img_id}.jpg")
    with open(LINKED_IMGS_PATH, "w") as f:
        json.dump(curr_imgs, f)
    a4.save(f"./src/authoringSystem/out/imgsLinked/{img_id}.pdf", "PDF")

    sucess_label = tk.Label(window, text="Successfully registered new image")
    sucess_label.grid(column=0, row=2, columnspan=2)
