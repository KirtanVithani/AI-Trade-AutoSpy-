cmake_minimum_required(VERSION 3.20)
project(ata_engine VERSION 1.0.0 LANGUAGES CXX)

option(ATA_BUILD_PYTHON "Build the pybind11 module" ON)
option(ATA_BUILD_BENCH "Build benchmarks" OFF)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Threads REQUIRED)

add_library(ata_core STATIC src/position.cpp src/portfolio.cpp src/indicators.cpp src/simd.cpp)
target_include_directories(ata_core PUBLIC include)
target_link_libraries(ata_core PUBLIC Threads::Threads)
if(MSVC)
  target_compile_options(ata_core PRIVATE /W4 /fp:precise)
else()
  # No -ffast-math and no FP contraction: results must be bit-identical across
  # optimisation levels and between x86 and ARM (where FMA contraction is on by default).
  target_compile_options(ata_core PRIVATE -Wall -Wextra -Wpedantic -Wshadow -ffp-contract=off)
endif()

if(ATA_BUILD_PYTHON)
  set(PYBIND11_FINDPYTHON ON)
  find_package(pybind11 CONFIG REQUIRED)
  pybind11_add_module(_core bindings/module.cpp)
  target_link_libraries(_core PRIVATE ata_core)
  target_compile_definitions(_core PRIVATE ATA_VERSION="${PROJECT_VERSION}")
  install(TARGETS _core DESTINATION ata_engine)
endif()

if(ATA_BUILD_BENCH)
  add_executable(ata_bench bench/bench.cpp)
  target_link_libraries(ata_bench PRIVATE ata_core)
endif()
