"""Build the tabbed Processes table out of the two tables KDE ships.

The "Processes" tab is KDE's Applications Table with its details panel moved to
the bottom; the "Details" tab is KDE's Process Table. Both are patched from the
installed versions, so running the installer again after a Plasma update picks
up KDE's changes. If a line that is patched here is not there (Plasma 6.7 and
older, or a later change), TablesDiffer is raised and build.py uses KDE's own
tables on two pages instead.
"""
import json
import re
import shutil
from pathlib import Path

ID = "local.taskmanager.processes"
STOCK = Path("/usr/share/ksysguard/sensorfaces")
SHARED = ("showToolBar", "showDetails", "askWhenKilling")   # settings both tabs use, or that Details ignores

WRAPPER = """\
/*
 * Two tabs: Processes (apps) and Details (every process).
 * SPDX-License-Identifier: LGPL-2.0-or-later
 */

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

import org.kde.kirigami as Kirigami

import org.kde.ksysguard.faces as Faces

Faces.SensorFace {
    id: root

    Layout.minimumHeight: Kirigami.Units.gridUnit * 12
    Layout.minimumWidth: Kirigami.Units.gridUnit * 5

    // The toolbar buttons belong to the open tab
    readonly property Item currentTab: tabs.currentIndex === 1 ? detailsTab.item : processesTab.item
    actions: currentTab?.actions ?? []

    contentItem: ColumnLayout {
        spacing: 0

        TabBar {
            id: tabs

            Layout.leftMargin: Kirigami.Units.smallSpacing
            Layout.topMargin: Kirigami.Units.smallSpacing

            TabButton {
                text: "Processes"
                width: Math.max(implicitWidth, Kirigami.Units.gridUnit * 7)
            }
            TabButton {
                text: "Details"
                width: Math.max(implicitWidth, Kirigami.Units.gridUnit * 7)
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true

            currentIndex: tabs.currentIndex

            Loader {
                id: processesTab
                sourceComponent: ProcessesTab {
                    controller: root.controller
                }
            }

            Loader {
                id: detailsTab

                // Loaded the first time it is opened, then kept
                active: false
                sourceComponent: DetailsTab {
                    controller: root.controller
                }

                Connections {
                    target: tabs
                    function onCurrentIndexChanged() {
                        if (tabs.currentIndex === 1) {
                            detailsTab.active = true
                        }
                    }
                }
            }
        }
    }
}
"""


class TablesDiffer(Exception):
    """KDE's tables do not have the lines that get patched."""


def detail_key(key):
    """Name of a Process Table setting in the shared settings group."""
    return key if key in SHARED else "process" + key[0].upper() + key[1:]


def patch(path, *pairs):
    text = path.read_text()
    for old, new in pairs:
        if text.count(old) != 1:
            raise TablesDiffer(f"{path.name}: expected once, found {text.count(old)} times: {old.strip()}")
        text = text.replace(old, new)
    path.write_text(text)


def as_tab(path):
    """A table is a whole page card; inside a tab it has to be an ordinary item."""
    patch(path, ("Faces.SensorFace {\n    id: root\n",
                 "Control {\n    id: root\n\n    property var controller\n    property list<Kirigami.Action> actions\n"))


def build(outdir):
    out = Path(outdir) / ID
    shutil.rmtree(out, ignore_errors=True)
    ui = out / "contents/ui"
    apps, procs = STOCK / "org.kde.ksysguard.applicationstable", STOCK / "org.kde.ksysguard.processtable"
    for src in apps.rglob("*"):
        if src.is_file():
            dst = out / src.relative_to(apps)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())
    (ui / "ProcessTableView.qml").write_bytes((procs / "contents/ui/ProcessTableView.qml").read_bytes())

    meta = out / "metadata.json"
    data = json.loads(re.sub(r",(\s*[}\]])", r"\1", meta.read_text()))
    plugin = data["KPlugin"]
    for key in [k for k in plugin if k.startswith(("Name[", "Description["))]:
        del plugin[key]
    plugin["Id"], plugin["Name"] = ID, "Processes and Details (tabs)"
    meta.write_text(json.dumps(data, indent=4) + "\n")

    # Settings of the Details tab, beside those of the Processes tab
    xml = (procs / "contents/config/main.xml").read_text()
    entries = re.finditer(r'        <entry name="(\w+)".*?</entry>\n', xml, re.S)
    extra = "".join(m[0].replace(f'name="{m[1]}"', f'name="{detail_key(m[1])}"', 1) for m in entries if m[1] not in SHARED)
    patch(out / "contents/config/main.xml", (
        "    </group>",
        '        <entry name="detailsHeight" type="Double">\n            <default>250</default>\n        </entry>\n' + extra + "    </group>"))

    # Processes tab: details panel at the bottom
    tab = ui / "ProcessesTab.qml"
    (ui / "FullRepresentation.qml").rename(tab)
    as_tab(tab)
    patch(tab,
          ("contentItem: SplitView {\n", "contentItem: SplitView {\n        orientation: Qt.Vertical\n"),
          ("SplitView.fillWidth: true", "SplitView.fillHeight: true\n            SplitView.minimumHeight: Kirigami.Units.gridUnit * 6"),
          ("SplitView.minimumWidth: Kirigami.Units.gridUnit * 8", "SplitView.minimumHeight: Kirigami.Units.gridUnit * 8"),
          ("SplitView.maximumWidth: Math.max(SplitView.minimumWidth, root.width * 0.75)", "SplitView.maximumHeight: Math.max(SplitView.minimumHeight, root.height * 0.75)"),
          ("SplitView.onPreferredWidthChanged: root.config.detailsWidth = width", "SplitView.onPreferredHeightChanged: root.config.detailsHeight = height"),
          ("implicitWidth: root.config.detailsWidth", "implicitHeight: root.config.detailsHeight"),
          ('"Show Details Sidebar"', '"Show Details Panel"'))
    panel_at_bottom(ui / "ApplicationDetails.qml")

    # Details tab: same table, its own settings
    tab = ui / "DetailsTab.qml"
    text = (procs / "contents/ui/FullRepresentation.qml").read_text().lstrip("﻿")
    tab.write_text(re.sub(r"root\.config\.(\w+)", lambda m: "root.config." + detail_key(m[1]), text))
    as_tab(tab)

    (ui / "FullRepresentation.qml").write_text(WRAPPER)
    return out


def panel_at_bottom(path):
    """Put the four graphs in a 2 × 2 grid with the process list beside them."""
    s = path.read_text()
    sep = "        Kirigami.Separator { Layout.fillWidth: true }\n\n"
    old = "            // Layout.maximumHeight: root.height * 0.5\n            Layout.verticalStretchFactor: 3\n"
    if s.count(sep) != 3 or s.count(old) != 1:
        raise TablesDiffer("ApplicationDetails.qml: the details panel is different")
    s = s.replace(sep, "")
    a = s.index("    ColumnLayout {\n        spacing: 0\n")
    b = s.index("        LineChartCard {")
    c = s.index("        Rectangle {\n            Layout.fillWidth: true\n            Layout.fillHeight: true")
    cards = "".join("    " + line if line.strip() else line for line in s[b:c].rstrip("\n").splitlines(True))
    s = (s[:a] + "    RowLayout {\n        spacing: 0\n\n        visible: root.firstApplication != null\n\n        anchors.fill: parent\n\n"
         "        GridLayout {\n            columns: 2\n            columnSpacing: 0\n            rowSpacing: 0\n            uniformCellWidths: true\n            uniformCellHeights: true\n"
         "            Layout.fillWidth: true\n            Layout.fillHeight: true\n            Layout.preferredWidth: 3\n\n" + cards
         + "\n        }\n\n        Kirigami.Separator { Layout.fillHeight: true }\n\n" + s[c:])
    path.write_text(s.replace(old, "            Layout.preferredWidth: 2\n"))
