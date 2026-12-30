# Distributed under the OSI-approved BSD 3-Clause License.  See accompanying
# file LICENSE.rst or https://cmake.org/licensing for details.

# CMake's generated commands still require POSIX semantics. Prefer the
# admitted build shell on Darwin, or a newer installed Bash when standalone.
# Do not change platform shell defaults for Windows or unrelated Unix hosts.
function(_cmake_whp_probe_shell path out)
  if(NOT IS_ABSOLUTE "${path}" OR NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    set(${out} "" PARENT_SCOPE)
    return()
  endif()
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E env --unset=BASH_ENV --unset=ENV
      --unset=POSIXLY_CORRECT --unset=SHELLOPTS --unset=BASHOPTS --unset=ZDOTDIR
      "${path}" -c [=[
words="one two"; set -- $words
test "$#" = 2 && test "$1" = one && test "$2" = two || exit 1
if test -n "${BASH_VERSION-}"; then
  printf 'bash:%s.%s.%s' "${BASH_VERSINFO[0]}" "${BASH_VERSINFO[1]}" "${BASH_VERSINFO[2]}"
else
  printf posix
fi
]=]
    RESULT_VARIABLE result OUTPUT_VARIABLE version ERROR_QUIET
    TIMEOUT 10)
  if(NOT result EQUAL 0 OR NOT version MATCHES "^(posix|bash:[0-9]+\\.[0-9]+\\.[0-9]+)$")
    set(version "")
  endif()
  set(${out} "${version}" PARENT_SCOPE)
endfunction()

set(CMAKE_WHP_BUILD_SHELL_EFFECTIVE "")
set(CMAKE_WHP_BUILD_SHELL_IS_BASH FALSE)
if(CMAKE_HOST_UNIX AND NOT CMAKE_HOST_SYSTEM_NAME STREQUAL "OpenVMS")
  if(NOT DEFINED CMAKE_WHP_BUILD_SHELL AND CMAKE_HOST_SYSTEM_NAME STREQUAL "Darwin")
    if(NOT "$ENV{WHP_BUILD_BASH}" STREQUAL "")
      set(CMAKE_WHP_BUILD_SHELL "$ENV{WHP_BUILD_BASH}")
    elseif(NOT "$ENV{CONFIG_SHELL}" STREQUAL "")
      set(CMAKE_WHP_BUILD_SHELL "$ENV{CONFIG_SHELL}")
    else()
      _cmake_whp_probe_shell("/bin/bash" _whp_system_bash)
      string(REPLACE "bash:" "" _whp_best_version "${_whp_system_bash}")
      if(NOT _whp_best_version MATCHES "^[0-9]")
        set(_whp_best_version "0")
      endif()
      find_program(_whp_brew NAMES brew HINTS "$ENV{HOMEBREW_PREFIX}/bin"
        PATHS /opt/homebrew/bin /usr/local/bin NO_CACHE NO_CMAKE_FIND_ROOT_PATH)
      set(_whp_candidates "")
      if(_whp_brew)
        execute_process(COMMAND "${_whp_brew}" --prefix --installed bash
          RESULT_VARIABLE _whp_brew_result OUTPUT_VARIABLE _whp_brew_prefix
          OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET TIMEOUT 10)
        if(_whp_brew_result EQUAL 0 AND IS_ABSOLUTE "${_whp_brew_prefix}")
          list(APPEND _whp_candidates "${_whp_brew_prefix}/bin/bash")
        endif()
      endif()
      find_program(_whp_path_bash NAMES bash NO_CACHE NO_CMAKE_FIND_ROOT_PATH)
      if(_whp_path_bash)
        list(APPEND _whp_candidates "${_whp_path_bash}")
      endif()
      foreach(_whp_candidate IN LISTS _whp_candidates)
        _cmake_whp_probe_shell("${_whp_candidate}" _whp_candidate_version)
        if(_whp_candidate_version MATCHES "^bash:([0-9.]+)$" AND
           CMAKE_MATCH_1 VERSION_GREATER _whp_best_version)
          set(_whp_best_version "${CMAKE_MATCH_1}")
          set(CMAKE_WHP_BUILD_SHELL "${_whp_candidate}")
        endif()
      endforeach()
    endif()
  endif()
  if(CMAKE_WHP_BUILD_SHELL)
    if(NOT IS_ABSOLUTE "${CMAKE_WHP_BUILD_SHELL}")
      find_program(_whp_explicit_shell NAMES "${CMAKE_WHP_BUILD_SHELL}"
        NO_CACHE NO_CMAKE_FIND_ROOT_PATH)
      if(NOT _whp_explicit_shell)
        message(FATAL_ERROR "Cannot resolve CMAKE_WHP_BUILD_SHELL: ${CMAKE_WHP_BUILD_SHELL}")
      endif()
      set(CMAKE_WHP_BUILD_SHELL "${_whp_explicit_shell}")
    endif()
    _cmake_whp_probe_shell("${CMAKE_WHP_BUILD_SHELL}" _whp_selected_version)
    if(NOT _whp_selected_version)
      message(FATAL_ERROR "Selected CMAKE_WHP_BUILD_SHELL is not a usable POSIX shell: ${CMAKE_WHP_BUILD_SHELL}")
    endif()
    set(CMAKE_WHP_BUILD_SHELL_EFFECTIVE "${CMAKE_WHP_BUILD_SHELL}")
    if(_whp_selected_version MATCHES "^bash:")
      set(CMAKE_WHP_BUILD_SHELL_IS_BASH TRUE)
    endif()
    list(APPEND CMAKE_TRY_COMPILE_PLATFORM_VARIABLES CMAKE_WHP_BUILD_SHELL)
    list(REMOVE_DUPLICATES CMAKE_TRY_COMPILE_PLATFORM_VARIABLES)
  endif()
endif()
