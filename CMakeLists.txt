cmake_minimum_required(VERSION 3.18)
project(drtv VERSION 0.4.1 LANGUAGES CXX)
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)
find_package(Threads REQUIRED)
find_package(ZLIB REQUIRED)
find_package(vvenc 1 CONFIG REQUIRED)

add_library(drtv src/transport.cpp src/encoder.cpp src/live.cpp)
add_library(drtv::drtv ALIAS drtv)
option(DRTV_HEVC "Enable native 8-bit x265 encoding via libavcodec" ON)
if(DRTV_HEVC)
    find_package(PkgConfig REQUIRED)
    pkg_check_modules(DRTV_HEVC_AV REQUIRED IMPORTED_TARGET libavcodec>=59 libavutil)
    target_sources(drtv PRIVATE src/hevc.cpp)
    target_link_libraries(drtv PRIVATE PkgConfig::DRTV_HEVC_AV)
    target_compile_definitions(drtv PRIVATE DRTV_HEVC)
endif()
configure_file(cmake/drtvConfig.cmake drtvConfig.cmake @ONLY)
target_compile_features(drtv PUBLIC cxx_std_17)
target_include_directories(drtv PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
    $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)
target_link_libraries(drtv PRIVATE vvenc::vvenc ZLIB::ZLIB Threads::Threads)
set_target_properties(drtv PROPERTIES VERSION ${PROJECT_VERSION} SOVERSION 3)

add_executable(drtv-encode src/main.cpp)
target_link_libraries(drtv-encode PRIVATE drtv Threads::Threads)

install(TARGETS drtv drtv-encode EXPORT drtvTargets)
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
set(config_dir ${CMAKE_INSTALL_LIBDIR}/cmake/drtv)
install(EXPORT drtvTargets NAMESPACE drtv:: DESTINATION ${config_dir})
write_basic_package_version_file(drtvConfigVersion.cmake COMPATIBILITY SameMinorVersion)
install(FILES ${CMAKE_CURRENT_BINARY_DIR}/drtvConfig.cmake ${CMAKE_CURRENT_BINARY_DIR}/drtvConfigVersion.cmake
        DESTINATION ${config_dir})
include(CTest)
if(BUILD_TESTING)
    add_executable(test-drtv tests/test.cpp)
    target_link_libraries(test-drtv PRIVATE drtv)
    add_test(NAME drtv COMMAND test-drtv)
endif()

if(BUILD_TESTING AND UNIX)
    find_package(Python3 QUIET COMPONENTS Interpreter NumPy)
    find_program(FFPROBE_EXECUTABLE ffprobe)
    if(Python3_Interpreter_FOUND AND Python3_VERSION VERSION_GREATER_EQUAL 3.9)
        add_test(NAME diveemo_transport COMMAND Python3::Interpreter -B
                 "${CMAKE_CURRENT_SOURCE_DIR}/tests/diveemo.py")
        add_test(NAME drtv_recovery COMMAND Python3::Interpreter -B
                 "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_recovery.py")
    endif()
    if(Python3_Interpreter_FOUND AND FFPROBE_EXECUTABLE)
        add_test(NAME drtv_xhe_timing COMMAND Python3::Interpreter -B
                 "${CMAKE_CURRENT_SOURCE_DIR}/tools/check_xhe.py")
    endif()
    if(Python3_NumPy_FOUND)
        add_test(NAME drtv_interop COMMAND Python3::Interpreter -B
                 "${CMAKE_CURRENT_SOURCE_DIR}/tests/interop.py" $<TARGET_FILE:drtv-encode>)
        add_test(NAME drtv_live COMMAND Python3::Interpreter -B
                 "${CMAKE_CURRENT_SOURCE_DIR}/tests/interop.py" $<TARGET_FILE:drtv-encode> --live)
        set_tests_properties(drtv_live PROPERTIES TIMEOUT 25 LABELS live)
    endif()
endif()
