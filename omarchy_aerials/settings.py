from __future__ import annotations

import threading
from pathlib import Path

from . import catalog, config, control

QUALITIES = ("4k-sdr", "4k-hdr", "1080p")
SOURCES = tuple(catalog.SOURCES)
DECODE = ("auto-safe", "auto", "vaapi", "no")

_window = None
_owns_loop = False


def show() -> None:
    global _window, _owns_loop
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if _window is not None:
        _window.present()
        return
    _owns_loop = Gtk.main_level() == 0
    _window = SettingsWindow()
    _window.connect("destroy", _closed)
    _window.show_all()
    if _owns_loop:
        Gtk.main()


def _closed(*_args) -> None:
    global _window, _owns_loop
    from gi.repository import Gtk

    _window = None
    if _owns_loop and Gtk.main_level():
        Gtk.main_quit()
    _owns_loop = False


class SettingsWindow:
    COL_CHECK, COL_STATUS, COL_CATEGORY, COL_LABEL, COL_ID = range(5)

    def __init__(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, GLib

        self.Gtk = Gtk
        self.GLib = GLib
        self.cfg = config.load()
        self.busy = False
        self.window = Gtk.Window(title="Aerials settings")
        self.window.set_default_size(820, 720)
        self.window.set_border_width(12)
        icon = Path(__file__).with_name("icons") / "aerials.svg"
        if icon.exists():
            try:
                self.window.set_icon_from_file(str(icon))
            except Exception:
                pass

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.window.add(root)
        root.pack_start(self._settings_grid(), False, False, 0)
        root.pack_start(Gtk.Separator(), False, False, 0)
        root.pack_start(self._library(), True, True, 0)
        root.pack_start(self._actions(), False, False, 0)

        self.status = Gtk.Label(label="Pick named aerials, then download. Unchecked films stay in the catalog.", xalign=0)
        self.status.set_line_wrap(True)
        root.pack_start(self.status, False, False, 0)

        self.window.connect("key-press-event", self._on_key)
        self._reload_catalog(refresh=False)

    def present(self) -> None:
        self.window.present()

    def show_all(self) -> None:
        self.window.show_all()

    def connect(self, signal, callback):
        return self.window.connect(signal, callback)

    def _combo(self, values: tuple[str, ...], current) -> "object":
        box = self.Gtk.ComboBoxText()
        for value in values:
            box.append_text(str(value))
        try:
            box.set_active(list(values).index(str(current)))
        except ValueError:
            box.set_active(0)
        return box

    def _settings_grid(self):
        Gtk = self.Gtk
        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        self.quality = self._combo(QUALITIES, self.cfg["quality"])
        self.source = self._combo(SOURCES, self.cfg["source"])
        self.decode = self._combo(DECODE, self.cfg["hardware_decode"])
        self.cycle = self._combo(tuple(str(n) for n in control.FREQUENCIES), str(int(self.cfg["cycle_minutes"])))
        self.per_monitor = Gtk.CheckButton(label="Per monitor")
        self.per_monitor.set_active(bool(self.cfg["per_monitor"]))
        self.auto_pause = Gtk.CheckButton(label="Auto-pause when covered")
        self.auto_pause.set_active(bool(self.cfg["auto_pause"]))
        self.location = Gtk.Entry()
        self.location.set_placeholder_text("Location filter (Hawaii, space, …)")
        self.location.set_text(str(self.cfg.get("location") or ""))
        self.max_cache = Gtk.SpinButton.new_with_range(0, 2000, 1)
        self.max_cache.set_value(float(self.cfg["max_cache_gb"]))
        self.max_cache.set_tooltip_text("0 = unlimited")
        self.covered = Gtk.SpinButton.new_with_range(0.1, 1.0, 0.05)
        self.covered.set_digits(2)
        self.covered.set_value(float(self.cfg["covered_threshold"]))

        def labeled(column, row, title, widget, width=1):
            label = Gtk.Label(label=title, xalign=0)
            grid.attach(label, column, row, width, 1)
            grid.attach(widget, column, row + 1, width, 1)

        labeled(0, 0, "Quality", self.quality)
        labeled(1, 0, "Cycle minutes", self.cycle)
        labeled(2, 0, "Catalog", self.source)
        labeled(3, 0, "Decode", self.decode)
        self.location.set_hexpand(True)
        labeled(0, 2, "Location filter", self.location, width=2)
        labeled(2, 2, "Max cache GB", self.max_cache)
        labeled(3, 2, "Covered threshold", self.covered)
        checks = Gtk.Box(spacing=12)
        checks.pack_start(self.per_monitor, False, False, 0)
        checks.pack_start(self.auto_pause, False, False, 0)
        grid.attach(checks, 0, 4, 4, 1)

        for widget in (self.quality, self.source, self.decode, self.cycle):
            widget.connect("changed", lambda *_a: self._save_settings())
        for widget in (self.per_monitor, self.auto_pause):
            widget.connect("toggled", lambda *_a: self._save_settings())
        self.location.connect("changed", lambda *_a: self._save_settings())
        self.max_cache.connect("value-changed", lambda *_a: self._save_settings())
        self.covered.connect("value-changed", lambda *_a: self._save_settings())
        return grid

    def _library(self):
        Gtk = self.Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        header = Gtk.Box(spacing=8)
        title = Gtk.Label(label="Apple TV archive", xalign=0)
        header.pack_start(title, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search by name")
        self.search.connect("search-changed", lambda *_a: self.filter.refilter())
        header.pack_start(self.search, True, True, 0)
        box.pack_start(header, False, False, 0)

        self.store = Gtk.ListStore(bool, str, str, str, str)
        self.filter = self.store.filter_new()
        self.filter.set_visible_func(self._visible)
        view = Gtk.TreeView(model=self.filter)
        view.set_headers_clickable(True)
        toggle = Gtk.CellRendererToggle()
        toggle.connect("toggled", self._toggled)
        view.append_column(Gtk.TreeViewColumn("Keep", toggle, active=self.COL_CHECK))
        for title, col in (("Status", self.COL_STATUS), ("Category", self.COL_CATEGORY), ("Aerial", self.COL_LABEL)):
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(title, renderer, text=col)
            column.set_sort_column_id(col)
            if col == self.COL_LABEL:
                column.set_expand(True)
            view.append_column(column)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(view)
        scroll.set_min_content_height(360)
        box.pack_start(scroll, True, True, 0)

        tools = Gtk.Box(spacing=8)
        self.check_visible = Gtk.Button(label="Check visible")
        self.check_visible.connect("clicked", lambda *_a: self._set_visible(True))
        self.uncheck_visible = Gtk.Button(label="Uncheck visible")
        self.uncheck_visible.connect("clicked", lambda *_a: self._set_visible(False))
        self.summary = Gtk.Label(xalign=1)
        tools.pack_start(self.check_visible, False, False, 0)
        tools.pack_start(self.uncheck_visible, False, False, 0)
        tools.pack_end(self.summary, False, False, 0)
        box.pack_start(tools, False, False, 0)
        return box

    def _actions(self):
        Gtk = self.Gtk
        row = Gtk.Box(spacing=8)
        refresh = Gtk.Button(label="Refresh catalog")
        refresh.connect("clicked", lambda *_a: self._reload_catalog(refresh=True))
        download = Gtk.Button(label="Download checked")
        download.get_style_context().add_class("suggested-action")
        download.connect("clicked", lambda *_a: self._download())
        remove = Gtk.Button(label="Delete unchecked from cache")
        remove.connect("clicked", lambda *_a: self._delete_unchecked())
        close = Gtk.Button(label="Close")
        close.connect("clicked", lambda *_a: self.window.destroy())
        row.pack_start(refresh, False, False, 0)
        row.pack_start(download, False, False, 0)
        row.pack_start(remove, False, False, 0)
        row.pack_end(close, False, False, 0)
        self.download_button = download
        self.remove_button = remove
        self.refresh_button = refresh
        return row

    def _on_key(self, _widget, event) -> bool:
        from gi.repository import Gdk

        if event.keyval == Gdk.KEY_Escape:
            self.window.destroy()
            return True
        return False

    def _visible(self, model, iterator, _data=None) -> bool:
        query = self.search.get_text().strip().lower()
        if not query:
            return True
        haystack = " ".join(str(model[iterator][col]) for col in (self.COL_STATUS, self.COL_CATEGORY, self.COL_LABEL, self.COL_ID)).lower()
        return query in haystack

    def _toggled(self, _renderer, path: str) -> None:
        iterator = self.filter.get_iter(path)
        source = self.filter.convert_iter_to_child_iter(iterator)
        self.store[source][self.COL_CHECK] = not self.store[source][self.COL_CHECK]
        self._save_wanted()
        self._update_summary()

    def _set_visible(self, checked: bool) -> None:
        iterator = self.filter.get_iter_first()
        while iterator:
            source = self.filter.convert_iter_to_child_iter(iterator)
            self.store[source][self.COL_CHECK] = checked
            iterator = self.filter.iter_next(iterator)
        self._save_wanted()
        self._update_summary()

    def _checked_ids(self) -> list[str]:
        return [row[self.COL_ID] for row in self.store if row[self.COL_CHECK]]

    def _cached_ids(self) -> set[str]:
        return {path.stem for path in control.videos()}

    def _save_settings(self) -> None:
        config.save({
            "quality": self.quality.get_active_text() or "4k-sdr",
            "source": self.source.get_active_text() or "apple-tvos26",
            "hardware_decode": self.decode.get_active_text() or "auto-safe",
            "cycle_minutes": int(self.cycle.get_active_text() or 15),
            "per_monitor": self.per_monitor.get_active(),
            "auto_pause": self.auto_pause.get_active(),
            "location": self.location.get_text().strip(),
            "max_cache_gb": int(self.max_cache.get_value()),
            "covered_threshold": float(self.covered.get_value()),
        })

    def _save_wanted(self) -> None:
        config.save({"wanted": self._checked_ids()})

    def _update_summary(self) -> None:
        cached = self._cached_ids()
        checked = self._checked_ids()
        missing = sum(1 for ident in checked if ident not in cached)
        self.summary.set_text(f"{len(checked)} checked · {len(cached)} cached · {missing} to download · {len(self.store)} in catalog")

    def _reload_catalog(self, refresh: bool) -> None:
        try:
            assets = catalog.refresh(config.paths()["cache"], config.load()["source"]) if refresh else catalog.load(config.paths()["cache"])
            if not assets:
                assets = catalog.refresh(config.paths()["cache"], config.load()["source"])
        except OSError as error:
            self.status.set_text(f"Could not load catalog: {error}")
            return
        items = catalog.films(assets, config.load()["quality"])
        cached = self._cached_ids()
        wanted = set(config.load().get("wanted") or [])
        if not wanted:
            wanted = set(cached)
        self.store.clear()
        for item in items:
            status = "cached" if item["id"] in cached else "missing"
            self.store.append([item["id"] in wanted, status, item["category"], item["label"], item["id"]])
        self.filter.refilter()
        self._save_wanted()
        self._update_summary()
        self.status.set_text("Catalog loaded. Check the aerials you want, then download.")

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        for widget in (self.download_button, self.remove_button, self.refresh_button, self.check_visible, self.uncheck_visible):
            widget.set_sensitive(not busy)

    def _download(self) -> None:
        if self.busy:
            return
        self._save_settings()
        self._save_wanted()
        cfg, paths = config.load(), config.paths()
        assets = catalog.load(paths["cache"])
        items = catalog.films(assets, cfg["quality"])
        pending, _, _ = catalog.plan_sync(items, self._cached_ids(), cfg.get("wanted") or [])
        if not pending:
            self.status.set_text("Nothing to download. Checked aerials are already cached.")
            return
        directory = paths["cache"] / "videos"
        directory.mkdir(parents=True, exist_ok=True)
        self._set_busy(True)
        cap = float(cfg["max_cache_gb"])

        def work() -> None:
            try:
                for index, item in enumerate(pending, 1):
                    self.GLib.idle_add(self.status.set_text, f'[{index}/{len(pending)}] {item["label"]}')
                    try:
                        limit = catalog.cache_download_limit(directory, cap)
                        catalog.download(item, directory, max_bytes=limit)
                    except catalog.CacheLimitReached as error:
                        self.GLib.idle_add(self.status.set_text, str(error))
                        break
                else:
                    self.GLib.idle_add(self.status.set_text, f"Cached {len(control.videos())} aerials.")
            except OSError as error:
                self.GLib.idle_add(self.status.set_text, str(error))
            self.GLib.idle_add(self._finished_download)

        threading.Thread(target=work, daemon=True).start()

    def _finished_download(self) -> None:
        self._set_busy(False)
        self._reload_catalog(refresh=False)

    def _delete_unchecked(self) -> None:
        if self.busy:
            return
        self._save_wanted()
        wanted = set(self._checked_ids())
        playing = set(control.current_ids())
        removed = 0
        skipped = 0
        for path in control.videos():
            if path.stem in wanted:
                continue
            if path.stem in playing:
                skipped += 1
                continue
            path.unlink(missing_ok=True)
            removed += 1
        message = f"Deleted {removed} unchecked aerials from cache."
        if skipped:
            message += f" Left {skipped} playing."
        self.status.set_text(message)
        self._reload_catalog(refresh=False)
