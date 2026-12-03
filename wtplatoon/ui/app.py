# SPDX-License-Identifier: MIT
import logging

from gi.repository import Adw, Gio

from .window import MainWindow

APP_ID = "io.github.pixtolero.WTPlatoon"


class App(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE
        )

    def do_activate(self):
        # a second launch re-focuses the window instead of opening another
        win = self.props.active_window or MainWindow(self)
        win.present()


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    App().run([])
