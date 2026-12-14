import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    signal openMediaRequested(var media)

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 18

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 24
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                PageTitle { text: "Biblioteca"; Layout.fillWidth: true }
                Text { text: backend.library.length + (backend.library.length === 1 ? " vídeo" : " vídeos"); color: Theme.muted; font.pixelSize: 13 }
            }

            GridLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                Layout.bottomMargin: 24
                columns: Math.max(1, Math.floor((page.width - 64 + 14) / 300))
                columnSpacing: 14
                rowSpacing: 14
                Repeater {
                    model: backend.library
                    MediaCard {
                        required property var modelData
                        media: modelData
                        removable: true
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.alignment: Qt.AlignTop
                        onOpenRequested: page.openMediaRequested(modelData)
                        onRemoveRequested: backend.removeMedia(modelData.key)
                    }
                }
            }
            Text {
                visible: backend.library.length === 0
                Layout.leftMargin: 32
                text: "Os vídeos que você abrir aparecem aqui."
                color: Theme.muted
                font.pixelSize: 13
            }
        }
    }
}
