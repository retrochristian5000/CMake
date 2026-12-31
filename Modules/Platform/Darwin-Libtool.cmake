# Distributed under the OSI-approved BSD 3-Clause License.  See accompanying
# file LICENSE.rst or https://cmake.org/licensing for details.

# An explicitly selected Darwin archive creator is different from GNU
# Libtool, even when both executables are called "libtool".  Normal CMake
# builds continue using the compiler's ar/ranlib rules.
if(NOT CMAKE_LIBTOOL)
  return()
endif()

function(_cmake_darwin_libtool_validator result executable)
  execute_process(
    COMMAND "${executable}" -V
    RESULT_VARIABLE status
    OUTPUT_VARIABLE version ERROR_VARIABLE version
    TIMEOUT 10)
  # Apple cctools may print its version on stderr and exit nonzero.
  # LLVM's generic -V banner alone is not proof of the libtool dialect.
  if(version MATCHES "GNU [Ll]ibtool" OR
     NOT ((status MATCHES "^[0-9]+$" AND
           version MATCHES "Apple[^\n]*cctools-[0-9]") OR
          (status STREQUAL "0" AND version MATCHES "LLVM version [0-9]")))
    set(${result} FALSE PARENT_SCOPE)
    return()
  endif()
  execute_process(
    COMMAND "${executable}" -help
    RESULT_VARIABLE status
    OUTPUT_VARIABLE help ERROR_VARIABLE help
    TIMEOUT 10)
  if(NOT status MATCHES "^[0-9]+$" OR
     NOT help MATCHES "-static" OR NOT help MATCHES "-o[ \t]")
    set(${result} FALSE PARENT_SCOPE)
  endif()
endfunction()

if(IS_ABSOLUTE "${CMAKE_LIBTOOL}")
  set(_cmake_libtool "${CMAKE_LIBTOOL}")
  set(_cmake_libtool_valid TRUE)
  _cmake_darwin_libtool_validator(_cmake_libtool_valid "${_cmake_libtool}")
  if(NOT _cmake_libtool_valid)
    unset(_cmake_libtool)
  endif()
else()
  # A tool name is searched on the host, not under a cross target sysroot.
  # VALIDATOR continues past incompatible GNU tools earlier in PATH.
  unset(_cmake_libtool)
  find_program(_cmake_libtool NAMES "${CMAKE_LIBTOOL}"
    HINTS ${_CMAKE_TOOLCHAIN_LOCATION}
    NO_CACHE NO_CMAKE_FIND_ROOT_PATH
    VALIDATOR _cmake_darwin_libtool_validator)
endif()
if(NOT _cmake_libtool)
  message(FATAL_ERROR
    "CMAKE_LIBTOOL='${CMAKE_LIBTOOL}' is not a Darwin-compatible static archive tool. "
    "Use Apple cctools libtool or llvm-libtool-darwin, not GNU Libtool or llvm-ar.")
endif()

set(CMAKE_LIBTOOL "${_cmake_libtool}")
list(APPEND CMAKE_TRY_COMPILE_PLATFORM_VARIABLES CMAKE_LIBTOOL)
list(REMOVE_DUPLICATES CMAKE_TRY_COMPILE_PLATFORM_VARIABLES)

if(CMAKE_GENERATOR STREQUAL "Xcode")
  if(DEFINED CMAKE_XCODE_ATTRIBUTE_LIBTOOL AND
     NOT CMAKE_XCODE_ATTRIBUTE_LIBTOOL STREQUAL CMAKE_LIBTOOL)
    message(FATAL_ERROR "CMAKE_LIBTOOL conflicts with CMAKE_XCODE_ATTRIBUTE_LIBTOOL")
  endif()
  set(CMAKE_XCODE_ATTRIBUTE_LIBTOOL "${CMAKE_LIBTOOL}")
else()
  foreach(_cmake_libtool_lang IN ITEMS C CXX OBJC OBJCXX Fortran)
    if(NOT DEFINED CMAKE_${_cmake_libtool_lang}_CREATE_STATIC_LIBRARY)
      set(CMAKE_${_cmake_libtool_lang}_CREATE_STATIC_LIBRARY
        "\"${CMAKE_LIBTOOL}\" -static -o <TARGET> <LINK_FLAGS> <OBJECTS>")
    endif()
  endforeach()
endif()
unset(_cmake_libtool)
unset(_cmake_libtool_valid)
unset(_cmake_libtool_lang)
