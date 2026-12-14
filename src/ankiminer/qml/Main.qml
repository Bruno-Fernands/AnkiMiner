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
            BusyIndicator { running: backend.syncing; visible: running; Layout.preferredHeight: 28; Layout.preferredWidth: 28 }
            ToolButton {
                text: "Sincronizar Anki"
                enabled: backend.ankiConnected && !backend.syncing
                onClicked: backend.syncAnki()
            }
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
            columns: 4
            columnSpacing: 16
            rowSpacing: 16

            StatCard {
                label: "Palavras conhecidas"
                value: backend.knownWords
                hint: "intervalo ≥ " + backend.knownIntervalDays + " dias"
            }
            StatCard {
                label: "Aprendendo"
                value: backend.learningWords
                hint: backend.newWords + " ainda novas no Anki"
            }
            StatCard { label: "Horas no player"; value: backend.hoursWatched.toFixed(1) }
            StatCard { label: "Cartas criadas"; value: backend.cardsMade }
        }

        Label {
            visible: backend.syncMessage !== ""
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            opacity: 0.7
            text: backend.syncMessage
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
        objectName: "settingsDialog"
        anchors.centerIn: parent
        width: 480
        modal: true
        title: "Configurações"
        onAboutToShow: {
            urlField.text = backend.ankiUrl
            queryField.text = backend.ankiQuery
            fieldsField.text = backend.ankiWordFields
            daysField.value = backend.knownIntervalDays
        }
        onAccepted: backend.saveSettings(urlField.text, queryField.text, fieldsField.text, daysField.value)

        footer: DialogButtonBox {
            Button { text: "Cancelar"; flat: true; DialogButtonBox.buttonRole: DialogButtonBox.RejectRole }
            Button { text: "Salvar"; flat: true; DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole }
        }

        ColumnLayout {
            anchors.fill: parent
            spacing: 12

            TextField { id: urlField; Layout.fillWidth: true; placeholderText: "Endereço do AnkiConnect" }
            TextField { id: queryField; Layout.fillWidth: true; placeholderText: "Busca do Anki, ex.: deck:Chines" }
            TextField {
                id: fieldsField
                Layout.fillWidth: true
                placeholderText: "Campos com a palavra, em ordem de prioridade"
            }
            Label { text: "Conhecida a partir de quantos dias de intervalo" }
            SpinBox { id: daysField; from: 1; to: 3650; editable: true }
        }
    }
}
