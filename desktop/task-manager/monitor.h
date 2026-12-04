#pragma once
#include <QObject>
#include <QProcess>
#include <QTimer>
#include <QVariantList>

class Monitor : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList processes READ processes NOTIFY changed)
    Q_PROPERTY(double cpu READ cpu NOTIFY changed)
    Q_PROPERTY(double memory READ memory NOTIFY changed)
    Q_PROPERTY(double disk READ disk NOTIFY changed)
    Q_PROPERTY(QString memoryLabel READ memoryLabel NOTIFY changed)
    Q_PROPERTY(QString diskLabel READ diskLabel NOTIFY changed)
    Q_PROPERTY(QString error READ error NOTIFY changed)
    Q_PROPERTY(bool paused READ paused WRITE setPaused NOTIFY pausedChanged)
    Q_PROPERTY(bool ready READ ready NOTIFY changed)
public:
    explicit Monitor(QObject *parent = nullptr);
    QVariantList processes() const { return rows; }
    double cpu() const { return cpuValue; }
    double memory() const { return memoryValue; }
    double disk() const { return diskValue; }
    QString memoryLabel() const { return memText; }
    QString diskLabel() const { return diskText; }
    QString error() const { return message; }
    bool ready() const { return !rows.isEmpty(); }
    bool paused() const { return stopped; }
    void setPaused(bool value);
    static QVariantList parseProcesses(const QString &output);
    Q_INVOKABLE void refresh();
signals:
    void changed();
    void pausedChanged();
private:
    QProcess ps;
    QTimer ticker;
    QVariantList rows;
    double cpuValue = -1, memoryValue = -1, diskValue = -1;
    QString memText, diskText, message;
    quint64 prevTotal = 0, prevIdle = 0;
    bool stopped = false;
};
