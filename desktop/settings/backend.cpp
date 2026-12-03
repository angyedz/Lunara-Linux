#include "backend.h"
#include <QRegularExpression>
#include <QStandardPaths>
#include <QSysInfo>
#include <QTimer>

SettingsBackend::SettingsBackend(QObject *parent) : QObject(parent)
{
    connect(&m_discovery, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        if (status == QProcess::NormalExit && code == 0) {
            m_modules = parseModules(QString::fromUtf8(m_discovery.readAllStandardOutput()));
            emit modulesChanged();
            if (m_modules.isEmpty())
                setError(tr("No KDE settings modules were found."));
        } else if (m_error.isEmpty()) {
            setError(tr("Unable to list KDE settings modules."));
        }
        finishDiscovery();
    });
    connect(&m_discovery, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) {
            setError(tr("Unable to start the KDE settings launcher."));
            finishDiscovery();
        }
    });
    auto *timer = new QTimer(this);
    timer->setSingleShot(true);
    timer->setInterval(10000);
    connect(this, &SettingsBackend::loadingChanged, timer, [this, timer] {
        if (m_loading) timer->start(); else timer->stop();
    });
    connect(timer, &QTimer::timeout, this, [this] {
        setError(tr("Listing settings modules timed out."));
        m_discovery.kill();
    });
}

QString SettingsBackend::operatingSystem() const { return QSysInfo::prettyProductName(); }
QString SettingsBackend::kernel() const { return QSysInfo::kernelVersion(); }
QString SettingsBackend::architecture() const { return QSysInfo::currentCpuArchitecture(); }

QStringList SettingsBackend::parseModules(const QString &output)
{
    // kcmshell6 --list emits one plugin ID followed by " - " and its description.
    static const QRegularExpression pattern(QStringLiteral(
        "^\\s*([A-Za-z0-9_][A-Za-z0-9_.-]*)\\s+-\\s+.+$"));
    QStringList modules;
    for (const QString &line : output.split(QLatin1Char('\n'))) {
        const auto match = pattern.match(line);
        if (match.hasMatch())
            modules.append(match.captured(1));
    }
    modules.removeDuplicates();
    return modules;
}

void SettingsBackend::setError(const QString &error)
{
    if (m_error == error) return;
    m_error = error;
    emit errorChanged();
}

void SettingsBackend::finishDiscovery()
{
    if (!m_loading) return;
    m_loading = false;
    emit loadingChanged();
}

void SettingsBackend::refresh()
{
    if (m_loading || m_discovery.state() != QProcess::NotRunning) return;
    setError({});
    m_modules.clear();
    emit modulesChanged();
    m_shell = QStandardPaths::findExecutable(QStringLiteral("kcmshell6"));
    if (m_shell.isEmpty()) {
        setError(tr("KDE settings launcher (kcmshell6) is not installed."));
        return;
    }
    m_loading = true;
    emit loadingChanged();
    m_discovery.start(m_shell, {QStringLiteral("--list")});
}

bool SettingsBackend::openModule(const QString &id)
{
    // Never execute shell strings or arbitrary commands from the UI.
    if (m_loading || m_shell.isEmpty() || !m_modules.contains(id)) {
        setError(tr("This settings module is not installed."));
        return false;
    }
    if (!QProcess::startDetached(m_shell, {id})) {
        setError(tr("Unable to open the settings module."));
        return false;
    }
    setError({});
    return true;
}
