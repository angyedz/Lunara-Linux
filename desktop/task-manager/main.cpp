#include "monitor.h"
#include <QGuiApplication>
#include <QCommandLineParser>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQmlError>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QImage>
#include <QTimer>
int main(int argc, char **argv) {
    QGuiApplication app(argc, argv);
    app.setApplicationName("Lunara Task Manager");
    app.setDesktopFileName("org.lunara.TaskManager");
    QQuickStyle::setStyle("Fusion");
    Monitor monitor;
    QQmlApplicationEngine engine;
    bool warnings = false;
    QObject::connect(&engine, &QQmlApplicationEngine::warnings, &app,
        [&warnings](const QList<QQmlError> &list) { warnings |= !list.isEmpty(); });
    engine.addImportPath("qrc:/qt/qml");
    engine.rootContext()->setContextProperty("monitor", &monitor);
    QCommandLineParser parser;
    parser.addHelpOption();
    parser.addOption({QStringLiteral("theme"), QStringLiteral("Preview theme: system, dark or light"), QStringLiteral("mode"), QStringLiteral("system")});
    parser.addOption({QStringLiteral("screenshot"), QStringLiteral("Capture the actual app"), QStringLiteral("file")});
    parser.process(app);
    const auto theme = parser.value(QStringLiteral("theme"));
    if (theme != "system" && theme != "dark" && theme != "light") return 2;
    engine.setInitialProperties({{QStringLiteral("initialTheme"), theme}});
    engine.load(QUrl("qrc:/Main.qml"));
    if (engine.rootObjects().isEmpty()) return 1;
    monitor.refresh();
    if (parser.isSet(QStringLiteral("screenshot"))) {
        const auto path = parser.value(QStringLiteral("screenshot"));
        QTimer::singleShot(3500, &app, [&app,&engine,&monitor,&warnings,path] {
            auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().first());
            app.exit(window && monitor.ready() && monitor.cpu() >= 0 && !warnings && window->grabWindow().save(path) ? 0 : 1);
        });
    }
    return app.exec();
}
