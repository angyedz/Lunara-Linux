#pragma once
#include <QObject>
#include <QProcess>
#include <QStringList>

class SettingsBackend : public QObject {
    Q_OBJECT
    Q_PROPERTY(QStringList modules READ modules NOTIFY modulesChanged)
    Q_PROPERTY(bool loading READ loading NOTIFY loadingChanged)
    Q_PROPERTY(QString error READ error NOTIFY errorChanged)
    Q_PROPERTY(QString operatingSystem READ operatingSystem CONSTANT)
    Q_PROPERTY(QString kernel READ kernel CONSTANT)
    Q_PROPERTY(QString architecture READ architecture CONSTANT)
public:
    explicit SettingsBackend(QObject *parent = nullptr);
    QStringList modules() const { return m_modules; }
    bool loading() const { return m_loading; }
    QString error() const { return m_error; }
    QString operatingSystem() const;
    QString kernel() const;
    QString architecture() const;
    static QStringList parseModules(const QString &output);

    Q_INVOKABLE void refresh();
    Q_INVOKABLE bool openModule(const QString &id);
signals:
    void modulesChanged();
    void loadingChanged();
    void errorChanged();
private:
    void setError(const QString &error);
    void finishDiscovery();
    QProcess m_discovery;
    QString m_shell;
    QStringList m_modules;
    QString m_error;
    bool m_loading = false;
};
