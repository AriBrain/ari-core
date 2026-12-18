# === Standard Library Imports ===
import sys
import os
import time
import traceback

# === Third-Party Library Imports ===
import qdarktheme
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QSurfaceFormat
from PyQt5.QtWidgets import QApplication

# === Internal Application Imports ===
from ari_application import get_package_dir
from ari_application.ui.main_window import BrainNav
from ari_application.ui.splash_screen import SplashScreen
from ari_application.ui.components.message_box import MessageLogger


def _install_excepthook():
    """
    Route uncaught exceptions to the in-app MessageLogger when one exists.
    Always also defer to the default hook so the traceback still reaches stderr
    and any debugger attached to the process.
    """
    default_hook = sys.excepthook

    def hook(exc_type, exc_value, exc_tb):
        default_hook(exc_type, exc_value, exc_tb)
        active = MessageLogger.get_active()
        if active is None:
            return
        try:
            active.error(
                f"Uncaught {exc_type.__name__}: {exc_value}",
                exc_info=(exc_type, exc_value, exc_tb),
            )
        except Exception:
            # If the UI itself is in a broken state, swallow — the default hook
            # has already printed to stderr.
            traceback.print_exc()

    sys.excepthook = hook


def _set_default_gl_format():
    """
    Install the OpenGL format VTK needs as the process-wide default.

    Must run before the QApplication and any window exist. pyvistaqt 0.13+
    draws the 3D viewer through a QOpenGLWidget composited into the main
    window, and that only works when every window was created with a
    compatible default format (desktop OpenGL, core profile, >= 3.2). Without
    it the docked 3D viewer renders black while a floating one may still
    draw. pyvistaqt sets this default itself, but only when the first
    QtInteractor is created, which in ARIbrain is after the splash screen,
    start window and main window already exist: too late. Older pyvistaqt
    (<= 0.12) used a native child window and ignores this setting.

    Mirrors pyvistaqt.rwi._default_format (VTK's
    QVTKRenderWindowAdapter::defaultFormat).
    """
    fmt = QSurfaceFormat()
    fmt.setRenderableType(QSurfaceFormat.OpenGL)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setVersion(3, 2)
    fmt.setSwapBehavior(QSurfaceFormat.DoubleBuffer)
    fmt.setRedBufferSize(8)
    fmt.setGreenBufferSize(8)
    fmt.setBlueBufferSize(8)
    fmt.setDepthBufferSize(8)
    fmt.setAlphaBufferSize(8)
    fmt.setStencilBufferSize(0)
    fmt.setSamples(0)  # VTK does its own multisampling in its framebuffers
    QSurfaceFormat.setDefaultFormat(fmt)


def main():
    # Enable HiDPI for better scaling on high-resolution displays
    # qdarktheme.enable_hi_dpi()

    _install_excepthook()

    _set_default_gl_format()  # before QApplication: see docstring
    app = QApplication(sys.argv)
    # Apply the Fusion theme
    # app.setStyle("Fusion")

    # Apply dark theme
    qdarktheme.setup_theme("dark")

    # Set the window icon
    icon_path = os.path.join(get_package_dir(), 'public', 'logo.jpg')
    app.setWindowIcon(QIcon(icon_path))

    # Create and display the splash screen
    splash = SplashScreen()
    splash.show()

    # Simulate a loading process
    for i in range(1, 3):
        splash.show_message(f"Loading...")  # Simulating some loading time
        time.sleep(0.10)

    # The main window opens empty, dimmed, with the welcome card on top: new
    # analysis, open project or demo data. showMaximized (not show): the
    # platform-guaranteed way to open maximized on macOS.
    main_window = BrainNav()
    main_window.showMaximized()
    main_window.welcome.show_welcome()

    splash.finish(main_window)

    sys.exit(app.exec_())

if __name__ == '__main__':
    main()