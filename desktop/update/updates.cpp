#include "updates.h"
#include <QDateTime>
#include <QProcessEnvironment>
#include <QRegularExpression>
#include <QStandardPaths>

Updates::Updates(QObject *parent) : QObject(parent) {
    auto env = QProcessEnvironment::systemEnvironment();
    env.insert("LC_ALL","C");
    apt.setProcessEnvironment(env);
    timeout.setSingleShot(true);
    timeout.setInterval(30000);
    connect(&timeout,&QTimer::timeout,this,[this] {
        message=tr("APT simulation timed out.");
        apt.kill();
    });
    connect(&apt,&QProcess::errorOccurred,this,[this](QProcess::ProcessError e) {
        if (e==QProcess::FailedToStart) {
            message=tr("Could not start APT.");
            running=false;
            timeout.stop();
            emit changed();
        }
    });
    connect(&apt,&QProcess::finished,this,[this](int code,QProcess::ExitStatus status) {
        timeout.stop();
        summary=QString::fromUtf8(apt.readAllStandardOutput());
        const auto stderrText=QString::fromUtf8(apt.readAllStandardError());
        if (!stderrText.isEmpty()) summary += "\n" + stderrText;
        running=false;
        complete=status==QProcess::NormalExit && code==0 && message.isEmpty();
        if (complete) {
            rows=parsePlan(summary);
            timestamp=QDateTime::currentDateTime().toString(Qt::ISODate);
        } else if (message.isEmpty()) message=tr("APT could not calculate an update plan.");
        emit changed();
    });
}
QVariantList Updates::parsePlan(const QString &output) {
    const QRegularExpression inst(QStringLiteral("^Inst (\\S+)(?: \\[([^\\]]+)\\])? \\((\\S+)(?:[^)]*)\\)"));
    const QRegularExpression remv(QStringLiteral("^Remv (\\S+)(?: \\[([^\\]]+)\\])?"));
    QVariantList result;
    for (const auto &line:output.split('\n')) {
        auto m=inst.match(line);
        if(m.hasMatch()){
            result.append(QVariantMap{{"name",m.captured(1)},{"installed",m.captured(2)},{"candidate",m.captured(3)},
                {"action",m.captured(2).isEmpty()?QStringLiteral("install"):QStringLiteral("upgrade")}});
            continue;
        }
        m=remv.match(line);
        if(m.hasMatch()) result.append(QVariantMap{{"name",m.captured(1)},{"installed",m.captured(2)},{"candidate",QString()},{"action",QStringLiteral("remove")}});
    }
    return result;
}
void Updates::check() {
    if(running || apt.state()!=QProcess::NotRunning) return;
    rows.clear(); summary.clear(); message.clear(); timestamp.clear(); complete=false;
    const auto path=QStandardPaths::findExecutable("apt-get");
    if(path.isEmpty()){message=tr("APT is not installed.");emit changed();return;}
    running=true;emit changed();
    // Simulation only, with normal user permissions. No package or index changes.
    apt.start(path,{"-s","upgrade"});
    timeout.start();
}
void Updates::cancel() {
    if(!running)return;
    message=tr("Check cancelled.");
    apt.kill();
}
