"""Main-thread event loop and the focus overlay.

When tkinter is available a hidden root window drives the loop so the focus
effect can be floated over the screen: four corner brackets fly in from the
screen corners and frame the active area, with a dot at the exact point.
Without tkinter the app runs headless with the overlay disabled.
"""
import queue
import threading

import config
import screen


class UI:
    def __init__(self):
        self._tk = None
        self._root = None
        self._overlay = []
        self._jobs = queue.Queue()
        if config.POINTER:
            try:
                import tkinter
                self._tk = tkinter
                self._root = tkinter.Tk()
                self._root.withdraw()
            except Exception:
                self._tk = None
                self._root = None

    @property
    def pointer_enabled(self):
        return self._root is not None

    def run(self):
        """Block the main thread until Ctrl+C."""
        if self._root is not None:
            self._pump()
            try:
                self._root.mainloop()
            except KeyboardInterrupt:
                pass
        else:
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass

    def _pump(self):
        while True:
            try:
                self._jobs.get_nowait()()
            except queue.Empty:
                break
            except Exception:
                pass
        self._root.after(60, self._pump)

    def point(self, x, y, image_size):
        """Show the focus effect at image-pixel (x, y), mapped onto the screen."""
        if self._root is None:
            return
        sx, sy = screen.to_screen(x, y, image_size)
        self._jobs.put(lambda: self._show_focus(sx, sy))

    def _clear_overlay(self):
        for w in self._overlay:
            try:
                w.destroy()
            except Exception:
                pass
        self._overlay = []

    def _make_window(self, w, h, x, y):
        tk = self._tk
        top = tk.Toplevel(self._root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.geometry(f"{w}x{h}+{x}+{y}")
        canvas = tk.Canvas(top, width=w, height=h, bg="#101018",
                           highlightthickness=0)
        try:
            top.attributes("-transparent", True)
            top.config(bg="systemTransparent")
            canvas.config(bg="systemTransparent")
        except Exception:
            pass
        canvas.pack()
        return top, canvas

    def _show_focus(self, x, y):
        self._clear_overlay()
        sw = self._root.winfo_screenwidth()
        sh = self._root.winfo_screenheight()
        x = max(0, min(x, sw - 1))
        y = max(0, min(y, sh - 1))

        box_w, box_h = 150, 100          # framed area around the point
        size, arm, th = 28, 18, 5        # bracket window and L-arm geometry
        color, rim = "#3B82F6", "#DBEAFE"
        tx = max(0, min(x - box_w // 2, sw - box_w))
        ty = max(0, min(y - box_h // 2, sh - box_h))

        corners = [
            ("nw", (0, 0), (tx, ty)),
            ("ne", (sw - size, 0), (tx + box_w - size, ty)),
            ("sw", (0, sh - size), (tx, ty + box_h - size)),
            ("se", (sw - size, sh - size), (tx + box_w - size, ty + box_h - size)),
        ]
        flying = []
        for corner, (sx0, sy0), (fx, fy) in corners:
            top, canvas = self._make_window(size, size, sx0, sy0)
            if corner == "nw":
                rects = [(0, 0, arm, th), (0, 0, th, arm)]
            elif corner == "ne":
                rects = [(size - arm, 0, size, th), (size - th, 0, size, arm)]
            elif corner == "sw":
                rects = [(0, size - th, arm, size), (0, size - arm, th, size)]
            else:
                rects = [(size - arm, size - th, size, size),
                         (size - th, size - arm, size, size)]
            for r in rects:
                canvas.create_rectangle(*r, fill=color, outline=color)
            flying.append((top, sx0, sy0, fx, fy))

        dot, dot_canvas = self._make_window(20, 20, x - 10, y - 10)
        dot_canvas.create_oval(3, 3, 17, 17, fill=color, outline=rim, width=2)

        self._overlay = [w for w, *_ in flying] + [dot]

        frames = 10
        state = {"i": 0}

        def step():
            for w in self._overlay:
                if not w.winfo_exists():
                    return
            state["i"] += 1
            t = min(1.0, state["i"] / frames)
            ease = 1 - (1 - t) ** 3
            for top, sx0, sy0, fx, fy in flying:
                cx = int(sx0 + (fx - sx0) * ease)
                cy = int(sy0 + (fy - sy0) * ease)
                top.geometry(f"+{cx}+{cy}")
            if state["i"] < frames:
                self._root.after(28, step)
            else:
                self._root.after(1400, self._clear_overlay)

        step()
