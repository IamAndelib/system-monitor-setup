/*
 * Names and values in one column. KDE's "Text Only" face switches to two columns
 * when only the values fit, and then the names disappear.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts

import org.kde.kirigami as Kirigami
import org.kde.ksysguard.faces as Faces
import org.kde.ksysguard.sensors as Sensors
import org.kde.quickcharts.controls as ChartsControls

Faces.SensorFace {
    id: root

    Layout.minimumWidth: Kirigami.Units.gridUnit * 8
    // Leave the row's height to the graphs beside it, instead of asking for room for every line
    Layout.minimumHeight: Kirigami.Units.gridUnit

    contentItem: Item {
        ColumnLayout {
            anchors.fill: parent
            spacing: Kirigami.Units.smallSpacing

            Kirigami.Heading {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                level: 2
                text: root.controller.title
                visible: root.controller.showTitle && text.length > 0
            }

            // Scrolls when the window is too small for every line
            Flickable {
                id: view

                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                interactive: contentHeight > height
                contentHeight: Math.max(height, lines.implicitHeight)
                QQC2.ScrollBar.vertical: QQC2.ScrollBar { id: bar }

                ColumnLayout {
                    id: lines

                    width: view.width - (view.interactive ? bar.width : 0)
                    height: view.contentHeight
                    spacing: Kirigami.Units.smallSpacing

                    Item { Layout.fillHeight: true }

                    Repeater {
                        model: root.controller.highPrioritySensorIds

                        ChartsControls.LegendDelegate {
                            id: line

                            required property string modelData

                            Layout.fillWidth: true

                            name: root.controller.sensorLabels[modelData] || sensor.name
                            value: sensor.formattedValue
                            color: root.colorSource.map[modelData] ?? Kirigami.Theme.disabledTextColor

                            Sensors.Sensor {
                                id: sensor
                                sensorId: line.modelData
                                updateRateLimit: root.controller.updateRateLimit
                            }
                        }
                    }

                    Item { Layout.fillHeight: true }
                }
            }
        }
    }
}
