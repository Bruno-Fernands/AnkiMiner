import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// How much of this video's subtitles you already understand.
ScrollView {
    id: panel
    required property var stats
    required property string message
    required property string script
    signal seekRequested(real seconds)
    signal nextOneUnknownRequested()

    function percent(part, whole) {
        return whole ? Math.round(100 * part / whole) + "%" : "–"
    }

    contentWidth: availableWidth
    clip: true

    component Heading: Text { color: Theme.muted; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.6; Layout.topMargin: 14 }

    ColumnLayout {
        x: 18; width: parent.width - 36
        spacing: 6

        Text {
            visible: panel.message !== ""
            Layout.topMargin: 16
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Theme.muted
            font.pixelSize: 13
            text: panel.message
        }

        ColumnLayout {
            visible: panel.stats.hasChinese === true
            Layout.fillWidth: true
            spacing: 6

            Text { Layout.topMargin: 16; text: Math.round(100 * (panel.stats.coverage || 0)) + "%"; color: Theme.ink
                   font.family: Theme.fontHeading; font.pixelSize: 44; font.weight: Theme.headingWeight }
            Text { Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13
                   text: "das palavras faladas você já conhece (contando repetições)" }
            Rectangle {
                Layout.fillWidth: true
                height: 6; radius: 3
                color: Theme.surface2
                Rectangle { height: parent.height; radius: 3; color: Theme.accent; width: parent.width * (panel.stats.coverage || 0) }
            }

            Heading { text: "PALAVRAS DIFERENTES · " + (panel.stats.uniqueWords || 0) }
            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                textFormat: Text.StyledText
                font.pixelSize: 13
                color: Theme.ink
                text: '<font color="' + Theme.ink + '">' + (panel.stats.uniqueKnown || 0) + " conhecidas</font> · "
                    + '<font color="' + Theme.learning + '">' + (panel.stats.uniqueLearning || 0) + " aprendendo</font> · "
                    + '<font color="' + Theme.unknown + '">' + (panel.stats.uniqueUnknown || 0) + " desconhecidas</font>"
            }

            Heading { text: "FRASES" }
            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                color: Theme.ink
                font.pixelSize: 13
                text: (panel.stats.comprehensibleLines || 0) + " de " + (panel.stats.lines || 0)
                      + " sem palavra desconhecida (" + panel.percent(panel.stats.comprehensibleLines, panel.stats.lines) + ")"
            }
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: Theme.ink
                    font.pixelSize: 13
                    text: (panel.stats.oneUnknownLines || []).length + " com uma só desconhecida — boas para minerar"
                }
                AppButton {
                    text: "Próxima"
                    shortcutHint: "N"
                    implicitHeight: 32
                    enabled: (panel.stats.oneUnknownLines || []).length > 0
                    onClicked: panel.nextOneUnknownRequested()
                }
            }

            Heading { visible: (panel.stats.topUnknown || []).length > 0; text: "DESCONHECIDAS MAIS FREQUENTES" }
            Repeater {
                model: panel.stats.topUnknown || []
                Rectangle {
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 34
                    radius: 6
                    color: wordHover.hovered ? Theme.surface2 : "transparent"
                    RowLayout {
                        anchors { fill: parent; leftMargin: 6; rightMargin: 6 }
                        Text { text: backend.convertScript(modelData.word, panel.script); color: Theme.unknown
                               font.family: Theme.hanFont(panel.script); font.pixelSize: 18; Layout.fillWidth: true }
                        Text { text: modelData.count + "×"; color: Theme.faint; font.pixelSize: 12 }
                    }
                    HoverHandler { id: wordHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: panel.seekRequested(modelData.firstAt) }
                    ToolTip.visible: wordHover.hovered
                    ToolTip.text: "Ir para a primeira vez que aparece"
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }
}
