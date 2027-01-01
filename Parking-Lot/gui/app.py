"""Opens the window."""
import glob
import os
import sys

import shiboken6
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterType
from PySide6.QtQuickControls2 import QQuickStyle

from gui.backend import Backend
from gui.items import CameraView, Photo

HERE = os.path.dirname(os.path.abspath(__file__))


def prepare(argv=()):
    """The application with its font. There can only be one of them."""
    app = QGuiApplication.instance()
    if app is None:
        # Qt may draw in a thread of its own. That thread calls the Python items in items.py and
        # waits for Python, while Python waits for the window to be drawn: both wait forever.
        os.environ["QSG_RENDER_LOOP"] = "basic"
        QQuickStyle.setStyle("Basic")
        app = QGuiApplication(list(argv))
        for path in glob.glob(os.path.join(HERE, "fonts", "*.ttf")):
            QFontDatabase.addApplicationFont(path)
        font = QFont("Geist")
        font.setPixelSize(13)
        font.setFeature(QFont.Tag("tnum"), 1)  # digits of equal width do not jump
        app.setFont(font)
        app.setApplicationDisplayName("Parking Lot")
        if sys.platform == "win32":  # otherwise the taskbar shows the icon of Python
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ParkingLot")
        app.setWindowIcon(QIcon(os.path.join(HERE, "icon.svg")))
        qmlRegisterType(CameraView, "Parking", 1, 0, "CameraView")
        qmlRegisterType(Photo, "Parking", 1, 0, "Photo")
    return app


def open_window(backend):
    """Returns (engine, window). Keep the engine, it owns the window."""
    engine = QQmlApplicationEngine()
    engine.addImportPath(os.path.join(HERE, "qml"))
    engine.rootContext().setContextProperty("app", backend)
    engine.rootContext().setContextProperty(
        "iconFolder", QUrl.fromLocalFile(os.path.join(HERE, "icons") + os.sep))
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "qml", "Main.qml")))
    if not engine.rootObjects():
        raise RuntimeError("The window could not be opened.")
    window = engine.rootObjects()[0]

    def paint():
        QGuiApplication.styleHints().setColorScheme(
            {"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}.get(
                backend.theme, Qt.ColorScheme.Unknown))  # Unknown: follow the computer
        colour_title_bar(window, window.property("color"))

    backend.settingsChanged.connect(paint)
    paint()
    return engine, window


def colour_title_bar(window, colour):
    """Windows 11 can give the title bar the colour of the window. Older ones ignore it."""
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        return
    import ctypes

    colour = QColor(colour)
    value = ctypes.c_int(colour.blue() << 16 | colour.green() << 8 | colour.red())
    try:
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(window.winId())), 35, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass


def run(settings, settings_path, manager, db, display, notices=(), sign_url=""):
    app = prepare(sys.argv[:1])
    backend = Backend(settings, settings_path, manager, db, display, notices, sign_url)
    engine, window = open_window(backend)
    window.show()
    if not backend.firstStart:       # the first time nobody has chosen a camera yet
        backend.start()
    code = app.exec()
    window.hide()
    backend.close()
    shiboken6.delete(engine)         # before the backend, which its pages still use
    return code
