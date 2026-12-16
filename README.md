# AIT102 Grid GUI

An AI-assisted desktop interface for exploring handwritten character recognition in the AIT102 v2 grid project. This study example was developed with ChatGPT from the project interfaces and a demonstration screenshot. It is not an independent third-party source or a standalone recognition engine.

## What the window does

- Open a PNG or JPEG, drop a file onto the image area, capture a screen region, or paste an image.
- Read a row of 2 to 8 cells and highlight predictions that need review.
- Display the recognized string, each cell's score, and up to ten recent grid records.

## Run inside an existing project

This repository contains only the interface and this guide. Bring your own compatible AIT102 v2 checkout, including the original digit_app package, grid_app modules, trained model and label file. The existing project environment needs Python with Tk, Pillow, NumPy and a compatible Keras backend. The model and labels must match the locations configured in grid_app/config.py.

1. Place `grid_gui.py` in the project root alongside `main_v2.py`.
2. Activate the project's Python environment. For drag and drop, run `python -m pip install tkinterdnd2==0.7.0`. The other input methods work without this add-on.
3. Run `python grid_gui.py`. Choose an image, enter the cell count and select **Recognize and save**.

With the project's six-cell margin example installed, `python grid_gui.py --check` runs a prediction without opening the window or writing history. This check still requires Python with Tk. Capture and clipboard access depend on operating-system permissions.

## Data and limitations

The interface processes images locally. The default history file is `records/grid_history.csv`. The latest labeled strip is saved in `reports/grid_v2/last_recognition.png`. These outputs may contain private information. Keep them out of public repositories.

The model was exercised against the v2 sample set. File-drop, clipboard and capture callbacks were tested with simulated inputs. Native desktop behavior still needs verification on the target system.
