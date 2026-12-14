import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Dialogs
import QtQuick.Layouts
import AnkiMiner

ApplicationWindow {
    id: playerWindow
    required property url source
    property real watchedSeconds: 0

    width: 1280
    height: 800
    visible: true
    transientParent: null  // a separate window, not a dialog of the dashboard
    title: "AnkiMiner — Player"
    color: "black"
    Material.theme: Material.Dark
    Material.accent: Material.Teal

    function formatTime(s) {
        s = Math.max(0, Math.floor(s))
        const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = s % 60
        const mm = (h > 0 && m < 10 ? "0" : "") + m, ss = (sec < 10 ? "0" : "") + sec
        return (h > 0 ? h + ":" : "") + mm + ":" + ss
    }

    Component.onCompleted: player.load(source)
    onClosing: {
        backend.recordWatchTime(watchedSeconds)
        player.shutdown()
        destroy()
    }

    // count only time actually spent playing
    Timer {
        interval: 1000
        repeat: true
        running: !player.paused && player.duration > 0
        onTriggered: playerWindow.watchedSeconds += 1
    }

    Shortcut { sequence: "Space"; onActivated: player.togglePause() }
    Shortcut { sequence: "Left"; onActivated: player.seek(-5) }
    Shortcut { sequence: "Right"; onActivated: player.seek(5) }
    Shortcut { sequence: "A"; onActivated: player.subSeekPrevious() }
    Shortcut { sequence: "D"; onActivated: player.subSeekNext() }
    Shortcut { sequence: "F"; onActivated: playerWindow.visibility = playerWindow.visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen }
    Shortcut { sequence: "Esc"; enabled: playerWindow.visibility === Window.FullScreen; onActivated: playerWindow.visibility = Window.Windowed }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            MpvPlayer {
                id: player
                objectName: "player"
                anchors.fill: parent
            }

            MouseArea {
                anchors.fill: parent
                onClicked: player.togglePause()
                onDoubleClicked: playerWindow.visibility = playerWindow.visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen
            }

            Text {
                objectName: "subtitle"
                anchors.bottom: parent.bottom
                anchors.bottomMargin: parent.height * 0.06
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width * 0.9
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: backend.convertScript(player.subtitle, backend.subtitleScript)
                color: "white"
                style: Text.Outline
                styleColor: "black"
                font.pixelSize: Math.max(24, parent.height * 0.06)
                font.family: backend.subtitleScript === "traditional" ? "Noto Sans CJK TC" : "Noto Sans CJK SC"
            }
        }

        Pane {
            Layout.fillWidth: true
            visible: playerWindow.visibility !== Window.FullScreen
            Material.background: "#24242b"
            padding: 4

            GridLayout {
                anchors.fill: parent
                columns: 6
                columnSpacing: 4
                rowSpacing: 0

                Label { text: formatTime(player.position); Layout.leftMargin: 8 }
                Slider {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 50
                    Layout.columnSpan: 4
                    from: 0
                    to: Math.max(1, player.duration)
                    value: pressed ? value : player.position
                    onMoved: player.seekTo(value)
                }
                Label { text: formatTime(player.duration); Layout.rightMargin: 8 }

                ToolButton {
                    text: player.paused ? "▶" : "⏸"
                    Accessible.name: player.paused ? "Tocar" : "Pausar"
                    onClicked: player.togglePause()
                }
                Item { Layout.fillWidth: true }

                ComboBox {
                    id: trackBox
                    Layout.fillWidth: true
                    Layout.minimumWidth: 80
                    Layout.maximumWidth: 220
                    model: player.subtitleTracks
                    textRole: "label"
                    valueRole: "id"
                    displayText: count ? currentText : "Sem legenda"
                    currentIndex: player.subtitleTracks.findIndex(t => t.selected)
                    onActivated: player.selectSubtitle(currentValue)
                    ToolTip.visible: hovered
                    ToolTip.text: "Faixa de legenda"
                }
                ToolButton {
                    text: "Legenda…"
                    onClicked: subtitleDialog.open()
                    ToolTip.visible: hovered
                    ToolTip.text: "Abrir arquivo de legenda"
                }

                ComboBox {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 80
                    Layout.maximumWidth: 180
                    model: [
                        { value: "original", text: "Original" },
                        { value: "simplified", text: "简体 Simplificado" },
                        { value: "traditional", text: "繁體 Tradicional" }
                    ]
                    textRole: "text"
                    valueRole: "value"
                    currentIndex: indexOfValue(backend.subtitleScript)
                    onActivated: backend.setSubtitleScript(currentValue)
                    ToolTip.visible: hovered
                    ToolTip.text: "Escrita da legenda"
                }
            }
        }
    }

    FileDialog {
        id: subtitleDialog
        title: "Escolha a legenda"
        nameFilters: ["Legendas (*.srt *.ass *.ssa *.vtt)", "Todos os arquivos (*)"]
        onAccepted: player.addSubtitle(selectedFile)
    }
}
