/*
 * fbstream_client.c — KindleFB-Stream Kindle Client
 *
 * A tiny, efficient thin-client that:
 *   1. Connects to a host TCP server
 *   2. Receives pixel patches (dirty rectangles)
 *   3. Writes them directly to /dev/fb0 via mmap
 *   4. Triggers partial e-ink refreshes via EPDC ioctl
 *   5. Reads touch input from /dev/input/event* 
 *   6. Sends touch coordinates back to the host
 *
 * Target: Kindle 8th Gen (SY69JL), i.MX6SL, ARMv7
 * Display: 800x600, 8bpp grayscale
 */

#define _POSIX_C_SOURCE 200809L

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <pthread.h>
#include <dirent.h>

/* Linux */
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/select.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include <linux/fb.h>
#include <linux/input.h>

#include "fbstream.h"

/* ── Globals ──────────────────────────────────────────────── */

static volatile int g_running = 1;      /* Main loop flag */
static int          g_fb_fd   = -1;     /* Framebuffer file descriptor */
static uint8_t     *g_fb_mem  = NULL;   /* mmap'd framebuffer memory */
static uint32_t     g_fb_stride = 0;    /* Bytes per row (may differ from width) */
static int          g_sock_fd = -1;     /* TCP socket to host */
static int          g_touch_fd = -1;    /* Touch input device fd */

/* Touch state */
static int g_touch_x = -1;
static int g_touch_y = -1;
static int g_touch_down = 0;
static int g_touch_start_x = -1;
static int g_touch_start_y = -1;

/* Debounce: ignore taps within this many ms of the last sent event */
#define TAP_DEBOUNCE_MS     300
#define SWIPE_THRESHOLD_PX  40      /* Minimum distance to count as swipe */

static struct timespec g_last_tap_time = {0, 0};

/* Update marker counter (wraps around) */
static uint32_t g_update_marker = 1;

/* ── Signal Handler ───────────────────────────────────────── */

static void signal_handler(int sig) {
    (void)sig;
    g_running = 0;
}

/* ── Logging ──────────────────────────────────────────────── */

static FILE *g_logfile = NULL;

#define LOG(fmt, ...) do { \
    time_t _t = time(NULL); \
    struct tm *_tm = localtime(&_t); \
    char _tbuf[20]; \
    strftime(_tbuf, sizeof(_tbuf), "%H:%M:%S", _tm); \
    fprintf(g_logfile ? g_logfile : stderr, "[%s] " fmt "\n", _tbuf, ##__VA_ARGS__); \
    if (g_logfile) fflush(g_logfile); \
} while(0)

/* ── Utility: Read exactly N bytes from socket ────────────── */

static int recv_exact(int fd, void *buf, size_t len) {
    size_t total = 0;
    while (total < len) {
        ssize_t n = recv(fd, (uint8_t*)buf + total, len - total, 0);
        if (n <= 0) {
            if (n == 0) {
                LOG("Connection closed by host");
            } else {
                LOG("recv error: %s", strerror(errno));
            }
            return -1;
        }
        total += n;
    }
    return 0;
}

/* ── Utility: Send exactly N bytes to socket ──────────────── */

static int send_exact(int fd, const void *buf, size_t len) {
    size_t total = 0;
    while (total < len) {
        ssize_t n = send(fd, (const uint8_t*)buf + total, len - total, MSG_NOSIGNAL);
        if (n <= 0) {
            LOG("send error: %s", strerror(errno));
            return -1;
        }
        total += n;
    }
    return 0;
}

/* ── Utility: Get current time in milliseconds ────────────── */

static long long now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

/* ── Framebuffer: Open and mmap ───────────────────────────── */

static int fb_open(void) {
    g_fb_fd = open("/dev/fb0", O_RDWR);
    if (g_fb_fd < 0) {
        LOG("Failed to open /dev/fb0: %s", strerror(errno));
        return -1;
    }

    /* Query actual screen geometry */
    struct fb_var_screeninfo vinfo;
    struct fb_fix_screeninfo finfo;

    if (ioctl(g_fb_fd, FBIOGET_VSCREENINFO, &vinfo) < 0) {
        LOG("FBIOGET_VSCREENINFO failed: %s", strerror(errno));
        close(g_fb_fd);
        return -1;
    }

    if (ioctl(g_fb_fd, FBIOGET_FSCREENINFO, &finfo) < 0) {
        LOG("FBIOGET_FSCREENINFO failed: %s", strerror(errno));
        close(g_fb_fd);
        return -1;
    }

    g_fb_stride = finfo.line_length;

    LOG("Framebuffer: %ux%u, %u bpp, stride=%u, smem_len=%u",
        vinfo.xres, vinfo.yres, vinfo.bits_per_pixel,
        g_fb_stride, finfo.smem_len);

    /* Verify it matches our expected 800x600 8bpp */
    if (vinfo.xres != FB_WIDTH || vinfo.yres != FB_HEIGHT) {
        LOG("WARNING: Expected %dx%d but got %dx%d. Continuing anyway.",
            FB_WIDTH, FB_HEIGHT, vinfo.xres, vinfo.yres);
    }

    /* mmap the framebuffer */
    size_t map_size = finfo.smem_len;
    g_fb_mem = (uint8_t *)mmap(NULL, map_size, PROT_READ | PROT_WRITE,
                                MAP_SHARED, g_fb_fd, 0);
    if (g_fb_mem == MAP_FAILED) {
        LOG("mmap failed: %s", strerror(errno));
        close(g_fb_fd);
        g_fb_mem = NULL;
        return -1;
    }

    LOG("Framebuffer mmap'd at %p, size %zu", g_fb_mem, map_size);
    return 0;
}

/* ── Framebuffer: Trigger partial e-ink refresh ───────────── */

static void fb_refresh_region(uint32_t x, uint32_t y,
                               uint32_t w, uint32_t h,
                               int full_refresh) {
    struct mxcfb_update_data update;
    memset(&update, 0, sizeof(update));

    update.update_region.left   = x;
    update.update_region.top    = y;
    update.update_region.width  = w;
    update.update_region.height = h;

    if (full_refresh) {
        /* User explicitly requested manual deep flash sequence: black -> white -> image */
        
        uint8_t *temp_img = (uint8_t *)malloc(FB_SIZE);
        if (temp_img) {
            /* 1. Save the new target image */
            memcpy(temp_img, g_fb_mem, FB_SIZE);
            
            /* 2. Paint Black */
            memset(g_fb_mem, 0x00, FB_SIZE);
            update.waveform_mode = WF_GC16;
            update.update_mode   = 0; 
            update.update_marker = g_update_marker++;
            ioctl(g_fb_fd, MXCFB_SEND_UPDATE, &update);
            struct mxcfb_update_marker_data marker1 = {update.update_marker, 0};
            ioctl(g_fb_fd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, &marker1);
            nanosleep(&(struct timespec){0, 150000000}, NULL); /* 150ms delay */

            /* 3. Paint White */
            memset(g_fb_mem, 0xFF, FB_SIZE);
            update.update_marker = g_update_marker++;
            ioctl(g_fb_fd, MXCFB_SEND_UPDATE, &update);
            struct mxcfb_update_marker_data marker2 = {update.update_marker, 0};
            ioctl(g_fb_fd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, &marker2);
            nanosleep(&(struct timespec){0, 150000000}, NULL); /* 150ms delay */

            /* 4. Restore the target image */
            memcpy(g_fb_mem, temp_img, FB_SIZE);
            free(temp_img);
        }

        /* 5. Draw actual image */
        update.waveform_mode = WF_GC16;
        update.update_mode   = 0;
    } else {
        /* WF_GC16 is a high-quality "Grayscale Clear" that prevents ghosting on hitboxes */
        update.waveform_mode = WF_GC16;
        update.update_mode   = 0;
    }

    update.update_marker = g_update_marker++;
    update.temp          = TEMP_USE_PAPYRUS;
    update.flags         = 0;
    update.alt_buffer_data = NULL;

    if (ioctl(g_fb_fd, MXCFB_SEND_UPDATE, &update) < 0) {
        LOG("MXCFB_SEND_UPDATE failed for region (%u,%u %ux%u): %s",
            x, y, w, h, strerror(errno));
        return;
    }

    /*
     * Hardware sync: Block until the EPDC finishes the physical refresh.
     * This is strictly required when using UPDATE_MODE_FULL to prevent driver deadlock.
     */
    struct mxcfb_update_marker_data marker;
    marker.update_marker = update.update_marker;
    marker.collision_test = 0;
    if (ioctl(g_fb_fd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, &marker) < 0) {
        /* Fallback: conservative sleep */
        struct timespec ts = {0, full_refresh ? 600000000 : 30000000};
        nanosleep(&ts, NULL);
    } else if (full_refresh) {
        /* Add an explicit delay after deep flashes for visual comfort and safety */
        struct timespec ts = {0, 400000000}; /* 400ms */
        nanosleep(&ts, NULL);
    }
}

/* ── Framebuffer: Write a pixel patch ─────────────────────── */

static void fb_write_patch(uint16_t x, uint16_t y,
                            uint16_t w, uint16_t h,
                            const uint8_t *pixels) {
    if (!g_fb_mem) return;

    /* Rotate 800x600 server coordinates to 600x800 Kindle coordinates */
    /* 90 degrees clockwise: fb_x = 599 - sY; fb_y = sX; */
    for (int rY = 0; rY < h; rY++) {
        for (int rX = 0; rX < w; rX++) {
            int sX = x + rX;
            int sY = y + rY;
            int fb_x = (FB_WIDTH - 1) - sY;
            int fb_y = sX;
            
            if (fb_x >= 0 && fb_x < FB_WIDTH && fb_y >= 0 && fb_y < FB_HEIGHT) {
                g_fb_mem[(uint32_t)fb_y * g_fb_stride + fb_x] = pixels[rY * w + rX];
            }
        }
    }

    /* Trigger partial refresh for the rotated region */
    int fb_min_x = (FB_WIDTH - 1) - (y + h - 1);
    int fb_min_y = x;
    int fb_max_x = (FB_WIDTH - 1) - y;
    int fb_max_y = x + w - 1;
    
    // Ensure bounds are safe
    if (fb_min_x < 0) fb_min_x = 0;
    if (fb_min_y < 0) fb_min_y = 0;
    int fb_w = fb_max_x - fb_min_x + 1;
    int fb_h = fb_max_y - fb_min_y + 1;
    
    fb_refresh_region(fb_min_x, fb_min_y, fb_w, fb_h, 0);
}

/* ── Framebuffer: Write a full frame ──────────────────────── */

static void fb_write_full_frame(const uint8_t *pixels) {
    if (!g_fb_mem) return;

    /* Rotate SERVER_WIDTH x SERVER_HEIGHT (server) into FB_WIDTH x FB_HEIGHT (framebuffer) */
    for (int sY = 0; sY < SERVER_HEIGHT; sY++) {
        for (int sX = 0; sX < SERVER_WIDTH; sX++) {
            int fb_x = (FB_WIDTH - 1) - sY;
            int fb_y = sX;
            if (fb_x >= 0 && fb_x < FB_WIDTH && fb_y >= 0 && fb_y < FB_HEIGHT) {
                g_fb_mem[(uint32_t)fb_y * g_fb_stride + fb_x] = pixels[sY * SERVER_WIDTH + sX];
            }
        }
    }

    /* One single full screen refresh */
    fb_refresh_region(0, 0, FB_WIDTH, FB_HEIGHT, 1);
}

/* ── Framebuffer: Clear screen ────────────────────────────── */

static void fb_clear(uint8_t color) {
    if (!g_fb_mem) return;

    for (int row = 0; row < FB_HEIGHT; row++) {
        memset(g_fb_mem + (uint32_t)row * g_fb_stride, color, FB_WIDTH);
    }
    fb_refresh_region(0, 0, FB_WIDTH, FB_HEIGHT, 1);
}

/* ── Touch: Find the correct input device ─────────────────── */

static int touch_find_device(void) {
    /* Scan /dev/input/ for touch devices */
    DIR *dir = opendir("/dev/input");
    if (!dir) {
        LOG("Cannot open /dev/input: %s", strerror(errno));
        return -1;
    }

    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (strncmp(ent->d_name, "event", 5) != 0)
            continue;

        char path[64];
        snprintf(path, sizeof(path), "/dev/input/%s", ent->d_name);

        int fd = open(path, O_RDONLY | O_NONBLOCK);
        if (fd < 0) continue;

        /* Check if this device supports ABS_MT_POSITION_X (touchscreen) */
        unsigned long absbits[(ABS_MT_POSITION_Y / (sizeof(unsigned long) * 8)) + 1];
        memset(absbits, 0, sizeof(absbits));

        if (ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(absbits)), absbits) >= 0) {
            /* Check for ABS_MT_POSITION_X bit */
            int bit = ABS_MT_POSITION_X;
            if (absbits[bit / (sizeof(unsigned long) * 8)] &
                (1UL << (bit % (sizeof(unsigned long) * 8)))) {
                LOG("Found touch device: %s", path);
                ioctl(fd, EVIOCGRAB, (void *)1);
                closedir(dir);
                return fd;
            }

            /* Fallback: check for single-touch ABS_X */
            bit = ABS_X;
            if (absbits[bit / (sizeof(unsigned long) * 8)] &
                (1UL << (bit % (sizeof(unsigned long) * 8)))) {
                LOG("Found touch device (single-touch): %s", path);
                ioctl(fd, EVIOCGRAB, (void *)1);
                closedir(dir);
                return fd;
            }
        }

        close(fd);
    }

    closedir(dir);
    LOG("No touch device found in /dev/input/");
    return -1;
}

/* ── Touch: Send a tap event to the host ──────────────────── */

static void touch_send_tap(int sock_fd, uint16_t fb_x, uint16_t fb_y) {
    /* Rotate Kindle physical coordinates back to server logical coordinates */
    uint16_t sX = fb_y;
    uint16_t sY = (FB_WIDTH - 1) - fb_x;

    /* Debounce check */
    long long now = now_ms();
    long long last = (long long)g_last_tap_time.tv_sec * 1000 +
                     g_last_tap_time.tv_nsec / 1000000;

    if (now - last < TAP_DEBOUNCE_MS) return;

    clock_gettime(CLOCK_MONOTONIC, &g_last_tap_time);

    uint8_t buf[5];
    buf[0] = EVT_TAP;
    buf[1] = sX & 0xFF;
    buf[2] = (sX >> 8) & 0xFF;
    buf[3] = sY & 0xFF;
    buf[4] = (sY >> 8) & 0xFF;

    send_exact(sock_fd, buf, sizeof(buf));
    LOG("TAP sent: (%u, %u)", sX, sY);
}

/* ── Touch: Send a swipe event to the host ────────────────── */

static void touch_send_swipe(int sock_fd,
                              uint16_t fb_x1, uint16_t fb_y1,
                              uint16_t fb_x2, uint16_t fb_y2) {
    /* Rotate Kindle physical coordinates back to server logical coordinates */
    uint16_t sX1 = fb_y1;
    uint16_t sY1 = (FB_WIDTH - 1) - fb_x1;
    uint16_t sX2 = fb_y2;
    uint16_t sY2 = (FB_WIDTH - 1) - fb_x2;

    uint8_t buf[9];
    buf[0] = EVT_SWIPE;
    buf[1] = sX1 & 0xFF;
    buf[2] = (sX1 >> 8) & 0xFF;
    buf[3] = sY1 & 0xFF;
    buf[4] = (sY1 >> 8) & 0xFF;
    buf[5] = sX2 & 0xFF;
    buf[6] = (sX2 >> 8) & 0xFF;
    buf[7] = sY2 & 0xFF;
    buf[8] = (sY2 >> 8) & 0xFF;

    send_exact(sock_fd, buf, sizeof(buf));
    LOG("SWIPE sent: (%u,%u) → (%u,%u)", sX1, sY1, sX2, sY2);
}

/* ── Touch: Process a single input_event ──────────────────── */

static void touch_process_event(const struct input_event *ev, int sock_fd) {
    if (ev->type == EV_ABS) {
        switch (ev->code) {
            case ABS_MT_POSITION_X:
            case ABS_X:
                g_touch_x = ev->value;
                break;
            case ABS_MT_POSITION_Y:
            case ABS_Y:
                g_touch_y = ev->value;
                break;
            case ABS_MT_TRACKING_ID:
                if (ev->value == -1) {
                    /* Finger lifted */
                    g_touch_down = 0;
                } else if (!g_touch_down) {
                    /* New touch starting */
                    g_touch_down = 1;
                    g_touch_start_x = g_touch_x;
                    g_touch_start_y = g_touch_y;
                }
                break;
        }
    } else if (ev->type == EV_KEY && ev->code == BTN_TOUCH) {
        if (ev->value == 1) {
            /* Touch down */
            g_touch_down = 1;
            g_touch_start_x = g_touch_x;
            g_touch_start_y = g_touch_y;
        } else if (ev->value == 0) {
            /* Touch up — decide if tap or swipe */
            g_touch_down = 0;
        }
    } else if (ev->type == EV_SYN && ev->code == 0) {
        /* SYN_REPORT — end of event packet */
        if (!g_touch_down && g_touch_x >= 0 && g_touch_y >= 0 &&
            g_touch_start_x >= 0 && g_touch_start_y >= 0) {

            int dx = g_touch_x - g_touch_start_x;
            int dy = g_touch_y - g_touch_start_y;
            int dist = dx * dx + dy * dy;

            if (dist > SWIPE_THRESHOLD_PX * SWIPE_THRESHOLD_PX) {
                touch_send_swipe(sock_fd,
                    (uint16_t)g_touch_start_x, (uint16_t)g_touch_start_y,
                    (uint16_t)g_touch_x, (uint16_t)g_touch_y);
            } else {
                touch_send_tap(sock_fd, (uint16_t)g_touch_x, (uint16_t)g_touch_y);
            }

            /* Reset */
            g_touch_start_x = -1;
            g_touch_start_y = -1;
        }
    }
}

/* ── Network: Connect to host ─────────────────────────────── */

static int net_connect(const char *host_ip, int port) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        LOG("socket() failed: %s", strerror(errno));
        return -1;
    }

    /* Disable Nagle's algorithm for low-latency */
    int flag = 1;
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &flag, sizeof(flag));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons(port);

    if (inet_pton(AF_INET, host_ip, &addr.sin_addr) <= 0) {
        LOG("Invalid host IP: %s", host_ip);
        close(fd);
        return -1;
    }

    LOG("Connecting to %s:%d ...", host_ip, port);

    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        LOG("connect() failed: %s", strerror(errno));
        close(fd);
        return -1;
    }

    LOG("Connected to host.");
    return fd;
}

/* ── Main Command Processing Loop ─────────────────────────── */

static int process_command(int sock_fd) {
    uint8_t cmd;

    if (recv_exact(sock_fd, &cmd, 1) < 0)
        return -1;

    switch (cmd) {

    case CMD_PATCH: {
        /* Read patch header: x(2) + y(2) + w(2) + h(2) = 8 bytes */
        uint8_t hdr[8];
        if (recv_exact(sock_fd, hdr, 8) < 0) return -1;

        uint16_t x = hdr[0] | (hdr[1] << 8);
        uint16_t y = hdr[2] | (hdr[3] << 8);
        uint16_t w = hdr[4] | (hdr[5] << 8);
        uint16_t h = hdr[6] | (hdr[7] << 8);

        uint32_t pixel_count = (uint32_t)w * h;

        if (pixel_count == 0 || pixel_count > FB_SIZE) {
            LOG("Invalid patch size: %ux%u (%u pixels)", w, h, pixel_count);
            return -1;
        }

        /* Allocate and receive pixel data */
        uint8_t *pixels = (uint8_t *)malloc(pixel_count);
        if (!pixels) {
            LOG("malloc failed for %u bytes", pixel_count);
            return -1;
        }

        if (recv_exact(sock_fd, pixels, pixel_count) < 0) {
            free(pixels);
            return -1;
        }

        /* Blit to framebuffer */
        fb_write_patch(x, y, w, h, pixels);
        free(pixels);
        break;
    }

    case CMD_FULL_REFRESH:
        LOG("Full refresh requested");
        fb_refresh_region(0, 0, FB_WIDTH, FB_HEIGHT, 1);
        break;

    case CMD_FULL_FRAME: {
        /* Receive entire 800x600 frame */
        uint8_t *frame = (uint8_t *)malloc(FB_SIZE);
        if (!frame) {
            LOG("malloc failed for full frame");
            return -1;
        }

        if (recv_exact(sock_fd, frame, FB_SIZE) < 0) {
            free(frame);
            return -1;
        }

        fb_write_full_frame(frame);
        free(frame);
        LOG("Full frame received and displayed");
        break;
    }

    case CMD_PING: {
        /* Respond with PONG */
        uint8_t pong = EVT_PONG;
        send_exact(sock_fd, &pong, 1);
        break;
    }

    case CMD_REBOOT: {
        LOG("Reboot command received from host! Rebooting Kindle...");
        system("reboot");
        return -1; // Force exit
    }

    default:
        LOG("Unknown command: 0x%02X", cmd);
        return -1;
    }

    return 0;
}

/* ── Battery: Read battery level ──────────────────────────── */

static int battery_get_level(void) {
    /* The most robust way to get battery on all Kindle models is via lipc */
    FILE *fp = popen("lipc-get-prop com.lab126.powerd battLevel", "r");
    if (fp) {
        int level = -1;
        if (fscanf(fp, "%d", &level) == 1) {
            pclose(fp);
            return level;
        }
        pclose(fp);
    }

    /* Fallback 1: basic linux */
    fp = fopen("/sys/class/power_supply/battery/capacity", "r");
    if (!fp) {
        /* Fallback 2: old kindles */
        fp = fopen("/sys/devices/system/yoshi_battery/yoshi_battery0/battery_capacity", "r");
    }

    if (!fp) return -1;

    int level = -1;
    if (fscanf(fp, "%d", &level) != 1) level = -1;
    fclose(fp);
    return level;
}

/* ── Battery: Send battery level to host ──────────────────── */

static void battery_send_level(int sock_fd) {
    int level = battery_get_level();
    if (level < 0) return;

    uint8_t buf[2];
    buf[0] = EVT_BATTERY;
    buf[1] = (uint8_t)(level > 100 ? 100 : level);

    send_exact(sock_fd, buf, sizeof(buf));
}

/* ── Main ─────────────────────────────────────────────────── */

static void print_usage(const char *prog) {
    fprintf(stderr,
        "Usage: %s <host_ip> [port]\n"
        "\n"
        "  host_ip   IP address of the KindleFB-Stream server\n"
        "  port      TCP port (default: %d)\n"
        "\n"
        "Example:\n"
        "  %s 192.168.1.100\n"
        "  %s 192.168.1.100 5555\n"
        "\n",
        prog, STREAM_PORT, prog, prog);
}

int main(int argc, char *argv[]) {
    if (argc < 2) {
        print_usage(argv[0]);
        return 1;
    }

    const char *host_ip = argv[1];
    int port = STREAM_PORT;
    if (argc >= 3) {
        port = atoi(argv[2]);
        if (port <= 0 || port > 65535) {
            fprintf(stderr, "Invalid port: %s\n", argv[2]);
            return 1;
        }
    }

    /* Set up signal handling */
    signal(SIGINT, signal_handler);
    signal(SIGTERM, signal_handler);
    signal(SIGPIPE, SIG_IGN);  /* Don't die on broken pipe */

    /* Open log file */
    g_logfile = fopen("/mnt/us/extensions/KindleFB-Stream/logs/client.log", "a");
    if (!g_logfile) {
        /* Fall back to stderr */
        g_logfile = NULL;
    }

    LOG("KindleFB-Stream client starting...");
    LOG("Host: %s:%d", host_ip, port);

    /* Open framebuffer */
    if (fb_open() < 0) {
        LOG("FATAL: Cannot open framebuffer");
        return 1;
    }

    /* Find and open touch device */
    g_touch_fd = touch_find_device();
    if (g_touch_fd < 0) {
        LOG("WARNING: No touch device found, touch input disabled");
    }

    /* ── Reconnect Loop ───────────────────────────────────────── */
    while (g_running) {
        printf("Connecting to %s:%d...\n", argv[1], port);
        
        g_sock_fd = net_connect(host_ip, port);
        if (g_sock_fd < 0) {
            LOG("Cannot connect, retrying in 3s...");
            sleep(3);
            continue;
        }
        printf("Connected!\n");

    /* Send initial battery level */
    battery_send_level(g_sock_fd);

    /* ── Main event loop using select() ───────────────────── */
    LOG("Entering main loop...");

    long long last_battery_ms = now_ms();
    #define BATTERY_INTERVAL_MS  60000   /* Send battery every 60s */

    while (g_running) {
        fd_set readfds;
        FD_ZERO(&readfds);
        FD_SET(g_sock_fd, &readfds);

        int maxfd = g_sock_fd;
        if (g_touch_fd >= 0) {
            FD_SET(g_touch_fd, &readfds);
            if (g_touch_fd > maxfd) maxfd = g_touch_fd;
        }

        /* Timeout: 1 second (for periodic battery reporting) */
        struct timeval tv = { .tv_sec = 1, .tv_usec = 0 };

        int ret = select(maxfd + 1, &readfds, NULL, NULL, &tv);
        if (ret < 0) {
            if (errno == EINTR) continue;
            LOG("select() error: %s", strerror(errno));
            break;
        }

        /* Process incoming commands from host */
        if (FD_ISSET(g_sock_fd, &readfds)) {
            if (process_command(g_sock_fd) < 0) {
                LOG("Command processing failed, disconnecting");
                break;
            }
        }

        /* Process touch events */
        if (g_touch_fd >= 0 && FD_ISSET(g_touch_fd, &readfds)) {
            struct input_event ev;
            while (read(g_touch_fd, &ev, sizeof(ev)) == sizeof(ev)) {
                touch_process_event(&ev, g_sock_fd);
            }
        }

        /* Periodic battery report */
        if (now_ms() - last_battery_ms > BATTERY_INTERVAL_MS) {
            battery_send_level(g_sock_fd);
            last_battery_ms = now_ms();
        }
    }

        /* ── Cleanup ──────────────────────────────────────────── */
        LOG("Connection closed. Shutting down socket...");

        if (g_sock_fd >= 0) {
            close(g_sock_fd);
            g_sock_fd = -1;
        }
        
        if (g_running) {
            LOG("Waiting 3s before reconnecting...");
            sleep(3);
        }
    }

    if (g_touch_fd >= 0) close(g_touch_fd);

    /* Clear screen before exit */
    fb_clear(0xFF);

    if (g_fb_mem) munmap(g_fb_mem, FB_SIZE);
    if (g_fb_fd >= 0) close(g_fb_fd);

    LOG("Goodbye.");
    if (g_logfile) fclose(g_logfile);

    return 0;
}
