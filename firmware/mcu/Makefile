TARGET := mcu

# The region the CIC starts in: the saved one, unless the bench says
# (make send REGION=ntsc or pal). The top Makefile keeps it off flash.
ifeq ($(REGION),pal)
CFLAGS += -DSTART_REGION_PAL
else ifeq ($(REGION),ntsc)
CFLAGS += -DSTART_REGION_NTSC
else ifneq ($(REGION),)
$(error REGION is ntsc or pal, or left out for the saved one)
endif

include ../runtime/runtime.mk

# The region isn't in any source, so make wouldn't notice it change: a
# file holding it, rewritten only when it does, is what cic.c depends on.
REGION_STAMP := $(BUILD)/region
$(shell mkdir -p $(BUILD); echo "$(REGION)" | cmp -s - $(REGION_STAMP) || echo "$(REGION)" > $(REGION_STAMP))
$(BUILD)/cic.c.o: $(REGION_STAMP)
