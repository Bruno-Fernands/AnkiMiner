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
    readonly property var info: { backend.statusRevision; return word ? backend.lookup(word) : ({ entries: [], status: "none" }) }

    function show(displayText, simplifiedSentence, clickedWord, clickedStart, clickedEnd, mouseX) {
        displaySentence = displayText
        sentence = simplifiedSentence
        alternatives = backend.wordsAround(simplifiedSentence, clickedStart, clickedEnd)
        // jieba produced a non-word (e.g. 会上): show the best dictionary word instead
        if (backend.lookup(clickedWord).entries.length === 0 && alternatives.length)
            select(alternatives[0])
        else
            select({ word: clickedWord, start: clickedStart, end: clickedEnd })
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

    width: Math.min(460, parent.width - 16)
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
                    text: popup.displaySentence.substring(popup.start, popup.end)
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

            Label {
                visible: popup.info.entries.length === 0
                text: "Não está no dicionário."
                opacity: 0.7
            }

            Repeater {
                model: popup.info.entries
                ColumnLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: 2
                    Label {
                        text: modelData.pinyin
                            + (modelData.traditional !== modelData.simplified
                               ? "   " + (popup.script === "traditional" ? modelData.simplified : modelData.traditional) : "")
                        color: Material.accent
                        font.pixelSize: 18
                    }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: modelData.definitions.slice(0, 8).map((d, i) => (i + 1) + ". " + d).join("\n")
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

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 4
                Item { Layout.fillWidth: true }
                Button {
                    text: popup.info.status === "ignored" ? "Deixar de ignorar" : "Ignorar"
                    flat: true
                    onClicked: backend.setIgnored(popup.word, popup.info.status !== "ignored")
                    ToolTip.visible: hovered
                    ToolTip.text: "Palavras ignoradas (nomes, interjeições…) nunca aparecem como desconhecidas"
                }
            }
        }
    }
}
