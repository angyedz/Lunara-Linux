#include "backend.h"
#include <QRegularExpression>
#include <QStandardPaths>
#include <QSysInfo>
#include <QTimer>
#include <QFile>
#include <QDir>
#include <QStorageInfo>
#include <QThread>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

SettingsBackend::SettingsBackend(QObject *parent) : QObject(parent)
{
    m_extensionTimeout.setSingleShot(true);
    m_extensionTimeout.setInterval(5000);
    connect(&m_extensionTimeout, &QTimer::timeout, &m_extensionDiscovery, &QProcess::kill);
    connect(&m_extensionDiscovery, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        m_extensionTimeout.stop();
        m_extensions = (code == 0 && status == QProcess::NormalExit)
            ? parseExtensions(m_extensionDiscovery.readAllStandardOutput()) : QVariantList{};
        emit extensionsChanged();
    });
    connect(&m_extensionDiscovery, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) {
            m_extensionTimeout.stop();
            m_extensions.clear();
            emit extensionsChanged();
        }
    });
    m_appearanceTimeout.setSingleShot(true);
    m_appearanceTimeout.setInterval(10000);
    connect(&m_appearanceTimeout, &QTimer::timeout, &m_appearance, &QProcess::kill);
    connect(&m_appearance, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        m_appearanceTimeout.stop();
        m_applying = false;
        if (code != 0 || status != QProcess::NormalExit)
            m_appearanceError = tr("Could not apply the color scheme.");
        emit appearanceChanged();
    });
    connect(&m_appearance, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) {
            m_appearanceTimeout.stop();
            m_applying = false;
            m_appearanceError = tr("The Plasma color scheme tool could not start.");
            emit appearanceChanged();
        }
    });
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

QVariantList SettingsBackend::parseExtensions(const QByteArray &output)
{
    QVariantList extensions;
    if (output.size() > 262144) return extensions;
    const auto doc = QJsonDocument::fromJson(output);
    const auto root = doc.object();
    const auto rows = root.value(QStringLiteral("extensions")).toArray();
    if (root.value(QStringLiteral("schema")).toInt() != 1 || rows.size() > 256)
        return extensions;
    const QStringList keys = {QStringLiteral("id"), QStringLiteral("title"),
                              QStringLiteral("description"), QStringLiteral("version"),
                              QStringLiteral("mode")};
    for (const auto &item : rows) {
        const auto row = item.toObject();
        QVariantMap values;
        for (const auto &key : keys) {
            const QString text = row.value(key).toString();
            if (!text.isEmpty() && text.size() <= 480)
                values.insert(key, text);
        }
        if (values.size() == keys.size()) extensions.append(values);
    }
    return extensions;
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
    if (m_extensionDiscovery.state() == QProcess::NotRunning) {
        m_extensionTimeout.start();
        m_extensionDiscovery.start(QStringLiteral("/usr/bin/lpkg"),
                                   {QStringLiteral("module"), QStringLiteral("settings-json")});
    }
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

namespace {
QString readText(const QString &path) {
    QFile f(path);
    return f.open(QIODevice::ReadOnly) ? QString::fromUtf8(f.readAll()) : QString();
}
QString gib(qint64 bytes) { return QString::number(double(bytes) / 1073741824.0, 'f', 1) + " GiB"; }
}
QString SettingsBackend::deviceName() const { return QSysInfo::machineHostName(); }
QString SettingsBackend::processor() const {
    const QRegularExpression pattern(QStringLiteral("^model name\\s*:\\s*(.+)$"), QRegularExpression::MultilineOption);
    const auto match = pattern.match(readText("/proc/cpuinfo"));
    const QString name = match.hasMatch() ? match.captured(1).trimmed() : architecture();
    const int threads = QThread::idealThreadCount();
    return threads > 0 ? tr("%1 · %2 logical CPUs").arg(name).arg(threads) : name;
}
QString SettingsBackend::ram() const {
    const auto match = QRegularExpression(QStringLiteral("^MemTotal:\\s*(\\d+)"), QRegularExpression::MultilineOption).match(readText("/proc/meminfo"));
    return match.hasMatch() ? gib(match.captured(1).toLongLong()*1024) : tr("Unavailable");
}
QString SettingsBackend::storage() const {
    const auto disk = QStorageInfo::root();
    if (!disk.isReady() || disk.bytesTotal() <= 0 || disk.bytesAvailable() < 0) return tr("Unavailable");
    return tr("%1 / %2").arg(gib(disk.bytesTotal()-disk.bytesAvailable()), gib(disk.bytesTotal()));
}
QString SettingsBackend::sessionType() const {
    const auto session = qEnvironmentVariable("XDG_SESSION_TYPE");
    return session.isEmpty() ? tr("Unavailable") : session;
}
QStringList SettingsBackend::schemes() const {
    QStringList result;
    for (const QString &name : {QStringLiteral("LunaraDark"), QStringLiteral("LunaraLight"),
                                QStringLiteral("BreezeDark"), QStringLiteral("BreezeLight")}) {
        if (!QStandardPaths::locate(QStandardPaths::GenericDataLocation,
                                   "color-schemes/" + name + ".colors").isEmpty())
            result.append(name);
    }
    return result;
}
QString SettingsBackend::currentScheme() const {
    const auto dirs = QStandardPaths::standardLocations(QStandardPaths::GenericConfigLocation);
    for (const auto &dir : dirs) {
        bool general = false;
        for (const auto &raw : readText(dir + "/kdeglobals").split('\n')) {
            const auto line = raw.trimmed();
            if (line.startsWith('[')) general = line == "[General]";
            if (general && line.startsWith("ColorScheme="))
                return line.mid(12).trimmed();
        }
    }
    return {};
}
void SettingsBackend::applyScheme(const QString &name) {
    if (m_applying) return;
    m_appearanceError.clear();
    const auto program = QStandardPaths::findExecutable("plasma-apply-colorscheme");
    if (program.isEmpty() || !schemes().contains(name)) {
        m_appearanceError = tr("This color scheme or the Plasma configuration tool is unavailable.");
        emit appearanceChanged();
        return;
    }
    m_applying = true;
    emit appearanceChanged();
    m_appearance.start(program, {name});
    if (m_applying) m_appearanceTimeout.start();
}
