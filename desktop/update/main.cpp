#include "updates.h"
#include <QGuiApplication>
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
    engine.load(QUrl("qrc:/Main.qml"));
    if(engine.rootObjects().isEmpty())return 1;
    const auto args=app.arguments();
    if(args.size()==3 && args[1]=="--screenshot"){
        const auto path=args[2];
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
