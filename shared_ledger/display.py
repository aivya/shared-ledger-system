"""Process-local Windows DPI setup, performed before creating any Tk window."""

import ctypes
import sys


def enable_dpi_awareness():
    if sys.platform != "win32":
        return "not-windows"
    try:
        # System awareness is stable with Tk 8.6; Windows renders at native pixels.
        user32 = ctypes.windll.user32
        setter = user32.SetProcessDpiAwarenessContext
        setter.argtypes = [ctypes.c_void_p]
        setter.restype = ctypes.c_bool
        if setter(ctypes.c_void_p(-2)):
            return "system-aware"
        # An embedding host may have already selected a DPI awareness mode.
        return "host-configured"
    except (AttributeError, OSError):
        try:
            return (
                "system-aware" if ctypes.windll.user32.SetProcessDPIAware() else "host-configured"
            )
        except (AttributeError, OSError):
            return "unavailable"


def configure_scaling(root):
    """Use a compact presentation density while keeping native-pixel rendering."""
    if sys.platform == "win32":
        dpi = (
            ctypes.windll.user32.GetDpiForSystem()
            if hasattr(ctypes.windll.user32, "GetDpiForSystem")
            else root.winfo_fpixels("1i")
        )
    else:
        dpi = root.winfo_fpixels("1i")
    root.ui_native_scale = max(1.0, float(dpi) / 96.0)
    # Density is independent of DPI awareness: small text is rendered sharply,
    # rather than asking Windows to shrink a previously rendered bitmap.
    fit = min((root.winfo_screenwidth() - 100) / 760, (root.winfo_screenheight() - 140) / 1340)
    root.ui_scale = max(0.65, fit)
    root.tk.call("tk", "scaling", root.ui_scale * 96.0 / 72.0)
    return root.ui_scale


def pixels(widget, value):
    return round(value * getattr(widget.winfo_toplevel(), "ui_scale", 1.0))
