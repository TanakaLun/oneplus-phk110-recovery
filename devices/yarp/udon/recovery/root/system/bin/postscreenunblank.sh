#!/system/bin/sh
# PHK110 / synaptics_tcm2 HBP: recovery DRM leaves the controller in early
# suspend while pwr_state is still PWR_ON. A bare resume then exits without
# waking it. Complete suspend before invoking the driver's normal resume.
# Source: OnePlusOSS sm8475_b_16.0.0_ace_2, synaptics_hbp/syna_tcm2.c.
touch_power=/sys/bus/spi/devices/spi0.0/synaptics_tcm_hbp.0/sysfs/power_state
if [ -w "$touch_power" ]; then
    echo suspend > "$touch_power" || exit 1
    echo resume > "$touch_power" || exit 1
fi
