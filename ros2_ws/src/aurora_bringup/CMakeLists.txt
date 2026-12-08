cmake_minimum_required(VERSION 3.8)
project(aurora_bringup)
find_package(ament_cmake REQUIRED)
install(DIRECTORY config launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(test_config test/test_config.py TIMEOUT 60)
endif()

ament_package()
