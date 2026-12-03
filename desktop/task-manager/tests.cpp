#include "monitor.h"
#include <QtTest>
class Tests : public QObject {
    Q_OBJECT
private slots:
    void parser() {
        auto rows = Monitor::parseProcesses(" 12 4.5 0.1 2048 a process\ninvalid\n");
        QCOMPARE(rows.size(),1);
        QCOMPARE(rows[0].toMap().value("pid").toInt(),12);
        QCOMPARE(rows[0].toMap().value("name").toString(),QString("a process"));
    }
    void live() {
        Monitor m;
        m.refresh();
        QTRY_VERIFY_WITH_TIMEOUT(m.ready(),5000);
        QTRY_VERIFY_WITH_TIMEOUT(m.cpu()>=0,5000);
        QVERIFY(m.memory()>=0);
        QVERIFY(m.disk()>=0);
        m.setPaused(true);
        QVERIFY(m.paused());
    }
};
QTEST_GUILESS_MAIN(Tests)
#include "tests.moc"
