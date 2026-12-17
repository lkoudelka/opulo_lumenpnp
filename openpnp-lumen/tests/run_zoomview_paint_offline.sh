#!/bin/sh
# ImageView painting with a Jython overlay on Java 17 (headless, no OpenPnP configuration needed).
HERE=$(cd "$(dirname "$0")" && pwd)
OPENPNP=${OPENPNP_HOME:-/opt/openpnp}
JAVA=${JAVA:-/usr/lib/jvm/java-17-openjdk-amd64/bin/java}
exec "$JAVA" -Djava.awt.headless=true -cp "$(ls $OPENPNP/openpnp-gui-*.jar):$OPENPNP/lib/*" \
    org.python.util.jython "$HERE/zoomview_paint_offline.py"
