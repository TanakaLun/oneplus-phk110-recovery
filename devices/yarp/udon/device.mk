$(call inherit-product, $(SRC_TARGET_DIR)/product/base.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota/compression_with_xor.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/emulated_storage.mk)
$(call inherit-product, vendor/twrp/config/common.mk)

PRODUCT_SHIPPING_API_LEVEL := 33
BOARD_SHIPPING_API_LEVEL := 31
PRODUCT_TARGET_VNDK_VERSION := 32
PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_CHECK_PREBUILT_MAX_PAGE_SIZE := false
PRODUCT_SOONG_NAMESPACES += $(DEVICE_PATH)
TARGET_RECOVERY_DEVICE_DIRS += $(DEVICE_PATH)

PRODUCT_PACKAGES += \
    android.hardware.boot@1.2-service \
    android.hardware.health@2.1-service

PRODUCT_PROPERTY_OVERRIDES += \
    ro.boot.dynamic_partitions=true \
    ro.adb.secure=0 \
    persist.sys.usb.config=adb

