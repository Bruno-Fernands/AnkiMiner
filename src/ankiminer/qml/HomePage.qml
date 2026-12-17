import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: home
    signal openFileRequested()
    signal openMediaRequested(var media)
    signal libraryRequested()

    readonly property var act: { backend.hoursWatched; backend.cardsMade; return backend.activity() }

    function hours(seconds) { return (seconds / 3600).toLocaleString(Qt.locale("en_US"), "f", 1) + " h" }
    function number(n) { return Number(n).toLocaleString(Qt.locale("en_US"), "f", 0) }

    component Metric: Card {
        property string label
        property string value
        property string hint
        property string strong: ""  // first words of the hint, in the accent colour
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        implicitHeight: 104
        Column {
            anchors { fill: parent; margins: 16; leftMargin: 18 }
            spacing: 2
            Text { text: label; color: Theme.muted; font.pixelSize: 13; font.weight: Font.Medium }
            Text { text: value; color: Theme.ink; font.family: Theme.fontHeading; font.pixelSize: 30; font.weight: Theme.headingWeight; topPadding: 2 }
            Text {
                width: parent.width
                elide: Text.ElideRight
                textFormat: Text.StyledText
                color: Theme.faint
                font.pixelSize: 12
                text: (strong ? '<b><font color="' + Theme.accent + '">' + strong + "</font></b> " : "") + hint
            }
        }
    }

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 22

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 24
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 8
                PageTitle { text: "Home"; Layout.fillWidth: true }
                AppField {
                    id: youtubeField
                    objectName: "youtubeField"
                    Layout.preferredWidth: 340
                    iconName: "link"
                    placeholderText: backend.youtubeBusy ? "Fetching the video…" : "Paste a YouTube link and press Enter"
                    enabled: !backend.youtubeBusy
                    onAccepted: backend.openYoutube(text)
                    Connections { target: backend; function onYoutubeReady() { youtubeField.clear() } }
                }
                AppButton { kind: "primary"; iconName: "play"; text: "Open video"; onClicked: home.openFileRequested() }
            }
            Text {
                visible: backend.youtubeMessage !== ""
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                Layout.topMargin: -12
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignRight
                wrapMode: Text.WordWrap
                text: backend.youtubeMessage
                color: Theme.muted
                font.pixelSize: 13
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 14
                Metric {
                    label: "Known words"; value: home.number(backend.knownWords)
                    hint: "interval ≥ " + backend.knownIntervalDays + " days" + (backend.ignoredWords ? " · " + backend.ignoredWords + " ignored" : "")
                }
                Metric { label: "Learning"; value: home.number(backend.learningWords); hint: "includes cards not studied yet" }
                Metric { label: "Hours in the player"; value: home.hours(backend.hoursWatched * 3600); strong: home.hours(home.act.weekSeconds); hint: "this week" }
                Metric { label: "Cards made"; value: home.number(backend.cardsMade); strong: String(home.act.weekCards); hint: "this week" }
            }

            Card {  // what to do when Anki is missing
                visible: !backend.ankiConnected
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                implicitHeight: warn.implicitHeight + 28
                border.color: Theme.alpha(Theme.unknown, 0.5)
                Text {
                    id: warn
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 16 }
                    wrapMode: Text.WordWrap
                    color: Theme.ink
                    font.pixelSize: 13
                    text: "Couldn't find AnkiConnect at " + backend.ankiUrl
                          + ". Open Anki with the AnkiConnect add-on (code 2055492159) to read your words and make cards."
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 12
                SectionLabel {
                    Layout.fillWidth: true
                    text: "Continue watching"
                    note: backend.library.length > 3 ? "see library →" : ""
                    noteIsLink: true
                    onNoteClicked: home.libraryRequested()
                }
                GridLayout {
                    visible: backend.library.length > 0
                    Layout.fillWidth: true
                    columns: 3
                    columnSpacing: 14
                    rowSpacing: 14
                    Repeater {
                        model: backend.library.slice(0, 3)
                        MediaCard {
                            required property var modelData
                            media: modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            Layout.alignment: Qt.AlignTop
                            onOpenRequested: home.openMediaRequested(modelData)
                        }
                    }
                    Repeater {  // keep three columns when fewer videos
                        model: Math.max(0, 3 - backend.library.length)
                        Item { Layout.fillWidth: true; Layout.preferredWidth: 1 }
                    }
                }
                Card {
                    visible: backend.library.length === 0
                    Layout.fillWidth: true
                    implicitHeight: 120
                    Column {
                        anchors.centerIn: parent
                        spacing: 6
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "No videos yet"; color: Theme.ink; font.pixelSize: 15; font.weight: Font.DemiBold }
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Open a video from your computer or paste a YouTube link. It shows up here so you can pick up where you left off."
                               color: Theme.muted; font.pixelSize: 13 }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                Layout.bottomMargin: 24
                spacing: 14

                Card {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1.15
                    Layout.alignment: Qt.AlignTop
                    implicitHeight: activity.implicitHeight + 34
                    ColumnLayout {
                        id: activity
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 18; topMargin: 16 }
                        spacing: 12
                        SectionLabel { Layout.fillWidth: true; text: "Activity"; note: "last 6 months" }
                        Heatmap { days: home.act.days; Layout.alignment: Qt.AlignLeft }
                        Text {
                            textFormat: Text.StyledText
                            color: Theme.muted
                            font.pixelSize: 12
                            text: '<b><font color="' + Theme.ink + '">' + home.hours(home.act.totalSeconds) + "</font></b> watched &nbsp;&nbsp; "
                                  + '<b><font color="' + Theme.ink + '">' + home.act.totalCards + "</font></b> cards &nbsp;&nbsp; "
                                  + '<b><font color="' + Theme.ink + '">' + home.act.streak + (home.act.streak === 1 ? " day" : " days") + "</font></b> in a row"
                        }
                    }
                }

                Card {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    implicitHeight: unknownCol.implicitHeight + 34
                    ColumnLayout {
                        id: unknownCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 18; topMargin: 16 }
                        spacing: 0
                        SectionLabel { Layout.fillWidth: true; Layout.bottomMargin: 6; text: "Most frequent unknown words"; note: "in your library" }
                        Text {
                            visible: backend.libraryUnknown.length === 0
                            Layout.topMargin: 8
                            text: "They show up here once you open videos with subtitles."
                            color: Theme.faint
                            font.pixelSize: 13
                        }
                        Repeater {
                            model: backend.libraryUnknown.slice(0, 5)
                            RowLayout {
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true
                                Layout.preferredHeight: 38
                                spacing: 12
                                Text { text: backend.convertScript(modelData.word, backend.subtitleScript); color: Theme.unknown
                                       font.family: Theme.hanFont(backend.subtitleScript); font.pixelSize: 19; Layout.preferredWidth: 96 }
                                Text { text: modelData.pinyin; color: Theme.accent; font.pixelSize: 13; Layout.fillWidth: true; elide: Text.ElideRight }
                                Text { text: modelData.count + "×"; color: Theme.faint; font.pixelSize: 12 }
                            }
                        }
                    }
                }
            }
        }
    }
}
