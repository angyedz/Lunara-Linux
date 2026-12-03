#include "updates.h"
#include <QtTest>
class Tests : public QObject {
    Q_OBJECT
private slots:
    void parsesPlan(){
        auto r=Updates::parsePlan("Inst hello [1.0] (2.0 Ubuntu [amd64])\nInst new (3.0 Ubuntu [amd64])\nRemv old [1.2]\n");
        QCOMPARE(r.size(),3);
        QCOMPARE(r[0].toMap().value("candidate").toString(),QString("2.0"));
        QCOMPARE(r[1].toMap().value("action").toString(),QString("install"));
        QCOMPARE(r[2].toMap().value("action").toString(),QString("remove"));
    }
    void realSimulation(){
        Updates u;
        u.check();
        QTRY_VERIFY_WITH_TIMEOUT(!u.busy(),32000);
        QVERIFY2(u.ready(),qPrintable(u.error()));
        QVERIFY(!u.checkedAt().isEmpty());
    }
};
QTEST_GUILESS_MAIN(Tests)
#include "tests.moc"
