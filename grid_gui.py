"""Part C desktop reference for the AIT102 v2 grid project.

AI-assisted study example. Run beside main_v2.py with python grid_gui.py.
Use --check to run one prediction without opening a window or saving data.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import Image, ImageGrab, ImageOps, ImageTk

from digit_app.preprocessing import load_image
from grid_app import history, predictor, preview, splitting, ui
from grid_app.config import MIN_CELLS, MAX_CELLS, REPORT_DIR

BASE = Path(__file__).resolve().parent
SAMPLE = BASE / "samples" / "grid_generated" / "margin_Ab07+Q_6格.png"
PREVIEW = REPORT_DIR / "last_recognition.png"
INK, TEAL, ALERT = "#142f37", "#006956", "#ad3026"


def cell_count(text):
    """复用菜单的格数检查，额外处理不能转换成整数的特殊数字。"""
    try:
        count = ui.parse_cell_count(text)
    except ValueError:
        count = None
    if count is None:
        raise ValueError(f"Enter a whole number from {MIN_CELLS} to {MAX_CELLS}.")
    return count


def prepare(image, count):
    # 只处理窗口中显示的图片。剪贴板和截图也使用同一套切格逻辑。
    with TemporaryDirectory() as folder:
        path = Path(folder) / "row.png"
        image.save(path, "PNG")
        return splitting.prepare_grid_file(path, count)


class GridReader:
    def __init__(self):
        self.model = None

    def read(self, image, count):
        row = prepare(image, count)
        if self.model is None:
            self.model = predictor.load_grid_model()
        model, labels = self.model
        results = predictor.predict_cells(model, labels, row["inputs"])
        if len(results) != count:
            raise ValueError("Prediction count does not match the number of cells.")
        return row, results


def review_message(row, results):
    lines = []
    if row.get("auto_cropped"):
        lines.append("The photo was cropped to the grid border.")
    positions = ui.suspicious_positions(results)
    if len(positions) > 3:
        lines.append("Review cells " + ", ".join(map(str, positions)) + " against the original.")
    else:
        for item in results:
            if item["suspicious"]:
                choices = " / ".join(f"{c} {v:.2f}" for c, v in item["candidates"])
                lines.append(f"Review cell {item['position']} — {choices}")
    return "\n".join(lines)


def rgb_image(image):
    # 透明区域铺白底，避免透明截图变成黑色背景。
    rgba = ImageOps.exif_transpose(image).convert("RGBA")
    white = Image.new("RGB", rgba.size, "white")
    white.paste(rgba, mask=rgba.getchannel("A"))
    return white


def show_image(label, image, bounds):
    copy = image.copy()
    copy.thumbnail(bounds, Image.Resampling.LANCZOS)
    photo = ImageTk.PhotoImage(copy)
    label.configure(image=photo, text="")
    label.image = photo


class GridApp:
    def __init__(self, root):
        self.root = root
        self.reader = GridReader()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.image = None
        self.name = ""
        root.title("Handwritten character recognition")
        root.geometry(f"990x{min(770, max(660, root.winfo_screenheight()-85))}")
        root.minsize(860, 660)
        root.configure(bg="#f4f7f6")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        root.rowconfigure(7, weight=2)
        root.option_add("*Font", "TkDefaultFont")
        bar = ttk.Frame(root, padding=(14, 10))
        bar.grid(row=0, column=0, sticky="ew")
        bar.columnconfigure(4, weight=1)
        self.controls = []

        def button(title, command, col):
            widget = ttk.Button(bar, text=title, command=command)
            widget.grid(row=0, column=col, padx=(0, 7))
            self.controls.append(widget)

        button("Open image…", self.open_file, 0)
        button("Capture", self.capture, 1)
        button("Paste", self.paste, 2)
        if SAMPLE.exists():
            button("Try example", self.example, 3)
        ttk.Label(bar, text="Cells").grid(row=0, column=5, padx=6)
        self.count = ttk.Spinbox(bar, from_=MIN_CELLS, to=MAX_CELLS, width=4)
        self.count.set("6")
        self.count.grid(row=0, column=6, padx=(0, 12))
        self.controls.append(self.count)
        button("Recognize and save", self.recognize, 7)

        def label(row, message="", color=INK, **kw):
            widget = tk.Label(root, text=message, bg="#f4f7f6", fg=color,
                              anchor="w", justify="left", **kw)
            widget.grid(row=row, column=0, sticky="ew", padx=16, pady=3)
            return widget

        self.original = label(1, "Open a PNG or JPEG, paste an image, or capture a row.")
        self.original.configure(bg="white", anchor="center", pady=5)
        self.original.grid(sticky="nsew")
        self.source = label(2, "No image selected", TEAL)
        self.result = label(3, "Recognized text", font=("Helvetica", 17, "bold"))
        self.strip = label(4)
        self.review = label(5, color=ALERT, wraplength=820)
        label(6, "Recent grid results    ·    Last 10, newest first", font=("Helvetica", 11, "bold"))
        frame = ttk.Frame(root)
        frame.grid(row=7, column=0, padx=16, sticky="nsew")
        cols = ("Time", "Image", "Cells", "Text", "Cell scores")
        self.table = ttk.Treeview(frame, columns=cols, show="headings", height=5)
        for col, width in zip(cols, (164, 190, 62, 112, 310)):
            self.table.heading(col, text=col)
            self.table.column(col, width=width, minwidth=45)
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.status = label(8, "Ready", TEAL, wraplength=820)
        self.refresh_history()
        paste_keys = ["<Control-v>"]
        if root.tk.call("tk", "windowingsystem") == "aqua":
            paste_keys.append("<Command-v>")
        for key in paste_keys:
            root.bind(key, self.paste)
            self.count.bind(key, self.paste)
        root.bind("<Return>", lambda event: self.recognize())

    def close(self):
        if self.busy:
            self.status.config(text="Finishing recognition. Please close again when it is done.")
            return
        self.worker.shutdown(wait=False)
        self.root.destroy()

    def message(self, text, error=False):
        self.status.config(text=text, fg=ALERT if error else TEAL)

    def clear_result(self):
        self.result.config(text="Recognized text")
        self.strip.config(image="", text="")
        self.strip.image = None
        self.review.config(text="")

    def set_image(self, image, name):
        if self.busy:
            return
        show_image(self.original, image, (820, 151))
        self.image, self.name = image, name
        shown = name if len(name) <= 56 else name[:28] + "…" + name[-24:]
        self.source.config(text=f"{shown}    ·    {image.width} × {image.height} px")
        self.clear_result()
        self.message("Check the cell count, then click Recognize and save.")

    def open_file(self):
        path = filedialog.askopenfilename(parent=self.root, title="Choose a row",
                                         filetypes=[("PNG or JPEG", "*.png *.jpg *.jpeg *.PNG *.JPG *.JPEG")])
        if path:
            self.load_file(path)

    def load_file(self, path):
        if self.busy:
            return
        try:
            self.set_image(load_image(path), Path(path).name)
        except (OSError, ValueError, splitting.ImageLoadError, Image.DecompressionBombError):
            self.image = None
            self.clear_result()
            self.original.config(text="Choose a different image.", image="")
            self.source.config(text="No image selected")
            self.message("Cannot open that file. Choose a valid PNG or JPEG.", True)

    def example(self):
        self.count.set("6")
        self.load_file(SAMPLE)

    def on_drop(self, event):
        if self.busy:
            return "refuse_drop"
        paths = self.root.tk.splitlist(event.data)
        if len(paths) != 1:
            self.message("Drop one image at a time.", True)
            return "refuse_drop"
        self.load_file(paths[0])
        return "copy"

    def paste(self, event=None):
        if self.busy:
            return "break"
        try:
            item = ImageGrab.grabclipboard()
            if isinstance(item, Image.Image):
                self.set_image(rgb_image(item), "clipboard.png")
            elif isinstance(item, list) and len(item) == 1:
                self.load_file(item[0])
            else:
                self.message("Copy one image or screenshot first.", True)
        except (OSError, ValueError, NotImplementedError, RuntimeError) as exc:
            self.message(f"Cannot paste this image. {exc}", True)
        return "break"

    def capture(self):
        if not self.busy:
            self.root.withdraw()
            self.root.after(300, self.select_region)

    def select_region(self):
        # 在静止的屏幕快照上框选。把窗口坐标换算为原图像素，兼容高分屏。
        overlay = None
        try:
            screen = ImageGrab.grab()
            w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            overlay = tk.Toplevel(self.root)
            overlay.overrideredirect(True)
            overlay.geometry(f"{w}x{h}+0+0")
            overlay.attributes("-topmost", True)
            canvas = tk.Canvas(overlay, cursor="crosshair", highlightthickness=0)
            canvas.pack(fill="both", expand=True)
            canvas.photo = ImageTk.PhotoImage(screen.resize((w, h)))
            canvas.create_image(0, 0, anchor="nw", image=canvas.photo)
            canvas.create_text(w//2, 28, text="Drag around the row. Esc cancels.",
                               fill=TEAL, font=("Helvetica", 14, "bold"))
            box = canvas.create_rectangle(0, 0, 0, 0, outline="#00a88a", width=3)
            start = []

            def cancel(event=None):
                overlay.destroy()
                self.root.deiconify()

            def drag(event):
                if start:
                    canvas.coords(box, *start, event.x, event.y)

            def finish(event):
                if not start:
                    return
                ax, ay = start
                x1, x2 = sorted((ax, min(w, max(0, event.x))))
                y1, y2 = sorted((ay, min(h, max(0, event.y))))
                cancel()
                if x2 - x1 < 8 or y2 - y1 < 8:
                    self.message("Selection too small. Try Capture again.", True)
                    return
                area = (round(x1*screen.width/w), round(y1*screen.height/h),
                        round(x2*screen.width/w), round(y2*screen.height/h))
                self.set_image(screen.crop(area).convert("RGB"), "capture.png")

            def begin(event):
                start[:] = [event.x, event.y]
                drag(event)

            canvas.bind("<ButtonPress-1>", begin)
            canvas.bind("<B1-Motion>", drag)
            canvas.bind("<ButtonRelease-1>", finish)
            overlay.bind("<Escape>", cancel)
            overlay.bind("<Button-3>", cancel)
            overlay.protocol("WM_DELETE_WINDOW", cancel)
            overlay.focus_force()
        except Exception as exc:
            if overlay is not None:
                overlay.destroy()
            self.root.deiconify()
            self.message(f"Cannot capture the screen. Check screen permissions. {exc}", True)

    def recognize(self):
        if self.busy:
            return
        if self.image is None:
            self.message("Choose an image first.", True)
            return
        try:
            count = cell_count(self.count.get())
        except ValueError as exc:
            self.message(str(exc), True)
            return
        self.clear_result()
        self.busy = True
        for widget in self.controls:
            widget.state(["disabled"])
        self.message("Reading the grid. The first run may take a moment…")
        # 工作线程只做计算。所有控件更新都在 Tk 主线程中进行。
        future = self.worker.submit(self.reader.read, self.image, count)
        self.wait_for_result(future)

    def wait_for_result(self, future):
        if not future.done():
            self.root.after(60, self.wait_for_result, future)
            return
        try:
            row, results = future.result()
            self.display_and_save(row, results)
        except splitting.BlankCellError as exc:
            positions = ", ".join(map(str, exc.positions))
            self.message(f"Fill in the blank cell(s) and try again: {positions}", True)
        except splitting.GridShapeError:
            self.message("Check the cell count and crop to the grid border.", True)
        except predictor.ModelFileError as exc:
            self.message(f"Check the model and labels in models/. {exc}", True)
        except Exception as exc:
            self.message(f"Recognition failed. {exc}", True)
        finally:
            self.busy = False
            for widget in self.controls:
                widget.state(["!disabled"])

    def display_and_save(self, row, results):
        # 先显示文字，历史和预览分别保存，任一失败都不影响另一项。
        text = predictor.join_text(results)
        self.result.config(text=f"Recognized text: {text}   ({len(results)} cells)")
        self.review.config(text=review_message(row, results))
        warnings = []
        try:
            sheet = preview.make_strip(row["cells"], results)
            show_image(self.strip, sheet, (820, 138))
            PREVIEW.parent.mkdir(parents=True, exist_ok=True)
            sheet.save(PREVIEW)
        except Exception as exc:
            warnings.append(f"Preview unavailable: {exc}")
        try:
            history.append_record(history.make_record(self.name, results))
        except Exception as exc:
            warnings.append(f"History not saved: {exc}")
        self.message("  ".join(warnings) or "Saved to grid_history.csv.", bool(warnings))
        self.refresh_history()

    def refresh_history(self):
        try:
            records = history.read_history(10)
            self.table.delete(*self.table.get_children())
            for record in records:
                scores = "  ".join(f"{v:.2f}" for v in record["cell_scores"])
                self.table.insert("", "end", values=(
                    record["timestamp"][:19].replace("T", " "), record["image_name"],
                    record["cell_count"], record["predicted_text"], scores))
        except Exception as exc:
            self.message(f"Cannot read history. {exc}", True)


def main():
    parser = argparse.ArgumentParser(description="Read one handwritten grid.")
    parser.add_argument("--check", action="store_true", help="Test the included six-cell sample")
    args = parser.parse_args()
    if args.check:
        row, results = GridReader().read(load_image(SAMPLE), 6)
        print("Recognized text:", predictor.join_text(results))
        print(review_message(row, results))
        return
    root = tk.Tk()
    app = GridApp(root)
    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        TkinterDnD.require(root)
        app.original.drop_target_register(DND_FILES)
        app.original.dnd_bind("<<Drop>>", app.on_drop)
        app.original.config(text="Drop an image here, open a file, capture or paste.")
    except (ImportError, AttributeError, RuntimeError, tk.TclError):
        app.original.config(text="Use Open image, Capture or Paste. Drop support is unavailable.")
    root.mainloop()


if __name__ == "__main__":
    main()
