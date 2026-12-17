import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Templates as T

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
        title: "Choose a Yomitan dictionary"
        nameFilters: ["Yomitan dictionaries (*.zip)", "All files (*)"]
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
            PageTitle { text: "Settings"; Layout.fillWidth: true }
            Text { id: savedNote; visible: false; text: "Saved ✓"; color: Theme.accent; font.pixelSize: 13 }
            AppButton { visible: settings.tab < 2; text: "Discard"; kind: "ghost"; onClicked: settings.load() }
            AppButton { visible: settings.tab < 2; text: "Save changes"; kind: "primary"; onClicked: settings.save() }
        }

        Row {  // tabs
            Layout.leftMargin: 32
            Layout.topMargin: 18
            spacing: 4
            Repeater {
                model: ["Anki", "Cards", "Dictionaries", "Appearance", "Account", "AI"]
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
                    Heading { text: "Connection"; Layout.topMargin: 22 }
                    AppField { id: urlField; Layout.fillWidth: true; placeholderText: "AnkiConnect address" }

                    Heading { text: "Words you study" }
                    Hint { text: backend.noteTypes.length ? "Choose the note type and the field that holds the word."
                                                         : "Open Anki to list the note types." }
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
                                displayText: currentIndex < 0 ? (row.noteType || "Choose a note type") : currentText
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
                                displayText: currentIndex < 0 ? (row.field || "Choose a field") : currentText
                                onActivated: sourcesModel.setProperty(row.index, "field", currentText)
                            }
                            AppButton { kind: "ghost"; iconName: "close"; Accessible.name: "Remove"; onClicked: sourcesModel.remove(row.index) }
                        }
                    }
                    AppButton { kind: "ghost"; iconName: "plus"; text: "Add note type"; onClicked: sourcesModel.append({ noteType: "", field: "" }) }

                    Heading { text: "When a word counts as known" }
                    Hint { text: "Minimum card interval, in days. Below it, the word counts as learning." }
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
                    Heading { text: "Destination"; Layout.topMargin: 22 }
                    Hint { text: "Where cards made in the player go (E key)." }
                    RowLayout {
                        Layout.fillWidth: true
                        ComboBox {
                            Layout.fillWidth: true
                            model: backend.noteTypes
                            currentIndex: backend.noteTypes.indexOf(settings.cardNoteType)
                            displayText: currentIndex < 0 ? (settings.cardNoteType || "Note type") : currentText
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
                            displayText: currentIndex < 0 ? (settings.cardDeck || "Deck") : currentText
                            onActivated: settings.cardDeck = currentText
                        }
                    }

                    Heading { text: "What goes in each field"; visible: settings.cardNoteType !== "" }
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
                                    { value: "word", text: "Word" },
                                    { value: "reading", text: "Word pinyin" },
                                    { value: "definition", text: "Definition" },
                                    { value: "frequency", text: "Frequency" },
                                    { value: "sentence", text: "Sentence" },
                                    { value: "sentence_pinyin", text: "Sentence pinyin" },
                                    { value: "ai_explanation", text: "AI explanation" },
                                    { value: "sentence_audio", text: "Sentence audio" },
                                    { value: "word_audio", text: "Word audio" },
                                    { value: "picture", text: "Picture" }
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

                    Heading { text: "Word audio voice"; visible: voiceBox.visible }
                    ComboBox {
                        id: voiceBox
                        visible: Object.values(settings.cardFieldItems).includes("word_audio")
                        // edge-tts Mandarin voices (Microsoft's online text-to-speech)
                        readonly property var voices: [
                            { value: "zh-CN-XiaoxiaoNeural", text: "Xiaoxiao · China · female" },
                            { value: "zh-CN-XiaoyiNeural", text: "Xiaoyi · China · female" },
                            { value: "zh-CN-YunxiNeural", text: "Yunxi · China · male" },
                            { value: "zh-CN-YunjianNeural", text: "Yunjian · China · male" },
                            { value: "zh-CN-YunyangNeural", text: "Yunyang · China · male" },
                            { value: "zh-TW-HsiaoChenNeural", text: "HsiaoChen · Taiwan · female" },
                            { value: "zh-TW-HsiaoYuNeural", text: "HsiaoYu · Taiwan · female" },
                            { value: "zh-TW-YunJheNeural", text: "YunJhe · Taiwan · male" }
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
                        text: "Check the ones shown in the popup. Takes Yomitan dictionaries (.zip), with definitions or frequencies. Changes here apply right away."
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
                                        text: [modelData.terms ? modelData.terms.toLocaleString(Qt.locale("en_US"), "f", 0) + " definitions" : "",
                                               modelData.frequencies ? modelData.frequencies.toLocaleString(Qt.locale("en_US"), "f", 0) + " frequencies" : ""]
                                              .filter(x => x).join(" · ") + (modelData.builtin ? " · built-in" : "")
                                    }
                                }
                                AppButton { visible: !modelData.builtin; kind: "ghost"; iconName: "trash"; Accessible.name: "Remover " + modelData.title
                                            onClicked: backend.removeDictionary(modelData.id) }
                            }
                        }
                    }
                    RowLayout {
                        AppButton { iconName: "plus"; text: "Import dictionary…"; enabled: !backend.importingDictionary; onClicked: dictionaryDialog.open() }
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
                    Heading { text: "Theme"; Layout.topMargin: 22 }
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
                                    Text { x: 10; y: 6; text: "4,163"; color: modelData.ink; font.family: modelData.fonts.heading; font.pixelSize: 20; font.weight: modelData.fonts.headingWeight }
                                    Text { x: 10; y: 31; text: "known"; color: modelData.muted; font.pixelSize: 10 } }
                                Text { x: 64; y: 74; text: "牛油果"; color: modelData.learning; font.family: modelData.fonts.han; font.pixelSize: 17 }
                                Text { x: 120; y: 74; text: "吐司"; color: modelData.unknown; font.family: modelData.fonts.han; font.pixelSize: 17 }
                                Rectangle { x: 64; y: 106; width: 70; height: 26; radius: Math.min(8, modelData.radius); color: modelData.accent
                                            Text { anchors.centerIn: parent; text: modelData.name; color: modelData.accentInk; font.pixelSize: 11; font.weight: Font.DemiBold } }
                                Text { visible: swatch.current; x: 146; y: 111; text: "in use"; color: modelData.muted; font.pixelSize: 11 }
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                TapHandler { onTapped: backend.setTheme(swatch.modelData.id) }
                            }
                        }
                    }
                    Hint {
                        Layout.topMargin: 8
                        text: "To make a theme, copy one of the files in src/ankiminer/themes/ to ~/.config/ankiminer/themes/ under another name and change the colors. It shows up here the next time you open the app."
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
                        text: "With an account, word statuses, history, cards made, the library and preferences stay the same on all your computers. The app keeps working offline."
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
                            Text { text: "Signed in as " + backend.accountUser; color: Theme.ink; font.pixelSize: 15; font.weight: Font.DemiBold }
                            Text { text: backend.accountServer; color: Theme.muted; font.pixelSize: 13 }
                            Text {
                                text: backend.cloudBusy ? "Syncing…"
                                    : backend.cloudLastSync ? "Last synced at " + backend.cloudLastSync
                                    : "Syncs on its own every 2 minutes"
                                color: Theme.faint; font.pixelSize: 13; Layout.topMargin: 6
                            }
                            RowLayout {
                                Layout.topMargin: 10
                                spacing: 8
                                AppButton { iconName: "sync"; text: "Sync now"; enabled: !backend.cloudBusy; onClicked: backend.cloudSync() }
                                AppButton { kind: "ghost"; text: "Sign out"; onClicked: backend.accountLogout() }
                            }
                        }
                    }

                    // logged out
                    ColumnLayout {
                        visible: !backend.accountLoggedIn
                        Layout.fillWidth: true
                        spacing: 10
                        Heading { text: accountTab.registering ? "Create account" : "Sign in" }
                        AppField { id: serverField; Layout.fillWidth: true; iconName: "link"; placeholderText: "Servidor (https://…)"
                                   text: backend.accountServer; onAccepted: userField.forceActiveFocus() }
                        AppField { id: inviteField; visible: accountTab.registering; Layout.fillWidth: true
                                   placeholderText: "Invite code"; onAccepted: userField.forceActiveFocus() }
                        AppField { id: userField; Layout.fillWidth: true; placeholderText: "Username"
                                   text: backend.accountUser; onAccepted: passwordField.forceActiveFocus() }
                        AppField { id: passwordField; Layout.fillWidth: true; placeholderText: "Password"
                                   echoMode: TextInput.Password; onAccepted: accountTab.submit() }
                        RowLayout {
                            spacing: 8
                            AppButton {
                                kind: "primary"
                                text: accountTab.registering ? "Create account" : "Sign in"
                                enabled: !backend.cloudBusy && serverField.text && userField.text && passwordField.text
                                         && (!accountTab.registering || inviteField.text)
                                onClicked: accountTab.submit()
                            }
                            AppButton {
                                kind: "ghost"
                                text: accountTab.registering ? "I have an account" : "I have an invite"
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

            // --- AI ---------------------------------------------------------------
            ScrollView {
                contentWidth: availableWidth
                ColumnLayout {
                    x: 32; width: Math.min(parent.width - 64, 560)
                    spacing: 10
                    Hint {
                        Layout.topMargin: 22
                        text: "The word popup can explain a word in the context of its sentence, and cards can take that explanation (Cards tab, \"AI explanation\"). It uses free online models: add a free API key from at least one provider. When one model is busy or out of its daily limit, the next one answers. Keys stay in the system keyring."
                    }
                    Repeater {
                        model: backend.aiProviders
                        Card {
                            id: providerCard
                            required property var modelData
                            property string error: ""
                            Layout.fillWidth: true
                            implicitHeight: providerColumn.implicitHeight + 28
                            ColumnLayout {
                                id: providerColumn
                                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
                                spacing: 8
                                RowLayout {
                                    Layout.fillWidth: true
                                    Heading { text: providerCard.modelData.name; Layout.topMargin: 0 }
                                    Text { text: providerCard.modelData.hasKey ? "Key saved ✓" : "No key"; font.pixelSize: 13
                                           color: providerCard.modelData.hasKey ? Theme.accent : Theme.muted; Layout.fillWidth: true }
                                    AppButton { kind: "ghost"; text: "Get a free key"; iconName: "link"
                                                onClicked: Qt.openUrlExternally(providerCard.modelData.keyUrl) }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    AppField {
                                        id: keyField
                                        Layout.fillWidth: true
                                        echoMode: TextInput.Password
                                        placeholderText: providerCard.modelData.hasKey ? "Paste a new key to replace it" : "Paste the API key"
                                        onAccepted: saveKey.clicked()
                                    }
                                    AppButton {
                                        id: saveKey
                                        kind: "primary"
                                        text: "Save key"
                                        enabled: keyField.text.trim() !== ""
                                        onClicked: {
                                            providerCard.error = backend.setAiKey(providerCard.modelData.id, keyField.text)
                                            if (!providerCard.error) keyField.text = ""
                                        }
                                    }
                                    AppButton {
                                        visible: providerCard.modelData.hasKey
                                        kind: "ghost"
                                        text: "Remove"
                                        onClicked: providerCard.error = backend.setAiKey(providerCard.modelData.id, "")
                                    }
                                }
                                Text { visible: providerCard.error !== ""; text: providerCard.error; color: Theme.unknown
                                       font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            }
                        }
                    }
                    Heading { text: "Language of the explanations" }
                    AppField {
                        Layout.preferredWidth: 240
                        text: backend.aiLanguage
                        placeholderText: "English"
                        onEditingFinished: if (text.trim() !== backend.aiLanguage) backend.setAiLanguage(text)
                    }
                    Hint { text: "Any language name the model understands, e.g. English, Português, Español." }

                    Heading { text: "Prompt" }
                    Hint { text: "This is exactly what is sent to the AI. {word}, {sentence} and {language} are replaced by the word, its sentence and the language above. Words already explained keep their explanation." }
                    T.TextArea {  // unstyled: the Material one shifts the text with its own insets
                        id: promptArea
                        hoverEnabled: true
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.max(150, contentHeight + topPadding + bottomPadding)
                        text: backend.aiPrompt
                        wrapMode: TextEdit.Wrap
                        color: Theme.ink
                        selectionColor: Theme.alpha(Theme.accent, 0.35)
                        selectedTextColor: Theme.ink
                        font.family: Theme.fontUi
                        font.pixelSize: 13
                        padding: 12
                        background: Rectangle {
                            radius: Math.max(4, Theme.radius - 2)
                            color: Theme.surface
                            border.color: promptArea.activeFocus ? Theme.accent : promptArea.hovered ? Theme.faint : Theme.line
                        }
                        Connections {  // a synced or reset prompt replaces the text, unless it is being edited
                            target: backend
                            function onSettingsChanged() { if (!promptArea.activeFocus) promptArea.text = backend.aiPrompt }
                        }
                    }
                    RowLayout {
                        AppButton {
                            kind: "primary"
                            text: "Save prompt"
                            enabled: promptArea.text !== backend.aiPrompt
                            onClicked: { backend.setAiPrompt(promptArea.text); promptArea.text = backend.aiPrompt }
                        }
                        AppButton {
                            kind: "ghost"
                            text: "Restore default"
                            enabled: promptArea.text !== backend.aiDefaultPrompt
                            onClicked: { backend.setAiPrompt(""); promptArea.text = backend.aiPrompt }
                        }
                        Text {
                            visible: !["{word}", "{sentence}"].every(p => promptArea.text.includes(p))
                            text: "Without {word} and {sentence} the AI won't know what to explain."
                            color: Theme.learning
                            font.pixelSize: 13
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }
                    Item { Layout.preferredHeight: 24 }
                }
            }
        }
    }
}
