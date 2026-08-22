import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui
import "Aerials.js" as Aerials

Panel {
  id: root
  moduleName: Aerials.PLUGIN_ID
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  property string pluginDir: Aerials.pluginDirFromUrl(Qt.resolvedUrl("."))
  readonly property var barIdentity: hostWidget || root
  readonly property color contentForeground: bar ? bar.foreground : Color.foreground
  readonly property string contentFontFamily: bar ? bar.fontFamily : Style.font.family

  property var status: ({ running: false, cached: 0, cache_gb: 0, cycle_minutes: 15, wanted: 0 })
  readonly property string currentName: currentLabel()
  readonly property string statusLabel: currentName !== "" ? currentName : "Aerials"

  function currentLabel() {
    var players = status.players || []
    if (players.length && players[0] && players[0].label)
      return Aerials.displayText(players[0].label, "Aerial")
    if (status.cached)
      return status.cached + " cached"
    return "No aerials cached"
  }

  function open() {
    root.refresh()
    root.controller.show()
  }

  function close() {
    root.controller.hide()
  }

  function toggle() {
    if (root.opened) root.close()
    else root.open()
  }

  function switchPanel(direction) {
    if (root.bar && typeof root.bar.switchPanelFrom === "function")
      return root.bar.switchPanelFrom(root.barIdentity, direction)
    return false
  }

  function run(args) {
    Quickshell.execDetached(Aerials.command(root.pluginDir, args))
    Qt.callLater(root.refresh)
  }

  function refresh() {
    if (!statusProcess.running) statusProcess.running = true
  }

  function applyStatus(raw) {
    try {
      var parsed = JSON.parse(String(raw || "").trim() || "{}")
      if (parsed && typeof parsed === "object") root.status = parsed
    } catch (e) {}
  }

  Process {
    id: statusProcess
    command: Aerials.command(root.pluginDir, ["status"])
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.applyStatus(text)
    }
  }

  Timer {
    interval: 4000
    running: root.opened
    repeat: true
    triggeredOnStart: true
    onTriggered: root.refresh()
  }

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.hostWidget || root
    bar: root.bar
    open: root.opened
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(Style.space(280))
    contentHeight: panel.fittedContentHeight(content.implicitHeight)

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }

      Column {
        id: content
        width: parent.width
        spacing: Style.space(8)

        Text {
          width: parent.width
          text: root.currentName
          textFormat: Text.PlainText
          color: root.contentForeground
          font.family: root.contentFontFamily
          font.pixelSize: Style.font.subtitle
          font.bold: true
          wrapMode: Text.WordWrap
        }

        Text {
          width: parent.width
          text: root.status.cached
            ? root.status.cached + " films · every " + root.status.cycle_minutes + " min"
            : "Open settings and download named films."
          textFormat: Text.PlainText
          color: root.contentForeground
          font.family: root.contentFontFamily
          font.pixelSize: Style.font.body
          wrapMode: Text.WordWrap
          opacity: 0.8
        }

        Flow {
          width: parent.width
          spacing: Style.space(6)

          Button {
            text: "Next"
            foreground: root.contentForeground
            fontFamily: root.contentFontFamily
            bordered: true
            onClicked: root.run(["next"])
          }
          Button {
            text: "Previous"
            foreground: root.contentForeground
            fontFamily: root.contentFontFamily
            bordered: true
            onClicked: root.run(["previous"])
          }
          Button {
            text: root.status.running ? "Pause" : "Start"
            foreground: root.contentForeground
            fontFamily: root.contentFontFamily
            bordered: true
            onClicked: root.run([root.status.running ? "pause" : "start"])
          }
        }

        Button {
          width: parent.width
          text: "Settings"
          iconText: "󰒓"
          foreground: root.contentForeground
          fontFamily: root.contentFontFamily
          bordered: true
          leftAlign: true
          onClicked: root.run(["settings"])
        }
      }
    }
  }
}
