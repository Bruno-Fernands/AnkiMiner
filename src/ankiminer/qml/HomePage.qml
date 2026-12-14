import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: home
    signal openFileRequested()
    signal openMediaRequested(var media)
    signal libraryRequested()

    readonly property var act: { backend.hoursWatched; backend.cardsMade; return backend.activity() }

    function hours(seconds) { return (seconds / 3600).toLocaleString(Qt.locale("pt_BR"), "f", 1) + " h" }
    function number(n) { return Number(n).toLocaleString(Qt.locale("pt_BR"), "f", 0) }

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
                PageTitle { text: "Início"; Layout.fillWidth: true }
                AppField {
                    id: youtubeField
                    objectName: "youtubeField"
                    Layout.preferredWidth: 340
                    iconName: "link"
                    placeholderText: backend.youtubeBusy ? "Buscando o vídeo…" : "Cole um link do YouTube e aperte Enter"
                    enabled: !backend.youtubeBusy
                    onAccepted: backend.openYoutube(text)
                    Connections { target: backend; function onYoutubeReady() { youtubeField.clear() } }
                }
                AppButton { kind: "primary"; iconName: "play"; text: "Abrir vídeo"; onClicked: home.openFileRequested() }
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
                    label: "Palavras conhecidas"; value: home.number(backend.knownWords)
                    hint: "intervalo ≥ " + backend.knownIntervalDays + " dias" + (backend.ignoredWords ? " · " + backend.ignoredWords + " ignoradas" : "")
                }
                Metric { label: "Aprendendo"; value: home.number(backend.learningWords); hint: "inclui cartas ainda não estudadas" }
                Metric { label: "Horas no player"; value: home.hours(backend.hoursWatched * 3600); strong: home.hours(home.act.weekSeconds); hint: "esta semana" }
                Metric { label: "Cartas criadas"; value: home.number(backend.cardsMade); strong: String(home.act.weekCards); hint: "esta semana" }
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
                    text: "Não encontrei o AnkiConnect em " + backend.ankiUrl
                          + ". Abra o Anki com o add-on AnkiConnect (código 2055492159) para ler suas palavras e criar cartas."
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 12
                SectionLabel {
                    Layout.fillWidth: true
                    text: "Continuar"
                    note: backend.library.length > 3 ? "ver biblioteca →" : ""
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
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Nenhum vídeo ainda"; color: Theme.ink; font.pixelSize: 15; font.weight: Font.DemiBold }
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Abra um vídeo do computador ou cole um link do YouTube. Ele aparece aqui para você continuar de onde parou."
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
                        SectionLabel { Layout.fillWidth: true; text: "Atividade"; note: "últimos 6 meses" }
                        Heatmap { days: home.act.days; Layout.alignment: Qt.AlignLeft }
                        Text {
                            textFormat: Text.StyledText
                            color: Theme.muted
                            font.pixelSize: 12
                            text: '<b><font color="' + Theme.ink + '">' + home.hours(home.act.totalSeconds) + "</font></b> assistidas &nbsp;&nbsp; "
                                  + '<b><font color="' + Theme.ink + '">' + home.act.totalCards + "</font></b> cartas &nbsp;&nbsp; "
                                  + '<b><font color="' + Theme.ink + '">' + home.act.streak + (home.act.streak === 1 ? " dia" : " dias") + "</font></b> seguidos"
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
                        SectionLabel { Layout.fillWidth: true; Layout.bottomMargin: 6; text: "Desconhecidas que mais aparecem"; note: "na sua biblioteca" }
                        Text {
                            visible: backend.libraryUnknown.length === 0
                            Layout.topMargin: 8
                            text: "Aparecem aqui depois que você abrir vídeos com legenda."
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
