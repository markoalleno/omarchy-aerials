import QtQuick
import Quickshell
import qs.Ui
import "Aerials.js" as Aerials

BarWidget {
  id: root
  moduleName: Aerials.PLUGIN_ID

  readonly property string pluginDir: Aerials.pluginDirFromUrl(Qt.resolvedUrl("."))
  readonly property bool opened: panelLoader.item ? panelLoader.item.opened === true : false
  readonly property bool popoutSwitchClosing: panelLoader.item ? panelLoader.item.popoutSwitchClosing === true : false
  readonly property string statusLabel: panelLoader.item ? panelLoader.item.statusLabel : "Aerials"

  function open() {
    if (panelLoader.item) panelLoader.item.open()
  }

  function close() {
    if (panelLoader.item) panelLoader.item.close()
  }

  function toggle() {
    if (panelLoader.item) panelLoader.item.toggle()
  }

  function closeForPopoutSwitch() {
    if (panelLoader.item) panelLoader.item.closeForPopoutSwitch()
  }

  function injectPanel() {
    var target = panelLoader.item
    if (!target) return
    if ("bar" in target) target.bar = root.bar
    if ("anchorItem" in target) target.anchorItem = button
    if ("hostWidget" in target) target.hostWidget = root
    if ("pluginDir" in target) target.pluginDir = root.pluginDir
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  onBarChanged: injectPanel()

  Loader {
    id: panelLoader
    active: true
    source: Qt.resolvedUrl("Panel.qml")
    visible: false
    onLoaded: {
      root.injectPanel()
      Qt.callLater(root.injectPanel)
    }
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰔎"
    tooltipText: Aerials.displayText(root.statusLabel, "Aerials")
    onPressed: function(buttonCode) {
      if (buttonCode === Qt.MiddleButton)
        Quickshell.execDetached(Aerials.command(root.pluginDir, ["next"]))
      else if (buttonCode === Qt.RightButton)
        Quickshell.execDetached(Aerials.command(root.pluginDir, ["settings"]))
      else
        root.toggle()
    }
  }
}
