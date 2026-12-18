import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 1280
    height: 800
    minimumWidth: 960
    minimumHeight: 600
    visible: true
    title: "AnkiMiner"
    color: Theme.bg
    font.family: Theme.fontUi
    // the stock controls still in use (combo boxes, spin boxes, check boxes) follow the theme too
    Material.theme: Theme.dark ? Material.Dark : Material.Light
    Material.accent: Theme.accent
    Material.background: Theme.surface
    Material.foreground: Theme.ink
    Material.primary: Theme.accent

    property string page: "home"

    function openPlayer(url, extra) {  // also used by tests
        return playerComponent.createObject(win, Object.assign({ source: url }, extra || {}))
    }

    function openMedia(media) {
        if (media.kind === "youtube")
            backend.openYoutube(media.key)
        else
            openPlayer("file://" + media.key.split("/").map(encodeURIComponent).join("/"), { mediaKind: "file" })
    }

    Connections {
        target: backend
        function onYoutubeReady(media) {
            win.openPlayer(media.video, { audioUrl: media.audio, subtitleFiles: media.subtitles, mediaTitle: media.title,
                                          mediaKey: media.page, mediaKind: "youtube" })
        }
    }

    component NavItem: Rectangle {
        id: nav
        required property string pageId
        required property string label
        required property string iconName
        readonly property bool current: win.page === pageId
        Layout.fillWidth: true
        implicitHeight: 38
        radius: 8
        color: current ? Theme.surface2 : navHover.hovered ? Theme.alpha(Theme.ink, 0.04) : "transparent"
        RowLayout {
            anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
            spacing: 12
            Icon { glyph: nav.iconName; color: nav.current ? Theme.accent : Theme.muted }
            Text { text: nav.label; color: nav.current ? Theme.ink : Theme.muted; font.pixelSize: 14; font.weight: Font.Medium; Layout.fillWidth: true }
        }
        HoverHandler { id: navHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: win.page = nav.pageId }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {  // sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: 224
            color: Theme.side
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.line }

            ColumnLayout {
                anchors { fill: parent; margins: 14; topMargin: 20; rightMargin: 15 }
                spacing: 2

                RowLayout {
                    Layout.leftMargin: 8
                    Layout.bottomMargin: 22
                    spacing: 10
                    Rectangle {
                        width: 28; height: 28
                        radius: Theme.dark ? 8 : 3
                        color: Theme.dark ? Theme.accent : Theme.unknown  // light theme: a red seal
                        Text { anchors.centerIn: parent; text: "矿"; color: Theme.dark ? Theme.accentInk : Theme.surface
                               font.family: Theme.fontHan; font.pixelSize: 15; font.bold: true }
                    }
                    Text { text: "AnkiMiner"; color: Theme.ink; font.pixelSize: 15; font.weight: Font.DemiBold }
                }

                NavItem { pageId: "home"; label: "Home"; iconName: "home" }
                NavItem { pageId: "library"; label: "Library"; iconName: "library" }
                NavItem { pageId: "stats"; label: "Statistics"; iconName: "chart" }
                NavItem { pageId: "settings"; label: "Settings"; iconName: "settings" }

                Item { Layout.fillHeight: true }

                Card {  // Anki status; click to sync
                    Layout.fillWidth: true
                    implicitHeight: ankiCol.implicitHeight + 20
                    color: ankiHover.hovered && backend.ankiConnected ? Theme.surface2 : Theme.surface
                    RowLayout {
                        anchors { fill: parent; margins: 10 }
                        spacing: 10
                        Rectangle {
                            Layout.alignment: Qt.AlignTop
                            Layout.topMargin: 5
                            width: 8; height: 8; radius: 4
                            color: backend.ankiConnected ? "#3fcf7a" : "#f04848"
                            border.width: 3
                            border.color: Theme.alpha(color, 0.18)
                        }
                        ColumnLayout {
                            id: ankiCol
                            Layout.fillWidth: true
                            spacing: 1
                            Text { text: backend.ankiConnected ? "Anki connected" : "Anki disconnected"; color: Theme.ink; font.pixelSize: 13; font.weight: Font.Medium }
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                maximumLineCount: 3
                                elide: Text.ElideRight
                                color: Theme.muted
                                font.pixelSize: 12
                                text: backend.syncing ? "reading cards…" : backend.syncMessage || (backend.ankiConnected ? "click to sync" : "open Anki")
                            }
                        }
                        Icon { visible: backend.ankiConnected; glyph: "sync"; color: Theme.faint; sourceSize: Qt.size(14, 14); Layout.alignment: Qt.AlignTop
                               RotationAnimator on rotation { running: backend.syncing; from: 0; to: 360; duration: 900; loops: Animation.Infinite } }
                    }
                    HoverHandler { id: ankiHover; cursorShape: backend.ankiConnected ? Qt.PointingHandCursor : Qt.ArrowCursor }
                    TapHandler { enabled: backend.ankiConnected && !backend.syncing; onTapped: backend.syncAnki() }
                }
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: ["home", "library", "stats", "settings"].indexOf(win.page)
            HomePage {
                onOpenFileRequested: videoDialog.open()
                onOpenMediaRequested: media => win.openMedia(media)
                onLibraryRequested: win.page = "library"
            }
            LibraryPage { onOpenMediaRequested: media => win.openMedia(media) }
            StatsPage { onOpenMediaRequested: media => win.openMedia(media) }
            SettingsPage {}
        }
    }

    FileDialog {
        id: videoDialog
        objectName: "videoDialog"
        title: "Choose a video"
        nameFilters: ["Videos (*.mp4 *.mkv *.webm *.avi *.mov *.m4v *.ts *.flv)", "All files (*)"]
        onAccepted: win.openPlayer(selectedFile, { mediaKind: "file" })
    }

    Component {
        id: playerComponent
        Player {}
    }
}
