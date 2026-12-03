#include <QCommandLineParser>
#include <QGuiApplication>
#include <QImage>
#include <QQmlApplicationEngine>
#include <QQmlError>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QTimer>
#include <QVariantMap>

int main(int argc, char **argv)
{
    QGuiApplication app(argc, argv);
    QGuiApplication::setApplicationName(QStringLiteral("Lunara UI Gallery"));
    QQuickStyle::setStyle(QStringLiteral("Fusion"));

    QCommandLineParser parser;
    parser.addHelpOption();
    parser.addOption({QStringLiteral("theme"), QStringLiteral("system, light or dark"),
                      QStringLiteral("mode"), QStringLiteral("system")});
    parser.addOption({QStringLiteral("screenshot"), QStringLiteral("Capture the rendered gallery and exit"),
                      QStringLiteral("file")});
    parser.process(app);
    const QString theme = parser.value(QStringLiteral("theme"));
    if (theme != QStringLiteral("system") && theme != QStringLiteral("light") &&
        theme != QStringLiteral("dark"))
        parser.showHelp(2);

    bool hadWarnings = false;
    QQmlApplicationEngine engine;
    QObject::connect(&engine, &QQmlApplicationEngine::warnings, &app,
                     [&hadWarnings](const QList<QQmlError> &warnings) {
                         hadWarnings = hadWarnings || !warnings.isEmpty();
                     });
    engine.addImportPath(QStringLiteral("qrc:/qt/qml"));
    engine.setInitialProperties({{QStringLiteral("initialTheme"), theme}});
    engine.load(QUrl(QStringLiteral("qrc:/gallery/Main.qml")));
    if (engine.rootObjects().isEmpty())
        return 1;

    if (parser.isSet(QStringLiteral("screenshot"))) {
        auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst());
        if (!window)
            return 1;
        const QString path = parser.value(QStringLiteral("screenshot"));
        QTimer::singleShot(1000, &app, [&app, window, path, &hadWarnings] {
            const QImage image = window->grabWindow();
            app.exit(!hadWarnings && !image.isNull() && image.save(path) ? 0 : 1);
        });
    }

    return app.exec();
}
