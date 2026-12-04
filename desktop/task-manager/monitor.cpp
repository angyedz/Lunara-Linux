#include "monitor.h"
#include <QFile>
#include <QRegularExpression>
#include <QStorageInfo>
#include <QProcessEnvironment>

static QString readFile(const QString &path) {
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? QString::fromUtf8(file.readAll()) : QString();
}
static QString gib(quint64 bytes) { return QString::number(double(bytes) / 1073741824.0, 'f', 1) + " GiB"; }

Monitor::Monitor(QObject *parent) : QObject(parent) {
    ticker.setInterval(2000);
    connect(&ticker, &QTimer::timeout, this, &Monitor::refresh);
    connect(&ps, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        if (code == 0 && status == QProcess::NormalExit) {
            rows = parseProcesses(QString::fromUtf8(ps.readAllStandardOutput()));
            message.clear();
        } else message = tr("Unable to read the process list.");
        emit changed();
    });
    connect(&ps, &QProcess::errorOccurred, this, [this](QProcess::ProcessError) {
        message = tr("Process listing failed.");
        emit changed();
    });
    auto env = QProcessEnvironment::systemEnvironment();
    env.insert("LC_ALL", "C");
    ps.setProcessEnvironment(env);
    ticker.start();
}

void Monitor::setPaused(bool value) {
    if (stopped == value) return;
    stopped = value;
    if (stopped) ticker.stop(); else { ticker.start(); refresh(); }
    emit pausedChanged();
}

QVariantList Monitor::parseProcesses(const QString &output) {
    const QRegularExpression re(QStringLiteral("^\\s*(\\d+)\\s+([0-9.]+)\\s+([0-9.]+)\\s+(\\d+)\\s+(.+?)\\s*$"));
    QVariantList result;
    for (const auto &line : output.split('\n')) {
        auto match = re.match(line);
        if (!match.hasMatch()) continue;
        result.append(QVariantMap{{"pid", match.captured(1).toInt()}, {"cpu", match.captured(2).toDouble()},
            {"memory", match.captured(3).toDouble()}, {"rss", match.captured(4).toLongLong()},
            {"name", match.captured(5)}});
    }
    return result;
}

void Monitor::refresh() {
    // System CPU is measured over the sampling interval, unlike ps lifetime CPU.
    const auto stat = readFile("/proc/stat").section('\n',0,0).simplified().split(' ');
    if (stat.size() >= 9 && stat[0] == "cpu") {
        quint64 total = 0;
        for (int i = 1; i <= 8; ++i) total += stat[i].toULongLong();
        quint64 idle = stat[4].toULongLong() + stat[5].toULongLong();
        if (prevTotal && total > prevTotal && idle >= prevIdle)
            cpuValue = qBound(0.0, 100.0 * (1.0 - double(idle-prevIdle)/double(total-prevTotal)), 100.0);
        prevTotal = total; prevIdle = idle;
    }
    quint64 total = 0, available = 0; bool foundAvailable = false;
    for (const auto &line : readFile("/proc/meminfo").split('\n')) {
        const auto parts = line.simplified().split(' ');
        if (parts.size() < 2) continue;
        if (parts[0] == "MemTotal:") total = parts[1].toULongLong()*1024;
        if (parts[0] == "MemAvailable:") { available = parts[1].toULongLong()*1024; foundAvailable = true; }
    }
    if (total && foundAvailable && available <= total) {
        memoryValue = 100.0 * double(total-available)/double(total);
        memText = gib(total-available) + " / " + gib(total);
    }
    QStorageInfo storage = QStorageInfo::root();
    storage.refresh();
    if (storage.isReady() && storage.bytesTotal() > 0 && storage.bytesAvailable() >= 0) {
        const auto used = storage.bytesTotal() - storage.bytesAvailable();
        diskValue = 100.0 * double(used)/double(storage.bytesTotal());
        diskText = gib(used) + " / " + gib(storage.bytesTotal());
    }
    emit changed();
    if (ps.state() == QProcess::NotRunning)
        ps.start("ps", {"-eo","pid=,pcpu=,pmem=,rss=,comm=", "--sort=-pcpu"});
}
