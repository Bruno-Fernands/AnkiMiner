import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Settings as a page with tabs. Anki and card choices are saved with the button; dictionaries and the theme
// apply at once.
Item {
    id: settings
    objectName: "settingsPage"
    property int tab: 0
    property string cardNoteType
    property string cardDeck
    property string cardVoice
    property var cardFieldItems: ({})  // Anki field -> what the app puts in it
    property var cardNoteFields: []

    function load() {  // also used by tests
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
        savedNote.visible = false
    }

    function save() {
        const sources = []
        for (let i = 0; i < sourcesModel.count; i++)
            sources.push({ note_type: sourcesModel.get(i).noteType, field: sourcesModel.get(i).field })
        backend.saveSettings(urlField.text, sources, daysField.value,
                             { note_type: cardNoteType, deck: cardDeck, field_items: cardFieldItems, voice: cardVoice })
        savedNote.visible = true
    }

    onVisibleChanged: if (visible) load()

    ListModel { id: sourcesModel }
    Connections {
        target: backend
        function onFieldsReady(noteTypeName, fieldNames) {
            if (noteTypeName === settings.cardNoteType) settings.cardNoteFields = fieldNames
        }
    }
    FileDialog {
        id: dictionaryDialog
        title: "Escolha um dicionário do Yomitan"
        nameFilters: ["Dicionários do Yomitan (*.zip)", "Todos os arquivos (*)"]
        onAccepted: backend.importDictionary(selectedFile)
    }

    component Heading: Text {
        color: Theme.ink
        font.pixelSize: 15
        font.weight: Font.DemiBold
        Layout.topMargin: 10
    }
    component Hint: Text {
        color: Theme.muted
        font.pixelSize: 13
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 24
            Layout.leftMargin: 32
            Layout.rightMargin: 32
            Layout.preferredHeight: 40  // same height with or without the save buttons
            spacing: 8
            PageTitle { text: "Configurações"; Layout.fillWidth: true }
            Text { id: savedNote; visible: false; text: "Salvo ✓"; color: Theme.accent; font.pixelSize: 13 }
            AppButton { visible: settings.tab < 2; text: "Descartar"; kind: "ghost"; onClicked: settings.load() }
            AppButton { visible: settings.tab < 2; text: "Salvar alterações"; kind: "primary"; onClicked: settings.save() }
        }

        Row {  // tabs
            Layout.leftMargin: 32
            Layout.topMargin: 18
            spacing: 4
            Repeater {
                model: ["Anki", "Cartas", "Dicionários", "Aparência", "Conta"]
                Item {
                    required property string modelData
                    required property int index
                    width: tabText.implicitWidth + 28; height: 38
                    Text {
                        id: tabText
                        anchors.centerIn: parent
                        text: modelData
                        color: settings.tab === index ? Theme.ink : tabHover.hovered ? Theme.ink : Theme.muted
                        font.pixelSize: 14
                        font.weight: settings.tab === index ? Font.DemiBold : Font.Medium
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2; radius: 1
                                color: settings.tab === index ? Theme.accent : "transparent" }
                    HoverHandler { id: tabHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: settings.tab = index }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: settings.tab

            // --- Anki ---------------------------------------------------------
            ScrollView {
                contentWidth: availableWidth
                ColumnLayout {
                    x: 32; width: Math.min(parent.width - 64, 720)
                    spacing: 10
                    Heading { text: "Conexão"; Layout.topMargin: 22 }
                    AppField { id: urlField; Layout.fillWidth: true; placeholderText: "Endereço do AnkiConnect" }

                    Heading { text: "Palavras que você estuda" }
                    Hint { text: backend.noteTypes.length ? "Escolha o tipo de nota e o campo onde fica a palavra."
                                                         : "Abra o Anki para listar os tipos de nota." }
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
                                function onFieldsReady(noteTypeName, fieldNames) { if (noteTypeName === row.noteType) row.fields = fieldNames }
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
                            AppButton { kind: "ghost"; iconName: "close"; Accessible.name: "Remover"; onClicked: sourcesModel.remove(row.index) }
                        }
                    }
                    AppButton { kind: "ghost"; iconName: "plus"; text: "Adicionar tipo de nota"; onClicked: sourcesModel.append({ noteType: "", field: "" }) }

                    Heading { text: "Quando uma palavra conta como conhecida" }
                    Hint { text: "Intervalo mínimo da carta, em dias. Abaixo disso, ela conta como aprendendo." }
                    SpinBox { id: daysField; from: 1; to: 3650; editable: true }
                    Item { Layout.preferredHeight: 24 }
                }
            }

            // --- Cards --------------------------------------------------------
            ScrollView {
                contentWidth: availableWidth
                ColumnLayout {
                    x: 32; width: Math.min(parent.width - 64, 720)
                    spacing: 10
                    Heading { text: "Destino"; Layout.topMargin: 22 }
                    Hint { text: "Para onde vão as cartas criadas no player (tecla E)." }
                    RowLayout {
                        Layout.fillWidth: true
                        ComboBox {
                            Layout.fillWidth: true
                            model: backend.noteTypes
                            currentIndex: backend.noteTypes.indexOf(settings.cardNoteType)
                            displayText: currentIndex < 0 ? (settings.cardNoteType || "Tipo de nota") : currentText
                            onActivated: {
                                settings.cardNoteType = currentText
                                settings.cardFieldItems = {}
                                settings.cardNoteFields = []
                                backend.requestFields(currentText)
                            }
                        }
                        ComboBox {
                            Layout.fillWidth: true
                            model: backend.decks
                            currentIndex: backend.decks.indexOf(settings.cardDeck)
                            displayText: currentIndex < 0 ? (settings.cardDeck || "Baralho") : currentText
                            onActivated: settings.cardDeck = currentText
                        }
                    }

                    Heading { text: "O que vai em cada campo"; visible: settings.cardNoteType !== "" }
                    GridLayout {
                        Layout.fillWidth: true
                        visible: settings.cardNoteType !== ""
                        columns: 2
                        columnSpacing: 16
                        Repeater {
                            model: settings.cardNoteFields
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
                                Layout.preferredWidth: 1
                                Text { text: fieldRow.modelData; color: Theme.ink; font.pixelSize: 13; elide: Text.ElideRight; Layout.preferredWidth: 110 }
                                ComboBox {
                                    Layout.fillWidth: true
                                    model: fieldRow.items
                                    textRole: "text"
                                    valueRole: "value"
                                    currentIndex: Math.max(0, fieldRow.items.findIndex(i => i.value === (settings.cardFieldItems[fieldRow.modelData] || "")))
                                    onActivated: {
                                        const f = Object.assign({}, settings.cardFieldItems)
                                        if (currentValue) f[fieldRow.modelData] = currentValue
                                        else delete f[fieldRow.modelData]
                                        settings.cardFieldItems = f
                                    }
                                }
                            }
                        }
                    }

                    Heading { text: "Voz do áudio da palavra"; visible: voiceBox.visible }
                    ComboBox {
                        id: voiceBox
                        visible: Object.values(settings.cardFieldItems).includes("word_audio")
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
                        Layout.preferredWidth: 340
                        model: voices
                        textRole: "text"
                        valueRole: "value"
                        currentIndex: Math.max(0, voices.findIndex(v => v.value === settings.cardVoice))
                        onActivated: settings.cardVoice = currentValue
                    }
                    Item { Layout.preferredHeight: 24 }
                }
            }

            // --- Dictionaries ---------------------------------------------------
            ScrollView {
                contentWidth: availableWidth
                ColumnLayout {
                    x: 32; width: Math.min(parent.width - 64, 720)
                    spacing: 10
                    Hint {
                        Layout.topMargin: 22
                        text: "Marque os que aparecem no pop-up. Aceita dicionários do Yomitan (.zip), de definições ou de frequência. Mudanças aqui valem na hora."
                    }
                    Repeater {
                        model: backend.dictionaries
                        Card {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: 58
                            RowLayout {
                                anchors { fill: parent; leftMargin: 6; rightMargin: 8 }
                                CheckBox { checked: modelData.enabled; onToggled: backend.setDictionaryEnabled(modelData.id, checked) }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    Text { text: modelData.title; color: Theme.ink; font.pixelSize: 14; font.weight: Font.Medium; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text {
                                        color: Theme.faint
                                        font.pixelSize: 12
                                        text: [modelData.terms ? modelData.terms.toLocaleString(Qt.locale("pt_BR"), "f", 0) + " definições" : "",
                                               modelData.frequencies ? modelData.frequencies.toLocaleString(Qt.locale("pt_BR"), "f", 0) + " frequências" : ""]
                                              .filter(x => x).join(" · ") + (modelData.builtin ? " · embutido" : "")
                                    }
                                }
                                AppButton { visible: !modelData.builtin; kind: "ghost"; iconName: "trash"; Accessible.name: "Remover " + modelData.title
                                            onClicked: backend.removeDictionary(modelData.id) }
                            }
                        }
                    }
                    RowLayout {
                        AppButton { iconName: "plus"; text: "Importar dicionário…"; enabled: !backend.importingDictionary; onClicked: dictionaryDialog.open() }
                        BusyIndicator { running: backend.importingDictionary; visible: running; Layout.preferredHeight: 32; Layout.preferredWidth: 32 }
                    }
                    Hint { visible: backend.dictionaryMessage !== ""; text: backend.dictionaryMessage }
                    Item { Layout.preferredHeight: 24 }
                }
            }

            // --- Appearance ---------------------------------------------------
            ScrollView {
                contentWidth: availableWidth
                ColumnLayout {
                    x: 32; width: Math.min(parent.width - 64, 720)
                    spacing: 10
                    Heading { text: "Tema"; Layout.topMargin: 22 }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 14
                        Repeater {
                            model: backend.themeList
                            Rectangle {  // a small preview drawn in the theme's own colours
                                id: swatch
                                required property var modelData
                                readonly property bool current: backend.theme.id === modelData.id
                                width: 210; height: 150
                                radius: modelData.radius
                                color: modelData.bg
                                border.width: current ? 2 : 1
                                border.color: current ? Theme.accent : Theme.line
                                Rectangle { x: 0; y: 0; width: 52; height: parent.height; radius: parent.radius; color: modelData.side
                                            Rectangle { anchors.right: parent.right; width: parent.radius; height: parent.height; color: modelData.side } }
                                Rectangle { x: 12; y: 14; width: 26; height: 26; radius: 6; color: modelData.accent
                                            Text { anchors.centerIn: parent; text: "矿"; color: modelData.accentInk; font.family: "Noto Sans CJK SC"; font.pixelSize: 13; font.bold: true } }
                                Rectangle { x: 64; y: 14; width: 132; height: 52; radius: Math.min(8, modelData.radius); color: modelData.surface; border.color: modelData.line
                                    Text { x: 10; y: 6; text: "4.163"; color: modelData.ink; font.family: modelData.fonts.heading; font.pixelSize: 20; font.weight: modelData.fonts.headingWeight }
                                    Text { x: 10; y: 31; text: "conhecidas"; color: modelData.muted; font.pixelSize: 10 } }
                                Text { x: 64; y: 74; text: "牛油果"; color: modelData.learning; font.family: modelData.fonts.han; font.pixelSize: 17 }
                                Text { x: 120; y: 74; text: "吐司"; color: modelData.unknown; font.family: modelData.fonts.han; font.pixelSize: 17 }
                                Rectangle { x: 64; y: 106; width: 70; height: 26; radius: Math.min(8, modelData.radius); color: modelData.accent
                                            Text { anchors.centerIn: parent; text: modelData.name; color: modelData.accentInk; font.pixelSize: 11; font.weight: Font.DemiBold } }
                                Text { visible: swatch.current; x: 146; y: 111; text: "em uso"; color: modelData.muted; font.pixelSize: 11 }
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                TapHandler { onTapped: backend.setTheme(swatch.modelData.id) }
                            }
                        }
                    }
                    Hint {
                        Layout.topMargin: 8
                        text: "Para criar um tema, copie um dos arquivos de src/ankiminer/themes/ para ~/.config/ankiminer/themes/ com outro nome e mude as cores. Ele aparece aqui na próxima vez que abrir o programa."
                    }
                    Item { Layout.preferredHeight: 24 }
                }
            }

            // --- Account ----------------------------------------------------------
            ScrollView {
                id: accountTab
                contentWidth: availableWidth
                property bool registering: false
                function submit() {
                    if (registering)
                        backend.accountRegister(serverField.text, inviteField.text, userField.text, passwordField.text)
                    else
                        backend.accountLogin(serverField.text, userField.text, passwordField.text)
                }
                Connections {
                    target: backend
                    function onAccountChanged() { if (backend.accountLoggedIn) passwordField.text = "" }
                }
                ColumnLayout {
                    x: 32; width: Math.min(parent.width - 64, 480)
                    spacing: 10
                    Hint {
                        Layout.topMargin: 22
                        text: "Com uma conta, o status das palavras, o histórico, as cartas criadas, a biblioteca e as preferências ficam iguais em todos os seus computadores. O programa continua funcionando sem internet."
                    }

                    // logged in
                    Card {
                        visible: backend.accountLoggedIn
                        Layout.fillWidth: true
                        implicitHeight: loggedColumn.implicitHeight + 32
                        ColumnLayout {
                            id: loggedColumn
                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                            spacing: 4
                            Text { text: "Conectado como " + backend.accountUser; color: Theme.ink; font.pixelSize: 15; font.weight: Font.DemiBold }
                            Text { text: backend.accountServer; color: Theme.muted; font.pixelSize: 13 }
                            Text {
                                text: backend.cloudBusy ? "Sincronizando…"
                                    : backend.cloudLastSync ? "Última sincronização às " + backend.cloudLastSync
                                    : "Sincroniza sozinho a cada 2 minutos"
                                color: Theme.faint; font.pixelSize: 13; Layout.topMargin: 6
                            }
                            RowLayout {
                                Layout.topMargin: 10
                                spacing: 8
                                AppButton { iconName: "sync"; text: "Sincronizar agora"; enabled: !backend.cloudBusy; onClicked: backend.cloudSync() }
                                AppButton { kind: "ghost"; text: "Sair da conta"; onClicked: backend.accountLogout() }
                            }
                        }
                    }

                    // logged out
                    ColumnLayout {
                        visible: !backend.accountLoggedIn
                        Layout.fillWidth: true
                        spacing: 10
                        Heading { text: accountTab.registering ? "Criar conta" : "Entrar" }
                        AppField { id: serverField; Layout.fillWidth: true; iconName: "link"; placeholderText: "Servidor (https://…)"
                                   text: backend.accountServer; onAccepted: userField.forceActiveFocus() }
                        AppField { id: inviteField; visible: accountTab.registering; Layout.fillWidth: true
                                   placeholderText: "Código de convite"; onAccepted: userField.forceActiveFocus() }
                        AppField { id: userField; Layout.fillWidth: true; placeholderText: "Usuário"
                                   text: backend.accountUser; onAccepted: passwordField.forceActiveFocus() }
                        AppField { id: passwordField; Layout.fillWidth: true; placeholderText: "Senha"
                                   echoMode: TextInput.Password; onAccepted: accountTab.submit() }
                        RowLayout {
                            spacing: 8
                            AppButton {
                                kind: "primary"
                                text: accountTab.registering ? "Criar conta" : "Entrar"
                                enabled: !backend.cloudBusy && serverField.text && userField.text && passwordField.text
                                         && (!accountTab.registering || inviteField.text)
                                onClicked: accountTab.submit()
                            }
                            AppButton {
                                kind: "ghost"
                                text: accountTab.registering ? "Já tenho conta" : "Tenho um convite"
                                onClicked: accountTab.registering = !accountTab.registering
                            }
                        }
                    }

                    Text {
                        visible: backend.cloudMessage !== "" && !backend.cloudBusy
                        text: backend.cloudMessage
                        color: Theme.unknown
                        font.pixelSize: 13
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }
                    Item { Layout.preferredHeight: 24 }
                }
            }
        }
    }
}
