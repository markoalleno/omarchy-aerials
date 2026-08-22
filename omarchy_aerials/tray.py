from __future__ import annotations

import os
from pathlib import Path

from . import control, config


def _icon() -> str:
    svg = Path(__file__).with_name("icons") / "aerials.svg"
    if svg.exists():
        return str(svg)
    return "preferences-desktop-wallpaper"


def _item(menu, label: str, callback) -> None:
    from gi.repository import Gtk

    entry = Gtk.MenuItem(label=label)
    entry.connect("activate", lambda _item: callback())
    menu.append(entry)


def run() -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3, Gtk

    config.paths()["state"].mkdir(parents=True, exist_ok=True)
    config.paths()["state"].joinpath("tray.pid").write_text(str(os.getpid()))

    menu = Gtk.Menu()
    _item(menu, "Next", control.guarded(control.next_aerial))
    _item(menu, "Previous", control.guarded(control.previous_aerial))
    _item(menu, "Pause", control.pause)
    _item(menu, "Start", control.guarded(control.start))
    _item(menu, "Select…", control.guarded(control.select_aerial))
    _item(menu, "Settings…", control.guarded(control.open_settings))
    _item(menu, "Change frequency…", control.guarded(control.set_frequency))
    _item(menu, "Save favorite", control.guarded(control.save_favorite))
    _item(menu, "Play favorite…", control.guarded(control.play_favorite))
    menu.append(Gtk.SeparatorMenuItem())
    _item(menu, "Open menu", control.guarded(control.run_menu))
    menu.show_all()

    indicator = AyatanaAppIndicator3.Indicator.new(
        "omarchy-aerials",
        "preferences-desktop-wallpaper",
        AyatanaAppIndicator3.IndicatorCategory.APPLICATION_STATUS,
    )
    icon = _icon()
    if icon.endswith(".svg"):
        indicator.set_icon_full(icon, "Omarchy Aerials")
    indicator.set_status(AyatanaAppIndicator3.IndicatorStatus.ACTIVE)
    indicator.set_title("Omarchy Aerials")
    indicator.set_menu(menu)
    # Omarchy left-clicks call SNI Activate. Ayatana only handles that if a
    # handler is connected; otherwise the click is a no-op.
    indicator.connect("activate", lambda *_args: control.guarded(control.run_menu)())
    Gtk.main()


if __name__ == "__main__":
    run()
