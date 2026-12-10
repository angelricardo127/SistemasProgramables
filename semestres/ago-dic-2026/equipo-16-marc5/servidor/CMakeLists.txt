cmake_minimum_required(VERSION 3.16)
project(marc5_apilado_mtc)

find_package(ament_cmake REQUIRED)
find_package(ament_index_cpp REQUIRED)
find_package(control_msgs REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(moveit_core REQUIRED)
find_package(moveit_msgs REQUIRED)
find_package(moveit_task_constructor_core REQUIRED)
find_package(moveit_task_constructor_msgs REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclcpp_action REQUIRED)
find_package(shape_msgs REQUIRED)
find_package(std_srvs REQUIRED)
find_package(trajectory_msgs REQUIRED)

add_executable(apilado src/apilado.cpp)
target_compile_features(apilado PRIVATE cxx_std_17)
target_include_directories(apilado PRIVATE include)
ament_target_dependencies(apilado
  ament_index_cpp control_msgs geometry_msgs moveit_core moveit_msgs
  moveit_task_constructor_core moveit_task_constructor_msgs rclcpp rclcpp_action shape_msgs std_srvs trajectory_msgs
)

install(TARGETS apilado DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY launch config meshes DESTINATION share/${PROJECT_NAME})
install(FILES plano_apilado.svg DESTINATION share/${PROJECT_NAME})
ament_package()
