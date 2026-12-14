import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Dialogs
import QtQuick.Layouts
import AnkiMiner

ApplicationWindow {
    id: playerWindow
    required property url source
    property string audioUrl: ""  // YouTube: audio comes as its own stream
    property var subtitleFiles: []  // file URLs to load once the video opens
    property string mediaTitle: ""
    property real watchedSeconds: 0

    width: 1280
    height: 800
    visible: true
    transientParent: null  // a separate window, not a dialog of the dashboard
    title: (mediaTitle ? mediaTitle + " — " : "") + "AnkiMiner — Player"
    color: "black"
    Material.theme: Material.Dark
    Material.accent: Material.Teal

    readonly property var statusColors: ({
        unknown: "#ff6e6e", learning: "#ffeb3b", known: "white", ignored: "white", none: "white"
    })
    readonly property var statusNames: ({
        known: "Conhecida", learning: "Aprendendo", unknown: "Desconhecida", ignored: "Ignorada"
    })

    function escapeHtml(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\n/g, "<br>")
    }

    function subtitleHtml(tokens, hovered) {
        return tokens.map((t, i) => t.word
            ? '<a href="' + i + '" style="color:' + statusColors[t.status] + ';text-decoration:'
              + (hovered === String(i) ? "underline" : "none") + '">' + escapeHtml(t.text) + "</a>"
            : escapeHtml(t.text)).join("")
    }

    function openWord(tokenIndex, x) {
        const t = subtitleText.parsed.tokens[tokenIndex]
        player.pause()
        wordPopup.show(subtitleText.plain, subtitleText.parsed.sentence, t.word, t.start, t.end, x)
    }

    // keys 1-4: status of the word under the mouse, or of the open popup's word
    function setStatusByKey(status) {
        if (wordPopup.opened)
            backend.setWordStatus(wordPopup.word, status)
        else if (subtitleText.hoveredLink !== "")
            backend.setWordStatus(subtitleText.parsed.tokens[parseInt(subtitleText.hoveredLink)].word, status)
    }

    // E: card for the popup's word, or for the word under the mouse
    function exportCard() {
        if (wordPopup.opened)
            backend.exportCard(wordPopup.word, wordPopup.displaySentence, wordPopup.start, wordPopup.end, player.clipInfo())
        else if (subtitleText.hoveredLink !== "") {
            const t = subtitleText.parsed.tokens[parseInt(subtitleText.hoveredLink)]
            backend.exportCard(t.word, subtitleText.plain, t.start, t.end, player.clipInfo())
        }
    }

    // analyse the whole subtitle whenever another track gets selected
    property var selectedTrack: player.subtitleTracks.find(t => t.selected) || null
    property string analyzedTrackKey: "-"
    onSelectedTrackChanged: {
        const key = selectedTrack ? selectedTrack.id + ":" + selectedTrack.externalFilename : ""
        if (key === analyzedTrackKey)
            return
        analyzedTrackKey = key
        backend.analyzeSubtitles(source, selectedTrack || {})
    }

    function toggleStats() {
        statsPanel.visible = !statsPanel.visible
    }

    function nextOneUnknown() {
        const times = backend.videoStats.oneUnknownLines || []
        const next = times.find(t => t > player.position + 0.5)
        if (next !== undefined || times.length)
            player.seekTo(next !== undefined ? next : times[0])  // wrap around at the end
    }

    function formatTime(s) {
        s = Math.max(0, Math.floor(s))
        const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = s % 60
        const mm = (h > 0 && m < 10 ? "0" : "") + m, ss = (sec < 10 ? "0" : "") + sec
        return (h > 0 ? h + ":" : "") + mm + ":" + ss
    }

    Component.onCompleted: {
        player.setAudioFile(audioUrl)
        player.load(source)
    }
    Connections {
        target: player
        function onFileLoaded() {
            for (const f of playerWindow.subtitleFiles)
                player.addSubtitle(f)
            playerWindow.subtitleFiles = []  // only once
        }
    }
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

    Shortcut { sequence: "1"; onActivated: setStatusByKey("known") }
    Shortcut { sequence: "2"; onActivated: setStatusByKey("learning") }
    Shortcut { sequence: "3"; onActivated: setStatusByKey("unknown") }
    Shortcut { sequence: "4"; onActivated: setStatusByKey("ignored") }
    Shortcut { sequence: "E"; onActivated: exportCard() }
    Shortcut { sequence: "S"; onActivated: toggleStats() }
    Shortcut { sequence: "N"; onActivated: nextOneUnknown() }
    Shortcut { sequence: "Space"; onActivated: player.togglePause() }
    Shortcut { sequence: "Left"; onActivated: player.subSeekPrevious() }
    Shortcut { sequence: "Right"; onActivated: player.subSeekNext() }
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
                id: subtitleText
                objectName: "subtitle"
                property string plain: backend.convertScript(player.subtitle, backend.subtitleScript)
                property var parsed: { backend.statusRevision; return backend.tokenize(plain) }
                property point lastMouse
                anchors.bottom: parent.bottom
                anchors.bottomMargin: parent.height * 0.06
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width * 0.9
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                textFormat: Text.RichText
                text: playerWindow.subtitleHtml(parsed.tokens, hoveredLink)
                onLinkActivated: link => playerWindow.openWord(parseInt(link), lastMouse.x)
                HoverHandler {
                    cursorShape: subtitleText.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onPointChanged: subtitleText.lastMouse = point.position
                }
                color: "white"
                style: Text.Outline
                styleColor: "black"
                font.pixelSize: Math.max(24, parent.height * 0.06)
                font.family: backend.subtitleScript === "traditional" ? "Noto Sans CJK TC" : "Noto Sans CJK SC"
            }

            // % known badge; click (or S) for the full panel
            Rectangle {
                visible: !statsPanel.visible && (backend.videoStats.hasChinese === true || backend.videoStatsMessage !== "")
                anchors.top: parent.top
                anchors.right: parent.right
                anchors.margins: 12
                width: badgeColumn.implicitWidth + 20
                height: badgeColumn.implicitHeight + 12
                radius: 8
                color: "#b0000000"

                Column {
                    id: badgeColumn
                    anchors.centerIn: parent
                    Label {
                        text: backend.videoStats.hasChinese
                              ? Math.round(100 * backend.videoStats.coverage) + "% conhecido"
                              : backend.videoStatsMessage
                        font.bold: backend.videoStats.hasChinese === true
                        color: "white"
                    }
                    Label {
                        visible: backend.videoStats.hasChinese === true
                        text: (backend.videoStats.oneUnknownLines || []).length + " frases i+1"
                        font.pixelSize: 12
                        color: "white"
                        opacity: 0.8
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: statsPanel.visible = true
                }
            }

            VideoStatsPanel {
                id: statsPanel
                visible: false
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.right: parent.right
                stats: backend.videoStats
                message: backend.videoStatsMessage
                script: backend.subtitleScript
                statusColors: playerWindow.statusColors
                onSeekRequested: seconds => player.seekTo(seconds)
                onNextOneUnknownRequested: playerWindow.nextOneUnknown()

                ToolButton {
                    anchors.top: parent.top
                    anchors.right: parent.right
                    anchors.margins: -8
                    text: "✕"
                    Accessible.name: "Fechar estatísticas"
                    onClicked: statsPanel.visible = false
                }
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
                    currentIndex: ["original", "simplified", "traditional"].indexOf(backend.subtitleScript)
                    onActivated: backend.setSubtitleScript(currentValue)
                    ToolTip.visible: hovered
                    ToolTip.text: "Escrita da legenda"
                }
            }
        }
    }

    Label {
        visible: !backend.dictionaryReady
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.margins: 12
        text: backend.dictionaryMessage
        color: "white"
        background: Rectangle { color: "#a0000000"; radius: 4 }
        padding: 6
    }

    // result of the last card export; stays a few seconds
    Label {
        id: exportToast
        visible: text !== "" && (backend.exportingCard || hideTimer.running)
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 12
        anchors.topMargin: 64  // under the % badge, clear of the word popup
        text: backend.exportMessage
        color: "white"
        background: Rectangle { color: "#d0000000"; radius: 6 }
        padding: 8
        onTextChanged: hideTimer.restart()
        Timer { id: hideTimer; interval: 4000 }
    }

    WordPopup {
        id: wordPopup
        onExportRequested: playerWindow.exportCard()
        script: backend.subtitleScript
        statusNames: playerWindow.statusNames
        statusColors: playerWindow.statusColors
        anchorItem: subtitleText
    }

    FileDialog {
        id: subtitleDialog
        title: "Escolha a legenda"
        nameFilters: ["Legendas (*.srt *.ass *.ssa *.vtt)", "Todos os arquivos (*)"]
        onAccepted: player.addSubtitle(selectedFile)
    }
}
