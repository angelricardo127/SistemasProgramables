/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   programa.hpp]
 * Objetivo:  Definición de estructuras de puntos, parámetros geométricos y secuencias de apilado.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#pragma once

#include "marc5_apilado_mtc/recorrido.hpp"

#include <moveit_task_constructor_msgs/msg/solution.hpp>
#include <trajectory_msgs/msg/joint_trajectory.hpp>

#include <cstdint>
#include <utility>

namespace marc5_apilado
{
inline int64_t nanosegundos(const builtin_interfaces::msg::Duration& t)
{
  return static_cast<int64_t>(t.sec) * 1000000000LL + t.nanosec;
}

struct CambioEscena
{
  int64_t tiempo;
  moveit_msgs::msg::PlanningScene escena;
};

struct Programa
{
  trajectory_msgs::msg::JointTrajectory trayectoria;
  std::vector<CambioEscena> cambios;
};

inline Programa ensamblar(const moveit_task_constructor_msgs::msg::Solution& solucion,
  const std::vector<Etapa>& etapas, const Juntas& inicio)
{
  using PuntoArticular = trajectory_msgs::msg::JointTrajectoryPoint;
  std::vector<const Movimiento*> movimientos;
  for (const auto& etapa : etapas)
    if (const auto* movimiento = std::get_if<Movimiento>(&etapa))
      movimientos.push_back(movimiento);
  size_t siguiente = 0;
  Programa programa;
  auto& trayectoria = programa.trayectoria;
  trayectoria.joint_names.assign(articulaciones.begin(), articulaciones.end());
  PuntoArticular primero;
  const auto contadores_inicio = a_contadores(inicio);
  primero.positions.assign(contadores_inicio.begin(), contadores_inicio.end());
  primero.velocities.resize(inicio.size(), 0.);
  primero.accelerations.resize(inicio.size(), 0.);
  trayectoria.points.push_back(std::move(primero));
  int64_t tiempo = 0;
  for (const auto& tramo : solucion.sub_trajectory)
  {
    if (!tramo.trajectory.multi_dof_joint_trajectory.points.empty())
      throw std::runtime_error("El ciclo usa las seis articulaciones del MARC-5");
    const auto& datos = tramo.trajectory.joint_trajectory;
    if (!datos.points.empty())
    {
      if (siguiente == movimientos.size())
        throw std::runtime_error("MoveIt devolvió un movimiento inesperado");
      const auto& movimiento = *movimientos[siguiente++];
      if (datos.points.size() != movimiento.muestras.size() || datos.joint_names.empty() ||
          nanosegundos(datos.points.front().time_from_start) != 0)
        throw std::runtime_error(movimiento.nombre + ": faltan puntos en la solución de MoveIt");
      for (size_t j = 0; j < datos.joint_names.size(); ++j)
      {
        const auto& nombre = datos.joint_names[j];
        const auto i = std::find(articulaciones.begin(), articulaciones.end(), nombre);
        if (i == articulaciones.end())
          throw std::runtime_error("Articulación inesperada en el ciclo: " + nombre);
        const size_t eje = static_cast<size_t>(i - articulaciones.begin());
        for (size_t k : {size_t{0}, datos.points.size() - 1})
        {
          const auto& posiciones = datos.points[k].positions;
          if (posiciones.size() != datos.joint_names.size() ||
              std::abs(posiciones[j] - movimiento.muestras[k].q[eje]) > 1.e-9)
            throw std::runtime_error(movimiento.nombre + ": la solución de MoveIt cambió la postura nominal");
        }
      }
      // Los cambios de objeto usan el tiempo de la trayectoria que se precarga completa.
      const auto& mando = movimiento.muestras;
      const auto& anterior = trayectoria.points.back().positions;
      for (size_t j = 0; j < articulaciones.size(); ++j)
        if (std::abs(mando.front().q[j] - anterior[j]) > 1.e-9)
          throw std::runtime_error(movimiento.nombre + ": discontinuidad de mando en " + articulaciones[j]);
      for (size_t k = 1; k < mando.size(); ++k)
      {
        const auto& muestra = mando[k];
        const int64_t instante = tiempo + std::llround(muestra.tiempo * 1.e9);
        if (instante <= nanosegundos(trayectoria.points.back().time_from_start))
          throw std::runtime_error(movimiento.nombre + ": tiempo de trayectoria fuera de orden");
        auto& punto = trayectoria.points.emplace_back();
        punto.positions.assign(muestra.q.begin(), muestra.q.end());
        punto.velocities.assign(muestra.velocidad.begin(), muestra.velocidad.end());
        punto.accelerations.assign(muestra.aceleracion.begin(), muestra.aceleracion.end());
        punto.time_from_start.sec = static_cast<int32_t>(instante / 1000000000LL);
        punto.time_from_start.nanosec = static_cast<uint32_t>(instante % 1000000000LL);
      }
      tiempo = nanosegundos(trayectoria.points.back().time_from_start);
    }
    auto escena = tramo.scene_diff;
    if (escena.world.collision_objects.empty() && escena.robot_state.attached_collision_objects.empty() &&
        escena.allowed_collision_matrix.entry_names.empty())
      continue;
    // La posición del robot en MoveIt sigue llegando de /joint_states.
    escena.robot_state.joint_state = sensor_msgs::msg::JointState{};
    escena.robot_state.multi_dof_joint_state = sensor_msgs::msg::MultiDOFJointState{};
    escena.robot_state.is_diff = true;
    escena.is_diff = true;
    programa.cambios.push_back({tiempo, std::move(escena)});
  }
  Juntas final{};
  std::copy(trayectoria.points.back().positions.begin(), trayectoria.points.back().positions.end(), final.begin());
  if (siguiente != movimientos.size())
    throw std::runtime_error("MoveIt no validó todos los movimientos del ciclo");
  if (trayectoria.points.size() < 2 || a_contadores(final) != a_contadores(casa))
    throw std::runtime_error("El plan debe terminar en HOME con la pinza abierta");
  return programa;
}
}  // namespace marc5_apilado
