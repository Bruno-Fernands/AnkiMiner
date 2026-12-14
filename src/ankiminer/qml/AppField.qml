import QtQuick
import QtQuick.Templates as T

// Text field in the theme, with an optional leading icon.
T.TextField {
    id: control
    property string iconName: ""
    implicitHeight: 36
    implicitWidth: 240
    leftPadding: iconName ? 36 : 12
    rightPadding: 12
    verticalAlignment: TextInput.AlignVCenter
    color: Theme.ink
    placeholderTextColor: Theme.faint
    selectionColor: Theme.alpha(Theme.accent, 0.35)
    selectedTextColor: Theme.ink
    font.family: Theme.fontUi
    font.pixelSize: 13
    hoverEnabled: true

    Text {
        x: control.leftPadding; width: control.width - control.leftPadding - control.rightPadding
        height: control.height
        verticalAlignment: Text.AlignVCenter
        text: control.placeholderText
        color: control.placeholderTextColor
        font: control.font
        elide: Text.ElideRight
        visible: !control.length && !control.preeditText
    }
    background: Rectangle {
        radius: Math.max(4, Theme.radius - 2)
        color: Theme.surface
        border.color: control.activeFocus ? Theme.accent : control.hovered ? Theme.faint : Theme.line
        Icon {
            visible: control.iconName !== ""
            glyph: control.iconName
            color: Theme.faint
            sourceSize: Qt.size(16, 16)
            x: 12; anchors.verticalCenter: parent.verticalCenter
        }
    }
}
