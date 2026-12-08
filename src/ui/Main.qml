import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

ApplicationWindow {
    id: root
    width: 800
    height: 755
    minimumWidth: 680
    minimumHeight: 635
    visible: true
    title: "Ultra HDR PNG Converter"
    color: "#1d1d1d"

    // Capture One-inspired neutral studio charcoal palette
    palette.window: "#1d1d1d"
    palette.windowText: "#e6e6e6"
    palette.base: "#181818"
    palette.alternateBase: "#242424"
    palette.text: "#e6e6e6"
    palette.button: "#2b2b2b"
    palette.buttonText: "#e6e6e6"
    palette.highlight: "#e87d24"
    palette.highlightedText: "#ffffff"

    readonly property color bgStudio: "#1d1d1d"
    readonly property color bgPanel: "#252525"
    readonly property color bgWell: "#171717"
    readonly property color bgCard: "#2b2b2b"
    readonly property color borderHairline: "#383838"
    readonly property color borderTopSheen: "#424242"
    readonly property color c1Orange: "#e87d24"
    readonly property color c1OrangeBright: "#f59e42"
    readonly property color c1Gold: "#f6b93b"
    readonly property color hdrCyan: "#38bdf8"
    readonly property color successColor: "#2ecc71"
    readonly property color errorColor: "#ef5350"
    readonly property color textPrimary: "#ebebeb"
    readonly property color textSecondary: "#9a9a9a"
    readonly property color textMuted: "#6c6c6c"

    component StudioButton: Button {
        id: sbtn
        property bool primary: false
        implicitHeight: 30
        leftPadding: 14
        rightPadding: 14
        font.pixelSize: 12
        font.weight: primary ? Font.DemiBold : Font.Medium
        background: Rectangle {
            radius: 4
            color: {
                if (sbtn.primary) {
                    if (sbtn.down) return "#c96615"
                    return sbtn.hovered ? root.c1OrangeBright : root.c1Orange
                }
                if (sbtn.down) return "#1f1f1f"
                return sbtn.hovered ? "#363636" : "#2e2e2e"
            }
            border.color: sbtn.primary ? "#ffae5c" : root.borderHairline
            border.width: 1
            Behavior on color { ColorAnimation { duration: 90 } }
        }
        contentItem: Text {
            text: sbtn.text
            font: sbtn.font
            color: sbtn.primary ? "#14100c" : root.textPrimary
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    component StudioSlider: Slider {
        id: sslider
        implicitHeight: 22
        background: Rectangle {
            x: sslider.leftPadding
            y: sslider.topPadding + sslider.availableHeight / 2 - height / 2
            width: sslider.availableWidth
            height: 3
            radius: 1.5
            color: "#151515"
            border.color: "#333333"
            border.width: 0.5

            Rectangle {
                width: sslider.visualPosition * parent.width
                height: parent.height
                radius: 1.5
                color: sslider.enabled ? root.c1Orange : "#4a4a4a"
            }
        }
        handle: Rectangle {
            x: sslider.leftPadding + sslider.visualPosition * (sslider.availableWidth - width)
            y: sslider.topPadding + sslider.availableHeight / 2 - height / 2
            width: 13
            height: 13
            radius: 6.5
            color: sslider.pressed ? root.c1Gold : (sslider.hovered ? "#ffffff" : "#dcdcdc")
            border.color: sslider.enabled ? root.c1Orange : "#555555"
            border.width: 1.5
            Behavior on color { ColorAnimation { duration: 80 } }
        }
    }

    component StudioCheckBox: CheckBox {
        id: scb
        font.pixelSize: 12
        indicator: Rectangle {
            implicitWidth: 16
            implicitHeight: 16
            x: scb.leftPadding
            y: parent.height / 2 - height / 2
            radius: 3
            color: scb.checked ? root.c1Orange : root.bgWell
            border.color: scb.checked ? root.c1OrangeBright : "#505050"
            border.width: 1

            Text {
                anchors.centerIn: parent
                visible: scb.checked
                text: "✓"
                font.pixelSize: 11
                font.weight: Font.Bold
                color: "#14100c"
            }
        }
        contentItem: Text {
            text: scb.text
            font: scb.font
            color: root.textPrimary
            verticalAlignment: Text.AlignVCenter
            leftPadding: scb.indicator.width + scb.spacing
        }
    }

    component TelemetryBadge: Rectangle {
        id: tbadge
        property string labelText: ""
        property color badgeColor: "#1a1a1a"
        property color badgeBorder: root.borderHairline
        property color badgeTextColor: root.textSecondary
        implicitWidth: badgeLbl.implicitWidth + 14
        implicitHeight: 20
        radius: 3
        color: badgeColor
        border.color: badgeBorder
        border.width: 1

        Label {
            id: badgeLbl
            anchors.centerIn: parent
            text: tbadge.labelText
            font.pixelSize: 10
            font.weight: Font.DemiBold
            font.letterSpacing: 0.5
            color: tbadge.badgeTextColor
        }
    }

    // Medieval geometric scrollwork & filigree border (3 distinct pure-geometry variants)
    component FiligreeFrame: Canvas {
        id: fframe
        property int patternVariant: 0  // 0: Octagram & Volutes, 1: Concentric Arcs & S-Scrolls, 2: Crenellated Knot & Arch
        property bool highlighted: false
        property bool drawSideClasps: true
        property real cornerScale: 1.0
        property color bronzeColor: highlighted ? root.c1OrangeBright : "#8f6232"
        property color goldColor: highlighted ? root.c1Gold : "#c98b3e"
        property color pewterColor: highlighted ? "#6b5a48" : "#454545"

        anchors.fill: parent
        z: 10

        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPatternVariantChanged: requestPaint()
        onHighlightedChanged: requestPaint()
        onBronzeColorChanged: requestPaint()
        onGoldColorChanged: requestPaint()

        function drawSpiral(ctx, x, y, r, turns, startAngle, ccw) {
            ctx.beginPath()
            var steps = 28
            var dir = ccw ? -1 : 1
            for (var i = 0; i <= steps; i++) {
                var t = i / steps
                var ang = startAngle + dir * t * turns * Math.PI * 2
                var rad = r * (1.0 - t * 0.78)
                var px = x + Math.cos(ang) * rad
                var py = y + Math.sin(ang) * rad
                if (i === 0) ctx.moveTo(px, py)
                else ctx.lineTo(px, py)
            }
            ctx.stroke()
        }

        function drawDiamond(ctx, cx, cy, rx, ry) {
            ctx.beginPath()
            ctx.moveTo(cx, cy - ry)
            ctx.lineTo(cx + rx, cy)
            ctx.lineTo(cx, cy + ry)
            ctx.lineTo(cx - rx, cy)
            ctx.closePath()
        }

        // Variant 0: Architectural Octagram & Double-Volute (Export Settings)
        function drawCornerVariant0(ctx, s) {
            ctx.strokeStyle = pewterColor
            ctx.lineWidth = 1.0
            ctx.beginPath()
            ctx.moveTo(5, 28 * s)
            ctx.lineTo(5, 11 * s)
            ctx.lineTo(11 * s, 5)
            ctx.lineTo(28 * s, 5)
            ctx.stroke()

            ctx.strokeStyle = bronzeColor
            ctx.lineWidth = 1.15
            ctx.beginPath()
            ctx.moveTo(8, 22 * s)
            ctx.lineTo(8, 13 * s)
            ctx.lineTo(13 * s, 8)
            ctx.lineTo(22 * s, 8)
            ctx.stroke()

            ctx.save()
            ctx.translate(10.5 * s, 10.5 * s)
            ctx.strokeStyle = goldColor
            ctx.lineWidth = 0.9
            ctx.strokeRect(-3.4 * s, -3.4 * s, 6.8 * s, 6.8 * s)
            ctx.rotate(Math.PI / 4)
            ctx.strokeRect(-3.4 * s, -3.4 * s, 6.8 * s, 6.8 * s)
            ctx.restore()

            ctx.fillStyle = goldColor
            ctx.beginPath()
            ctx.arc(10.5 * s, 10.5 * s, 1.5 * s, 0, Math.PI * 2)
            ctx.fill()

            ctx.strokeStyle = bronzeColor
            ctx.lineWidth = 1.1
            ctx.beginPath()
            ctx.moveTo(16 * s, 5.5)
            ctx.lineTo(38 * s, 5.5)
            ctx.moveTo(5.5, 16 * s)
            ctx.lineTo(5.5, 38 * s)
            ctx.stroke()
            drawSpiral(ctx, 27 * s, 10.2 * s, 4.6 * s, 1.15, -Math.PI / 2, false)
            drawSpiral(ctx, 37.5 * s, 8.2 * s, 2.8 * s, 1.0, -Math.PI / 2, true)
            drawSpiral(ctx, 10.2 * s, 27 * s, 4.6 * s, 1.15, Math.PI, true)
            drawSpiral(ctx, 8.2 * s, 37.5 * s, 2.8 * s, 1.0, Math.PI, false)

            ctx.strokeStyle = goldColor
            ctx.lineWidth = 0.9
            drawDiamond(ctx, 43 * s, 5.5, 3.0 * s, 2.0 * s)
            ctx.stroke()
            drawDiamond(ctx, 5.5, 43 * s, 2.0 * s, 3.0 * s)
            ctx.stroke()

            ctx.fillStyle = goldColor
            ctx.beginPath()
            ctx.arc(49 * s, 5.5, 1.0, 0, Math.PI * 2)
            ctx.arc(5.5, 49 * s, 1.0, 0, Math.PI * 2)
            ctx.fill()
        }

        // Variant 1: Concentric Corner Fans & Opposing S-Scrolls (Drop Deck)
        function drawCornerVariant1(ctx, s) {
            // Concentric quarter-circle corner arcs
            ctx.strokeStyle = bronzeColor
            ctx.lineWidth = 1.15
            ctx.beginPath()
            ctx.arc(5, 5, 12 * s, 0, Math.PI / 2)
            ctx.stroke()
            ctx.strokeStyle = pewterColor
            ctx.lineWidth = 0.95
            ctx.beginPath()
            ctx.arc(5, 5, 17 * s, 0, Math.PI / 2)
            ctx.stroke()
            ctx.strokeStyle = goldColor
            ctx.lineWidth = 0.9
            ctx.beginPath()
            ctx.arc(5, 5, 7 * s, 0, Math.PI / 2)
            ctx.stroke()

            // Radial geometric fan spokes
            ctx.strokeStyle = bronzeColor
            ctx.lineWidth = 0.85
            for (var k = 1; k <= 3; k++) {
                var ang = (Math.PI / 2) * (k / 4.0)
                ctx.beginPath()
                ctx.moveTo(5 + Math.cos(ang) * 7 * s, 5 + Math.sin(ang) * 7 * s)
                ctx.lineTo(5 + Math.cos(ang) * 17 * s, 5 + Math.sin(ang) * 17 * s)
                ctx.stroke()
            }

            // Opposing geometric S-scroll waves along edges
            ctx.strokeStyle = goldColor
            ctx.lineWidth = 1.05
            ctx.beginPath()
            ctx.moveTo(22 * s, 5.5)
            ctx.lineTo(48 * s, 5.5)
            ctx.moveTo(5.5, 22 * s)
            ctx.lineTo(5.5, 48 * s)
            ctx.stroke()

            ctx.strokeStyle = bronzeColor
            drawSpiral(ctx, 27 * s, 9.5 * s, 4.0 * s, 1.1, -Math.PI / 2, true)
            drawSpiral(ctx, 35 * s, 9.5 * s, 4.0 * s, 1.1, -Math.PI / 2, false)
            drawSpiral(ctx, 9.5 * s, 27 * s, 4.0 * s, 1.1, Math.PI, false)
            drawSpiral(ctx, 9.5 * s, 35 * s, 4.0 * s, 1.1, Math.PI, true)

            // Triple chevron ticks
            ctx.strokeStyle = goldColor
            ctx.lineWidth = 0.95
            for (var c = 0; c < 3; c++) {
                var off = (41 + c * 4.5) * s
                ctx.beginPath()
                ctx.moveTo(off - 2, 4)
                ctx.lineTo(off + 1, 6.5)
                ctx.lineTo(off - 2, 9)
                ctx.moveTo(4, off - 2)
                ctx.lineTo(6.5, off + 1)
                ctx.lineTo(9, off - 2)
                ctx.stroke()
            }
        }

        // Variant 2: Crenellated Battlement & Interlocking Square Knot (Export Log)
        function drawCornerVariant2(ctx, s) {
            // Interlocking orthogonal + rotated square knot in corner
            ctx.strokeStyle = bronzeColor
            ctx.lineWidth = 1.1
            ctx.strokeRect(5.5, 5.5, 11 * s, 11 * s)
            ctx.save()
            ctx.translate(11 * s, 11 * s)
            ctx.rotate(Math.PI / 4)
            ctx.strokeStyle = goldColor
            ctx.lineWidth = 0.95
            ctx.strokeRect(-4.6 * s, -4.6 * s, 9.2 * s, 9.2 * s)
            ctx.restore()

            ctx.fillStyle = goldColor
            ctx.fillRect(10 * s, 10 * s, 2.2 * s, 2.2 * s)

            // Stepped crenellated (battlement) geometric border along edges
            ctx.strokeStyle = bronzeColor
            ctx.lineWidth = 1.05
            ctx.beginPath()
            ctx.moveTo(18 * s, 5.5)
            ctx.lineTo(24 * s, 5.5)
            ctx.lineTo(24 * s, 10 * s)
            ctx.lineTo(31 * s, 10 * s)
            ctx.lineTo(31 * s, 5.5)
            ctx.lineTo(38 * s, 5.5)
            ctx.lineTo(38 * s, 9.5 * s)
            ctx.lineTo(44 * s, 9.5 * s)
            ctx.lineTo(44 * s, 5.5)
            ctx.lineTo(52 * s, 5.5)

            ctx.moveTo(5.5, 18 * s)
            ctx.lineTo(5.5, 24 * s)
            ctx.lineTo(10 * s, 24 * s)
            ctx.lineTo(10 * s, 31 * s)
            ctx.lineTo(5.5, 31 * s)
            ctx.lineTo(5.5, 38 * s)
            ctx.lineTo(9.5 * s, 38 * s)
            ctx.lineTo(9.5 * s, 44 * s)
            ctx.lineTo(5.5, 44 * s)
            ctx.lineTo(5.5, 52 * s)
            ctx.stroke()

            // Crisp tight square-nested curls inside battlements
            ctx.strokeStyle = goldColor
            ctx.lineWidth = 0.9
            drawSpiral(ctx, 27.5 * s, 7.6 * s, 2.5 * s, 0.95, Math.PI / 2, false)
            drawSpiral(ctx, 7.6 * s, 27.5 * s, 2.5 * s, 0.95, 0, true)

            ctx.fillStyle = pewterColor
            ctx.fillRect(40 * s, 6.2, 2.2, 2.2)
            ctx.fillRect(6.2, 40 * s, 2.2, 2.2)
        }

        function drawHorizontalClasp(ctx, cx, y, flipY) {
            var dir = flipY ? -1 : 1
            ctx.save()
            ctx.translate(cx, y)
            ctx.scale(1, dir)

            if (patternVariant === 1) {
                // Triple-diamond crown clasp
                ctx.strokeStyle = bronzeColor
                ctx.lineWidth = 1.15
                ctx.beginPath()
                ctx.moveTo(-48, 0)
                ctx.lineTo(-22, 0)
                ctx.moveTo(22, 0)
                ctx.lineTo(48, 0)
                ctx.stroke()

                drawSpiral(ctx, -26, 4.5, 4.4, 1.15, -Math.PI / 2, false)
                drawSpiral(ctx, 26, 4.5, 4.4, 1.15, -Math.PI / 2, true)

                ctx.strokeStyle = goldColor
                ctx.lineWidth = 1.05
                drawDiamond(ctx, 0, 2.5, 10.5, 5.5)
                ctx.stroke()
                drawDiamond(ctx, -15, 1.5, 5.0, 2.8)
                ctx.stroke()
                drawDiamond(ctx, 15, 1.5, 5.0, 2.8)
                ctx.stroke()
                ctx.fillStyle = goldColor
                drawDiamond(ctx, 0, 2.5, 3.8, 2.0)
                ctx.fill()
            } else if (patternVariant === 2) {
                // Stepped Gothic keystone arch clasp
                ctx.strokeStyle = bronzeColor
                ctx.lineWidth = 1.1
                ctx.beginPath()
                ctx.moveTo(-44, 0)
                ctx.lineTo(-16, 0)
                ctx.lineTo(-16, 4.5)
                ctx.lineTo(-8, 4.5)
                ctx.lineTo(-8, 8.0)
                ctx.lineTo(8, 8.0)
                ctx.lineTo(8, 4.5)
                ctx.lineTo(16, 4.5)
                ctx.lineTo(16, 0)
                ctx.lineTo(44, 0)
                ctx.stroke()

                ctx.strokeStyle = goldColor
                ctx.lineWidth = 1.0
                ctx.strokeRect(-4.5, -1.5, 9, 6.5)
                ctx.fillStyle = goldColor
                drawDiamond(ctx, 0, 1.8, 2.8, 2.8)
                ctx.fill()
                ctx.beginPath()
                ctx.arc(-28, 3.0, 1.3, 0, Math.PI * 2)
                ctx.arc(28, 3.0, 1.3, 0, Math.PI * 2)
                ctx.fill()
            } else {
                // Variant 0: Mirrored C-scrolls + faceted lozenge
                ctx.strokeStyle = bronzeColor
                ctx.lineWidth = 1.15
                ctx.beginPath()
                ctx.moveTo(-42, 0)
                ctx.lineTo(-14, 0)
                ctx.moveTo(14, 0)
                ctx.lineTo(42, 0)
                ctx.stroke()

                drawSpiral(ctx, -18, 4.5, 4.2, 1.05, -Math.PI / 2, true)
                drawSpiral(ctx, 18, 4.5, 4.2, 1.05, -Math.PI / 2, false)
                drawSpiral(ctx, -30, 3.4, 2.8, 0.95, -Math.PI / 2, false)
                drawSpiral(ctx, 30, 3.4, 2.8, 0.95, -Math.PI / 2, true)

                ctx.strokeStyle = goldColor
                ctx.lineWidth = 1.05
                drawDiamond(ctx, 0, 2.0, 9.5, 4.8)
                ctx.stroke()
                ctx.fillStyle = goldColor
                drawDiamond(ctx, 0, 2.0, 3.5, 1.8)
                ctx.fill()

                ctx.beginPath()
                ctx.arc(-47, 0, 1.1, 0, Math.PI * 2)
                ctx.arc(47, 0, 1.1, 0, Math.PI * 2)
                ctx.fill()
            }
            ctx.restore()
        }

        function drawVerticalClasp(ctx, x, cy, flipX) {
            var dir = flipX ? -1 : 1
            ctx.save()
            ctx.translate(x, cy)
            ctx.scale(dir, 1)

            if (patternVariant === 1) {
                // Concentric arc + opposing scrolls
                ctx.strokeStyle = bronzeColor
                ctx.lineWidth = 1.1
                ctx.beginPath()
                ctx.moveTo(0, -34)
                ctx.lineTo(0, -14)
                ctx.moveTo(0, 14)
                ctx.lineTo(0, 34)
                ctx.stroke()
                ctx.strokeStyle = goldColor
                ctx.beginPath()
                ctx.arc(0, 0, 9.5, -Math.PI / 2, Math.PI / 2)
                ctx.stroke()
                drawDiamond(ctx, 2.0, 0, 3.5, 6.0)
                ctx.stroke()
            } else if (patternVariant === 2) {
                // Stepped battlement vertical clasp
                ctx.strokeStyle = bronzeColor
                ctx.lineWidth = 1.05
                ctx.beginPath()
                ctx.moveTo(0, -30)
                ctx.lineTo(0, -11)
                ctx.lineTo(5.0, -11)
                ctx.lineTo(5.0, 11)
                ctx.lineTo(0, 11)
                ctx.lineTo(0, 30)
                ctx.stroke()
                ctx.fillStyle = goldColor
                ctx.fillRect(1.2, -3.5, 2.5, 7.0)
            } else {
                ctx.strokeStyle = bronzeColor
                ctx.lineWidth = 1.1
                ctx.beginPath()
                ctx.moveTo(0, -34)
                ctx.lineTo(0, -12)
                ctx.moveTo(0, 12)
                ctx.lineTo(0, 34)
                ctx.stroke()

                drawSpiral(ctx, 4.2, -16, 3.8, 1.0, Math.PI, false)
                drawSpiral(ctx, 4.2, 16, 3.8, 1.0, Math.PI, true)

                ctx.strokeStyle = goldColor
                ctx.lineWidth = 1.0
                drawDiamond(ctx, 1.8, 0, 4.4, 8.5)
                ctx.stroke()
                ctx.fillStyle = goldColor
                drawDiamond(ctx, 1.8, 0, 1.6, 3.2)
                ctx.fill()
            }
            ctx.restore()
        }

        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (width < 80 || height < 40) return

            var s = cornerScale

            // Recessed filigree rule styled per variant
            ctx.save()
            ctx.strokeStyle = pewterColor
            ctx.lineWidth = 0.9
            if (patternVariant === 1) ctx.setLineDash([5, 3, 1.5, 3])
            else if (patternVariant === 2) ctx.setLineDash([4, 4])
            else ctx.setLineDash([2, 4])

            ctx.beginPath()
            ctx.moveTo(54 * s, 5.5)
            ctx.lineTo(width / 2 - 52, 5.5)
            ctx.moveTo(width / 2 + 52, 5.5)
            ctx.lineTo(width - 54 * s, 5.5)

            ctx.moveTo(54 * s, height - 5.5)
            ctx.lineTo(width / 2 - 52, height - 5.5)
            ctx.moveTo(width / 2 + 52, height - 5.5)
            ctx.lineTo(width - 54 * s, height - 5.5)

            if (height > 120) {
                ctx.moveTo(5.5, 54 * s)
                ctx.lineTo(5.5, height / 2 - 38)
                ctx.moveTo(5.5, height / 2 + 38)
                ctx.lineTo(5.5, height - 54 * s)

                ctx.moveTo(width - 5.5, 54 * s)
                ctx.lineTo(width - 5.5, height / 2 - 38)
                ctx.moveTo(width - 5.5, height / 2 + 38)
                ctx.lineTo(width - 5.5, height - 54 * s)
            }
            ctx.stroke()
            ctx.restore()

            var corners = [
                [0, 0, 1, 1],
                [width, 0, -1, 1],
                [0, height, 1, -1],
                [width, height, -1, -1]
            ]
            for (var i = 0; i < corners.length; i++) {
                ctx.save()
                ctx.translate(corners[i][0], corners[i][1])
                ctx.scale(corners[i][2], corners[i][3])
                if (patternVariant === 1) drawCornerVariant1(ctx, s)
                else if (patternVariant === 2) drawCornerVariant2(ctx, s)
                else drawCornerVariant0(ctx, s)
                ctx.restore()
            }

            if (width >= 260) {
                drawHorizontalClasp(ctx, width / 2, 5.5, false)
                drawHorizontalClasp(ctx, width / 2, height - 5.5, true)
            }
            if (drawSideClasps && height >= 140) {
                drawVerticalClasp(ctx, 5.5, height / 2, false)
                drawVerticalClasp(ctx, width - 5.5, height / 2, true)
            }
        }
    }

    // Pattern 4: Full-width warm-gold geometric frieze banner above the header
    component HeaderCrownFiligree: Canvas {
        id: hcrown
        height: 26
        onWidthChanged: requestPaint()

        function drawSpiral(ctx, x, y, r, turns, startAngle, ccw) {
            ctx.beginPath()
            var steps = 32
            var dir = ccw ? -1 : 1
            for (var i = 0; i <= steps; i++) {
                var t = i / steps
                var ang = startAngle + dir * t * turns * Math.PI * 2
                var rad = r * (1.0 - t * 0.78)
                var px = x + Math.cos(ang) * rad
                var py = y + Math.sin(ang) * rad
                if (i === 0) ctx.moveTo(px, py)
                else ctx.lineTo(px, py)
            }
            ctx.stroke()
        }

        function drawDiamond(ctx, cx, cy, rx, ry) {
            ctx.beginPath()
            ctx.moveTo(cx, cy - ry)
            ctx.lineTo(cx + rx, cy)
            ctx.lineTo(cx, cy + ry)
            ctx.lineTo(cx - rx, cy)
            ctx.closePath()
        }

        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (width < 120) return

            var cx = width / 2
            var cy = height / 2
            var warmGold = "#f6b93b"
            var midGold = "#d4943a"
            var deepBronze = "#8a5c28"

            // Top and bottom warm-gold guide rails
            ctx.strokeStyle = deepBronze
            ctx.lineWidth = 0.9
            ctx.beginPath()
            ctx.moveTo(14, 3)
            ctx.lineTo(width - 14, 3)
            ctx.moveTo(14, height - 3)
            ctx.lineTo(width - 14, height - 3)
            ctx.stroke()

            // Repeating interlocking geometric diamond-wave frieze across the entire width
            var spanHalf = cx - 44
            var step = 28
            for (var dx = 42; dx < spanHalf; dx += step) {
                for (var side = -1; side <= 1; side += 2) {
                    ctx.save()
                    ctx.translate(cx, cy)
                    ctx.scale(side, 1)

                    // Interlocking chevron lattice diamond
                    ctx.strokeStyle = midGold
                    ctx.lineWidth = 1.05
                    drawDiamond(ctx, dx, 0, 9.5, 5.5)
                    ctx.stroke()

                    // Paired warm-gold scrolls flanking the lattice link
                    ctx.strokeStyle = warmGold
                    ctx.lineWidth = 1.0
                    drawSpiral(ctx, dx - 9, -3.5, 4.2, 0.95, Math.PI / 2, false)
                    drawSpiral(ctx, dx + 9, 3.5, 4.2, 0.95, -Math.PI / 2, false)

                    // Center rivet bead
                    ctx.fillStyle = warmGold
                    ctx.beginPath()
                    ctx.arc(dx, 0, 1.3, 0, Math.PI * 2)
                    ctx.fill()
                    ctx.restore()
                }
            }

            // Left & right terminal geometric scroll brackets
            for (var s = -1; s <= 1; s += 2) {
                var tx = s < 0 ? 12 : width - 12
                ctx.save()
                ctx.translate(tx, cy)
                ctx.scale(-s, 1)
                ctx.strokeStyle = warmGold
                ctx.lineWidth = 1.25
                ctx.beginPath()
                ctx.moveTo(0, -9)
                ctx.lineTo(12, -9)
                ctx.lineTo(16, 0)
                ctx.lineTo(12, 9)
                ctx.lineTo(0, 9)
                ctx.stroke()
                drawSpiral(ctx, 8, -4.5, 4.8, 1.15, 0, false)
                drawSpiral(ctx, 8, 4.5, 4.8, 1.15, 0, true)
                ctx.fillStyle = warmGold
                ctx.beginPath()
                ctx.arc(21, 0, 1.6, 0, Math.PI * 2)
                ctx.fill()
                ctx.restore()
            }

            // Grand center warm-gold geometric crown medallion
            ctx.save()
            ctx.translate(cx, cy)
            ctx.fillStyle = "#1d1d1d"
            drawDiamond(ctx, 0, 0, 32, 11)
            ctx.fill()

            ctx.strokeStyle = warmGold
            ctx.lineWidth = 1.3
            drawDiamond(ctx, 0, 0, 26, 9.5)
            ctx.stroke()

            ctx.strokeStyle = midGold
            ctx.lineWidth = 1.0
            drawDiamond(ctx, 0, 0, 17, 6.5)
            ctx.stroke()

            // Octagram core inside center medallion
            ctx.strokeStyle = warmGold
            ctx.lineWidth = 1.05
            ctx.strokeRect(-4.5, -4.5, 9, 9)
            ctx.rotate(Math.PI / 4)
            ctx.strokeRect(-4.5, -4.5, 9, 9)
            ctx.rotate(-Math.PI / 4)

            ctx.fillStyle = "#fff1cc"
            drawDiamond(ctx, 0, 0, 2.5, 2.5)
            ctx.fill()

            // Larger sweeping warm-gold volute wings flanking center
            ctx.strokeStyle = warmGold
            ctx.lineWidth = 1.2
            drawSpiral(ctx, -31, -3.8, 6.2, 1.25, Math.PI / 2, true)
            drawSpiral(ctx, 31, -3.8, 6.2, 1.25, Math.PI / 2, false)
            drawSpiral(ctx, -31, 3.8, 6.2, 1.25, -Math.PI / 2, false)
            drawSpiral(ctx, 31, 3.8, 6.2, 1.25, -Math.PI / 2, true)
            ctx.restore()
        }
    }

    // Intricate geometric crest icon matching the warm-gold filigree
    component IntricatePrismCrest: Canvas {
        id: pcrest
        width: 46
        height: 46
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var cx = width / 2
            var cy = height / 2

            // Outer chamfered octagonal frame
            ctx.fillStyle = "#151515"
            ctx.strokeStyle = "#8a5c28"
            ctx.lineWidth = 1.2
            var rOut = 20.5
            var cCut = 6.5
            ctx.beginPath()
            ctx.moveTo(cx - rOut + cCut, cy - rOut)
            ctx.lineTo(cx + rOut - cCut, cy - rOut)
            ctx.lineTo(cx + rOut, cy - rOut + cCut)
            ctx.lineTo(cx + rOut, cy + rOut - cCut)
            ctx.lineTo(cx + rOut - cCut, cy + rOut)
            ctx.lineTo(cx - rOut + cCut, cy + rOut)
            ctx.lineTo(cx - rOut, cy + rOut - cCut)
            ctx.lineTo(cx - rOut, cy - rOut + cCut)
            ctx.closePath()
            ctx.fill()
            ctx.stroke()

            // Concentric filigree rings
            ctx.strokeStyle = "#c98b3e"
            ctx.lineWidth = 1.0
            ctx.beginPath()
            ctx.arc(cx, cy, 16.2, 0, Math.PI * 2)
            ctx.stroke()
            ctx.strokeStyle = "#4d4d4d"
            ctx.lineWidth = 0.85
            ctx.beginPath()
            ctx.arc(cx, cy, 13.5, 0, Math.PI * 2)
            ctx.stroke()

            // 8 cardinal & ordinal geometric ticks
            ctx.strokeStyle = "#f6b93b"
            ctx.lineWidth = 1.0
            for (var i = 0; i < 8; i++) {
                var a = i * Math.PI / 4
                ctx.beginPath()
                ctx.moveTo(cx + Math.cos(a) * 13.5, cy + Math.sin(a) * 13.5)
                ctx.lineTo(cx + Math.cos(a) * 16.5, cy + Math.sin(a) * 16.5)
                ctx.stroke()
            }

            // Corner geometric micro-scroll dots
            ctx.fillStyle = "#f6b93b"
            var d = 15.0
            for (var sx = -1; sx <= 1; sx += 2) {
                for (var sy = -1; sy <= 1; sy += 2) {
                    ctx.beginPath()
                    ctx.arc(cx + sx * d, cy + sy * d, 1.15, 0, Math.PI * 2)
                    ctx.fill()
                }
            }

            // Double rotated square octagram in warm gold
            ctx.save()
            ctx.translate(cx, cy)
            ctx.strokeStyle = "#f6b93b"
            ctx.lineWidth = 1.15
            ctx.strokeRect(-8.2, -8.2, 16.4, 16.4)
            ctx.rotate(Math.PI / 4)
            ctx.strokeStyle = "#e87d24"
            ctx.strokeRect(-8.2, -8.2, 16.4, 16.4)
            ctx.restore()

            // Faceted glowing amber/gold diamond jewel core
            var grad = ctx.createLinearGradient(cx - 6, cy - 6, cx + 6, cy + 6)
            grad.addColorStop(0.0, "#f6b93b")
            grad.addColorStop(0.6, "#e87d24")
            grad.addColorStop(1.0, "#b8500f")
            ctx.fillStyle = grad
            ctx.beginPath()
            ctx.moveTo(cx, cy - 7.5)
            ctx.lineTo(cx + 7.5, cy)
            ctx.lineTo(cx, cy + 7.5)
            ctx.lineTo(cx - 7.5, cy)
            ctx.closePath()
            ctx.fill()

            ctx.fillStyle = "#fff4d6"
            ctx.beginPath()
            ctx.moveTo(cx, cy - 2.8)
            ctx.lineTo(cx + 2.8, cy)
            ctx.lineTo(cx, cy + 2.8)
            ctx.lineTo(cx - 2.8, cy)
            ctx.closePath()
            ctx.fill()
        }
    }

    component FiligreeDivider: Canvas {
        id: fdiv
        property real centerX: -1
        height: 12
        onWidthChanged: requestPaint()
        onCenterXChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (width < 40) return
            var cy = height / 2
            var cx = centerX >= 0 ? Math.max(28, Math.min(width - 28, centerX)) : width / 2

            ctx.strokeStyle = "#3c3c3c"
            ctx.lineWidth = 1.0
            ctx.beginPath()
            ctx.moveTo(0, cy)
            ctx.lineTo(cx - 24, cy)
            ctx.moveTo(cx + 24, cy)
            ctx.lineTo(width, cy)
            ctx.stroke()

            ctx.strokeStyle = "#8f6232"
            ctx.lineWidth = 1.0
            ctx.beginPath()
            ctx.moveTo(cx - 22, cy)
            ctx.lineTo(cx - 8, cy)
            ctx.moveTo(cx + 8, cy)
            ctx.lineTo(cx + 22, cy)
            ctx.stroke()

            // Center geometric diamond
            ctx.strokeStyle = "#c98b3e"
            ctx.beginPath()
            ctx.moveTo(cx, cy - 3.5)
            ctx.lineTo(cx + 6, cy)
            ctx.lineTo(cx, cy + 3.5)
            ctx.lineTo(cx - 6, cy)
            ctx.closePath()
            ctx.stroke()

            ctx.fillStyle = "#c98b3e"
            ctx.beginPath()
            ctx.arc(cx - 14, cy, 1.1, 0, Math.PI * 2)
            ctx.arc(cx + 14, cy, 1.1, 0, Math.PI * 2)
            ctx.fill()
        }
    }

    FileDialog {
        id: pngFileDialog
        title: "Select PNG Image(s)"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["PNG Images (*.png *.PNG)"]
        onAccepted: backend.enqueueUrls(selectedFiles)
    }

    FolderDialog {
        id: outputFolderDialog
        title: "Select Output Folder"
        currentFolder: backend.outputDirUrl
        onAccepted: backend.setOutputDirFromUrl(selectedFolder.toString())
    }

    // Subtle hairline under the native Windows title bar
    Rectangle {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: 2
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: root.c1Orange }
            GradientStop { position: 0.45; color: root.c1Gold }
            GradientStop { position: 1.0; color: "#2b2b2b" }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        anchors.topMargin: 10
        spacing: 10

        // Full-width Warm Gold Filigree Banner above header
        HeaderCrownFiligree {
            Layout.fillWidth: true
        }

        // Studio Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            // Intricate Geometric HDR Prism Crest
            IntricatePrismCrest {}

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                Label {
                    text: "ULTRA HDR CONVERTER"
                    font.pixelSize: 16
                    font.weight: Font.Bold
                    font.letterSpacing: 1.5
                    color: root.textPrimary
                }
                Label {
                    text: "32-bit PQ Rec.2020 PNG → ISO 21496-1 Gain Map JPEG"
                    font.pixelSize: 11
                    color: root.textSecondary
                }
            }
        }

        // Capture One Style Inspector Panel
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: inspectorCol.implicitHeight + 40
            radius: 6
            color: root.bgPanel
            border.color: root.borderHairline
            border.width: 1

            // Subtle Capture One top edge bevel
            Rectangle {
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.leftMargin: 1
                anchors.rightMargin: 1
                anchors.topMargin: 1
                height: 1
                color: root.borderTopSheen
            }

            FiligreeFrame {
                patternVariant: 0
                cornerScale: 0.92
            }

            ColumnLayout {
                id: inspectorCol
                anchors.fill: parent
                anchors.leftMargin: 22
                anchors.rightMargin: 22
                anchors.topMargin: 20
                anchors.bottomMargin: 20
                spacing: 10

                // Section label
                RowLayout {
                    id: exportSettingsRow
                    Layout.fillWidth: true
                    spacing: 8
                    Label {
                        text: "EXPORT SETTINGS"
                        font.pixelSize: 10
                        font.weight: Font.Bold
                        font.letterSpacing: 1.2
                        color: root.textSecondary
                    }
                    FiligreeDivider {
                        Layout.fillWidth: true
                        centerX: exportSettingsRow.width / 2 - x
                    }
                }

                // Output Directory Row
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Label {
                        text: "Destination"
                        font.pixelSize: 12
                        color: root.textSecondary
                        Layout.preferredWidth: 74
                    }

                    TextField {
                        Layout.fillWidth: true
                        implicitHeight: 30
                        text: backend.outputDir
                        readOnly: true
                        selectByMouse: true
                        font.pixelSize: 12
                        color: root.textPrimary
                        leftPadding: 10
                        rightPadding: 10
                        background: Rectangle {
                            radius: 4
                            color: root.bgWell
                            border.color: root.borderHairline
                            border.width: 1
                        }
                    }

                    StudioButton {
                        text: "Change..."
                        onClicked: outputFolderDialog.open()
                    }

                    StudioButton {
                        text: "Open Folder"
                        onClicked: backend.openOutputDir()
                    }
                }

                // Sliders Row (Capture One Precision Sliders)
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 16

                    // Base Quality
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Label {
                            text: "Base"
                            font.pixelSize: 12
                            color: root.textSecondary
                        }
                        StudioSlider {
                            Layout.fillWidth: true
                            from: 1
                            to: 100
                            stepSize: 1
                            value: backend.baseQuality
                            onMoved: backend.baseQuality = Math.round(value)
                        }
                        Rectangle {
                            width: 38
                            height: 24
                            radius: 4
                            color: root.bgWell
                            border.color: root.borderHairline
                            Label {
                                anchors.centerIn: parent
                                text: backend.baseQuality
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                color: root.textPrimary
                            }
                        }
                    }

                    // Gain Map Quality
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Label {
                            text: "Gain Map"
                            font.pixelSize: 12
                            color: root.textSecondary
                        }
                        StudioSlider {
                            Layout.fillWidth: true
                            from: 1
                            to: 100
                            stepSize: 1
                            value: backend.gainMapQuality
                            onMoved: backend.gainMapQuality = Math.round(value)
                        }
                        Rectangle {
                            width: 38
                            height: 24
                            radius: 4
                            color: root.bgWell
                            border.color: root.borderHairline
                            Label {
                                anchors.centerIn: parent
                                text: backend.gainMapQuality
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                color: root.textPrimary
                            }
                        }
                    }

                    // Auto Peak + Manual Override
                    RowLayout {
                        spacing: 8
                        StudioCheckBox {
                            text: "Auto Peak"
                            checked: backend.autoPeak
                            onToggled: backend.autoPeak = checked
                            ToolTip.visible: hovered
                            ToolTip.text: "Measures each PNG's 99th-percentile HDR brightness (capped at 600 nits) so highlights stay bright across monitors and phones."
                        }
                        SpinBox {
                            enabled: !backend.autoPeak
                            opacity: enabled ? 1.0 : 0.45
                            from: 203
                            to: 10000
                            stepSize: 50
                            value: backend.targetPeakNits
                            editable: true
                            implicitHeight: 28
                            implicitWidth: 102
                            onValueModified: backend.targetPeakNits = value
                            ToolTip.visible: hovered
                            ToolTip.text: "Manual -L override (nits) when Auto Peak is unchecked."
                        }
                    }
                }

                // Social Media Export Row with Platform Badges & Facebook HDR Video Options
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: socialExportCol.implicitHeight + 14
                    radius: 4
                    color: root.bgWell
                    border.color: root.borderHairline
                    border.width: 1

                    ColumnLayout {
                        id: socialExportCol
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        anchors.topMargin: 7
                        anchors.bottomMargin: 7
                        spacing: 7

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10

                            StudioCheckBox {
                                text: "Social Media Export"
                                checked: backend.socialMediaExport
                                onToggled: backend.socialMediaExport = checked
                                ToolTip.visible: hovered
                                ToolTip.text: "Creates a 2048px PNG (-SM), gain-mapped Ultra HDR JPEGs for Instagram (-IG, 1080px max width within 3:4 to 1.91:1) and WhatsApp (-WA), plus an optional Facebook HDR Video (_hdr-FB.mp4)."
                            }

                            Item { Layout.fillWidth: true }

                            RowLayout {
                                spacing: 6
                                opacity: backend.socialMediaExport ? 1.0 : 0.35
                                Behavior on opacity { NumberAnimation { duration: 120 } }

                                TelemetryBadge {
                                    labelText: "-SM · 2048 PNG"
                                    badgeColor: "#222222"
                                    badgeBorder: "#404040"
                                    badgeTextColor: "#d6d6d6"
                                }
                                TelemetryBadge {
                                    opacity: backend.facebookVideoExport ? 1.0 : 0.4
                                    labelText: "_hdr-FB · " + backend.facebookVideoDuration + "s HLG"
                                    badgeColor: "#16242c"
                                    badgeBorder: "#294d61"
                                    badgeTextColor: root.hdrCyan
                                }
                                TelemetryBadge {
                                    labelText: "-IG · 1080w"
                                    badgeColor: "#261d14"
                                    badgeBorder: "#593b1d"
                                    badgeTextColor: root.c1OrangeBright
                                }
                                TelemetryBadge {
                                    labelText: "-WA · 1600"
                                    badgeColor: "#261d14"
                                    badgeBorder: "#593b1d"
                                    badgeTextColor: root.c1OrangeBright
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: "#282828"
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Layout.leftMargin: 18
                            spacing: 10
                            opacity: backend.socialMediaExport ? 1.0 : 0.4
                            Behavior on opacity { NumberAnimation { duration: 120 } }

                            StudioCheckBox {
                                text: "Facebook HDR Video (Native 1080p HLG MP4)"
                                enabled: backend.socialMediaExport
                                checked: backend.facebookVideoExport
                                onToggled: backend.facebookVideoExport = checked
                                ToolTip.visible: hovered
                                ToolTip.text: "Encodes a strictly static 10-bit HLG Rec.2020 HEVC video (<name>_hdr-FB.mp4) at your image's native aspect ratio (up to 1080×1920 portrait or 1920×1080 landscape, no black bars)."
                            }

                            Item { Layout.fillWidth: true }

                            RowLayout {
                                spacing: 6
                                enabled: backend.socialMediaExport && backend.facebookVideoExport
                                opacity: enabled ? 1.0 : 0.45

                                Label {
                                    text: "Duration"
                                    font.pixelSize: 11
                                    color: root.textSecondary
                                }

                                SpinBox {
                                    id: fbVideoDurationSpin
                                    from: 3
                                    to: 30
                                    stepSize: 1
                                    value: backend.facebookVideoDuration
                                    editable: true
                                    implicitHeight: 26
                                    implicitWidth: 88
                                    validator: RegularExpressionValidator {
                                        regularExpression: /^\s*\d{1,2}\s*s?\s*$/i
                                    }
                                    textFromValue: function(value, locale) {
                                        return value + "s"
                                    }
                                    valueFromText: function(text, locale) {
                                        var parsed = parseInt(text, 10)
                                        return isNaN(parsed) ? backend.facebookVideoDuration : parsed
                                    }
                                    onValueModified: backend.facebookVideoDuration = value
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Static video duration in seconds (3–30s)."
                                }
                            }
                        }
                    }
                }
            }
        }

        // Camera Viewfinder Drop Deck
        Rectangle {
            id: dropZone
            Layout.fillWidth: true
            Layout.preferredHeight: 184
            radius: 6
            color: dropArea.containsDrag ? "#2a2219" : root.bgWell
            border.color: dropArea.containsDrag ? root.c1Orange : root.borderHairline
            border.width: dropArea.containsDrag ? 1.5 : 1
            clip: true

            Behavior on color { ColorAnimation { duration: 120 } }
            Behavior on border.color { ColorAnimation { duration: 120 } }

            FiligreeFrame {
                patternVariant: 1
                highlighted: dropArea.containsDrag || backend.isBusy
                cornerScale: 1.0
            }

            // Subtle studio grid crosshairs
            Rectangle {
                anchors.centerIn: parent
                width: parent.width - 68
                height: 1
                color: "#222222"
            }
            Rectangle {
                anchors.centerIn: parent
                width: 1
                height: parent.height - 52
                color: "#222222"
            }

            // Viewfinder Corner Brackets (top-left, top-right, bottom-left, bottom-right)
            readonly property int bracketInset: dropArea.containsDrag ? 17 : 21
            readonly property int bracketLen: 16
            readonly property color bracketColor: dropArea.containsDrag ? root.c1Gold : "#525252"

            // Top-Left
            Rectangle {
                x: dropZone.bracketInset; y: dropZone.bracketInset
                width: dropZone.bracketLen; height: 2
                color: dropZone.bracketColor
                Behavior on x { NumberAnimation { duration: 120 } }
                Behavior on y { NumberAnimation { duration: 120 } }
            }
            Rectangle {
                x: dropZone.bracketInset; y: dropZone.bracketInset
                width: 2; height: dropZone.bracketLen
                color: dropZone.bracketColor
                Behavior on x { NumberAnimation { duration: 120 } }
                Behavior on y { NumberAnimation { duration: 120 } }
            }
            // Top-Right
            Rectangle {
                x: dropZone.width - dropZone.bracketInset - dropZone.bracketLen
                y: dropZone.bracketInset
                width: dropZone.bracketLen; height: 2
                color: dropZone.bracketColor
            }
            Rectangle {
                x: dropZone.width - dropZone.bracketInset - 2
                y: dropZone.bracketInset
                width: 2; height: dropZone.bracketLen
                color: dropZone.bracketColor
            }
            // Bottom-Left
            Rectangle {
                x: dropZone.bracketInset
                y: dropZone.height - dropZone.bracketInset - 2
                width: dropZone.bracketLen; height: 2
                color: dropZone.bracketColor
            }
            Rectangle {
                x: dropZone.bracketInset
                y: dropZone.height - dropZone.bracketInset - dropZone.bracketLen
                width: 2; height: dropZone.bracketLen
                color: dropZone.bracketColor
            }
            // Bottom-Right
            Rectangle {
                x: dropZone.width - dropZone.bracketInset - dropZone.bracketLen
                y: dropZone.height - dropZone.bracketInset - 2
                width: dropZone.bracketLen; height: 2
                color: dropZone.bracketColor
            }
            Rectangle {
                x: dropZone.width - dropZone.bracketInset - 2
                y: dropZone.height - dropZone.bracketInset - dropZone.bracketLen
                width: 2; height: dropZone.bracketLen
                color: dropZone.bracketColor
            }

            ColumnLayout {
                anchors.centerIn: parent
                spacing: 8
                width: parent.width - 80

                // Animated HDR Prism Badge
                Rectangle {
                    Layout.alignment: Qt.AlignHCenter
                    width: 26
                    height: 26
                    radius: 4
                    color: "#242424"
                    border.color: dropArea.containsDrag || backend.isBusy ? root.c1Orange : "#3f3f3f"
                    rotation: backend.isBusy ? 45 : 0

                    RotationAnimation on rotation {
                        running: backend.isBusy
                        from: 0
                        to: 360
                        duration: 2400
                        loops: Animation.Infinite
                    }

                    Rectangle {
                        width: 10
                        height: 10
                        anchors.centerIn: parent
                        rotation: 45
                        radius: 1.5
                        color: dropArea.containsDrag || backend.isBusy ? root.c1Gold : root.c1Orange
                    }
                }

                Label {
                    Layout.alignment: Qt.AlignHCenter
                    text: dropArea.containsDrag
                          ? "RELEASE TO PROCESS PNG"
                          : (backend.isBusy ? "PROCESSING HDR PIPELINE..." : "DROP 32-BIT PQ PNG IMAGE(S) HERE")
                    font.pixelSize: 14
                    font.weight: Font.Bold
                    font.letterSpacing: 1.0
                    color: dropArea.containsDrag ? root.c1Gold : root.textPrimary
                }

                Label {
                    Layout.alignment: Qt.AlignHCenter
                    text: "Exports <name>_uhdr.jpg with automatic (1), (2) conflict numbering"
                    font.pixelSize: 11
                    color: root.textSecondary
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                StudioButton {
                    Layout.alignment: Qt.AlignHCenter
                    Layout.topMargin: 2
                    primary: true
                    text: "Select PNG Files..."
                    onClicked: pngFileDialog.open()
                }
            }

            // Shimmer progress bar at bottom of drop deck while busy
            Rectangle {
                visible: backend.isBusy
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                height: 3
                color: "#222222"

                Rectangle {
                    id: shimmerBar
                    width: parent.width * 0.32
                    height: parent.height
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: "transparent" }
                        GradientStop { position: 0.5; color: root.c1OrangeBright }
                        GradientStop { position: 1.0; color: "transparent" }
                    }
                    NumberAnimation on x {
                        running: backend.isBusy
                        from: -shimmerBar.width
                        to: dropZone.width
                        duration: 1100
                        loops: Animation.Infinite
                    }
                }
            }

            DropArea {
                id: dropArea
                anchors.fill: parent
                onEntered: function(drag) {
                    if (drag.hasUrls) {
                        drag.acceptProposedAction()
                    }
                }
                onDropped: function(drop) {
                    if (drop.hasUrls) {
                        backend.enqueueUrls(drop.urls)
                    }
                }
            }
        }

        // Studio Telemetry Status Bar
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 32
            radius: 4
            color: backend.statusError
                   ? "#2b1919"
                   : (backend.statusWarning ? "#2b2314" : root.bgPanel)
            border.color: backend.statusError
                          ? root.errorColor
                          : (backend.statusWarning ? root.c1Gold : root.borderHairline)
            border.width: 1

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                spacing: 8

                Rectangle {
                    width: 7
                    height: 7
                    radius: 3.5
                    color: backend.statusError
                           ? root.errorColor
                           : ((backend.statusWarning || backend.isBusy) ? root.c1Gold : root.successColor)
                }

                Label {
                    id: statusBarLabel
                    Layout.fillWidth: true
                    elide: Text.ElideMiddle
                    text: backend.statusText
                    font.pixelSize: 12
                    color: backend.statusError
                           ? "#fca5a5"
                           : (backend.statusWarning ? "#fde68a" : root.textPrimary)

                    MouseArea {
                        id: statusHover
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.NoButton
                    }

                    ToolTip.visible: statusHover.containsMouse && statusBarLabel.truncated
                    ToolTip.text: backend.statusText
                }

                TelemetryBadge {
                    visible: backend.queueCount > 0
                    labelText: backend.queueCount + " IN QUEUE"
                    badgeColor: "#261d14"
                    badgeBorder: "#593b1d"
                    badgeTextColor: root.c1Gold
                }
            }
        }

        // Export Log Header
        RowLayout {
            id: exportLogRow
            Layout.fillWidth: true
            spacing: 8

            Label {
                text: "EXPORT LOG"
                font.pixelSize: 10
                font.weight: Font.Bold
                font.letterSpacing: 1.2
                color: root.textSecondary
            }

            TelemetryBadge {
                visible: historyList.count > 0
                labelText: historyList.count.toString()
                badgeColor: root.bgPanel
                badgeBorder: root.borderHairline
                badgeTextColor: root.textPrimary
            }

            FiligreeDivider {
                Layout.fillWidth: true
                centerX: exportLogRow.width / 2 - x
            }

            StudioButton {
                visible: historyList.count > 0
                implicitHeight: 24
                leftPadding: 10
                rightPadding: 10
                font.pixelSize: 11
                text: "Clear Finished"
                onClicked: backend.clearHistory()
            }
        }

        // Export Log List
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: 6
            color: root.bgWell
            border.color: root.borderHairline
            border.width: 1
            clip: true

            FiligreeFrame {
                patternVariant: 2
                cornerScale: 0.92
            }

            Label {
                anchors.centerIn: parent
                visible: historyList.count === 0
                text: "Ready — drop a 32-bit PQ PNG above to begin."
                font.pixelSize: 12
                color: root.textMuted
            }

            ListView {
                id: historyList
                anchors.fill: parent
                anchors.leftMargin: 20
                anchors.rightMargin: 20
                anchors.topMargin: 18
                anchors.bottomMargin: 18
                spacing: 6
                model: backend.historyModel
                ScrollBar.vertical: ScrollBar {}

                delegate: Rectangle {
                    width: historyList.width
                    height: Math.max(58, cardRow.implicitHeight + 18)
                    radius: 5
                    color: root.bgPanel
                    border.color: {
                        if (model.status === "error") return root.errorColor
                        if (model.status === "converting") return root.c1Orange
                        if (model.status === "done" && model.hasWarning) return root.c1Gold
                        if (model.status === "done") return "#354a39"
                        return root.borderHairline
                    }
                    border.width: 1

                    RowLayout {
                        id: cardRow
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.leftMargin: 12
                        anchors.rightMargin: 10
                        spacing: 10

                        // Left accent status bar
                        Rectangle {
                            width: 3
                            height: Math.max(34, cardCol.implicitHeight)
                            radius: 1.5
                            color: {
                                if (model.status === "done" && model.hasWarning) return root.c1Gold
                                if (model.status === "done") return root.successColor
                                if (model.status === "error") return root.errorColor
                                if (model.status === "converting") return root.c1Gold
                                return root.textMuted
                            }
                        }

                        ColumnLayout {
                            id: cardCol
                            Layout.fillWidth: true
                            spacing: 3

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6

                                Label {
                                    text: model.outputName !== "" ? model.outputName : model.sourceName
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                    color: root.textPrimary
                                    elide: Text.ElideMiddle
                                    Layout.fillWidth: true
                                }

                                TelemetryBadge {
                                    visible: model.dimensions !== ""
                                    labelText: model.dimensions
                                    badgeColor: root.bgWell
                                    badgeBorder: root.borderHairline
                                    badgeTextColor: "#cccccc"
                                }

                                TelemetryBadge {
                                    visible: model.peakLabel !== ""
                                    labelText: model.peakLabel
                                    badgeColor: "#261d14"
                                    badgeBorder: "#593b1d"
                                    badgeTextColor: root.c1Gold
                                }

                                TelemetryBadge {
                                    visible: model.socialLabel !== ""
                                    labelText: model.socialLabel
                                    badgeColor: model.hasWarning ? "#2b2314" : "#16242c"
                                    badgeBorder: model.hasWarning ? "#7a5b1e" : "#294d61"
                                    badgeTextColor: model.hasWarning ? root.c1Gold : root.hdrCyan
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                text: model.message
                                font.pixelSize: 11
                                wrapMode: Text.WordWrap
                                color: model.status === "error"
                                       ? "#fca5a5"
                                       : (model.hasWarning ? "#fde68a" : root.textSecondary)
                            }
                        }

                        StudioButton {
                            visible: model.status === "done" && model.outputPath !== ""
                            implicitHeight: 28
                            text: "Show File"
                            onClicked: backend.revealFile(model.outputPath)
                        }
                    }
                }
            }
        }
    }
}
