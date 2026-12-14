import QtQuick

// Progress bar with the i+1 lines marked on it; click or drag to seek.
Item {
    id: bar
    property real position
    property real duration
    property var marks: []  // seconds
    signal seekRequested(real seconds)

    readonly property real shown: drag.pressed ? drag.preview : position
    implicitHeight: 18

    Rectangle {
        id: rail
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        height: drag.containsMouse || drag.pressed ? 6 : 4
        radius: height / 2
        color: Theme.surface2
        Behavior on height { NumberAnimation { duration: 80 } }
        Rectangle { height: parent.height; radius: parent.radius; color: Theme.accent
                    width: bar.duration ? parent.width * Math.min(1, bar.shown / bar.duration) : 0 }
    }
    Repeater {
        model: bar.duration ? bar.marks : []
        Rectangle {
            required property real modelData
            x: bar.width * modelData / bar.duration - 1
            y: rail.y - 4
            width: 2; height: 4; radius: 1
            color: Theme.accent
            opacity: 0.75
        }
    }
    Rectangle {
        visible: bar.duration > 0
        width: 14; height: 14; radius: 7
        color: Theme.dark ? "white" : Theme.ink
        anchors.verticalCenter: parent.verticalCenter
        x: bar.width * Math.min(1, bar.shown / Math.max(1, bar.duration)) - 7
        scale: drag.containsMouse || drag.pressed ? 1 : 0.8
        Behavior on scale { NumberAnimation { duration: 80 } }
    }
    MouseArea {
        id: drag
        property real preview: 0
        anchors.fill: parent
        anchors.topMargin: -6
        anchors.bottomMargin: -6
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        function at(x) { return Math.max(0, Math.min(1, x / bar.width)) * bar.duration }
        onPressed: mouse => preview = at(mouse.x)
        onPositionChanged: mouse => { if (pressed) preview = at(mouse.x) }
        onReleased: mouse => bar.seekRequested(at(mouse.x))
    }
}
