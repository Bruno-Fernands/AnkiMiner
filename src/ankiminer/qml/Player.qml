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
    property string mediaKind: "file"  // file | youtube
    property string mediaKey: ""  // library key: local path, or the YouTube page
    property real resumeAt: 0
    property real watchedSeconds: 0
    property int sessionStartCards: 0
    readonly property bool fullscreen: visibility === Window.FullScreen
    readonly property bool narrow: width < 980  // a tiled half screen: the video gets the room

    width: 1280
    height: 800
    visible: true
    transientParent: null  // a separate window, not a dialog of the dashboard
    title: (mediaTitle ? mediaTitle + " — " : "") + "AnkiMiner — Player"
    color: Theme.bg
    font.family: Theme.fontUi
    Material.theme: Theme.dark ? Material.Dark : Material.Light
    Material.accent: Theme.accent
    Material.background: Theme.surface
    Material.foreground: Theme.ink

    function escapeHtml(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\n/g, "<br>")
    }

    function subtitleHtml(tokens, hovered) {
        return tokens.map((t, i) => t.word
            ? '<a href="' + i + '" style="color:' + Theme.videoStatus[t.status] + ';text-decoration:'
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
        backend.analyzeSubtitles(source, selectedTrack || {}, mediaKey)
    }

    function toggleStats() {
        if (sidePanel.shown && sidePanel.tab === 1) sidePanel.shown = false
        else { sidePanel.shown = true; sidePanel.tab = 1 }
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

    function toggleFullscreen() {
        visibility = fullscreen ? Window.Windowed : Window.FullScreen
    }

    Component.onCompleted: {
        if (!mediaKey && mediaKind === "file")
            mediaKey = decodeURIComponent(String(source).replace(/^file:\/\//, ""))
        const name = mediaTitle || mediaKey.split("/").pop().replace(/\.[^.]+$/, "")
        mediaTitle = name
        sessionStartCards = backend.cardsMade
        resumeAt = backend.mediaOpened(mediaKey, mediaKind, name)
        player.setAudioFile(audioUrl)
        player.load(source)
    }
    Connections {
        target: player
        function onFileLoaded() {
            for (const f of playerWindow.subtitleFiles)
                player.addSubtitle(f)
            playerWindow.subtitleFiles = []  // only once
            if (playerWindow.resumeAt > 0) {
                player.seekTo(playerWindow.resumeAt)
                playerWindow.resumeAt = 0
            }
        }
    }
    onClosing: {
        backend.recordWatchTime(watchedSeconds)
        backend.mediaClosed(mediaKey, player.position, player.duration, player.clipInfo().path)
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
    Shortcut { sequence: "L"; onActivated: sidePanel.shown = !sidePanel.shown }
    Shortcut { sequence: "P"; onActivated: backend.setShowPinyin(!backend.showPinyin) }
    Shortcut { sequence: "N"; onActivated: nextOneUnknown() }
    Shortcut { sequence: "Space"; onActivated: player.togglePause() }
    Shortcut { sequence: "Left"; onActivated: player.subSeekPrevious() }
    Shortcut { sequence: "Right"; onActivated: player.subSeekNext() }
    Shortcut { sequence: "A"; onActivated: player.subSeekPrevious() }
    Shortcut { sequence: "D"; onActivated: player.subSeekNext() }
    Shortcut { sequence: "F"; onActivated: toggleFullscreen() }
    Shortcut { sequence: "Esc"; enabled: playerWindow.fullscreen; onActivated: playerWindow.visibility = Window.Windowed }

    component Chip: Rectangle {
        property alias text: chipText.text
        implicitWidth: chipText.implicitWidth + 20
        implicitHeight: 26
        radius: 13
        color: Theme.surface2
        border.color: Theme.line
        Text { id: chipText; anchors.centerIn: parent; textFormat: Text.StyledText; color: Theme.muted; font.pixelSize: 12 }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {  // top bar
            visible: !playerWindow.fullscreen
            Layout.fillWidth: true
            Layout.preferredHeight: 46
            color: Theme.bg
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
            RowLayout {
                anchors { fill: parent; leftMargin: 8; rightMargin: 12 }
                spacing: 8
                AppButton { kind: "ghost"; iconName: "back"; text: "Início"; implicitHeight: 32; onClicked: playerWindow.close() }
                Text { text: playerWindow.mediaTitle; color: Theme.ink; font.pixelSize: 14; font.weight: Font.DemiBold
                       elide: Text.ElideRight; Layout.fillWidth: true }
                Chip {
                    visible: backend.videoStats.hasChinese === true
                    text: "<b><font color='" + Theme.ink + "'>" + Math.round(100 * (backend.videoStats.coverage || 0)) + "%</font></b> conhecido"
                }
                Chip {
                    visible: backend.videoStats.hasChinese === true
                    text: "<b><font color='" + Theme.ink + "'>" + (backend.videoStats.oneUnknownLines || []).length + "</font></b> frases i+1"
                }
                Chip {
                    visible: backend.videoStats.hasChinese !== true && backend.videoStatsMessage !== ""
                    text: backend.videoStatsMessage
                }
                Chip {
                    visible: !playerWindow.narrow
                    text: "<b><font color='" + Theme.ink + "'>" + (backend.cardsMade - playerWindow.sessionStartCards) + "</font></b> cartas nesta sessão"
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Item {  // video
                id: videoArea
                Layout.fillWidth: true
                Layout.fillHeight: true

                Rectangle { anchors.fill: parent; color: "black" }
                MpvPlayer {
                    id: player
                    objectName: "player"
                    anchors.fill: parent
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: player.togglePause()
                    onDoubleClicked: playerWindow.toggleFullscreen()
                }

                Column {
                    id: subtitleBox  // the popup opens above it, pinyin line included
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: parent.height * 0.06
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: parent.width * 0.9
                    spacing: 2

                    Text {  // pinyin line (P)
                        visible: backend.showPinyin && text !== ""
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.Wrap
                        text: backend.showPinyin ? backend.sentencePinyin(subtitleText.plain) : ""
                        color: "#e6ffffff"
                        style: Text.Outline
                        styleColor: "black"
                        font.pixelSize: Math.max(15, subtitleText.font.pixelSize * 0.42)
                        font.weight: Font.Medium
                    }
                    Text {
                        id: subtitleText
                        objectName: "subtitle"
                        property string plain: backend.convertScript(player.subtitle, backend.subtitleScript)
                        property var parsed: { backend.statusRevision; return backend.tokenize(plain) }
                        property point lastMouse
                        width: parent.width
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
                        font.pixelSize: Math.max(24, videoArea.height * 0.06)
                        font.family: Theme.hanFont(backend.subtitleScript)
                    }
                }

                Text {
                    visible: !backend.dictionaryReady
                    anchors { top: parent.top; left: parent.left; margins: 12 }
                    text: backend.dictionaryMessage
                    color: "white"
                    font.pixelSize: 13
                    Rectangle { anchors { fill: parent; margins: -6 } z: -1; color: "#b0000000"; radius: 4 }
                }

                Rectangle {  // result of the last card export; stays a few seconds
                    visible: backend.exportMessage !== "" && (backend.exportingCard || hideTimer.running)
                    anchors { right: parent.right; top: parent.top; margins: 14 }
                    width: Math.min(toast.implicitWidth + 24, parent.width - 28)
                    height: toast.implicitHeight + 16
                    radius: Theme.radius
                    color: Theme.surface
                    border.color: Theme.line
                    Text {
                        id: toast
                        anchors.centerIn: parent
                        width: Math.min(implicitWidth, parent.width - 24)
                        wrapMode: Text.WordWrap
                        text: backend.exportMessage
                        color: Theme.ink
                        font.pixelSize: 13
                        onTextChanged: hideTimer.restart()
                    }
                    Timer { id: hideTimer; interval: 4000 }
                }
            }

            SidePanel {
                id: sidePanel
                visible: !playerWindow.fullscreen && shown
                property bool shown: !playerWindow.narrow
                Layout.fillHeight: true
                Layout.preferredWidth: 340
                position: player.position
                script: backend.subtitleScript
                onSeekRequested: seconds => player.seekTo(seconds)
                onNextOneUnknownRequested: playerWindow.nextOneUnknown()
            }
        }

        Rectangle {  // controls
            visible: !playerWindow.fullscreen
            Layout.fillWidth: true
            Layout.preferredHeight: 88
            color: Theme.bg
            Rectangle { width: parent.width; height: 1; color: Theme.line }

            ColumnLayout {
                anchors { fill: parent; leftMargin: 16; rightMargin: 16; topMargin: 10; bottomMargin: 10 }
                spacing: 6

                SeekBar {
                    Layout.fillWidth: true
                    position: player.position
                    duration: player.duration
                    marks: backend.videoStats.oneUnknownLines || []
                    onSeekRequested: seconds => player.seekTo(seconds)
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    AppButton { kind: "ghost"; iconName: "prev"; Accessible.name: "Legenda anterior"
                                ToolTip.visible: hovered; ToolTip.text: "Legenda anterior (←)"; onClicked: player.subSeekPrevious() }
                    AppButton { kind: "secondary"; iconName: player.paused ? "play" : "pause"; Accessible.name: player.paused ? "Tocar" : "Pausar"
                                onClicked: player.togglePause() }
                    AppButton { kind: "ghost"; iconName: "next"; Accessible.name: "Próxima legenda"
                                ToolTip.visible: hovered; ToolTip.text: "Próxima legenda (→)"; onClicked: player.subSeekNext() }
                    Text {
                        Layout.leftMargin: 6
                        visible: playerWindow.width > 560
                        textFormat: Text.StyledText
                        text: "<font color='" + Theme.ink + "'>" + formatTime(player.position) + "</font> / " + formatTime(player.duration)
                        color: Theme.muted
                        font.pixelSize: 13
                    }
                    Item { Layout.fillWidth: true }

                    ComboBox {
                        id: trackBox
                        visible: playerWindow.width > 720
                        Layout.preferredWidth: playerWindow.narrow ? 150 : 200
                        Layout.preferredHeight: 40
                        model: player.subtitleTracks
                        textRole: "label"
                        valueRole: "id"
                        displayText: count ? currentText : "Sem legenda"
                        currentIndex: player.subtitleTracks.findIndex(t => t.selected)
                        onActivated: player.selectSubtitle(currentValue)
                        ToolTip.visible: hovered
                        ToolTip.text: "Faixa de legenda"
                    }
                    AppButton { kind: "ghost"; iconName: "subtitles"; Accessible.name: "Abrir arquivo de legenda"
                                ToolTip.visible: hovered; ToolTip.text: "Abrir arquivo de legenda"; onClicked: subtitleDialog.open() }
                    ComboBox {
                        visible: !playerWindow.narrow
                        Layout.preferredWidth: 196
                        Layout.preferredHeight: 40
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
                    AppButton { kind: backend.showPinyin ? "primary" : "secondary"; text: "Pinyin"; shortcutHint: "P"
                                onClicked: backend.setShowPinyin(!backend.showPinyin) }
                    AppButton { kind: sidePanel.shown ? "secondary" : "ghost"; iconName: "panel"; Accessible.name: "Painel lateral"
                                ToolTip.visible: hovered; ToolTip.text: "Legendas e estatísticas (L)"; onClicked: sidePanel.shown = !sidePanel.shown }
                    AppButton { kind: "ghost"; iconName: "fullscreen"; Accessible.name: "Tela cheia"
                                ToolTip.visible: hovered; ToolTip.text: "Tela cheia (F)"; onClicked: playerWindow.toggleFullscreen() }
                }
            }
        }
    }

    WordPopup {
        id: wordPopup
        script: backend.subtitleScript
        anchorItem: subtitleBox
        onExportRequested: playerWindow.exportCard()
    }

    FileDialog {
        id: subtitleDialog
        title: "Escolha a legenda"
        nameFilters: ["Legendas (*.srt *.ass *.ssa *.vtt)", "Todos os arquivos (*)"]
        onAccepted: player.addSubtitle(selectedFile)
    }
}
