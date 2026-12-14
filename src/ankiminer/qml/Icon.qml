import QtQuick
import QtQuick.Controls.impl

// A monochrome icon from icons/, tinted with any colour.
IconImage {
    property string glyph
    source: glyph ? "icons/" + glyph + ".svg" : ""
    sourceSize: Qt.size(18, 18)
    color: Theme.ink
}
