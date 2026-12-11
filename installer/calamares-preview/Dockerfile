FROM ubuntu:26.04

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      calamares dbus-daemon fonts-dejavu-core libqt6svg6 qt6-qpa-plugins qt6-svg-plugins python3 x11-utils xauth xvfb \
 && rm -rf /var/lib/apt/lists/*

COPY config/ /opt/lunara-calamares/
COPY probe.py /usr/local/lib/lunara/calamares-preview-probe.py
ENTRYPOINT ["/usr/bin/xvfb-run", "-a", "-s", "-screen 0 1280x800x24 -nolisten tcp", "/usr/bin/dbus-run-session", "--", "/usr/bin/python3", "/usr/local/lib/lunara/calamares-preview-probe.py"]
