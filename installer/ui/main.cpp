#include <QClipboard>
#include <QCommandLineParser>
#include <QCoreApplication>
#include <QGuiApplication>
#include <QImage>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQmlError>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QTimer>
#include <QVariantMap>

class Planner final : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(QString error READ error NOTIFY changed)
    Q_PROPERTY(QVariantMap plan READ plan NOTIFY changed)
public:
    explicit Planner(QObject *parent = nullptr) : QObject(parent)
    {
        timeout.setSingleShot(true);
        timeout.setInterval(5000);
        connect(&process, &QProcess::readyReadStandardOutput, this, &Planner::consume);
        process.setStandardErrorFile(QProcess::nullDevice());
        connect(&process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError) {
            if (busy()) fail(tr("The read-only planner could not run. No installation was attempted."));
        });
        connect(&timeout, &QTimer::timeout, this, [this] {
            fail(tr("The planner timed out. No installation was attempted."));
            process.kill();
        });
        connect(&process, &QProcess::finished, this, [this](int code, QProcess::ExitStatus exit) {
            timeout.stop();
            if (!busy()) return;
            consume();
            if (!busy()) return;
            const auto response = QJsonDocument::fromJson(output);
            const auto data = response.object();
            const auto target = data.value("target").toObject();
            QJsonObject expectedTarget{{"id", requested.value("target")},
                {"path_hint", QJsonValue::Null}, {"expected_serial", QJsonValue::Null},
                {"observed", false}};
            if (requested.value("target").toString() == QStringLiteral("fixture-vda")) {
                expectedTarget["path_hint"] = QStringLiteral("/dev/vda");
                expectedTarget["expected_serial"] = QStringLiteral("lunara-install-ci");
            }
            QJsonObject expected = requested;
            expected["target"] = expectedTarget;
            expected["schema"] = 1;
            expected["mode"] = QStringLiteral("dry-run");
            expected["writes_authorized"] = false;
            if (exit != QProcess::NormalExit || code != 0 || !response.isObject() ||
                target != expectedTarget || data != expected) {
                fail(tr("The planner declined the request or returned an unexpected result."));
                return;
            }
            report = data;
            pending = false;
            emit changed();
        });
    }

    bool busy() const { return pending; }
    QString error() const { return failure; }
    QVariantMap plan() const { return report.toVariantMap(); }

    Q_INVOKABLE void generate(const QString &profile, const QString &locale,
                              const QString &keyboard, const QString &target)
    {
        if (busy() || process.state() != QProcess::NotRunning) return;
        report = {};
        failure.clear();
        if (!QStringList{"ready-to-use", "build-my-system"}.contains(profile) ||
            !QStringList{"en_US.UTF-8", "ru_RU.UTF-8", "de_DE.UTF-8"}.contains(locale) ||
            !QStringList{"us", "ru", "de"}.contains(keyboard) ||
            !QStringList{"defer", "fixture-vda"}.contains(target)) {
            fail(tr("Choose a supported profile, language, keyboard and target."));
            return;
        }
        output.clear();
        requested = QJsonObject{{"profile", profile}, {"locale", locale},
            {"keyboard", keyboard}, {"target", target}};
        pending = true;
        emit changed();
        timeout.start();
        // Hard-coded interpreter and backend path: no shell, user path, device inspection,
        // elevation or install command. Only the canonical planner is invoked.
        process.start(QStringLiteral("/usr/bin/python3"), {QStringLiteral("-I"), QStringLiteral("-B"),
            QStringLiteral(LUNARA_PLAN_BACKEND), QStringLiteral("--dry-run"),
            QStringLiteral("--profile"), profile, QStringLiteral("--locale"), locale,
            QStringLiteral("--keyboard"), keyboard, QStringLiteral("--target"), target});
    }

    Q_INVOKABLE void copyPlan() const
    {
        if (!report.isEmpty())
            QGuiApplication::clipboard()->setText(QString::fromUtf8(QJsonDocument(report).toJson()));
    }

signals:
    void changed();

private:
    void consume()
    {
        const auto chunk = process.readAllStandardOutput();
        if (!busy()) return;
        if (output.size() + chunk.size() > 8192) {
            fail(tr("The planner returned more data than expected."));
            process.kill();
            return;
        }
        output.append(chunk);
    }
    void fail(const QString &message)
    {
        timeout.stop();
        pending = false;
        report = {};
        failure = message;
        emit changed();
    }

    QProcess process;
    QTimer timeout;
    QByteArray output;
    QJsonObject requested, report;
    QString failure;
    bool pending = false;
};

int main(int argc, char **argv)
{
    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("Lunara Installer Preview"));
    QQuickStyle::setStyle(QStringLiteral("Fusion"));

    QCommandLineParser args;
    args.addHelpOption();
    args.addOption({QStringLiteral("screenshot"),
                    QStringLiteral("Capture a real page in the dark theme. Review waits for the read-only backend."),
                    QStringLiteral("file")});
    args.addOption({QStringLiteral("page"), QStringLiteral("Screenshot page: system, storage or review"),
                    QStringLiteral("name"), QStringLiteral("review")});
    args.process(app);
    const bool screen = args.isSet(QStringLiteral("screenshot"));
    const QStringList pages{"system", "storage", "review"};
    const int page = pages.indexOf(args.value(QStringLiteral("page")));
    if (page < 0 || (!screen && args.isSet(QStringLiteral("page")))) args.showHelp(2);

    Planner backend;
    QQmlApplicationEngine engine;
    bool warnings = false;
    QObject::connect(&engine, &QQmlApplicationEngine::warnings, &app,
        [&warnings](const QList<QQmlError> &list) { warnings |= !list.isEmpty(); });
    engine.addImportPath(QStringLiteral("qrc:/qt/qml"));
    engine.rootContext()->setContextProperty(QStringLiteral("installerPlanner"), &backend);
    engine.setInitialProperties({{QStringLiteral("captureStep"), screen ? page : -1}});
    engine.load(QUrl(QStringLiteral("qrc:/Main.qml")));
    if (engine.rootObjects().isEmpty()) return 1;

    if (screen) {
        auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst());
        if (!window) return 1;
        const QString path = args.value(QStringLiteral("screenshot"));
        auto *timer = new QTimer(&app);
        timer->setInterval(120);
        QObject::connect(timer, &QTimer::timeout, &app, [&, timer, window, path] {
            if (page == 2 && backend.busy()) return;
            if (!backend.error().isEmpty()) {
                qCritical().noquote() << backend.error();
                app.exit(1);
                return;
            }
            if (page == 2 && backend.plan().isEmpty()) return;
            timer->stop();
            QTimer::singleShot(400, &app, [&, window, path] {
                const auto image = window->grabWindow();
                app.exit(!warnings && !image.isNull() && image.save(path) ? 0 : 1);
            });
        });
        timer->start();
        QTimer::singleShot(8000, &app, [&app] { app.exit(1); });
    }
    return app.exec();
}

#include "main.moc"
