# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
set(client "${CMAKE_CURRENT_LIST_DIR}/../../client")
set(ici "${CMAKE_CURRENT_LIST_DIR}")

# No REQUIRES: main may use every component of the build.
idf_component_register(
  SRCS app_main.cpp banc.cpp bluetooth.cpp carte.c debit.cpp ecran.cpp essai.cpp etat.cpp image.cpp jpeg.cpp manettes.cpp
       pad.cpp reglages.cpp reseau.cpp retro.cpp son.cpp ui/pages.cpp ui/polices.cpp ui/toile.cpp "${client}/main.cpp"
  INCLUDE_DIRS .
  EMBED_FILES ui/heros.jpg)

# PortallRetro is the source of the Store's app, untouched: the compiler alone is told what it is part of.
file(STRINGS "${client}/retro/version.txt" retro LIMIT_COUNT 1)
target_compile_definitions(${COMPONENT_LIB} PRIVATE PAPP_APP_VERSION="${retro}")
set_source_files_properties("${client}/main.cpp" PROPERTIES
  COMPILE_DEFINITIONS "main=retro_main;PG_RETRO;PG_ONE;PG_AUTO;PG_PAD"
  COMPILE_OPTIONS "-Wno-error")
# Pictures are drawn and converted by the processor.
set_source_files_properties(image.cpp ui/toile.cpp PROPERTIES COMPILE_OPTIONS "-O3")

idf_build_get_property(python PYTHON)
set(fait "${CMAKE_CURRENT_BINARY_DIR}/fait")
file(MAKE_DIRECTORY "${fait}")
execute_process(COMMAND ${python} "${ici}/../outils/firmware_rtl.py" "${ici}/../components/usb_bluetooth/firmware"
                        "${fait}/firmware_rtl.h" COMMAND_ERROR_IS_FATAL ANY)
target_include_directories(${COMPONENT_LIB} PRIVATE "${fait}")
