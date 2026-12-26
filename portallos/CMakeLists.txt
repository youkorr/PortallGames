# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
cmake_minimum_required(VERSION 3.16)

# Espressif's Wi-Fi link to the ESP32-C6, with the receive engine of youkorr/esp-hosted-mcu.
find_package(Python3 COMPONENTS Interpreter REQUIRED)
execute_process(COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_LIST_DIR}/outils/esp_hosted.py" ${PORTALLOS_REGLAGES}
                COMMAND_ERROR_IS_FATAL ANY)
# Every version is pinned: no look at the registry for newer ones.
set(ENV{IDF_COMPONENT_CHECK_NEW_VERSION} 0)

set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_LIST_DIR}/version.txt")
file(STRINGS version.txt numero LIMIT_COUNT 1)
set(PROJECT_VER "PortallOS-${numero}")
# -DPORTALLOS_REGLAGES=portall: the same program with sdkconfig.portall on top, and a name that says so.
if(PORTALLOS_REGLAGES)
  set(SDKCONFIG_DEFAULTS "sdkconfig.defaults;sdkconfig.${PORTALLOS_REGLAGES}")
  string(APPEND PROJECT_VER "-${PORTALLOS_REGLAGES}")
endif()

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# Gil's launcher installs a file of the memory card only when it bears its own project's name: that is how
# PortallOS takes the other of the two places, and how one goes back.
project(launcher_waveshare_p4_7b)
