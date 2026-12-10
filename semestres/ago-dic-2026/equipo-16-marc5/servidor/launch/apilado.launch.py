### ============================================
### Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
### Archivo:   apilado.launch.py
### Objetivo:  Lanzar el gemelo digital URDF, RViz2 y los nodos de control de apilado en ROS 2
### Equipo:    Hernández Hernández José Manuel, Sepúlveda Becerra Frida Paulina, Silva Sánchez Enrique
### Materia:   Sistemas Programables — ISC TecNM León
### Semestre:  ago-dic-2026
### ============================================
"""Archivo de lanzamiento (Launch) principal para el ciclo de apilado del robot M.A.R.C-5."""
from pathlib import Path

import yaml

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, SetParameter
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    """Configura y levanta los nodos de MoveIt 2, RViz2 y el controlador de apilado."""
    # Obtención de rutas de los paquetes instalados en el workspace de ROS 2
    paquete = Path(get_package_share_directory('marc5_apilado_mtc'))
    moveit = Path(get_package_share_directory('marc5_moveit_config'))
    config = moveit / 'config'
    modelo = Path(get_package_share_directory('marc5_description'))
    # Lectura del modelo físico (URDF) y restricciones semánticas (SRDF)
    descripcion = {
        'robot_description': ParameterValue(
            (modelo / 'urdf/marc5.urdf').read_text(), value_type=str),
        'robot_description_semantic': ParameterValue(
            (config / 'marc5.srdf').read_text(), value_type=str),
    }
    return LaunchDescription([
        # Argumentos configurables desde consola (simulación vs hardware real ESP32)
        DeclareLaunchArgument('mode', default_value='sim', choices=['sim', 'esp32']),
        DeclareLaunchArgument('port', default_value='/dev/ttyACM0'),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument('ajustes', default_value=str(paquete / 'config/apilado.yaml')),
        # Habilita el modo de ciclo continuo precargado en la memoria del ESP32
        GroupAction([
            SetParameter(name='ciclo_lineal', value=True),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(moveit / 'launch/bringup.launch.py')),
                launch_arguments={
                    'mode': LaunchConfiguration('mode'),
                    'port': LaunchConfiguration('port'),
                    'calibration_mode': 'false',
                    'rviz': 'false',
                }.items(),
            ),
        ]),
        # Visualizador 3D RViz2 para monitoreo del gemelo digital y colisiones
        Node(
            package='rviz2',
            executable='rviz2',
            output='screen',
            arguments=['-d', str(paquete / 'config/apilado.rviz')],
            parameters=[
                descripcion,
                {'robot_description_kinematics': yaml.safe_load(
                    (config / 'kinematics.yaml').read_text())},
                {'robot_description_planning': yaml.safe_load(
                    (config / 'joint_limits.yaml').read_text())},
            ],
            condition=IfCondition(LaunchConfiguration('rviz')),
        ),
        # Nodo principal que planifica y coordina las etapas de toma y apilado (MTC)
        Node(
            package='marc5_apilado_mtc',
            executable='apilado',
            output='screen',
            parameters=[LaunchConfiguration('ajustes'), descripcion,
                        {'mode': ParameterValue(LaunchConfiguration('mode'), value_type=str)}],
        ),
    ])
