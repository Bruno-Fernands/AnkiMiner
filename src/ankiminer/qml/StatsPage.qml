import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Statistics: vocabulary over time (rebuilt from Anki's review log), frequency and HSK coverage, time and
// cards, what to watch next, and the state in Anki of the cards made here.
Item {
    id: page
    objectName: "statsPage"
    signal openMediaRequested(var media)

    property int period: 84  // days; 0 = since the beginning
    property int frequencyId: 0  // 0: the first enabled frequency list
    property var s: ({})

    function refresh() { if (visible) s = backend.statistics(period, frequencyId) }
    onVisibleChanged: refresh()
    onPeriodChanged: refresh()
    onFrequencyIdChanged: refresh()
    Timer { id: later; interval: 300; onTriggered: page.refresh() }  // statuses change on every key in the player
    Connections {
        target: backend
        function onStatsChanged() { later.restart() }
        function onLibraryChanged() { later.restart() }
        function onWordStatusChanged() { later.restart() }
        function onDictionariesChanged() { later.restart() }
    }

    function number(n) { return Number(n || 0).toLocaleString(Qt.locale("en_US"), "f", 0) }
    function hours(seconds) { return (seconds / 3600).toLocaleString(Qt.locale("en_US"), "f", 1) + " h" }
    function minutes(seconds) { return Math.round(seconds / 60) + " min" }
    function shortDate(iso) {  // with the year once the period spans more than one
        return iso ? Qt.formatDate(new Date(iso + "T12:00:00"), (s.days || 0) > 300 ? "MMM d, yyyy" : "MMM d") : ""
    }
    function percent(part, total) { return total ? Math.round(part / total * 100) + "%" : "–" }

    component Section: Card {
        default property alias content: column.data
        property alias title: label.text
        property alias note: label.note
        Layout.fillWidth: true
        implicitHeight: column.implicitHeight + 34
        ColumnLayout {
            id: column
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 18; topMargin: 16 }
            spacing: 12
            SectionLabel { id: label; Layout.fillWidth: true }
        }
    }

    // known (ink) and learning (yellow) share of a group of words; click for its unknown words
    component CoverageRow: Item {
        id: row
        required property var modelData
        signal picked()
        Layout.fillWidth: true
        implicitHeight: 30
        RowLayout {
            anchors.fill: parent
            spacing: 12
            Text { text: row.modelData.label; color: rowHover.hovered ? Theme.ink : Theme.muted; font.pixelSize: 13
                   font.weight: Font.Medium; Layout.preferredWidth: 72 }
            Rectangle {
                Layout.fillWidth: true
                height: 10; radius: 5
                color: Theme.surface2
                clip: true
                Row {
                    height: parent.height
                    Rectangle { height: parent.height; color: Theme.ink
                                width: parent.parent.width * row.modelData.known / Math.max(1, row.modelData.total) }
                    Rectangle { height: parent.height; color: Theme.learning
                                width: parent.parent.width * row.modelData.learning / Math.max(1, row.modelData.total) }
                }
            }
            Text {
                Layout.preferredWidth: 150
                horizontalAlignment: Text.AlignRight
                textFormat: Text.StyledText
                color: Theme.muted
                font.pixelSize: 13
                text: '<b><font color="' + Theme.ink + '">' + page.percent(row.modelData.known, row.modelData.total) + "</font></b> · "
                      + page.number(row.modelData.known) + "/" + page.number(row.modelData.total)
            }
        }
        HoverHandler { id: rowHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: row.picked() }
        ToolTip.visible: rowHover.hovered && !missing.opened
        ToolTip.delay: 500
        ToolTip.text: "See the unknown words"
    }

    component Legend: Row {
        spacing: 16
        Repeater {
            model: [{ text: "Known", color: Theme.ink }, { text: "Learning", color: Theme.learning }]
            Row {
                required property var modelData
                spacing: 6
                Rectangle { width: 10; height: 3; radius: 2; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                Text { text: modelData.text; color: Theme.muted; font.pixelSize: 12 }
            }
        }
    }

    component Head: Text { color: Theme.faint; font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.6 }

    component Fact: Rectangle {
        property string value
        property string label
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        implicitHeight: 58
        radius: Math.max(4, Theme.radius - 2)
        color: Theme.surface2
        Column {
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 12 }
            spacing: 2
            Text { text: value; color: Theme.ink; font.pixelSize: 16; font.weight: Font.DemiBold }
            Text { text: label; color: Theme.muted; font.pixelSize: 12 }
        }
    }

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 14

            RowLayout {  // title and period
                Layout.fillWidth: true
                Layout.topMargin: 24
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                Layout.bottomMargin: 8
                PageTitle { text: "Statistics"; Layout.fillWidth: true }
                Rectangle {
                    implicitWidth: periods.implicitWidth; implicitHeight: 34
                    radius: Math.max(4, Theme.radius - 2)
                    color: "transparent"
                    border.color: Theme.line
                    clip: true
                    Row {
                        id: periods
                        height: parent.height
                        Repeater {
                            model: [{ days: 30, text: "30 days" }, { days: 84, text: "12 weeks" }, { days: 365, text: "1 year" }, { days: 0, text: "All" }]
                            Rectangle {
                                required property var modelData
                                required property int index
                                readonly property bool on: page.period === modelData.days
                                width: periodText.implicitWidth + 28; height: parent.height
                                color: on ? Theme.surface2 : periodHover.hovered ? Theme.alpha(Theme.ink, 0.04) : "transparent"
                                Rectangle { visible: index > 0; width: 1; height: parent.height; color: Theme.line }
                                Text { id: periodText; anchors.centerIn: parent; text: modelData.text; font.pixelSize: 13
                                       font.weight: Font.Medium; color: parent.on ? Theme.ink : Theme.muted }
                                HoverHandler { id: periodHover; cursorShape: Qt.PointingHandCursor }
                                TapHandler { onTapped: page.period = modelData.days }
                            }
                        }
                    }
                }
            }

            RowLayout {  // headline numbers
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 14
                Metric {
                    label: "Known words"; value: page.number(page.s.known)
                    strong: page.s.hasHistory ? (page.s.knownGain >= 0 ? "+" : "") + page.number(page.s.knownGain) : ""
                    hint: page.s.hasHistory ? "in Anki in this period" : "interval ≥ " + backend.knownIntervalDays + " days"
                }
                Metric {
                    label: "Learning"; value: page.number(page.s.learning)
                    strong: page.s.hasHistory ? "+" + page.number(page.s.newWords) : ""
                    hint: page.s.hasHistory ? "new words in Anki in this period" : "includes cards not studied yet"
                }
                Metric {
                    label: "Time watched"; value: page.hours(page.s.seconds || 0)
                    hint: page.minutes((page.s.seconds || 0) / Math.max(1, page.s.days || 1)) + " a day on average"
                }
                Metric {
                    label: "Cards made"; value: page.number(page.s.cards)
                    hint: page.s.seconds >= 600 ? (page.s.cards / (page.s.seconds / 3600)).toFixed(0) + " per hour watched" : "in this period"
                }
            }

            Section {  // vocabulary over time
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                title: "Vocabulary"
                note: "words in Anki, from your review history"
                Text {
                    visible: !page.s.hasHistory
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    color: Theme.faint
                    font.pixelSize: 13
                    text: "The chart is built from Anki's review history the next time the app reads your cards. Open Anki, then click the Anki card at the bottom left."
                }
                Legend { visible: !!page.s.hasHistory }
                Item {
                    visible: !!page.s.hasHistory
                    Layout.fillWidth: true
                    Layout.preferredHeight: 200
                    Canvas {
                        id: chart
                        anchors.fill: parent
                        readonly property var points: page.s.vocabulary || []
                        readonly property real peak: {
                            let m = 1
                            for (const p of points) m = Math.max(m, p.known, p.learning)
                            return m * 1.1
                        }
                        function xAt(i) { return points.length < 2 ? width / 2 : i * width / (points.length - 1) }
                        function yAt(v) { return height - 4 - v / peak * (height - 8) }
                        onPointsChanged: requestPaint()
                        onWidthChanged: requestPaint()
                        onPaint: {
                            const ctx = getContext("2d")
                            ctx.reset()
                            ctx.strokeStyle = Theme.line
                            ctx.lineWidth = 1
                            for (let g = 1; g <= 4; g++) {
                                const y = Math.round(height - 4 - g * (height - 8) / 5) + 0.5
                                ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke()
                            }
                            if (!points.length) return
                            const line = key => { ctx.beginPath(); points.forEach((p, i) => i ? ctx.lineTo(xAt(i), yAt(p[key])) : ctx.moveTo(xAt(i), yAt(p[key]))) }
                            line("known")
                            ctx.lineTo(xAt(points.length - 1), height); ctx.lineTo(xAt(0), height); ctx.closePath()
                            ctx.fillStyle = Theme.alpha(Theme.ink, 0.06); ctx.fill()
                            ctx.lineWidth = 2.2; ctx.strokeStyle = Theme.ink; line("known"); ctx.stroke()
                            ctx.lineWidth = 2; ctx.strokeStyle = Theme.learning; line("learning"); ctx.stroke()
                        }
                    }
                    Repeater {  // values of the grid lines
                        model: 4
                        Text {
                            required property int index
                            x: 4; y: chart.yAt(chart.peak * (index + 1) / 5) - height - 1
                            text: page.number(Math.round(chart.peak * (index + 1) / 5))
                            color: Theme.faint; font.pixelSize: 11
                        }
                    }
                    Item {  // hover: the day under the pointer
                        id: probe
                        anchors.fill: parent
                        readonly property int index: hover.hovered && chart.points.length
                            ? Math.max(0, Math.min(chart.points.length - 1, Math.round(hover.point.position.x / Math.max(1, width) * (chart.points.length - 1)))) : -1
                        readonly property var point: index >= 0 ? chart.points[index] : null
                        HoverHandler { id: hover }
                        Rectangle { visible: probe.point !== null; x: chart.xAt(probe.index); width: 1; height: parent.height; color: Theme.faint }
                        Rectangle {
                            visible: probe.point !== null
                            x: Math.min(parent.width - width, Math.max(0, chart.xAt(probe.index) + 10)); y: 6
                            width: probeText.implicitWidth + 20; height: probeText.implicitHeight + 12
                            radius: 6; color: Theme.surface2; border.color: Theme.line
                            Text {
                                id: probeText
                                anchors.centerIn: parent
                                textFormat: Text.StyledText
                                font.pixelSize: 12
                                color: Theme.muted
                                text: probe.point ? page.shortDate(probe.point.date) + "<br><font color='" + Theme.ink + "'>" + page.number(probe.point.known)
                                                    + " known</font><br><font color='" + Theme.learning + "'>" + page.number(probe.point.learning) + " learning</font>" : ""
                            }
                        }
                    }
                }
                RowLayout {  // dates
                    visible: !!page.s.hasHistory
                    Layout.fillWidth: true
                    Repeater {
                        model: 4
                        Text {
                            required property int index
                            readonly property var pts: page.s.vocabulary || []
                            Layout.fillWidth: true
                            horizontalAlignment: index === 0 ? Text.AlignLeft : index === 3 ? Text.AlignRight : Text.AlignHCenter
                            text: pts.length ? page.shortDate(pts[Math.round(index * (pts.length - 1) / 3)].date) : ""
                            color: Theme.faint; font.pixelSize: 11
                        }
                    }
                }
            }

            RowLayout {  // frequency and HSK coverage
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 14
                visible: (page.s.frequency || []).length > 0 || (page.s.hsk || []).length > 0
                Section {
                    visible: (page.s.frequency || []).length > 0
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    title: "Most frequent words"
                    note: (page.s.frequencyLists || []).length === 1 ? page.s.frequencyLists[0].title : ""
                    ComboBox {
                        visible: (page.s.frequencyLists || []).length > 1
                        Layout.preferredWidth: 200
                        model: page.s.frequencyLists || []
                        textRole: "title"
                        valueRole: "id"
                        currentIndex: Math.max(0, model.findIndex(f => f.id === page.s.frequencyId))
                        onActivated: page.frequencyId = currentValue
                    }
                    Repeater {
                        model: page.s.frequency || []
                        CoverageRow { onPicked: missing.show("frequency", page.s.frequencyId, modelData.top, "Unknown words in the " + modelData.label) }
                    }
                    Text {
                        readonly property var first: (page.s.frequency || [])[0]
                        visible: first !== undefined
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        textFormat: Text.StyledText
                        color: Theme.muted
                        font.pixelSize: 13
                        text: first ? "Of the " + page.number(first.top) + " most frequent words, <b><font color='" + Theme.ink + "'>"
                                      + page.number(first.total - first.known - first.learning) + "</font></b> are still unknown. Click a row to see them." : ""
                    }
                }
                Section {
                    visible: (page.s.hsk || []).length > 0
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    title: "HSK levels"
                    Legend {}
                    Repeater {
                        model: page.s.hsk || []
                        CoverageRow { onPicked: missing.show("hsk", page.s.hskId, modelData.level, "Unknown words in " + modelData.label) }
                    }
                    Text { text: "Click a level to see its unknown words."; color: Theme.muted; font.pixelSize: 13 }
                }
            }

            Section {  // time and cards
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                title: "Time and cards"
                note: (page.s.weekly ? "minutes watched per week" : "minutes watched per day") + " · dots: cards made"
                Item {
                    id: bars
                    Layout.fillWidth: true
                    Layout.preferredHeight: 140
                    readonly property var items: page.s.time || []
                    readonly property real most: {
                        let m = 1
                        for (const d of items) m = Math.max(m, d.seconds)
                        return m
                    }
                    readonly property real slot: width / Math.max(1, items.length)
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
                    Repeater {
                        model: bars.items
                        Item {
                            required property var modelData
                            required property int index
                            x: index * bars.slot
                            width: bars.slot
                            height: bars.height
                            Rectangle {
                                anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                                width: Math.max(2, bars.slot - Math.min(6, bars.slot * 0.35))
                                height: modelData.seconds ? Math.max(3, (bars.height - 18) * modelData.seconds / bars.most) : 2
                                radius: Math.min(3, width / 2)
                                color: modelData.seconds ? Theme.accent : Theme.surface2
                                opacity: barHover.hovered ? 1 : 0.85
                                Rectangle {  // cards made
                                    visible: modelData.cards > 0
                                    anchors { bottom: parent.top; bottomMargin: 4; horizontalCenter: parent.horizontalCenter }
                                    width: Math.min(7, Math.max(4, bars.slot * 0.5)); height: width; radius: width / 2
                                    color: Theme.ink
                                }
                            }
                            HoverHandler { id: barHover }
                            ToolTip.visible: barHover.hovered
                            ToolTip.text: (page.s.weekly ? "Week of " : "") + page.shortDate(modelData.date) + " · "
                                          + page.minutes(modelData.seconds) + " · " + modelData.cards + (modelData.cards === 1 ? " card" : " cards")
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: -6
                    Repeater {
                        model: 4
                        Text {
                            required property int index
                            readonly property var items: page.s.time || []
                            Layout.fillWidth: true
                            horizontalAlignment: index === 0 ? Text.AlignLeft : index === 3 ? Text.AlignRight : Text.AlignHCenter
                            text: items.length ? page.shortDate(items[Math.round(index * (items.length - 1) / 3)].date) : ""
                            color: Theme.faint; font.pixelSize: 11
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Fact { value: page.number(page.s.longestStreak) + (page.s.longestStreak === 1 ? " day" : " days"); label: "longest streak" }
                    Fact { value: page.number(page.s.currentStreak) + (page.s.currentStreak === 1 ? " day" : " days"); label: "current streak" }
                    Fact { value: page.s.activeHour >= 0 ? page.s.activeHour + "–" + (page.s.activeHour + 1) % 24 + " h" : "–"; label: "most active hour" }
                    Fact { value: page.number(page.s.activeDays) + " of " + page.number(page.s.days); label: "days with activity" }
                }
            }

            Section {  // what to watch next
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                title: "What to watch next"
                note: "your library, by how much of it you understand"
                Text {
                    visible: (page.s.library || []).length === 0
                    text: "Videos show up here once you open them with Chinese subtitles."
                    color: Theme.faint; font.pixelSize: 13
                }
                RowLayout {  // column titles, on the rows' margins
                    visible: (page.s.library || []).length > 0
                    Layout.fillWidth: true
                    Layout.leftMargin: 6
                    Layout.rightMargin: 6
                    spacing: 16
                    Head { text: "VIDEO"; Layout.fillWidth: true }
                    Head { text: "UNDERSTOOD"; Layout.preferredWidth: 170 }
                    Head { text: "UNKNOWN WORDS"; Layout.preferredWidth: 110 }
                    Head { text: "CARDS MADE"; Layout.preferredWidth: 90 }
                    Item { Layout.preferredWidth: 84 }
                }
                Repeater {
                    model: (page.s.library || []).slice(0, 10)
                    Rectangle {
                        id: video
                        required property var modelData
                        readonly property string level: modelData.coverage >= 0.95 ? "easy" : modelData.coverage >= 0.85 ? "good next" : "hard"
                        Layout.fillWidth: true
                        Layout.topMargin: -6
                        implicitHeight: 54
                        radius: Math.max(4, Theme.radius - 4)
                        color: videoHover.hovered ? Theme.surface2 : "transparent"
                        Rectangle { width: parent.width; height: 1; color: Theme.line }
                        RowLayout {
                            anchors { fill: parent; leftMargin: 6; rightMargin: 6 }
                            spacing: 16
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12
                                Rectangle {
                                    width: 64; height: 36; radius: 5
                                    color: Theme.surface2
                                    clip: true
                                    Image { anchors.fill: parent; source: video.modelData.thumbnail; fillMode: Image.PreserveAspectCrop; asynchronous: true }
                                }
                                Text { text: video.modelData.title; color: Theme.ink; font.pixelSize: 13; font.weight: Font.Medium
                                       elide: Text.ElideRight; Layout.fillWidth: true; font.family: Theme.fontUi + ", " + Theme.fontHan }
                            }
                            RowLayout {
                                Layout.preferredWidth: 170
                                spacing: 10
                                Rectangle {
                                    Layout.preferredWidth: 110; height: 8; radius: 4; color: Theme.surface2
                                    Rectangle { width: parent.width * video.modelData.coverage; height: parent.height; radius: 4; color: Theme.ink }
                                }
                                Text { text: Math.round(video.modelData.coverage * 100) + "%"; color: Theme.ink; font.pixelSize: 13; font.weight: Font.DemiBold }
                            }
                            Text { text: page.number(video.modelData.unknownWords); color: Theme.muted; font.pixelSize: 13; Layout.preferredWidth: 110 }
                            Text { text: page.number(video.modelData.cards); color: Theme.muted; font.pixelSize: 13; Layout.preferredWidth: 90 }
                            Item {
                                Layout.preferredWidth: 84
                                implicitHeight: 22
                                Rectangle {
                                    readonly property color tint: video.level === "good next" ? Theme.accent : video.level === "hard" ? Theme.unknown : Theme.muted
                                    width: chipText.implicitWidth + 18; height: 22; radius: 11
                                    color: Theme.alpha(tint, video.level === "easy" ? 0.1 : 0.13)
                                    Text { id: chipText; anchors.centerIn: parent; text: video.level; color: parent.tint; font.pixelSize: 12; font.weight: Font.DemiBold }
                                }
                            }
                        }
                        HoverHandler { id: videoHover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: page.openMediaRequested(video.modelData) }
                    }
                }
            }

            Section {  // state of the cards made here
                id: minedSection
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                Layout.bottomMargin: 28
                title: "Cards you mined"
                note: "their words in Anki"
                readonly property var parts: {
                    const m = page.s.mined || {}
                    return [{ key: "new", text: "New", color: Theme.faint }, { key: "learning", text: "Learning (&lt; 7 days)", color: Theme.unknown },
                            { key: "young", text: "Young (7–" + (backend.knownIntervalDays - 1) + " days)", color: Theme.learning },
                            { key: "known", text: "Known (" + backend.knownIntervalDays + "+ days)", color: Theme.ink },
                            { key: "gone", text: "No longer in Anki", color: Theme.line }].map(p => Object.assign(p, { count: m[p.key] || 0 }))
                }
                readonly property int total: parts.reduce((n, p) => n + p.count, 0)
                Text { visible: minedSection.total === 0; text: "No cards made in AnkiMiner yet."; color: Theme.faint; font.pixelSize: 13 }
                RowLayout {
                    visible: minedSection.total > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: 18
                    spacing: 2
                    Repeater {
                        model: minedSection.parts.filter(p => p.count > 0)
                        Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: modelData.count
                            Layout.fillHeight: true
                            radius: 4
                            color: modelData.color
                        }
                    }
                }
                Flow {
                    visible: minedSection.total > 0
                    Layout.fillWidth: true
                    spacing: 22
                    Repeater {
                        model: minedSection.parts.filter(p => p.count > 0 || p.key !== "gone")
                        Row {
                            required property var modelData
                            spacing: 7
                            Rectangle { width: 9; height: 9; radius: 2; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: modelData.text + "  <b><font color='" + Theme.ink + "'>" + modelData.count + "</font></b>"
                                   textFormat: Text.StyledText; color: Theme.muted; font.pixelSize: 13 }
                        }
                    }
                }
            }
        }
    }

    Popup {  // unknown words of a frequency tier or an HSK level
        id: missing
        objectName: "missingWords"
        property string title
        property var words: []
        function show(kind, dictId, value, heading) {
            title = heading
            words = backend.missingWords(kind, dictId, value)
            open()
        }
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(800, page.width - 64)
        height: Math.min(600, page.height - 64)
        modal: true
        focus: true  // Esc closes it
        padding: 20
        background: Rectangle { color: Theme.surface; border.color: Theme.line; radius: Theme.radius + 4 }
        Overlay.modal: Rectangle { color: "#80000000" }
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Text { text: missing.title; color: Theme.ink; font.pixelSize: 16; font.weight: Font.DemiBold; Layout.fillWidth: true; elide: Text.ElideRight }
                Text { text: missing.words.length >= 300 ? "first 300" : missing.words.length + (missing.words.length === 1 ? " word" : " words")
                       color: Theme.faint; font.pixelSize: 13 }
                AppButton { kind: "ghost"; iconName: "close"; onClicked: missing.close() }
            }
            Text {
                visible: missing.words.length === 0
                text: "None: you know or are learning all of them."
                color: Theme.muted; font.pixelSize: 13
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: missing.words
                ScrollBar.vertical: ScrollBar {}
                delegate: RowLayout {
                    id: wordRow
                    required property var modelData
                    // stays in the list once changed, so a misclick is easy to undo
                    readonly property string status: { backend.statusRevision; return backend.wordStatus(modelData.word) }
                    width: ListView.view.width - 12
                    height: 44
                    spacing: 14
                    Text { text: backend.convertScript(wordRow.modelData.word, backend.subtitleScript)
                           color: wordRow.status === "unknown" || wordRow.status === "learning" ? Theme.status[wordRow.status] : Theme.ink
                           font.family: Theme.hanFont(backend.subtitleScript); font.pixelSize: 20; Layout.preferredWidth: 90 }
                    Text { text: wordRow.modelData.pinyin; color: Theme.accent; font.pixelSize: 13; Layout.preferredWidth: 110; elide: Text.ElideRight }
                    Text { text: wordRow.modelData.gloss; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true; elide: Text.ElideRight }
                    Rectangle {  // status picker, like the word popup's
                        Layout.preferredWidth: 300
                        implicitHeight: 28
                        radius: Math.max(4, Theme.radius - 2)
                        color: "transparent"
                        border.color: Theme.line
                        clip: true
                        RowLayout {
                            anchors.fill: parent
                            spacing: 0
                            Repeater {
                                model: ["known", "learning", "unknown", "ignored"]
                                Rectangle {
                                    required property string modelData
                                    required property int index
                                    readonly property bool on: wordRow.status === modelData
                                    readonly property color tint: Theme.status[modelData] === Theme.ink ? Theme.accent : Theme.status[modelData]
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    color: on ? Theme.alpha(tint, 0.16) : segHover.hovered ? Theme.alpha(Theme.ink, 0.05) : "transparent"
                                    Rectangle { visible: index > 0; width: 1; height: parent.height; color: Theme.line }
                                    Text { anchors.centerIn: parent; text: Theme.statusNames[modelData]; font.pixelSize: 12
                                           font.weight: parent.on ? Font.DemiBold : Font.Normal; color: parent.on ? parent.tint : Theme.muted }
                                    HoverHandler { id: segHover; cursorShape: Qt.PointingHandCursor }
                                    TapHandler { onTapped: backend.setWordStatus(wordRow.modelData.word, modelData) }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
