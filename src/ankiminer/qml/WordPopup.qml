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

    property string displaySentence: ""  // as shown on screen (original / simplified / traditional)
    property string sentence: ""  // simplified, same offsets as displaySentence
    property string word: ""
    property int start: 0
    property int end: 0
    property var alternatives: []
    property real centerX: 0  // where the click was, in the popup parent's coordinates
    property real anchorTop: 0  // top of the subtitle; mapToItem isn't reactive, so it is measured on each show()
    readonly property string displayed: displaySentence.substring(start, end)
    readonly property var info: {
        backend.statusRevision
        backend.dictionaries
        return word ? backend.lookup(word, displayed) : ({ status: "none", frequencies: [], dictionaries: [] })
    }

    function show(displayText, simplifiedSentence, clickedWord, clickedStart, clickedEnd, mouseX) {
        displaySentence = displayText
        sentence = simplifiedSentence
        alternatives = backend.wordsAround(simplifiedSentence, displayText, clickedStart, clickedEnd)
        const clicked = { word: clickedWord, start: clickedStart, end: clickedEnd }
        // jieba produced a non-word (e.g. 会上): show the best dictionary word instead
        const known = backend.lookup(clickedWord, displayText.substring(clickedStart, clickedEnd)).dictionaries.length
        select(known || !alternatives.length ? clicked : alternatives[0])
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
                Label {
                    text: popup.displayed
                    font.pixelSize: 40
                    font.family: popup.script === "traditional" ? "Noto Sans CJK TC" : "Noto Sans CJK SC"
                    Layout.fillWidth: true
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
                text: "Não está em nenhum dicionário ativo."
                opacity: 0.7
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
