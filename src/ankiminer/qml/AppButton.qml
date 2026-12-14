import QtQuick
import QtQuick.Templates as T

// Button in the theme: kind "primary" (accent), "secondary" (surface with border) or "ghost" (text only).
T.Button {
    id: control
    property string kind: "secondary"
    property string iconName: ""
    property string shortcutHint: ""  // shown as a key cap, e.g. "E"

    readonly property color fg: kind === "primary" ? Theme.accentInk : (kind === "ghost" ? Theme.muted : Theme.ink)
    implicitHeight: 36
    implicitWidth: Math.max(implicitHeight, row.implicitWidth + (text ? 28 : 0))
    font.family: Theme.fontUi
    font.pixelSize: 13
    font.weight: Font.Medium
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    opacity: enabled ? 1 : 0.45

    contentItem: Item {
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Icon {
                visible: control.iconName !== ""
                glyph: control.iconName
                color: control.kind === "ghost" && control.hovered ? Theme.ink : control.fg
                sourceSize: Qt.size(16, 16)
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                visible: control.text !== ""
                text: control.text
                font: control.font
                color: control.kind === "ghost" && control.hovered ? Theme.ink : control.fg
                anchors.verticalCenter: parent.verticalCenter
            }
            Rectangle {
                visible: control.shortcutHint !== ""
                width: hint.implicitWidth + 10; height: 18; radius: 4
                color: Theme.alpha(control.fg, 0.12)
                border.color: Theme.alpha(control.fg, 0.25)
                anchors.verticalCenter: parent.verticalCenter
                Text { id: hint; anchors.centerIn: parent; text: control.shortcutHint; color: control.fg; font.pixelSize: 11; font.weight: Font.DemiBold }
            }
        }
    }

    background: Rectangle {
        radius: Math.max(4, Theme.radius - 2)
        color: control.kind === "primary" ? (control.down ? Qt.darker(Theme.accent, 1.15) : control.hovered ? Qt.lighter(Theme.accent, 1.08) : Theme.accent)
             : control.kind === "secondary" ? (control.down ? Theme.surface2 : control.hovered ? Theme.surface2 : Theme.surface)
             : (control.hovered ? Theme.alpha(Theme.ink, 0.06) : "transparent")
        border.color: control.kind === "secondary" ? Theme.line : "transparent"
        border.width: 1
        Behavior on color { ColorAnimation { duration: 90 } }
    }
}
