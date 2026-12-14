import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 960
    height: 600
    visible: true
    title: "AnkiMiner"
    Material.theme: Material.Dark
    Material.accent: Material.Teal

    component StatCard: Pane {
        property string label
        property string value
        property string hint: ""
        Layout.fillWidth: true
        Layout.preferredWidth: 1  // equal widths inside the grid
        Layout.preferredHeight: 130
        Material.background: "#2a2a32"
        Material.elevation: 2
        Material.roundedScale: Material.MediumScale

        ColumnLayout {
            anchors.fill: parent
            Label { text: label; opacity: 0.7 }
            Label { text: value; font.pixelSize: 34; font.bold: true }
            Label { text: hint; opacity: 0.5; font.pixelSize: 12; visible: hint !== "" }
        }
    }

    header: ToolBar {
        Material.background: "#24242b"
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 8
            spacing: 8

            Label { text: "AnkiMiner"; font.pixelSize: 20; font.bold: true }
            Item { Layout.fillWidth: true }
            Rectangle {
                width: 10; height: 10; radius: 5
                color: backend.ankiConnected ? "#4caf50" : "#f44336"
            }
            Label {
                text: backend.ankiConnected ? "Anki conectado (AnkiConnect v" + backend.ankiVersion + ")"
                                            : "Anki desconectado"
            }
            ToolButton { text: "Configurações"; onClicked: settingsDialog.open() }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 24

        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: 16
            rowSpacing: 16

            StatCard { label: "Palavras conhecidas"; value: "—"; hint: "vem do Anki na fase 1" }
            StatCard { label: "Horas no player"; value: backend.hoursWatched.toFixed(1) }
            StatCard { label: "Cartas criadas"; value: backend.cardsMade }
        }

        Label {
            visible: !backend.ankiConnected
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            opacity: 0.7
            text: "Não encontrei o AnkiConnect em " + backend.ankiUrl
                  + ". Abra o Anki com o add-on AnkiConnect (código 2055492159) instalado."
        }

        Item { Layout.fillHeight: true }

        Button {
            text: "Abrir player"
            highlighted: true
            font.pixelSize: 18
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 240
            Layout.preferredHeight: 64
            onClicked: playerNotice.open()
        }

        Item { Layout.fillHeight: true }
    }

    Dialog {
        id: playerNotice
        anchors.centerIn: parent
        title: "Player"
        standardButtons: Dialog.Ok
        Label { text: "O player chega na fase 2." }
    }

    Dialog {
        id: settingsDialog
        anchors.centerIn: parent
        width: 480
        modal: true
        title: "Configurações"
        standardButtons: Dialog.Save | Dialog.Cancel
        onAboutToShow: urlField.text = backend.ankiUrl
        onAccepted: backend.saveSettings(urlField.text)

        ColumnLayout {
            anchors.fill: parent
            Label { text: "Endereço do AnkiConnect" }
            TextField { id: urlField; Layout.fillWidth: true; placeholderText: "http://127.0.0.1:8765" }
        }
    }
}
