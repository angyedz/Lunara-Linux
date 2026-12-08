#include "backend.h"
#include <QtTest>

class SettingsTests : public QObject {
    Q_OBJECT
private slots:
    void parsesOnlyModuleIds() {
        QCOMPARE(SettingsBackend::parseModules(
            QStringLiteral("Available modules:\n  kcm_colors - Colors\n"
                           " kcm_kscreen     - Displays\n kcm_colors - Duplicate\n"
                           "warning: ignored\n --evil - Not a module\n")),
                 (QStringList{QStringLiteral("kcm_colors"), QStringLiteral("kcm_kscreen")}));
    }
    void parsesDeclarativeExtensions() {
        const auto result = SettingsBackend::parseExtensions(R"({"schema":1,"extensions":[
            {"id":"demo","title":"<b>Card</b>","description":"Text","version":"1","mode":"isolated"},
            {"id":"broken","title":"Missing description"}]})");
        QCOMPARE(result.size(), 1);
        QCOMPARE(result.first().toMap().value(QStringLiteral("title")).toString(), QStringLiteral("<b>Card</b>"));
        QVERIFY(SettingsBackend::parseExtensions(R"({"schema":2,"extensions":[]})").isEmpty());
    }
    void reportsSystemInfo() {
        SettingsBackend backend;
        QVERIFY(!backend.operatingSystem().isEmpty());
        QVERIFY(!backend.kernel().isEmpty());
        QVERIFY(!backend.architecture().isEmpty());
        QVERIFY(!backend.deviceName().isEmpty());
        QVERIFY(!backend.processor().isEmpty());
        QVERIFY(!backend.ram().isEmpty());
        QVERIFY(!backend.storage().isEmpty());
        backend.applyScheme(QStringLiteral("--invalid"));
        QVERIFY(!backend.appearanceError().isEmpty());
        QVERIFY(!backend.openModule(QStringLiteral("unknown")));
        QVERIFY(!backend.error().isEmpty());
    }
    void discoversActualKdeModules() {
        SettingsBackend backend;
        backend.refresh();
        QTRY_VERIFY_WITH_TIMEOUT(!backend.loading(), 12000);
        QVERIFY2(backend.modules().contains(QStringLiteral("kcm_colors")),
                 qPrintable(backend.error() + backend.modules().join(QLatin1Char(' '))));
    }
};
QTEST_GUILESS_MAIN(SettingsTests)
#include "tests.moc"
