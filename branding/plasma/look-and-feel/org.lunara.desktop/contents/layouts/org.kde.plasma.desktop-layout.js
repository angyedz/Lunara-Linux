// Lunara live layout: native, movable Plasma widgets, no replacement shell.
let panel = panels().find(p => p.location === "bottom") || panels()[0];
if (!panel) panel = new Panel;
panel.location = "bottom";
panel.height = 48;
panel.lengthMode = "fill";
panel.alignment = "center";
panel.hiding = "none";
panel.floating = true;
function ensure(type) {
    return panel.widgets().find(w => w.type === type) || panel.addWidget(type);
}
let launcher = ensure("org.kde.plasma.kickoff");
launcher.currentConfigGroup = ["General"];
launcher.writeConfig("icon", "start-here");
launcher.writeConfig("favorites", ["org.lunara.Settings.desktop","org.lunara.TaskManager.desktop","org.lunara.Update.desktop","org.kde.dolphin.desktop","org.kde.konsole.desktop"]);
launcher.reloadConfig();
let tasks = panel.widgets().find(w => w.type === "org.kde.plasma.icontasks" || w.type === "org.kde.plasma.taskmanager");
if (!tasks) tasks = panel.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers", ["applications:org.kde.dolphin.desktop","applications:org.kde.konsole.desktop","applications:org.lunara.Settings.desktop","applications:org.lunara.TaskManager.desktop","applications:org.lunara.Update.desktop"]);
tasks.reloadConfig();
ensure("org.kde.plasma.systemtray");
ensure("org.kde.plasma.digitalclock");
print("Lunara panel configured");
