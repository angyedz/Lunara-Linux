#pragma once
#include <QObject>
#include <QProcess>
#include <QStringList>
#include <QVariantList>
#include <QTimer>

class SettingsBackend : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList extensions READ extensions NOTIFY extensionsChanged)
    Q_PROPERTY(QStringList modules READ modules NOTIFY modulesChanged)
    Q_PROPERTY(bool loading READ loading NOTIFY loadingChanged)
    Q_PROPERTY(QString error READ error NOTIFY errorChanged)
    Q_PROPERTY(QString operatingSystem READ operatingSystem CONSTANT)
    Q_PROPERTY(QString kernel READ kernel CONSTANT)
    Q_PROPERTY(QString architecture READ architecture CONSTANT)
    Q_PROPERTY(QString deviceName READ deviceName CONSTANT)
    Q_PROPERTY(QString processor READ processor CONSTANT)
    Q_PROPERTY(QString ram READ ram CONSTANT)
    Q_PROPERTY(QString storage READ storage CONSTANT)
    Q_PROPERTY(QString sessionType READ sessionType CONSTANT)
    Q_PROPERTY(QStringList schemes READ schemes CONSTANT)
    Q_PROPERTY(QString currentScheme READ currentScheme NOTIFY appearanceChanged)
    Q_PROPERTY(bool applying READ applying NOTIFY appearanceChanged)
    Q_PROPERTY(QString appearanceError READ appearanceError NOTIFY appearanceChanged)
public:
    QString deviceName() const;
    QString processor() const;
    QString ram() const;
    QString storage() const;
    QString sessionType() const;
    QStringList schemes() const;
    QString currentScheme() const;
    bool applying() const { return m_applying; }
    QString appearanceError() const { return m_appearanceError; }
    Q_INVOKABLE void applyScheme(const QString &name);
    explicit SettingsBackend(QObject *parent = nullptr);
    QStringList modules() const { return m_modules; }
    QVariantList extensions() const { return m_extensions; }
    static QVariantList parseExtensions(const QByteArray &output);
    bool loading() const { return m_loading; }
    QString error() const { return m_error; }
    QString operatingSystem() const;
    QString kernel() const;
    QString architecture() const;
    static QStringList parseModules(const QString &output);

    Q_INVOKABLE void refresh();
    Q_INVOKABLE bool openModule(const QString &id);
signals:
    void appearanceChanged();
    void modulesChanged();
    void extensionsChanged();
    void loadingChanged();
    void errorChanged();
private:
    void setError(const QString &error);
    void finishDiscovery();
    QProcess m_discovery;
    QProcess m_extensionDiscovery;
    QTimer m_extensionTimeout;
    QVariantList m_extensions;
    QProcess m_appearance;
    QTimer m_appearanceTimeout;
    bool m_applying = false;
    QString m_appearanceError;
    QString m_shell;
    QStringList m_modules;
    QString m_error;
    bool m_loading = false;
};
