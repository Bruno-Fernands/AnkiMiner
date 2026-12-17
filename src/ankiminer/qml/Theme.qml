pragma Singleton
import QtQuick

// The active colour theme (themes/*.json, chosen in Settings). Every screen reads its colours and fonts here.
QtObject {
    readonly property var t: backend.theme

    readonly property bool dark: t.dark
    readonly property color bg: t.bg
    readonly property color side: t.side
    readonly property color surface: t.surface
    readonly property color surface2: t.surface2
    readonly property color line: t.line
    readonly property color ink: t.ink
    readonly property color muted: t.muted
    readonly property color faint: t.faint
    readonly property color accent: t.accent
    readonly property color accentInk: t.accentInk
    readonly property color unknown: t.unknown
    readonly property color learning: t.learning
    readonly property color known: t.known
    readonly property int radius: t.radius
    readonly property string fontUi: t.fonts.ui
    readonly property string fontHan: t.fonts.han
    readonly property string fontHeading: t.fonts.heading
    readonly property int headingWeight: t.fonts.headingWeight

    // word colours on screen surfaces (popup, lists)
    readonly property var status: ({ unknown: unknown, learning: learning, known: ink, ignored: ink, none: ink })
    // over video: always bright, whatever the theme (a light theme's darker reds vanish on a dark frame)
    readonly property var videoStatus: ({ unknown: dark ? unknown : "#ff6b6b", learning: dark ? learning : "#f4c74e",
                                          known: "white", ignored: "white", none: "white" })
    // tone colours over video (index = tone; 5 = neutral, 0 = unknown reading)
    readonly property var toneColors: ["white", "#ff5f5f", "#f6c945", "#4fd68a", "#56a8ff", "#a3a7b0"]
    readonly property var statusNames: ({ known: "Conhecida", learning: "Aprendendo", unknown: "Desconhecida", ignored: "Ignorada" })

    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    function hanFont(script) { return script === "traditional" ? fontHan.replace(" SC", " TC") : fontHan }
}
