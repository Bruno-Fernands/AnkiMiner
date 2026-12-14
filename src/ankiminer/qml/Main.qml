import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Dialogs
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
                      + (backend.ignoredWords ? " · " + backend.ignoredWords + " ignoradas" : "")
            }
            StatCard {
                label: "Aprendendo"
                value: backend.learningWords
                hint: "inclui cartas ainda não estudadas"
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
            text: "Abrir vídeo do computador"
            highlighted: true
            font.pixelSize: 18
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 320
            Layout.preferredHeight: 64
            onClicked: videoDialog.open()
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 560
            Layout.maximumWidth: 560
            TextField {
                id: youtubeField
                objectName: "youtubeField"
                Layout.fillWidth: true
                placeholderText: "Ou cole um link do YouTube"
                enabled: !backend.youtubeBusy
                onAccepted: backend.openYoutube(text)
            }
            Button {
                text: "Abrir"
                enabled: youtubeField.text.trim() !== "" && !backend.youtubeBusy
                onClicked: backend.openYoutube(youtubeField.text)
            }
            BusyIndicator { running: backend.youtubeBusy; visible: running; Layout.preferredHeight: 32; Layout.preferredWidth: 32 }
        }
        Label {
            visible: backend.youtubeMessage !== ""
            Layout.alignment: Qt.AlignHCenter
            Layout.maximumWidth: 560
            wrapMode: Text.WordWrap
            opacity: 0.7
            text: backend.youtubeMessage
        }

        Item { Layout.fillHeight: true }
    }

    FileDialog {
        id: videoDialog
        objectName: "videoDialog"
        title: "Escolha um vídeo"
        nameFilters: ["Vídeos (*.mp4 *.mkv *.webm *.avi *.mov *.m4v *.ts *.flv)", "Todos os arquivos (*)"]
        onAccepted: win.openPlayer(selectedFile)
    }

    FileDialog {
        id: dictionaryDialog
        title: "Escolha um dicionário do Yomitan"
        nameFilters: ["Dicionários do Yomitan (*.zip)", "Todos os arquivos (*)"]
        onAccepted: backend.importDictionary(selectedFile)
    }

    Component {
        id: playerComponent
        Player {}
    }

    function openPlayer(url, extra) {  // also used by tests
        return playerComponent.createObject(win, Object.assign({ source: url }, extra || {}))
    }

    Connections {
        target: backend
        function onYoutubeReady(media) {
            win.openPlayer(media.video, { audioUrl: media.audio, subtitleFiles: media.subtitles, mediaTitle: media.title })
            youtubeField.clear()
        }
    }

    Dialog {
        id: settingsDialog
        objectName: "settingsDialog"
        anchors.centerIn: parent
        width: Math.min(640, win.width - 40)
        height: Math.min(implicitHeight, win.height - 40)
        modal: true
        title: "Configurações"

        onAboutToShow: {
            urlField.text = backend.ankiUrl
            daysField.value = backend.knownIntervalDays
            sourcesModel.clear()
            for (const src of backend.ankiNoteFields)
                sourcesModel.append({ noteType: src.note_type, field: src.field })
            const card = backend.cardSettings
            cardNoteType = card.note_type
            cardDeck = card.deck
            cardVoice = card.voice
            cardFieldItems = Object.assign({}, card.field_items)
            cardNoteFields = []
            if (cardNoteType) backend.requestFields(cardNoteType)
            backend.loadNoteTypes()
        }
        property string cardNoteType
        property string cardDeck
        property string cardVoice
        property var cardFieldItems: ({})  // Anki field -> what the app puts in it
        property var cardNoteFields: []
        Connections {
            target: backend
            function onFieldsReady(noteTypeName, fieldNames) {
                if (noteTypeName === settingsDialog.cardNoteType) settingsDialog.cardNoteFields = fieldNames
            }
        }
        onAccepted: {
            const sources = []
            for (let i = 0; i < sourcesModel.count; i++)
                sources.push({ note_type: sourcesModel.get(i).noteType, field: sourcesModel.get(i).field })
            backend.saveSettings(urlField.text, sources, daysField.value,
                                 { note_type: cardNoteType, deck: cardDeck, field_items: cardFieldItems, voice: cardVoice })
        }

        footer: DialogButtonBox {
            Button { text: "Cancelar"; flat: true; DialogButtonBox.buttonRole: DialogButtonBox.RejectRole }
            Button { text: "Salvar"; flat: true; DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole }
        }

        ListModel { id: sourcesModel }

        ScrollView {
            anchors.fill: parent
            contentWidth: availableWidth

            ColumnLayout {
                width: parent.width
                spacing: 12

                TextField { id: urlField; Layout.fillWidth: true; Layout.topMargin: 8; placeholderText: "Endereço do AnkiConnect" }

                Label { text: "Palavras que você estuda"; font.bold: true; Layout.topMargin: 8 }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    opacity: 0.7
                    text: backend.noteTypes.length ? "Escolha o tipo de nota e o campo onde fica a palavra."
                                                   : "Abra o Anki para listar os tipos de nota."
                }

                Repeater {
                    model: sourcesModel

                    RowLayout {
                        id: row
                        required property int index
                        required property string noteType
                        required property string field
                        property var fields: []
                        Layout.fillWidth: true

                        Component.onCompleted: if (noteType) backend.requestFields(noteType)

                        Connections {
                            target: backend
                            function onFieldsReady(noteTypeName, fieldNames) {
                                if (noteTypeName === row.noteType) row.fields = fieldNames
                            }
                        }

                        ComboBox {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 3
                            model: backend.noteTypes
                            currentIndex: backend.noteTypes.indexOf(row.noteType)
                            displayText: currentIndex < 0 ? (row.noteType || "Escolha o tipo de nota") : currentText
                            onActivated: {
                                sourcesModel.setProperty(row.index, "noteType", currentText)
                                sourcesModel.setProperty(row.index, "field", "")
                                row.fields = []
                                backend.requestFields(currentText)
                            }
                        }
                        ComboBox {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 2
                            model: row.fields
                            currentIndex: row.fields.indexOf(row.field)
                            displayText: currentIndex < 0 ? (row.field || "Escolha o campo") : currentText
                            onActivated: sourcesModel.setProperty(row.index, "field", currentText)
                        }
                        ToolButton {
                            text: "✕"
                            Accessible.name: "Remover"
                            onClicked: sourcesModel.remove(row.index)
                        }
                    }
                }

                Button {
                    text: "+ Adicionar tipo de nota"
                    flat: true
                    onClicked: sourcesModel.append({ noteType: "", field: "" })
                }

                Label { text: "Conhecida a partir de quantos dias de intervalo"; Layout.topMargin: 8 }
                SpinBox { id: daysField; from: 1; to: 3650; editable: true }

                Label { text: "Cartas novas"; font.bold: true; Layout.topMargin: 16 }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    opacity: 0.7
                    text: "Para onde vão as cartas criadas no player (tecla E) e o que vai em cada campo."
                }
                RowLayout {
                    Layout.fillWidth: true
                    ComboBox {
                        Layout.fillWidth: true
                        model: backend.noteTypes
                        currentIndex: backend.noteTypes.indexOf(settingsDialog.cardNoteType)
                        displayText: currentIndex < 0 ? (settingsDialog.cardNoteType || "Tipo de nota") : currentText
                        onActivated: {
                            settingsDialog.cardNoteType = currentText
                            settingsDialog.cardFieldItems = {}
                            settingsDialog.cardNoteFields = []
                            backend.requestFields(currentText)
                        }
                    }
                    ComboBox {
                        Layout.fillWidth: true
                        model: backend.decks
                        currentIndex: backend.decks.indexOf(settingsDialog.cardDeck)
                        displayText: currentIndex < 0 ? (settingsDialog.cardDeck || "Baralho") : currentText
                        onActivated: settingsDialog.cardDeck = currentText
                    }
                }
                GridLayout {
                    Layout.fillWidth: true
                    visible: settingsDialog.cardNoteType !== ""
                    columns: 2
                    columnSpacing: 12
                    Repeater {
                        model: settingsDialog.cardNoteFields
                        delegate: RowLayout {
                            id: fieldRow
                            required property string modelData  // Anki field name
                            readonly property var items: [
                                { value: "", text: "—" },
                                { value: "word", text: "Palavra" },
                                { value: "reading", text: "Pinyin da palavra" },
                                { value: "definition", text: "Definição" },
                                { value: "frequency", text: "Frequência" },
                                { value: "sentence", text: "Frase" },
                                { value: "sentence_pinyin", text: "Pinyin da frase" },
                                { value: "sentence_audio", text: "Áudio da frase" },
                                { value: "word_audio", text: "Áudio da palavra" },
                                { value: "picture", text: "Imagem" }
                            ]
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1  // both columns the same width
                            Label { text: fieldRow.modelData; elide: Text.ElideRight; Layout.preferredWidth: 100 }
                            ComboBox {
                                Layout.fillWidth: true
                                model: fieldRow.items
                                textRole: "text"
                                valueRole: "value"
                                currentIndex: Math.max(0, fieldRow.items.findIndex(i => i.value === (settingsDialog.cardFieldItems[fieldRow.modelData] || "")))
                                onActivated: {
                                    const f = Object.assign({}, settingsDialog.cardFieldItems)
                                    if (currentValue) f[fieldRow.modelData] = currentValue
                                    else delete f[fieldRow.modelData]
                                    settingsDialog.cardFieldItems = f
                                }
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: Object.values(settingsDialog.cardFieldItems).includes("word_audio")
                    Label { text: "Voz do áudio da palavra" }
                    ComboBox {
                        id: voiceBox
                        // edge-tts Mandarin voices (Microsoft's online text-to-speech)
                        readonly property var voices: [
                            { value: "zh-CN-XiaoxiaoNeural", text: "Xiaoxiao · China · feminina" },
                            { value: "zh-CN-XiaoyiNeural", text: "Xiaoyi · China · feminina" },
                            { value: "zh-CN-YunxiNeural", text: "Yunxi · China · masculina" },
                            { value: "zh-CN-YunjianNeural", text: "Yunjian · China · masculina" },
                            { value: "zh-CN-YunyangNeural", text: "Yunyang · China · masculina" },
                            { value: "zh-TW-HsiaoChenNeural", text: "HsiaoChen · Taiwan · feminina" },
                            { value: "zh-TW-HsiaoYuNeural", text: "HsiaoYu · Taiwan · feminina" },
                            { value: "zh-TW-YunJheNeural", text: "YunJhe · Taiwan · masculina" }
                        ]
                        Layout.fillWidth: true
                        model: voices
                        textRole: "text"
                        valueRole: "value"
                        currentIndex: Math.max(0, voices.findIndex(v => v.value === settingsDialog.cardVoice))
                        onActivated: settingsDialog.cardVoice = currentValue
                    }
                }

                Label { text: "Dicionários"; font.bold: true; Layout.topMargin: 16 }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    opacity: 0.7
                    text: "Marque os que aparecem no pop-up. Mudanças aqui valem na hora. Aceita dicionários do Yomitan (.zip), de definições ou de frequência."
                }

                Repeater {
                    model: backend.dictionaries

                    RowLayout {
                        required property var modelData
                        Layout.fillWidth: true

                        CheckBox {
                            checked: modelData.enabled
                            onToggled: backend.setDictionaryEnabled(modelData.id, checked)
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            Label { text: modelData.title; elide: Text.ElideRight; Layout.fillWidth: true }
                            Label {
                                opacity: 0.6
                                font.pixelSize: 12
                                text: [modelData.terms ? modelData.terms.toLocaleString(Qt.locale(), "f", 0) + " definições" : "",
                                       modelData.frequencies ? modelData.frequencies.toLocaleString(Qt.locale(), "f", 0) + " frequências" : ""]
                                      .filter(x => x).join(" · ") + (modelData.builtin ? " · embutido" : "")
                            }
                        }
                        ToolButton {
                            visible: !modelData.builtin
                            text: "✕"
                            Accessible.name: "Remover " + modelData.title
                            onClicked: backend.removeDictionary(modelData.id)
                        }
                    }
                }

                RowLayout {
                    Button {
                        text: "+ Importar dicionário…"
                        flat: true
                        enabled: !backend.importingDictionary
                        onClicked: dictionaryDialog.open()
                    }
                    BusyIndicator { running: backend.importingDictionary; visible: running; Layout.preferredHeight: 32; Layout.preferredWidth: 32 }
                }
                Label {
                    visible: backend.dictionaryMessage !== ""
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    opacity: 0.7
                    text: backend.dictionaryMessage
                }
            }
        }
    }
}
