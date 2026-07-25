#!/bin/sh
#
# stop.sh — KindleFB-Stream KUAL stop script
#
# Kills the streaming client and restores the native Kindle UI.
#

BASEDIR="/mnt/us/extensions/KindleFB-Stream"
PIDFILE="${BASEDIR}/client.pid"

# Kill the client process
if [ -f "${PIDFILE}" ]; then
    PID=$(cat "${PIDFILE}")
    kill "${PID}" 2>/dev/null
    rm -f "${PIDFILE}"
fi

# Also killall as a safety net
killall fbstream_client 2>/dev/null

rm -f /tmp/fbstream_client
sleep 1

# Re-enable screensaver
lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null

# Clear screen
eips -c

# Show exit message
eips 2 4 "KindleFB-Stream stopped."
eips 2 6 "Returning to Kindle..."
sleep 2

# Restart the native Kindle GUI
start lab126_gui

exit 0
