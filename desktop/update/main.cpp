#include "updates.h"
#include <QGuiApplication>
#include <QCommandLineParser>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQmlError>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QImage>
#include <QTimer>
int main(int argc,char **argv){
    QGuiApplication app(argc,argv);
    app.setApplicationName("Lunara Update");
    app.setDesktopFileName("org.lunara.Update");
    QQuickStyle::setStyle("Fusion");
    Updates backend;
    QQmlApplicationEngine engine;
    bool warnings=false;
    QObject::connect(&engine,&QQmlApplicationEngine::warnings,&app,[&](const QList<QQmlError>& list){warnings|=!list.isEmpty();});
    engine.addImportPath("qrc:/qt/qml");
    engine.rootContext()->setContextProperty("updates",&backend);
    QCommandLineParser parser;
    parser.addHelpOption();
    parser.addOption({QStringLiteral("theme"), QStringLiteral("Preview theme: system, dark or light"), QStringLiteral("mode"), QStringLiteral("system")});
    parser.addOption({QStringLiteral("screenshot"), QStringLiteral("Capture the actual app"), QStringLiteral("file")});
    parser.process(app);
    const auto theme = parser.value(QStringLiteral("theme"));
    if (theme != "system" && theme != "dark" && theme != "light") return 2;
    engine.setInitialProperties({{QStringLiteral("initialTheme"), theme}});
    engine.load(QUrl("qrc:/Main.qml"));
    if(engine.rootObjects().isEmpty())return 1;
    if(parser.isSet(QStringLiteral("screenshot"))){
        const auto path=parser.value(QStringLiteral("screenshot"));
        QObject::connect(&backend,&Updates::changed,&app,[&,path]{
            if(backend.busy())return;
            if(!backend.ready()){app.exit(1);return;}
            QTimer::singleShot(500,&app,[&,path]{
                auto *w=qobject_cast<QQuickWindow*>(engine.rootObjects().first());
                app.exit(w && !warnings && w->grabWindow().save(path)?0:1);
            });
        });
        QTimer::singleShot(35000,&app,[&]{app.exit(1);});
    }
    QTimer::singleShot(0,&backend,&Updates::check);
    return app.exec();
}
