cmake_minimum_required(VERSION 4.0)

set(CMAKE_SYSTEM_NAME Darwin)
set(CMAKE_HOST_SYSTEM_NAME Darwin)
set(CMAKE_CROSSCOMPILING FALSE)
set(CMAKE_GENERATOR Ninja)
set(_fixture "${CMAKE_CURRENT_BINARY_DIR}/sdk-warning-fixture")
file(MAKE_DIRECTORY "${_fixture}/bin" "${_fixture}/MacOSX.sdk")
file(WRITE "${_fixture}/bin/xcrun" [=[#!/bin/sh
case "$*" in
  *missing-sdk*) printf '%s\n' "$TEST_VALID_SDK"; echo 'fixture lookup failed' >&2; exit 7 ;;
  *) printf '%s\n' "$TEST_VALID_SDK"; exit "${TEST_DEFAULT_EXIT:-0}" ;;
esac
]=])
file(CHMOD "${_fixture}/bin/xcrun" PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE)
set(ENV{PATH} "${_fixture}/bin:$ENV{PATH}")
set(ENV{TEST_VALID_SDK} "${_fixture}/MacOSX.sdk")
set(ENV{SDKROOT} "${_fixture}/uninstalled.sdk")
set(_module "${CMAKE_CURRENT_LIST_DIR}/../../../Modules/Platform/Darwin-Initialize.cmake")

include("${_module}")
if(NOT _CMAKE_OSX_SYSROOT_PATH STREQUAL "$ENV{TEST_VALID_SDK}")
  message(FATAL_ERROR "Valid default SDK was not selected")
endif()

unset(ENV{SDKROOT})
set(CMAKE_OSX_SYSROOT missing-sdk)
include("${_module}")
if(_CMAKE_OSX_SYSROOT_PATH OR NOT CMAKE_OSX_SYSROOT STREQUAL "missing-sdk")
  message(FATAL_ERROR "Failed named lookup was accepted or selection was replaced")
endif()

unset(CMAKE_OSX_SYSROOT)
unset(CMAKE_OSX_SYSROOT CACHE)
set(ENV{TEST_DEFAULT_EXIT} 9)
include("${_module}")
if(_CMAKE_OSX_SYSROOT_PATH)
  message(FATAL_ERROR "Failed default lookup was accepted")
endif()
