"""macOS permission (TCC) checks and requests, no third-party deps.

Used by the menu-bar app's first-run wizard: each helper reports the live grant
state so the wizard can poll while the user flips toggles in System Settings.
Input Monitoring and Screen Recording grants only take effect after the app
restarts — macOS usually force-quits the app on toggle, which is why the wizard
is state-derived and simply resumes at the next missing permission on relaunch.
"""
import ctypes
import subprocess

_iokit = ctypes.cdll.LoadLibrary(
    "/System/Library/Frameworks/IOKit.framework/IOKit")
_iokit.IOHIDCheckAccess.restype = ctypes.c_int
_iokit.IOHIDCheckAccess.argtypes = [ctypes.c_int]
_iokit.IOHIDRequestAccess.restype = ctypes.c_bool
_iokit.IOHIDRequestAccess.argtypes = [ctypes.c_int]
_KIOHID_LISTEN = 1          # kIOHIDRequestTypeListenEvent
_KIOHID_GRANTED = 0         # kIOHIDAccessTypeGranted

_appsvc = ctypes.cdll.LoadLibrary(
    "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
_appsvc.AXIsProcessTrusted.restype = ctypes.c_bool

_PANES = {
    "microphone": "Privacy_Microphone",
    "input_monitoring": "Privacy_ListenEvent",
    "accessibility": "Privacy_Accessibility",
    "screen_recording": "Privacy_ScreenCapture",
}


def input_monitoring_ok():
    return _iokit.IOHIDCheckAccess(_KIOHID_LISTEN) == _KIOHID_GRANTED


def input_monitoring_request():
    """Triggers the system prompt (and registers Sonitura in the pane)."""
    _iokit.IOHIDRequestAccess(_KIOHID_LISTEN)


def accessibility_ok():
    return bool(_appsvc.AXIsProcessTrusted())


def screen_ok():
    from Quartz import CGPreflightScreenCaptureAccess
    return bool(CGPreflightScreenCaptureAccess())


def screen_request():
    from Quartz import CGRequestScreenCaptureAccess
    CGRequestScreenCaptureAccess()


def microphone_poke():
    """Force the native mic consent dialog by briefly opening an input stream.
    (No pollable status without AVFoundation; the dialog itself is the UX.)"""
    try:
        import sounddevice as sd
        with sd.InputStream(channels=1, samplerate=16000):
            pass
        return True
    except Exception:
        return False


def open_settings(name):
    subprocess.Popen(["open",
                      "x-apple.systempreferences:com.apple.preference.security?"
                      + _PANES[name]])
