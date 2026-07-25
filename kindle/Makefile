# KindleFB-Stream Kindle Client Makefile
#
# Cross-compile for Kindle 8th Gen (i.MX6SL, ARMv7, Cortex-A9)
#
# Usage:
#   make              — cross-compile for Kindle
#   make NATIVE=1     — compile natively (if building on the Kindle itself)
#   make clean        — remove build artifacts

TARGET = fbstream_client
SRC    = fbstream_client.c

# Cross-compilation toolchain
# Install: sudo apt install gcc-arm-linux-gnueabi
CROSS_CC = arm-linux-gnueabi-gcc

# Architecture flags for i.MX6SL
ARCH_FLAGS = -march=armv7-a -mtune=cortex-a9 -mfloat-abi=softfp

# Compiler flags
CFLAGS  = -O2 -Wall -Wextra -std=c99 $(ARCH_FLAGS)
LDFLAGS = -lpthread -static

ifdef NATIVE
  CC = gcc
  ARCH_FLAGS =
  CFLAGS = -O2 -Wall -Wextra -std=c99
else
  CC = $(CROSS_CC)
endif

.PHONY: all clean install

all: $(TARGET)

$(TARGET): $(SRC) fbstream.h
	$(CC) $(CFLAGS) -o $(TARGET) $(SRC) $(LDFLAGS)

clean:
	rm -f $(TARGET)

# Deploy to Kindle via USB mount (adjust path as needed)
KINDLE_MOUNT = /mnt/us
KINDLE_DIR   = $(KINDLE_MOUNT)/extensions/KindleFB-Stream

install: $(TARGET)
	@echo "Deploying to Kindle..."
	mkdir -p $(KINDLE_DIR)/bin
	mkdir -p $(KINDLE_DIR)/logs
	cp $(TARGET) $(KINDLE_DIR)/bin/
	chmod +x $(KINDLE_DIR)/bin/$(TARGET)
	@echo "Done. Binary at $(KINDLE_DIR)/bin/$(TARGET)"
