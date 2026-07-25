#!/bin/sh
#
# launch.sh — KindleFB-Stream KUAL launcher
#
# Stops the native Kindle GUI, keeps WiFi alive,
# and starts the framebuffer streaming client.
#

BASEDIR="/mnt/us/extensions/KindleFB-Stream"
BINDIR="${BASEDIR}/bin"
LOGDIR="${BASEDIR}/logs"
CONFFILE="${BASEDIR}/server.conf"
CLIENT="${BINDIR}/fbstream_client"

# 1. Stop the native Kindle GUI framework immediately
stop lab126_gui
sleep 1

# 2. Double-clear the screen to remove all e-ink ghosting from the home screen
eips -c
eips -c
sleep 1

# Create logs directory if missing
mkdir -p "${LOGDIR}"

# Read server IP from config file
if [ ! -f "${CONFFILE}" ]; then
    # Write a default config if none exists
    echo "# KindleFB-Stream Server Configuration" > "${CONFFILE}"
    echo "# Edit this file with the IP of your laptop/VPS" >> "${CONFFILE}"
    echo "SERVER_IP=192.168.1.100" >> "${CONFFILE}"
    echo "SERVER_PORT=5555" >> "${CONFFILE}"

    # Show instructions on screen
    eips 2 3 "KindleFB-Stream"
    eips 2 5 "No server configured yet."
    eips 2 7 "Edit: ${CONFFILE}"
    eips 2 9 "Set SERVER_IP to your laptop IP"
    eips 2 11 "Then relaunch from KUAL."
    
    sleep 5
    start lab126_gui
    exit 0
fi

# Source the config
. "${CONFFILE}"

# Default port if not set
SERVER_PORT="${SERVER_PORT:-5555}"

# Check if binary exists
if [ ! -f "${CLIENT}" ]; then
    eips 2 3 "KindleFB-Stream"
    eips 2 5 "ERROR: Client binary not found"
    eips 2 7 "Expected: ${CLIENT}"
    
    sleep 5
    start lab126_gui
    exit 1
fi

# Bypass /mnt/us noexec mount by copying binary to RAM (/tmp)
cp -f "${CLIENT}" /tmp/fbstream_client
chmod +x /tmp/fbstream_client
CLIENT="/tmp/fbstream_client"

# Kill any existing instance
killall fbstream_client 2>/dev/null
sleep 1

# Keep WiFi alive
lipc-set-prop com.lab126.wifid enable 1 2>/dev/null

# Prevent screensaver
lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null

# Show connecting message
eips 2 4 "KindleFB-Stream v0.0.1"
eips 2 6 "Connecting to ${SERVER_IP}:${SERVER_PORT}..."
sleep 1

# Launch the client (blocking)
"${CLIENT}" "${SERVER_IP}" "${SERVER_PORT}" >> "${LOGDIR}/client.log" 2>&1

# When the client exits (either failed to connect, or server closed connection),
# restart the Kindle UI automatically so the user isn't stuck on a white screen.
eips -c
eips 2 4 "Disconnected."
eips 2 6 "Returning to Kindle home..."
sleep 2

start lab126_gui
exit 0
