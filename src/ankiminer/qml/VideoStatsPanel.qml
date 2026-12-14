import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

// Side panel: how much of this video's subtitles you already understand.
Pane {
    id: panel
    required property var stats
    required property string message
    required property string script
    required property var statusColors
    signal seekRequested(real seconds)
    signal nextOneUnknownRequested()

    function percent(part, whole) {
        return whole ? Math.round(100 * part / whole) + "%" : "–"
    }

    width: 320
    padding: 16
    Material.background: "#e624242b"
    Material.elevation: 6

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: parent.width
            spacing: 6

            Label { text: "Este vídeo"; font.bold: true; font.pixelSize: 18 }

            Label {
                visible: panel.message !== ""
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                opacity: 0.7
                text: panel.message
            }

            ColumnLayout {
                visible: panel.stats.hasChinese === true
                Layout.fillWidth: true
                spacing: 6

                Label {
                    text: Math.round(100 * (panel.stats.coverage || 0)) + "%"
                    font.pixelSize: 44
                    font.bold: true
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    text: "das palavras faladas você já conhece (contando repetições)"
                }
                ProgressBar { Layout.fillWidth: true; value: panel.stats.coverage || 0 }

                Label { text: "Palavras diferentes: " + (panel.stats.uniqueWords || 0); Layout.topMargin: 10; font.bold: true }
                Label {
                    textFormat: Text.StyledText
                    text: '<font color="' + panel.statusColors.known + '">' + (panel.stats.uniqueKnown || 0) + " conhecidas</font> · "
                        + '<font color="' + panel.statusColors.learning + '">' + (panel.stats.uniqueLearning || 0) + " aprendendo</font> · "
                        + '<font color="' + panel.statusColors.unknown + '">' + (panel.stats.uniqueUnknown || 0) + " desconhecidas</font>"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }

                Label { text: "Frases"; Layout.topMargin: 10; font.bold: true }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: (panel.stats.comprehensibleLines || 0) + " de " + (panel.stats.lines || 0)
                          + " sem palavra desconhecida (" + panel.percent(panel.stats.comprehensibleLines, panel.stats.lines) + ")"
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: (panel.stats.oneUnknownLines || []).length + " com uma só desconhecida — boas para minerar"
                    }
                    Button {
                        text: "Próxima ▶"
                        flat: true
                        enabled: (panel.stats.oneUnknownLines || []).length > 0
                        onClicked: panel.nextOneUnknownRequested()
                        ToolTip.visible: hovered
                        ToolTip.text: "Pular para a próxima frase com uma só desconhecida (tecla N)"
                    }
                }

                Label {
                    visible: (panel.stats.topUnknown || []).length > 0
                    text: "Desconhecidas mais frequentes"
                    Layout.topMargin: 10
                    font.bold: true
                }
                Repeater {
                    model: panel.stats.topUnknown || []
                    ItemDelegate {
                        required property var modelData
                        Layout.fillWidth: true
                        topPadding: 2
                        bottomPadding: 2
                        contentItem: RowLayout {
                            Label {
                                text: backend.convertScript(modelData.word, panel.script)
                                font.pixelSize: 20
                                color: panel.statusColors.unknown
                                Layout.fillWidth: true
                            }
                            Label { text: "×" + modelData.count; opacity: 0.7 }
                        }
                        onClicked: panel.seekRequested(modelData.firstAt)
                        ToolTip.visible: hovered
                        ToolTip.text: "Ir para a primeira vez que aparece"
                    }
                }
            }
        }
    }
}
