// Lunara live layout: native, movable Plasma widgets, no replacement shell.
let panel = panels().find(p => p.location === "bottom") || panels()[0];
if (!panel) panel = new Panel;
panel.location = "bottom";
panel.height = 40;
panel.lengthMode = "fill";
panel.alignment = "center";
panel.hiding = "none";
panel.floating = false;
function ensure(type) {
    return panel.widgets().find(w => w.type === type) || panel.addWidget(type);
}
let launcher = ensure("org.kde.plasma.kickoff");
launcher.currentConfigGroup = ["General"];
launcher.writeConfig("icon", "start-here");
launcher.writeConfig("favorites", ["org.lunara.Settings.desktop","org.kde.dolphin.desktop","org.kde.konsole.desktop"]);
launcher.reloadConfig();
let tasks = panel.widgets().find(w => w.type === "org.kde.plasma.icontasks" || w.type === "org.kde.plasma.taskmanager");
if (!tasks) tasks = panel.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers", ["applications:org.kde.dolphin.desktop","applications:org.kde.konsole.desktop","applications:org.lunara.Settings.desktop"]);
// Compact icon-only tasks, keeping upstream grouping and window controls.
tasks.writeConfig("iconSpacing", 0);
tasks.reloadConfig();
launcher.index = 0;
tasks.index = 1;
let tray = ensure("org.kde.plasma.systemtray");
let clock = ensure("org.kde.plasma.digitalclock");
// The system tray stores its settings in an internal containment.
let trayId = Number(tray.readConfig("SystrayContainmentId", 0));
if (trayId > 0) {
    let inner = desktopById(trayId);
    if (inner) {
        inner.currentConfigGroup = ["General"];
        inner.writeConfig("iconSpacing", 1);
        inner.writeConfig("scaleIconsToFit", false);
        inner.reloadConfig();
    }
}
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", true);
clock.writeConfig("dateFormat", "shortDate");
clock.writeConfig("autoFontAndSize", false);
clock.writeConfig("fontFamily", "Noto Sans");
clock.writeConfig("fontSize", 10);
clock.writeConfig("boldText", false);
clock.reloadConfig();
tray.index = panel.widgets().length - 1;
clock.index = panel.widgets().length - 1;
print("Lunara panel configured");
