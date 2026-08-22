import QtQuick
import Quickshell
import Quickshell.Io
import "Aerials.js" as Aerials

// Headless supervisor for the Python wallpaper daemon. `omarchy plugin add`
// has no post-install hook, so the first load also writes a PATH wrapper.
// It does not edit Hyprland bindings or Omarchy menu config.
Item {
  id: root

  property var shell: null
  readonly property string pluginDir: Aerials.pluginDirFromUrl(Qt.resolvedUrl("."))

  Process {
    id: setup
    running: true
    command: ["bash", root.pluginDir + "/install.sh", "--cli"]
    stderr: StdioCollector {
      onStreamFinished: if (text.trim()) console.warn("omarchy-aerials setup:", text.trim())
    }
  }

  Process {
    id: daemon
    running: true
    command: Aerials.command(root.pluginDir, ["daemon", "--no-tray"])
    stderr: StdioCollector {
      onStreamFinished: if (text.trim()) console.warn("omarchy-aerials daemon:", text.trim())
    }
  }

  Component.onDestruction: {
    Quickshell.execDetached(Aerials.command(root.pluginDir, ["stop"]))
  }
}
