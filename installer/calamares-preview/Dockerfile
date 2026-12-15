FROM ubuntu:26.04

ARG PROFILE=welcome
ENV LUNARA_CALAMARES_PROFILE=${PROFILE}

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      calamares dbus-bin dbus-daemon fonts-dejavu-core libqt6svg6 qt6-qpa-plugins qt6-svg-plugins python3 x11-utils xauth xvfb \
 && if [ "$PROFILE" = live ]; then DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends imagemagick x11-apps; fi \
 && rm -rf /var/lib/apt/lists/*

COPY config/ /opt/lunara-calamares/
COPY jobs/ /usr/lib/lunara/calamares-write/jobs/
# --config overrides the application data directory, including its QML tree.
RUN test -r /usr/share/calamares/qml/calamares/slideshow/qmldir \
 && ln -s /usr/share/calamares/qml /opt/lunara-calamares/qml
COPY probe.py /usr/local/lib/lunara/calamares-preview-probe.py
ENTRYPOINT ["/usr/bin/python3", "-u", "/usr/local/lib/lunara/calamares-preview-probe.py"]
