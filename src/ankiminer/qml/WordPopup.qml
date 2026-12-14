import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

// Dictionary card for a clicked subtitle word.
Popup {
    id: popup
    required property string script
    required property var statusNames
    required property var statusColors
    required property Item anchorItem
    signal exportRequested()

    property string displaySentence: ""  // as shown on screen (original / simplified / traditional)
    property string sentence: ""  // simplified, same offsets as displaySentence
    property string word: ""
    property int start: 0
    property int end: 0
    property var alternatives: []
    property real centerX: 0  // where the click was, in the popup parent's coordinates
    property real anchorTop: 0  // top of the subtitle; mapToItem isn't reactive, so it is measured on each show()
    readonly property string displayed: displaySentence.substring(start, end)
    // dictionary words inside the selection, explained when the selection itself isn't in any dictionary
    readonly property var parts: alternatives.filter(a => a.start >= start && a.end <= end && a.end - a.start < end - start)
    readonly property var info: {
        backend.statusRevision
        backend.dictionaries
        return word ? backend.lookup(word, displayed) : ({ status: "none", frequencies: [], dictionaries: [] })
    }

    function show(displayText, simplifiedSentence, clickedWord, clickedStart, clickedEnd, mouseX) {
        displaySentence = displayText
        sentence = simplifiedSentence
        const clicked = { word: clickedWord, start: clickedStart, end: clickedEnd }
        const around = backend.wordsAround(simplifiedSentence, displayText, clickedStart, clickedEnd)
        // always offer the clicked word itself, even when no dictionary has it: it is what the subtitle
        // colours, so it must be selectable to set its status
        if (!around.some(a => a.start === clickedStart && a.end === clickedEnd))
            around.unshift(clicked)
        alternatives = around
        select(clicked)
        const p = anchorItem.mapToItem(parent, mouseX, 0)
        centerX = p.x
        anchorTop = p.y
        open()
    }

    function select(w) {
        word = w.word
        start = w.start
        end = w.end
    }

    width: Math.min(480, parent.width - 16)
    height: Math.min(implicitHeight, anchorTop - 20)
    x: Math.max(8, Math.min(parent.width - width - 8, centerX - width / 2))
    y: Math.max(8, anchorTop - height - 12)  // just above the subtitle
    padding: 16
    Material.elevation: 8
    Material.roundedScale: Material.MediumScale

    contentItem: ScrollView {
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: parent.width
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Label {
                        text: popup.displayed
                        font.pixelSize: 40
                        font.family: popup.script === "traditional" ? "Noto Sans CJK TC" : "Noto Sans CJK SC"
                    }
                    Label {
                        text: backend.pinyin(popup.word)
                        color: Material.accent
                        font.pixelSize: 18
                        visible: text !== ""
                    }
                }
                Button {
                    text: "Criar carta (E)"
                    enabled: !backend.exportingCard
                    highlighted: true
                    font.pixelSize: 12
                    onClicked: popup.exportRequested()
                }
                Label {
                    text: popup.statusNames[popup.info.status] || ""
                    color: popup.statusColors[popup.info.status] || "white"
                    font.bold: true
                }
            }

            Flow {
                Layout.fillWidth: true
                spacing: 6
                visible: popup.info.frequencies.length > 0
                Repeater {
                    model: popup.info.frequencies
                    Label {
                        required property var modelData
                        text: modelData.dictionary + "  <b>" + modelData.display + "</b>"
                        textFormat: Text.StyledText
                        font.pixelSize: 12
                        leftPadding: 8; rightPadding: 8; topPadding: 3; bottomPadding: 3
                        background: Rectangle { color: "#33ffffff"; radius: height / 2 }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                                spacing: 4
                Repeater {
                    model: ["known", "learning", "unknown", "ignored"]
                    Button {
                        required property string modelData
                        required property int index
                        Layout.fillWidth: true
                        text: (index + 1) + " " + popup.statusNames[modelData]
                        font.pixelSize: 12
                        flat: popup.info.status !== modelData
                        highlighted: popup.info.status === modelData
                        onClicked: backend.setWordStatus(popup.word, modelData)
                        ToolTip.visible: hovered
                        ToolTip.text: "Tecla " + (index + 1) + " com o mouse sobre a palavra"
                    }
                }
            }
            Label {
                visible: popup.info.dictionaries.length === 0
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "Não está em nenhum dicionário ativo." + (popup.parts.length ? " Partes:" : "")
                opacity: 0.7
            }

            Repeater {
                model: popup.info.dictionaries.length === 0 ? popup.parts : []
                RowLayout {
                    id: part
                    required property var modelData
                    // a character often has several readings (说 shuì / shuō): show a few, briefly
                    readonly property var entries: {
                        backend.dictionaries
                        const groups = backend.lookup(modelData.word, popup.displaySentence.substring(modelData.start, modelData.end)).dictionaries
                        return groups.length ? groups[0].entries.slice(0, 3) : []
                    }
                    Layout.fillWidth: true
                    spacing: 10
                    Label {
                        text: popup.displaySentence.substring(part.modelData.start, part.modelData.end)
                        font.pixelSize: 22
                        Layout.alignment: Qt.AlignTop
                    }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        textFormat: Text.StyledText
                        text: part.entries.map(e => '<font color="' + Material.accent + '">' + e.reading + "</font> "
                                                       + e.definitions.slice(0, 2).join("; ")).join("<br>")
                    }
                }
            }

            Repeater {
                model: popup.info.dictionaries
                ColumnLayout {
                    id: group
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    spacing: 2
                    Label {
                        text: group.modelData.dictionary
                        font.pixelSize: 11
                        font.capitalization: Font.AllUppercase
                        opacity: 0.6
                    }
                    Repeater {
                        model: group.modelData.entries
                        ColumnLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 0
                            Label {
                                text: modelData.reading + (modelData.alt ? "   " + modelData.alt : "")
                                color: Material.accent
                                font.pixelSize: 17
                                visible: text !== ""
                            }
                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                text: modelData.definitions.slice(0, 8).map((d, i) => (i + 1) + ". " + d).join("\n")
                            }
                        }
                    }
                }
            }

            Label {
                visible: otherWords.count > 0
                text: "Outras palavras aqui"
                opacity: 0.7
                Layout.topMargin: 4
            }
            Flow {
                Layout.fillWidth: true
                spacing: 4
                Repeater {
                    id: otherWords
                    model: popup.alternatives.filter(a => a.start !== popup.start || a.end !== popup.end)
                    Button {
                        required property var modelData
                        text: popup.displaySentence.substring(modelData.start, modelData.end)
                        font.pixelSize: 18
                        flat: true
                        onClicked: popup.select(modelData)
                    }
                }
            }

        }
    }
}
