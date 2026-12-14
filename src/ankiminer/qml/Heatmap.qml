import QtQuick
import QtQuick.Controls

// Days with player time or cards, one column per week (Monday on top), like a contribution graph.
Grid {
    id: heat
    required property var days  // oldest first, starting on a Monday
    property int cell: 14
    flow: Grid.TopToBottom
    rows: 7
    spacing: 4

    function level(d) {
        const score = d.seconds / 600 + d.cards  // 10 minutes ~ one card
        return score <= 0 ? 0 : score < 1 ? 1 : score < 3 ? 2 : score < 6 ? 3 : 4
    }

    Repeater {
        model: heat.days
        Rectangle {
            required property var modelData
            readonly property int lvl: heat.level(modelData)
            width: heat.cell; height: heat.cell; radius: 3
            color: lvl === 0 ? Theme.surface2 : Theme.alpha(Theme.accent, [0, 0.25, 0.5, 0.75, 1][lvl])
            HoverHandler { id: h }
            ToolTip.text: modelData.date + " · " + Math.round(modelData.seconds / 60) + " min · " + modelData.cards + " cartas"
            ToolTip.visible: h.hovered
        }
    }
}
