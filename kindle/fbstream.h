/*
 * fbstream.h — KindleFB-Stream Protocol Definitions
 *
 * Binary protocol for streaming pixel patches from a host to
 * a Kindle 8th Gen (800x600, 8bpp grayscale) framebuffer.
 *
 * All multi-byte integers are LITTLE-ENDIAN.
 */

#ifndef FBSTREAM_H
#define FBSTREAM_H

#include <stdint.h>

/* ── Screen Constants ─────────────────────────────────────── */
#define FB_WIDTH        600     /* Physical Kindle width in portrait */
#define FB_HEIGHT       800     /* Physical Kindle height in portrait */
#define SERVER_WIDTH    800     /* Server logical width */
#define SERVER_HEIGHT   600     /* Server logical height */
#define FB_BPP          1       /* 8-bit grayscale = 1 byte/pixel */
#define FB_SIZE         (FB_WIDTH * FB_HEIGHT * FB_BPP)  /* 480,000 bytes */

/* ── Network Constants ────────────────────────────────────── */
#define STREAM_PORT     5555
#define RECV_BUF_SIZE   (FB_SIZE + 16)   /* Worst case: full frame + header */

/* ── Host → Kindle Commands ───────────────────────────────── */
#define CMD_PATCH           0x01    /* Partial pixel update */
#define CMD_FULL_REFRESH    0x02    /* Trigger full e-ink flash (no payload) */
#define CMD_FULL_FRAME      0x03    /* Full 800x600 frame replacement */
#define CMD_REBOOT          0x04    /* Reboot the Kindle */
#define CMD_PING            0xFF    /* Keepalive ping */

/*
 * CMD_PATCH payload layout:
 *   [cmd:1][x:2][y:2][w:2][h:2][pixels:w*h]
 *   Total header = 1 + 2 + 2 + 2 + 2 = 9 bytes
 *
 * CMD_FULL_FRAME payload:
 *   [cmd:1][pixels:480000]
 *   Total = 480,001 bytes
 */
#define PATCH_HEADER_SIZE   9

/* ── Kindle → Host Events ─────────────────────────────────── */
#define EVT_TAP             0x01    /* Single tap: u16 x, u16 y */
#define EVT_SWIPE           0x02    /* Swipe: u16 x1, y1, x2, y2 */
#define EVT_BATTERY         0xFE    /* Battery level: u8 percent */
#define EVT_PONG            0xFF    /* Keepalive response */

/* ── E-Ink Refresh Waveform Modes ─────────────────────────── */
/* These map to the Freescale EPDC waveform constants.
 * The exact values may vary slightly across firmware versions;
 * these are the standard ones for i.MX6SL Kindles. */
#define WF_INIT     0   /* INIT — Full black→white flash, clears ghosting */
#define WF_DU       1   /* Direct Update — Fast monochrome (no grays) */
#define WF_GC16     2   /* Grayscale Clear 16 — High quality, 16 gray levels */
#define WF_GL16     3   /* Grayscale Local 16 — High quality partial update */
#define WF_A2       6   /* Animation mode — Fastest, 2-level only */

/* ── E-Ink Update Modes ───────────────────────────────────── */
#define UPDATE_MODE_PARTIAL     0
#define UPDATE_MODE_FULL        1

/* ── mxcfb structures for Kindle EPDC ioctl ───────────────── */
/* These are the kernel structures needed to trigger screen updates.
 * Defined here so we don't need the Kindle kernel headers to compile. */

struct mxcfb_rect {
    uint32_t top;
    uint32_t left;
    uint32_t width;
    uint32_t height;
};

/* MXCFB_SEND_UPDATE ioctl number:
 * Calculated as _IOW('F', 0x2E, struct mxcfb_update_data)
 * On Kindle 8th gen this is typically 0x4048462E */
#define MXCFB_SEND_UPDATE           0x4048462E
#define MXCFB_WAIT_FOR_UPDATE_COMPLETE 0x4004462F

struct mxcfb_update_data {
    struct mxcfb_rect update_region;
    uint32_t waveform_mode;
    uint32_t update_mode;
    uint32_t update_marker;
    uint32_t temp;          /* TEMP_USE_PAPYRUS = 0x1001 */
    uint32_t flags;
    /* NOTE: Some firmware versions have additional fields here
     * (alt_buffer_data, etc). For basic operation these 6 fields
     * are sufficient. If you get EINVAL, you may need to pad. */
    void *alt_buffer_data;  /* Usually NULL */
};

#define TEMP_USE_PAPYRUS    0x1001

struct mxcfb_update_marker_data {
    uint32_t update_marker;
    uint32_t collision_test;  /* 0 = no collision test */
};

/* ── Touch Event Constants (Linux input subsystem) ────────── */
#define EV_SYN      0x00
#define EV_KEY      0x01
#define EV_ABS      0x03

#define ABS_X               0x00
#define ABS_Y               0x01
#ifndef ABS_MT_SLOT
#define ABS_MT_SLOT         0x2F
#endif
#ifndef ABS_MT_POSITION_X
#define ABS_MT_POSITION_X   0x35
#endif
#ifndef ABS_MT_POSITION_Y
#define ABS_MT_POSITION_Y   0x36
#endif
#ifndef ABS_MT_TRACKING_ID
#define ABS_MT_TRACKING_ID  0x39
#endif

#ifndef BTN_TOUCH
#define BTN_TOUCH           0x14A
#endif

/* Linux input_event struct (for reference, we use the kernel's) */
/* struct input_event {
 *     struct timeval time;
 *     uint16_t type;
 *     uint16_t code;
 *     int32_t  value;
 * }; */

#endif /* FBSTREAM_H */
