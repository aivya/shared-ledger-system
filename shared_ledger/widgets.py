"""Reusable native Tk widgets matching the supplied pale blue UI design."""

import tkinter as tk
from tkinter import ttk

from .display import pixels

BG = "#ffffff"
PALE = "#e9f2ff"
SOFT = "#f2f6fd"
BLUE = "#427fd5"
INK = "#1b2029"
MUTED = "#8294ad"
LINE = "#e5ecf5"
ORANGE = "#bc8636"
RED = "#c66666"
FONT = "Microsoft YaHei UI"


def configure_theme(root):
    root.configure(bg=BG)
    root.option_add("*Font", (FONT, 11))
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        "TCombobox",
        padding=pixels(root, 8),
        fieldbackground=BG,
        background=BG,
        bordercolor=LINE,
        lightcolor=LINE,
        darkcolor=LINE,
        arrowcolor=BLUE,
        relief="flat",
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", BG)],
        selectbackground=[("readonly", BG)],
        selectforeground=[("readonly", INK)],
        bordercolor=[("focus", BLUE)],
    )
    style.configure(
        "TEntry",
        padding=pixels(root, 8),
        fieldbackground=BG,
        bordercolor=LINE,
        lightcolor=LINE,
        darkcolor=LINE,
    )
    style.map("TEntry", bordercolor=[("focus", BLUE)])
    style.configure("Field.TEntry", borderwidth=0, relief="flat", padding=pixels(root, 8))
    style.configure(
        "Vertical.TScrollbar",
        background="#dae4f1",
        troughcolor=BG,
        borderwidth=0,
        arrowsize=pixels(root, 10),
    )
    style.configure("TCheckbutton", background=BG, foreground=INK)
    style.configure("TRadiobutton", background=BG, foreground=INK)
    style.configure(
        "TProgressbar",
        troughcolor="#dfebfa",
        background="#9cc2f5",
        borderwidth=0,
        lightcolor="#9cc2f5",
        darkcolor="#9cc2f5",
    )


def label(parent, value, size=12, color=INK, bold=False, bg=None, **kwargs):
    return tk.Label(
        parent,
        text=value,
        font=(FONT, size, "bold" if bold else "normal"),
        fg=color,
        bg=bg or parent.cget("bg"),
        anchor="w",
        borderwidth=0,
        highlightthickness=0,
        **kwargs,
    )


def heading(parent, value, size=20):
    item = label(parent, value, size, bold=True)
    item.pack(anchor="w", fill="x", pady=(24, 16))
    return item


def button(parent, value, callback, primary=True, **kwargs):
    if primary:
        return RoundedButton(parent, value, callback, **kwargs)
    item = tk.Button(
        parent,
        text=value,
        command=callback,
        relief="flat",
        bd=0,
        bg=PALE if primary else parent.cget("bg"),
        fg=BLUE,
        activebackground="#dceaff",
        activeforeground=BLUE,
        cursor="hand2",
        padx=pixels(parent, 12),
        pady=pixels(parent, 9),
        font=(FONT, 12, "bold" if primary else "normal"),
        **kwargs,
    )
    return item


def line(parent):
    tk.Frame(parent, bg=LINE, height=1).pack(fill="x", pady=8)


def empty(parent, value="暂无记录"):
    item = label(parent, value, 12, MUTED)
    item.pack(pady=26, anchor="center")
    return item


def avatar(parent, value, bg=PALE):
    size = pixels(parent, 56)
    canvas = tk.Canvas(parent, width=size, height=size, bg=parent.cget("bg"), highlightthickness=0)
    radius = pixels(parent, 17)
    rounded(canvas, 1, 1, size - 1, size - 1, radius, bg, bg)
    canvas.create_text(size / 2, size / 2, text=value[:1], fill="#618bc7", font=(FONT, 22, "bold"))
    return canvas


def rounded(canvas, x1, y1, x2, y2, radius, fill, outline):
    points = [
        x1 + radius,
        y1,
        x2 - radius,
        y1,
        x2,
        y1,
        x2,
        y1 + radius,
        x2,
        y2 - radius,
        x2,
        y2,
        x2 - radius,
        y2,
        x1 + radius,
        y2,
        x1,
        y2,
        x1,
        y2 - radius,
        x1,
        y1 + radius,
        x1,
        y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=32, fill=fill, outline=outline)


class RoundedButton(tk.Canvas):
    """Rounded surface with a native button for keyboard focus and activation."""

    def __init__(self, parent, value, callback, **kwargs):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0)
        self.inner = tk.Button(
            self,
            text=value,
            command=callback,
            bg=PALE,
            fg=BLUE,
            activebackground="#dceaff",
            activeforeground=BLUE,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FONT, 12, "bold"),
            padx=0,
            pady=pixels(parent, 8),
            **kwargs,
        )
        self.window = self.create_window(0, 0, window=self.inner, anchor="center")
        self.configure(
            width=self.inner.winfo_reqwidth() + pixels(parent, 36),
            height=self.inner.winfo_reqheight() + pixels(parent, 12),
        )
        self.bind("<Configure>", self.draw)
        self.bind("<Button-1>", lambda _event: self.inner.invoke())

    def draw(self, _event=None):
        width, height = self.winfo_width(), self.winfo_height()
        self.delete("surface")
        shape = rounded(
            self, 1, 1, width - 1, height - 1, min(pixels(self, 18), height / 2), PALE, PALE
        )
        self.addtag_withtag("surface", shape)
        self.tag_lower(shape)
        self.coords(self.window, width / 2, height / 2)
        self.itemconfigure(self.window, width=max(1, width - pixels(self, 32)))

    def invoke(self):
        return self.inner.invoke()


class AddButton(RoundedButton):
    def __init__(self, parent, callback):
        super().__init__(parent, "＋", callback)
        self.inner.configure(font=(FONT, 26), pady=0)
        size = pixels(parent, 58)
        self.configure(width=size, height=size)

    def draw(self, _event=None):
        width, height = self.winfo_width(), self.winfo_height()
        self.delete("surface")
        self.create_oval(
            2,
            2,
            width - 2,
            height - 2,
            fill=PALE,
            outline="#84ade8",
            width=pixels(self, 2),
            tags="surface",
        )
        self.tag_lower("surface")
        self.coords(self.window, width / 2, height / 2)
        self.itemconfigure(
            self.window,
            width=max(1, width - pixels(self, 24)),
            height=max(1, height - pixels(self, 24)),
        )


class Card(tk.Canvas):
    """Rounded surface containing ordinary keyboard-accessible native controls."""

    def __init__(self, parent, color=PALE, outline=None, padding=24):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, height=100)
        self.color = color
        self.border = outline or color
        padding = pixels(parent, padding)
        self.padding = padding
        self.body = tk.Frame(self, bg=color)
        self.window = self.create_window(padding, padding, anchor="nw", window=self.body)
        self.body.bind("<Configure>", self.resize)
        self.bind("<Configure>", self.resize)

    def resize(self, _event=None):
        width = max(self.winfo_width(), 80)
        inside = max(20, width - self.padding * 2)
        self.itemconfigure(self.window, width=inside)
        height = self.body.winfo_reqheight() + self.padding * 2
        if int(float(self.cget("height"))) != height:
            self.configure(height=height)
        radius = min(pixels(self, 28), height / 3)
        points = [
            radius,
            1,
            width - radius,
            1,
            width - 1,
            1,
            width - 1,
            radius,
            width - 1,
            height - radius,
            width - 1,
            height - 1,
            width - radius,
            height - 1,
            radius,
            height - 1,
            1,
            height - 1,
            1,
            height - radius,
            1,
            radius,
            1,
            1,
        ]
        self.delete("surface")
        self.create_polygon(
            points, smooth=True, fill=self.color, outline=self.border, tags="surface"
        )
        self.tag_lower("surface")


class ScrollPage(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=BG, padx=pixels(self, 30), pady=pixels(self, 16))
        self.window = self.canvas.create_window(0, 0, window=self.content, anchor="nw")
        self.canvas.bind("<Configure>", self.layout)
        self.content.bind("<Configure>", self.region)
        # Binding on the toplevel catches wheel events from entries and cards too.
        self.wheel_id = self.winfo_toplevel().bind("<MouseWheel>", self.wheel, add="+")
        self.bind("<Destroy>", self.cleanup)

    def cleanup(self, event):
        if event.widget is self and self.wheel_id:
            self.winfo_toplevel().unbind("<MouseWheel>", self.wheel_id)
            self.wheel_id = None

    def layout(self, event):
        width = min(event.width, pixels(self, 780))
        self.canvas.itemconfigure(self.window, width=width)
        self.canvas.coords(self.window, max(0, (event.width - width) / 2), 0)
        self.region()

    def region(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def wheel(self, event):
        if self.winfo_exists() and self.canvas.winfo_height() < self.content.winfo_height():
            self.canvas.yview_scroll(-int(event.delta / 120), "units")


class Choice:
    """ID-backed combobox: names are labels and never parsed as identifiers."""

    def __init__(self, parent, items, selected=None, width=22, readonly=True):
        self.items = list(items)
        self.mapping = {str(caption): key for key, caption in self.items}
        self.variable = tk.StringVar()
        self.widget = ttk.Combobox(
            parent,
            textvariable=self.variable,
            width=width,
            state="readonly" if readonly else "normal",
            values=list(self.mapping),
        )
        for key, caption in self.items:
            if key == selected:
                self.variable.set(str(caption))
                break
        if not self.variable.get() and self.items:
            self.variable.set(str(self.items[0][1]))

    def get(self):
        return self.mapping.get(self.variable.get())

    def pack(self, **kwargs):
        self.widget.pack(**kwargs)

    def grid(self, **kwargs):
        self.widget.grid(**kwargs)


def pair(parent, left, right, color=MUTED):
    row = tk.Frame(parent, bg=parent.cget("bg"))
    row.pack(fill="x", pady=7)
    label(row, left, 11, color).pack(side="left")
    label(row, right, 11, color).pack(side="right")
    return row


def progress(parent, percentage):
    widget = ttk.Progressbar(parent, maximum=100, value=min(max(percentage, 0), 100))
    widget.pack(fill="x", pady=(18, 12))
    return widget
