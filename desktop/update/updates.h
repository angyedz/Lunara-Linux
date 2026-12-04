#pragma once
#include <QObject>
#include <QProcess>
#include <QTimer>
#include <QVariantList>

class Updates : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList packages READ packages NOTIFY changed)
    Q_PROPERTY(QString report READ report NOTIFY changed)
    Q_PROPERTY(QString error READ error NOTIFY changed)
    Q_PROPERTY(QString checkedAt READ checkedAt NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool ready READ ready NOTIFY changed)
public:
    explicit Updates(QObject *parent = nullptr);
    QVariantList packages() const { return rows; }
    QString report() const { return summary; }
    QString error() const { return message; }
    QString checkedAt() const { return timestamp; }
    bool busy() const { return running; }
    bool ready() const { return complete; }
    static QVariantList parsePlan(const QString &output);
    Q_INVOKABLE void check();
    Q_INVOKABLE void cancel();
signals:
    void changed();
private:
    QProcess apt;
    QTimer timeout;
    QVariantList rows;
    QString summary, message, timestamp;
    bool running = false, complete = false;
};
