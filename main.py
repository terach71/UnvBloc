"""UnvBloc entry point:  python main.py   (desktop preview)  |  packaged by Buildozer for Android."""
import os

try:                                   # make HTTPS work inside the Android bundle
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass

from kivy.config import Config
from kivy.utils import platform

if platform in ("macosx", "linux", "win"):          # phone-shaped window for desktop development
    Config.set("graphics", "width", "400")
    Config.set("graphics", "height", "780")

from unvbloc.ui.app import UnvBlocApp   # noqa: E402

if __name__ == "__main__":
    UnvBlocApp().run()
