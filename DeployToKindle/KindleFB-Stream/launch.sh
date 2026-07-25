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

# Hardcoded Server Configuration
SERVER_IP="3.110.48.107"
SERVER_PORT="5555"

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

# Launch the client in the background so we can monitor it
> "${LOGDIR}/client.log"  # Clear previous log
"${CLIENT}" "${SERVER_IP}" "${SERVER_PORT}" >> "${LOGDIR}/client.log" 2>&1 &
CLIENT_PID=$!

CONNECTED=0
# 5-second timeout loop with progress bar
for i in 1 2 3 4 5; do
    if ! kill -0 $CLIENT_PID 2>/dev/null; then
        break # Client crashed or exited
    fi
    if grep -q "Connected!" "${LOGDIR}/client.log"; then
        CONNECTED=1
        break # Connected successfully!
    fi
    
    # Draw a simple progress bar using eips
    BAR=$(printf "%${i}s" | tr ' ' '#')
    eips 2 8 "Loading: [${BAR}]"
    sleep 1
done

if [ $CONNECTED -eq 1 ]; then
    # It connected! Now just wait for it to finish (e.g. if server closes)
    wait $CLIENT_PID
else
    # Failed to connect within 5 seconds
    kill $CLIENT_PID 2>/dev/null
    eips -c
    eips 2 4 "Connection Timeout!"
    eips 2 6 "Could not reach ${SERVER_IP}"
    eips 2 8 "Returning to home in 3s..."
    sleep 3
fi

# Cleanup and restart the Kindle UI
start lab126_gui
exit 0
