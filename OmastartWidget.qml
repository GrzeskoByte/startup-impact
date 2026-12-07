pragma ComponentBehavior: Bound

import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.grzeskobyte.omastart"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property bool popupOpen: false
  function close() {
    popupOpen = false
  }

  readonly property var sections: ["xdg", "hypr", "systemd", "omarchy"]
  readonly property color textColor: Commons.Color.popups.text
  readonly property color dimColor: Qt.darker(textColor, 1.5)

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }
  StartupModel {
    id: startup
  }

  onPopupOpenChanged: if (popupOpen) {
    startup.lastError = ""
    startup.refresh()
  }

  function impactColor(level) {
    if (level === "high")
      return Commons.Color.urgent
    if (level === "medium")
      return Commons.Color.warning
    return root.dimColor
  }

  function impactText(item) {
    var impact = item.impact || {}
    var label = strings.t("impact." + (impact.level || "unknown"))
    if (impact.measured && impact.cpuMs !== null && impact.cpuMs !== undefined)
      label += " · " + strings.t("impact.cpu").arg(Commons.I18n.formatNumber(impact.cpuMs / 1000, impact.cpuMs < 10000 ? 2 : 1))
    if (impact.memBytes)
      label += " · " + strings.t("impact.mem").arg(Commons.I18n.formatNumber(Math.round(impact.memBytes / 1048576)))
    return label
  }

  function itemsIn(source) {
    return startup.items.filter(function (i) {
      return i.source === source
    })
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F14DF}"
    tooltipText: startup.highCount > 0 ? strings.tn("tooltip.high", startup.enabledCount).arg(Commons.I18n.formatNumber(startup.enabledCount)).arg(Commons.I18n.formatNumber(startup.highCount)) : strings.tn("tooltip", startup.enabledCount).arg(Commons.I18n.formatNumber(startup.enabledCount))
    onPressed: function (mouseButton) {
      root.popupOpen = !root.popupOpen
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(420))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(8)

      Text {
        textFormat: Text.PlainText
        text: strings.t("title")
        color: root.textColor
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      Text {
        textFormat: Text.PlainText
        width: parent.width
        wrapMode: Text.Wrap
        text: !startup.loaded ? strings.t("loading") : strings.tn("summary.on", startup.enabledCount).arg(Commons.I18n.formatNumber(startup.enabledCount)) + " · " + (startup.measured ? strings.t("summary.measured").arg(Commons.I18n.formatNumber(Math.round(startup.measuredAtS))) : strings.t("summary.pending"))
        color: root.dimColor
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
      }

      Flickable {
        id: list
        width: parent.width
        height: Math.min(listColumn.implicitHeight, Style.space(460))
        contentHeight: listColumn.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Column {
          id: listColumn
          width: list.width
          spacing: Style.space(4)

          Text {
            visible: startup.loaded && startup.items.length === 0
            textFormat: Text.PlainText
            text: strings.t("empty")
            color: root.dimColor
            font.family: Style.font.family
            font.pixelSize: Style.font.body
          }

          Repeater {
            model: root.sections

            Column {
              id: section
              required property string modelData
              readonly property var entries: root.itemsIn(modelData)
              width: listColumn.width
              spacing: Style.space(2)
              visible: entries.length > 0

              Text {
                textFormat: Text.PlainText
                text: strings.t("section." + section.modelData)
                color: Commons.Color.accent
                font.family: Style.font.family
                font.pixelSize: Style.font.caption
                font.bold: true
                topPadding: Style.space(6)
                bottomPadding: Style.space(2)
              }

              Repeater {
                model: section.entries

                Item {
                  id: row
                  required property var modelData
                  readonly property bool busy: !!startup.busy[modelData.id]
                  width: section.width
                  height: Math.max(rowText.implicitHeight, control.height) + Style.space(8)
                  opacity: modelData.enabled ? 1 : 0.6

                  Column {
                    id: rowText
                    anchors.left: parent.left
                    anchors.right: control.left
                    anchors.rightMargin: Style.space(10)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Style.space(1)

                    Text {
                      textFormat: Text.PlainText
                      width: parent.width
                      elide: Text.ElideRight
                      text: row.modelData.name
                      color: root.textColor
                      font.family: Style.font.family
                      font.pixelSize: Style.font.body
                      font.bold: true
                    }
                    Text {
                      textFormat: Text.PlainText
                      width: parent.width
                      elide: Text.ElideRight
                      text: row.modelData.locked ? strings.t("locked") : row.modelData.command
                      color: root.dimColor
                      font.family: Style.font.family
                      font.pixelSize: Style.font.caption
                      visible: text !== ""
                    }
                    Row {
                      spacing: Style.space(10)
                      Text {
                        textFormat: Text.PlainText
                        text: root.impactText(row.modelData)
                        color: root.impactColor(row.modelData.impact ? row.modelData.impact.level : "")
                        font.family: Style.font.family
                        font.pixelSize: Style.font.caption
                      }
                      Text {
                        visible: !row.modelData.enabled && row.modelData.running && !row.modelData.locked
                        textFormat: Text.PlainText
                        text: strings.t("stopNow")
                        color: Commons.Color.accent
                        font.family: Style.font.family
                        font.pixelSize: Style.font.caption
                        font.underline: stopMouse.containsMouse
                        MouseArea {
                          id: stopMouse
                          anchors.fill: parent
                          hoverEnabled: true
                          cursorShape: Qt.PointingHandCursor
                          onClicked: startup.stopNow(row.modelData.id)
                        }
                      }
                    }
                  }

                  Item {
                    id: control
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    width: toggle.visible ? toggle.implicitWidth : lockGlyph.implicitWidth
                    height: toggle.visible ? toggle.implicitHeight : lockGlyph.implicitHeight

                    ToggleSwitch {
                      id: toggle
                      visible: !row.modelData.locked
                      checked: row.modelData.enabled
                      busy: row.busy
                      foreground: root.textColor
                      onToggled: startup.setEnabled(row.modelData.id, !row.modelData.enabled)
                    }
                    Text {
                      id: lockGlyph
                      visible: row.modelData.locked
                      textFormat: Text.PlainText
                      text: "\u{F0341}"
                      color: root.dimColor
                      font.family: Style.font.family
                      font.pixelSize: Style.font.body
                    }
                  }
                }
              }
            }
          }
        }
      }

      Text {
        textFormat: Text.PlainText
        width: parent.width
        wrapMode: Text.Wrap
        text: startup.lastError ? strings.t("error").arg(startup.lastError) : strings.t("footer")
        color: startup.lastError ? Commons.Color.urgent : root.dimColor
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
      }
    }
  }
}
