#!/bin/sh

BASEDIR="/mnt/us/extensions/KindleFB-Stream"
BINDIR="${BASEDIR}/bin"
LOGDIR="${BASEDIR}/logs"
CLIENT="${BINDIR}/fbstream_client"

# Create logs directory
mkdir -p "${LOGDIR}"

# Hardcoded Server Configuration
SERVER_IP="3.110.48.107"
SERVER_PORT="5555"

# Kill any existing client
killall fbstream_client 2>/dev/null

# Keep WiFi alive and prevent screensaver
lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null

# Bypass /mnt/us noexec mount
cp -f "${CLIENT}" /tmp/fbstream_client
chmod +x /tmp/fbstream_client
CLIENT="/tmp/fbstream_client"

# Show connecting message
eips 2 4 "KindleFB-Stream v0.0.1"
eips 2 6 "Connecting to ${SERVER_IP}:${SERVER_PORT}..."
sleep 1

# ── FREEZE the Kindle UI framework ──────────────────────────
# SIGSTOP pauses processes in-place. They stop drawing to the
# framebuffer, but the kernel wifi/networking stack stays alive
# because it runs independently of userspace processes.
# This is the key to preventing EPDC ioctl collisions.
killall -STOP cvm 2>/dev/null          # Main Kindle Java VM (draws everything)
killall -STOP awesome 2>/dev/null       # Window manager
killall -STOP blanket 2>/dev/null       # Home screen overlay
killall -STOP kfxreader 2>/dev/null     # Book reader
killall -STOP mesquite 2>/dev/null      # Store/browser
killall -STOP kb 2>/dev/null            # Keyboard
sleep 1

# Launch the client
> "${LOGDIR}/client.log"
"${CLIENT}" "${SERVER_IP}" "${SERVER_PORT}" >> "${LOGDIR}/client.log" 2>&1 &
CLIENT_PID=$!

CONNECTED=0
# 5-second timeout loop
for i in 1 2 3 4 5; do
    if ! kill -0 $CLIENT_PID 2>/dev/null; then
        break
    fi
    if grep -q "Connected" "${LOGDIR}/client.log" 2>/dev/null; then
        CONNECTED=1
        break
    fi
    sleep 1
done

if [ $CONNECTED -eq 1 ]; then
    # Wait for the client to exit (server closed or connection lost)
    wait $CLIENT_PID
else
    # Client never connected in 5 seconds
    kill -9 $CLIENT_PID 2>/dev/null
    eips 2 4 "Connection Timeout."
    eips 2 6 "Could not reach ${SERVER_IP}"
    sleep 3
fi

# ── RESUME the Kindle UI framework ─────────────────────────
# SIGCONT unfreezes the processes — the Kindle goes back to normal
killall -CONT cvm 2>/dev/null
killall -CONT awesome 2>/dev/null
killall -CONT blanket 2>/dev/null
killall -CONT kfxreader 2>/dev/null
killall -CONT mesquite 2>/dev/null
killall -CONT kb 2>/dev/null

# Allow screensaver again
lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null

exit 0
