#include "backend.h"
#include <QCommandLineParser>
#include <QGuiApplication>
#include <QImage>
#include <QQmlApplicationEngine>
#include <QQmlError>
#include <QQmlContext>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QTimer>

int main(int argc, char **argv)
{
    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("Lunara Settings"));
    app.setDesktopFileName(QStringLiteral("org.lunara.Settings"));
    QQuickStyle::setStyle(QStringLiteral("Fusion"));

    QCommandLineParser parser;
    parser.addHelpOption();
    parser.addOption({QStringLiteral("screenshot"), QStringLiteral("Capture the actual app"),
                      QStringLiteral("file")});
    parser.addOption({QStringLiteral("page"), QStringLiteral("Initial settings page"),
                      QStringLiteral("id"), QStringLiteral("appearance")});
    parser.addOption({QStringLiteral("theme"), QStringLiteral("Application preview: system, dark or light"),
                      QStringLiteral("mode"), QStringLiteral("system")});
    parser.process(app);
    SettingsBackend backend;
    QQmlApplicationEngine engine;
    bool warnings = false;
    QObject::connect(&engine, &QQmlApplicationEngine::warnings, &app,
        [&warnings](const QList<QQmlError> &list) { warnings |= !list.isEmpty(); });
    engine.addImportPath(QStringLiteral("qrc:/qt/qml"));
    engine.rootContext()->setContextProperty(QStringLiteral("settingsBackend"), &backend);
    engine.setInitialProperties({{QStringLiteral("initialPage"), parser.value(QStringLiteral("page"))},
                                 {QStringLiteral("initialTheme"), parser.value(QStringLiteral("theme"))}});
    engine.load(QUrl(QStringLiteral("qrc:/Main.qml")));
    if (engine.rootObjects().isEmpty()) return 1;
    backend.refresh();

    if (parser.isSet(QStringLiteral("screenshot"))) {
        const auto path = parser.value(QStringLiteral("screenshot"));
        auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst());
        if (!window) return 1;
        auto *timer = new QTimer(&app);
        timer->setInterval(200);
        QObject::connect(timer, &QTimer::timeout, &app, [&, timer, path, window] {
            if (backend.loading()) return;
            timer->stop();
            QTimer::singleShot(500, &app, [&, path, window] {
                const auto image = window->grabWindow();
                app.exit(!warnings && !backend.modules().isEmpty() && !image.isNull() && image.save(path) ? 0 : 1);
            });
        });
        timer->start();
        QTimer::singleShot(15000, &app, [&app] { app.exit(1); });
    }
    return app.exec();
}
