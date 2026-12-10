/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   apilado.cpp
 * Objetivo:  Nodo ROS 2 que construye y ejecuta las etapas de toma y apilado en MoveIt Task Constructor (MTC).
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#include "marc5_apilado_mtc/programa.hpp"

#include <atomic>
#include <ament_index_cpp/get_package_share_directory.hpp>
#include <control_msgs/action/follow_joint_trajectory.hpp>
#include <geometry_msgs/msg/point.hpp>
#include <geometry_msgs/msg/pose.hpp>
#include <moveit/collision_detection/collision_matrix.h>
#include <moveit/planning_scene/planning_scene.h>
#include <moveit/robot_trajectory/robot_trajectory.h>
#include <moveit/task_constructor/stages/fixed_state.h>
#include <moveit/task_constructor/stages/modify_planning_scene.h>
#include <moveit/task_constructor/storage.h>
#include <moveit/task_constructor/task.h>
#include <moveit_msgs/msg/collision_object.hpp>
#include <moveit_msgs/msg/move_it_error_codes.hpp>
#include <moveit_msgs/msg/object_color.hpp>
#include <moveit_msgs/msg/planning_scene_components.hpp>
#include <moveit_msgs/srv/apply_planning_scene.hpp>
#include <moveit_msgs/srv/get_planning_scene.hpp>
#include <moveit_task_constructor_msgs/action/execute_task_solution.hpp>
#include <rclcpp/rclcpp.hpp>
#include <rclcpp_action/rclcpp_action.hpp>
#include <shape_msgs/msg/mesh.hpp>
#include <std_srvs/srv/set_bool.hpp>
#include <std_srvs/srv/trigger.hpp>

#include <chrono>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <future>
#include <memory>
#include <sstream>
#include <thread>
#include <utility>

namespace marc5_apilado
{
namespace mtc = moveit::task_constructor;
using namespace std::chrono_literals;
using Escena = moveit_msgs::msg::PlanningScene;
using LeerEscena = moveit_msgs::srv::GetPlanningScene;
using AplicarEscena = moveit_msgs::srv::ApplyPlanningScene;
using Trigger = std_srvs::srv::Trigger;
using ControlCola = std_srvs::srv::SetBool;
using CargarCola = moveit_task_constructor_msgs::action::ExecuteTaskSolution;
using EjecutarPrograma = control_msgs::action::FollowJointTrajectory;

constexpr const char* tcp = "punta_pinza_tcp";
const std::array<std::pair<std::string, double>, 5> imitaciones = {{
  {"joint_barra_paralela_izq", 1.}, {"joint_punta_izq", -1.},
  {"joint_brazo_der", -1.}, {"joint_barra_paralela_der", -1.}, {"joint_punta_der", 1.}
}};

void cargar_muestra(moveit::core::RobotState& estado, const Muestra& muestra)
{
  const auto& modelo = estado.getRobotModel();
  std::vector<double> velocidad(modelo->getVariableCount(), 0.);
  std::vector<double> aceleracion(modelo->getVariableCount(), 0.);
  for (size_t i = 0; i < articulaciones.size(); ++i)
  {
    estado.setVariablePosition(articulaciones[i], muestra.q[i]);
    const auto j = modelo->getVariableIndex(articulaciones[i]);
    velocidad[j] = muestra.velocidad[i];
    aceleracion[j] = muestra.aceleracion[i];
  }
  for (const auto& [nombre, factor] : imitaciones)
  {
    estado.setVariablePosition(nombre, factor * muestra.q[5]);
    const auto j = modelo->getVariableIndex(nombre);
    velocidad[j] = factor * muestra.velocidad[5];
    aceleracion[j] = factor * muestra.aceleracion[5];
  }
  estado.setVariableVelocities(velocidad.data());
  estado.setVariableAccelerations(aceleracion.data());
  estado.update();
}

Dimensiones medir_modelo(const moveit::core::RobotModelConstPtr& modelo)
{
  moveit::core::RobotState estado(modelo);
  estado.setToDefaultValues();
  cargar_muestra(estado, Muestra{0., casa, {}, {}});
  auto pivote = [&](size_t i) {
    return estado.getGlobalLinkTransform(modelo->getJointModel(articulaciones[i])->getChildLinkModel()).translation();
  };
  const Eigen::Vector3d base = pivote(0), hombro = pivote(1), codo = pivote(2), muneca = pivote(3);
  const Eigen::Vector3d punta = estado.getGlobalLinkTransform(tcp).translation();
  return {{base.x(), base.y(), base.z()}, hombro.z(), codo.z() - hombro.z(), muneca.z() - codo.z(),
    punta.x() - base.x(), punta.z() - muneca.z()};
}

class RecorridoMTC : public mtc::PropagatingForward
{
public:
  RecorridoMTC(Movimiento movimiento, double lado)
  : mtc::PropagatingForward(movimiento.nombre), movimiento_(std::move(movimiento)), lado_(lado) {}

protected:
  void computeForward(const mtc::InterfaceState& entrada) override
  {
    auto escena = entrada.scene()->diff();
    auto estado = escena->getCurrentState();
    const auto& modelo = estado.getRobotModel();
    auto trayectoria = std::make_shared<robot_trajectory::RobotTrajectory>(modelo, movimiento_.grupo);
    Juntas actual{};
    for (size_t i = 0; i < articulaciones.size(); ++i)
      actual[i] = estado.getVariablePosition(articulaciones[i]);
    actual = a_contadores(actual);
    const auto previsto = a_contadores(movimiento_.muestras.front().q);
    for (size_t i = 0; i < articulaciones.size(); ++i)
      if (!std::isfinite(actual[i]) || std::abs(actual[i] - previsto[i]) > 1.e-9)
        throw std::runtime_error(movimiento_.nombre + ": referencia inicial distinta en " + articulaciones[i]);

    collision_detection::CollisionRequest solicitud;
    solicitud.contacts = true;
    solicitud.max_contacts = 1;
    double anterior = 0.;
    for (const auto& muestra : movimiento_.muestras)
    {
      cargar_muestra(estado, muestra);
      if (!estado.satisfiesBounds(1.e-8))
        throw std::runtime_error(movimiento_.nombre + ": fuera de los límites del URDF");
      if (movimiento_.linea)
      {
        const auto& [inicio, destino] = *movimiento_.linea;
        const Eigen::Map<const Eigen::Vector3d> a(inicio.data()), b(destino.data());
        const auto& transformacion = estado.getGlobalLinkTransform(tcp);
        const Eigen::Vector3d centro = transformacion * Eigen::Vector3d(-lado_ / 4., 0., 0.);
        const Eigen::Vector3d d = b - a;
        const double u = std::clamp((centro - a).dot(d) / d.squaredNorm(), 0., 1.);
        if ((centro - (a + u * d)).norm() > .00012 ||
            (transformacion.linear().col(0) + Eigen::Vector3d::UnitZ()).norm() > .0002)
          throw std::runtime_error(movimiento_.nombre + ": la recta calculada no coincide con el URDF");
      }
      collision_detection::CollisionResult colision;
      escena->checkCollision(solicitud, colision, estado);
      if (colision.collision)
      {
        std::string error = movimiento_.nombre + ": colisión";
        if (!colision.contacts.empty())
        {
          const auto& par = colision.contacts.begin()->first;
          error += " entre " + par.first + " y " + par.second;
        }
        throw std::runtime_error(error);
      }
      trayectoria->addSuffixWayPoint(estado, muestra.tiempo - anterior);
      anterior = muestra.tiempo;
    }
    escena->getCurrentStateNonConst() = estado;
    mtc::SubTrajectory solucion;
    solucion.setTrajectory(trayectoria);
    solucion.setCost(anterior);
    solucion.setComment(movimiento_.nombre);
    sendForward(entrada, mtc::InterfaceState(escena), std::move(solucion));
  }

private:
  Movimiento movimiento_;
  double lado_;
};

uint32_t entero_le(std::istream& datos)
{
  std::array<unsigned char, 4> bytes{};
  if (!datos.read(reinterpret_cast<char*>(bytes.data()), bytes.size()))
    throw std::runtime_error("STL incompleto");
  return uint32_t(bytes[0]) | (uint32_t(bytes[1]) << 8) |
    (uint32_t(bytes[2]) << 16) | (uint32_t(bytes[3]) << 24);
}

double coordenada_stl(std::istream& datos)
{
  const uint32_t bits = entero_le(datos);
  float valor;
  static_assert(sizeof(valor) == sizeof(bits));
  std::memcpy(&valor, &bits, sizeof(valor));
  if (!std::isfinite(valor))
    throw std::runtime_error("Coordenada inválida en el STL");
  return valor;
}

shape_msgs::msg::Mesh cargar_cubo(double lado)
{
  const auto archivo = ament_index_cpp::get_package_share_directory("marc5_apilado_mtc") +
    "/meshes/cubo.stl";
  std::ifstream datos(archivo, std::ios::binary);
  datos.seekg(80);
  const auto cantidad = entero_le(datos);
  if (!cantidad || cantidad > 100000)
    throw std::runtime_error("Número de triángulos inválido en cubo.stl");
  const double escala = lado / 29.991775512695312;
  shape_msgs::msg::Mesh malla;
  malla.triangles.reserve(cantidad);
  malla.vertices.reserve(3 * cantidad);
  for (uint32_t i = 0; i < cantidad; ++i)
  {
    datos.ignore(12);  // Normal de la cara.
    shape_msgs::msg::MeshTriangle cara;
    for (size_t j = 0; j < 3; ++j)
    {
      geometry_msgs::msg::Point p;
      p.x = escala * coordenada_stl(datos);
      p.y = escala * coordenada_stl(datos);
      p.z = escala * coordenada_stl(datos);
      cara.vertex_indices[j] = static_cast<uint32_t>(malla.vertices.size());
      malla.vertices.push_back(p);
    }
    datos.ignore(2);
    malla.triangles.push_back(cara);
  }
  if (!datos)
    throw std::runtime_error("No se pudo leer cubo.stl");
  return malla;
}

class Apilado
{
public:
  explicit Apilado(rclcpp::Node::SharedPtr node)
  : node_(std::move(node))
  {
    servicios_ = node_->create_callback_group(rclcpp::CallbackGroupType::MutuallyExclusive);
    leer_ = node_->create_client<LeerEscena>("/get_planning_scene");
    aplicar_ = node_->create_client<AplicarEscena>("/apply_planning_scene");
    cola_ = node_->create_client<ControlCola>("/marc5/activar_cola");
    cargar_cola_ = rclcpp_action::create_client<CargarCola>(node_, "/marc5/cargar_cola");
    mover_ = rclcpp_action::create_client<EjecutarPrograma>(node_, "/marc5_ciclo/follow_joint_trajectory");
    planificar_ = node_->create_service<Trigger>("~/planificar",
      [this](const Trigger::Request::SharedPtr, Trigger::Response::SharedPtr respuesta) {
        responder(*respuesta, [this] { return planificar(); });
      }, rmw_qos_profile_services_default, servicios_);
    ejecutar_ = node_->create_service<Trigger>("~/ejecutar",
      [this](const Trigger::Request::SharedPtr, Trigger::Response::SharedPtr respuesta) {
        responder(*respuesta, [this] { return ejecutar(); });
      }, rmw_qos_profile_services_default, servicios_);
    RCLCPP_INFO(node_->get_logger(), "MARC5 SOLO_PRIMERA_PILA_V5 | 3 tomas, 3 colocaciones y HOME");
    RCLCPP_INFO(node_->get_logger(), "Servicios /marc5_apilado/planificar y /marc5_apilado/ejecutar");
  }

private:
  template<typename Funcion>
  void responder(Trigger::Response& respuesta, Funcion accion)
  {
    try
    {
      respuesta.message = accion();
      respuesta.success = true;
    }
    catch (const std::exception& error)
    {
      respuesta.success = false;
      respuesta.message = error.what();
      RCLCPP_ERROR(node_->get_logger(), "%s", error.what());
    }
  }

  template<typename Tipo>
  Tipo parametro(const std::string& nombre, const Tipo& defecto)
  {
    if (!node_->has_parameter(nombre))
      return node_->declare_parameter<Tipo>(nombre, defecto);
    return node_->get_parameter(nombre).get_value<Tipo>();
  }

  Ajustes ajustes()
  {
    Ajustes a;
    a.plano = parametro("plano_mm", 0.) / 1000.;
    a.lado = parametro("lado_cubo_mm", 30.) / 1000.;
    a.elevacion = parametro("elevacion_mm", a.elevacion * 1000.) / 1000.;
    a.cierre = parametro("cierre_rad", a.cierre);
    a.velocidad_pinza = parametro("pinza_vel_rad_s", a.velocidad_pinza);
    a.descenso = parametro("descenso_mm_s", a.descenso * 1000.) / 1000.;
    a.ascenso = parametro("ascenso_mm_s", a.ascenso * 1000.) / 1000.;
    a.traslado = parametro("traslado_mm_s", a.traslado * 1000.) / 1000.;
    for (size_t i = 0; i < a.posiciones.size(); ++i)
    {
      const std::string nombre = i == 3 ? "torre_xy_mm" : "cubo_" + std::to_string(i + 1) + "_xy_mm";
      const auto xy = parametro(nombre,
        std::vector<double>{1000. * a.posiciones[i][0], 1000. * a.posiciones[i][1]});
      if (xy.size() != 2)
        throw std::runtime_error(nombre + " debe contener dos coordenadas");
      a.posiciones[i] = {xy[0] / 1000., xy[1] / 1000.};
    }
    return a;
  }

  Escena leer_escena()
  {
    if (!leer_->wait_for_service(3s))
      throw std::runtime_error("MoveIt no publica /get_planning_scene");
    using C = moveit_msgs::msg::PlanningSceneComponents;
    auto solicitud = std::make_shared<LeerEscena::Request>();
    solicitud->components.components = C::SCENE_SETTINGS | C::ROBOT_STATE |
      C::ROBOT_STATE_ATTACHED_OBJECTS | C::WORLD_OBJECT_NAMES | C::WORLD_OBJECT_GEOMETRY |
      C::OCTOMAP | C::TRANSFORMS | C::ALLOWED_COLLISION_MATRIX |
      C::LINK_PADDING_AND_SCALING | C::OBJECT_COLORS;
    auto respuesta = leer_->async_send_request(solicitud);
    if (respuesta.wait_for(4s) != std::future_status::ready)
      throw std::runtime_error("MoveIt no respondió al leer la escena");
    return respuesta.get()->scene;
  }

  static Juntas postura_en_escena(const Escena& escena)
  {
    Juntas postura{};
    const auto& articulacion = escena.robot_state.joint_state;
    for (size_t i = 0; i < articulaciones.size(); ++i)
    {
      const auto j = std::find(articulacion.name.begin(), articulacion.name.end(), articulaciones[i]);
      if (j == articulacion.name.end())
        throw std::runtime_error("Falta la posición actual de " + articulaciones[i]);
      postura[i] = articulacion.position.at(j - articulacion.name.begin());
      if (!std::isfinite(postura[i]))
        throw std::runtime_error("Posición inválida de " + articulaciones[i]);
    }
    return a_contadores(postura);
  }

  Escena leer_home()
  {
    // Dar tiempo a que MoveIt reciba el estado confirmado por el controlador.
    const auto contadores_home = a_contadores(casa);
    const auto limite = std::chrono::steady_clock::now() + 2s;
    for (;;)
    {
      auto escena = leer_escena();
      try
      {
        if (!escena.robot_state.attached_collision_objects.empty())
          throw std::runtime_error("La escena debe mostrar la pinza libre antes de planificar");
        if (postura_en_escena(escena) != contadores_home)
          throw std::runtime_error("Confirma HOME con la pinza abierta antes del ciclo");
        return escena;
      }
      catch (const std::runtime_error&)
      {
        if (!rclcpp::ok() || std::chrono::steady_clock::now() >= limite)
          throw;
      }
      std::this_thread::sleep_for(50ms);
    }
  }

  void colocar_cubos(const Geometria& g, const Escena& anterior)
  {
    auto solicitud = std::make_shared<AplicarEscena::Request>();
    auto& escena = solicitud->scene;
    escena.is_diff = true;
    escena.robot_state.is_diff = true;
    const auto malla = cargar_cubo(g.ajustes.lado);
    collision_detection::AllowedCollisionMatrix contactos(anterior.allowed_collision_matrix);
    constexpr std::array<std::array<float, 3>, 3> colores = {{
      {{.20f, .55f, .95f}}, {{.98f, .53f, .12f}}, {{.25f, .75f, .40f}}
    }};
    for (size_t i = 0; i < cubos.size(); ++i)
    {
      const Punto p = g.puesto(i);
      const double giro = g.giro_cubo(p);
      moveit_msgs::msg::CollisionObject objeto;
      objeto.header.frame_id = "world";
      objeto.id = cubos[i];
      objeto.operation = moveit_msgs::msg::CollisionObject::ADD;
      geometry_msgs::msg::Pose pose;
      pose.position.x = p[0];
      pose.position.y = p[1];
      pose.position.z = p[2];
      pose.orientation.z = std::sin(giro / 2.);
      pose.orientation.w = std::cos(giro / 2.);
      objeto.meshes.push_back(malla);
      objeto.mesh_poses.push_back(pose);
      escena.world.collision_objects.push_back(std::move(objeto));
      moveit_msgs::msg::ObjectColor color;
      color.id = cubos[i];
      color.color.r = colores[i][0];
      color.color.g = colores[i][1];
      color.color.b = colores[i][2];
      color.color.a = 1.;
      escena.object_colors.push_back(color);
      contactos.setEntry(cubos[i], "ground_plane", true);
      for (const auto& dedo : dedos)
        contactos.setEntry(cubos[i], dedo, false);
      for (size_t j = 0; j < i; ++j)
        contactos.setEntry(cubos[i], cubos[j], false);
      RCLCPP_INFO(node_->get_logger(), "Cubo %zu, centro (%.2f, %.2f, %.2f) mm, giro %.2f grados",
        i + 1, 1000. * p[0], 1000. * p[1], 1000. * p[2], giro * 180. / pi);
    }
    contactos.getMessage(escena.allowed_collision_matrix);
    if (!aplicar_->wait_for_service(3s))
      throw std::runtime_error("MoveIt no publica /apply_planning_scene");
    auto respuesta = aplicar_->async_send_request(solicitud);
    if (respuesta.wait_for(5s) != std::future_status::ready || !respuesta.get()->success)
      throw std::runtime_error("MoveIt no confirmó los tres cubos en la escena");
    const auto p = g.puesto(3);
    RCLCPP_INFO(node_->get_logger(), "Primera torre, centro (%.2f, %.2f) mm, giro %.2f grados",
      1000. * p[0], 1000. * p[1], g.giro_cubo(p) * 180. / pi);

  }

  std::string controlar_cola(bool activar)
  {
    if (!cola_->wait_for_service(3s))
      throw std::runtime_error("El driver de apilado no ofrece /marc5/activar_cola");
    auto solicitud = std::make_shared<ControlCola::Request>();
    solicitud->data = activar;
    auto futuro = cola_->async_send_request(solicitud);
    if (futuro.wait_for(5s) != std::future_status::ready)
      throw std::runtime_error("El driver no respondió al controlar la cola");
    const auto respuesta = futuro.get();
    if (!respuesta->success)
      throw std::runtime_error(respuesta->message);
    return respuesta->message;
  }

  void precargar(const Programa& programa)
  {
    if (!cargar_cola_->wait_for_action_server(3s))
      throw std::runtime_error("El driver de apilado no ofrece /marc5/cargar_cola");
    CargarCola::Goal objetivo;
    auto& unico = objetivo.solution.sub_trajectory.emplace_back();
    unico.info.comment = "SOLO_PRIMERA_PILA_V5";
    unico.execution_info.controller_names.push_back("marc5_ciclo");
    unico.trajectory.joint_trajectory = programa.trayectoria;
    RCLCPP_INFO(node_->get_logger(), "Precargando ciclo completo de %zu puntos",
      programa.trayectoria.points.size());
    auto envio = cargar_cola_->async_send_goal(objetivo);
    if (envio.wait_for(5s) != std::future_status::ready)
      throw std::runtime_error("El driver no confirmó la solicitud de precarga");
    const auto orden = envio.get();
    if (!orden)
      throw std::runtime_error("Precarga rechazada. Comprueba /marc5/status");
    auto futuro = cargar_cola_->async_get_result(orden);
    if (futuro.wait_for(180s) != std::future_status::ready)
    {
      cargar_cola_->async_cancel_goal(orden);
      throw std::runtime_error("La precarga excedió 180 s. Comprueba la conexión USB");
    }
    const auto resultado = futuro.get();
    if (resultado.code != rclcpp_action::ResultCode::SUCCEEDED || !resultado.result ||
        resultado.result->error_code.val != moveit_msgs::msg::MoveItErrorCodes::SUCCESS)
      throw std::runtime_error("La precarga falló. Consulta last_abort en /marc5/status");
  }

  std::string planificar()
  {
    tarea_.reset();
    ejecutable_ = false;
    controlar_cola(false);
    const auto escena = leer_home();
    const auto inicio = postura_en_escena(escena);
    RCLCPP_INFO(node_->get_logger(), "Calculando el ciclo completo desde HOME");
    auto tarea = std::make_unique<mtc::Task>();
    tarea->stages()->setName("MARC-5 | SOLO_PRIMERA_PILA_V5");
    tarea->loadRobotModel(node_);
    const auto& modelo = tarea->getRobotModel();
    if (!modelo || modelo->getModelFrame() != "world" || !modelo->getLinkModel(tcp) ||
        !modelo->getJointModelGroup("brazo") || !modelo->getJointModelGroup("pinza"))
      throw std::runtime_error("El modelo cargado no corresponde al MARC-5");
    for (const auto& nombre : articulaciones)
      if (!modelo->getJointModel(nombre))
        throw std::runtime_error("Falta la articulación " + nombre + " en el URDF");
    const Geometria g(ajustes(), medir_modelo(modelo));
    const auto recorrido = construir_ciclo(g, inicio);
    colocar_cubos(g, escena);
    escena_planificada_ = leer_home();
    for (const auto& cubo : cubos)
      if (std::none_of(escena_planificada_.world.collision_objects.begin(),
          escena_planificada_.world.collision_objects.end(),
          [&](const auto& objeto) { return objeto.id == cubo && !objeto.meshes.empty(); }))
        throw std::runtime_error("Falta " + cubo + " en la escena de MoveIt");
    auto escena_inicial = std::make_shared<planning_scene::PlanningScene>(modelo);
    if (!escena_inicial->setPlanningSceneMsg(escena_planificada_))
      throw std::runtime_error("No se pudo cargar la escena inicial de MoveIt");
    tarea->add(std::make_unique<mtc::stages::FixedState>("Estado inicial y escena", escena_inicial));
    for (const auto& etapa : recorrido)
    {
      if (const auto* movimiento = std::get_if<Movimiento>(&etapa))
      {
        tarea->add(std::make_unique<RecorridoMTC>(*movimiento, g.ajustes.lado));
      }
      else if (const auto* contacto = std::get_if<Contacto>(&etapa))
      {
        auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>(
          (contacto->permitir ? "Permitir contacto de " : "Restaurar colisión de ") + contacto->objeto);
        stage->allowCollisions(contacto->objeto, contacto->con, contacto->permitir);
        tarea->add(std::move(stage));
      }
      else
      {
        const auto& sujecion = std::get<Sujecion>(etapa);
        auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>(
          (sujecion.unir ? "Sujetar " : "Dejar ") + sujecion.objeto);
        if (sujecion.unir)
          stage->attachObject(sujecion.objeto, tcp);
        else
          stage->detachObject(sujecion.objeto, tcp);
        tarea->add(std::move(stage));
      }
    }
    tarea_ = std::move(tarea);
    RCLCPP_INFO(node_->get_logger(), "Comprobando geometría y colisiones del ciclo completo");
    const auto resultado = tarea_->plan(1);
    if (!resultado || tarea_->solutions().empty())
    {
      std::ostringstream detalle;
      tarea_->explainFailure(detalle);
      throw std::runtime_error("El ciclo no tiene solución (código " +
        std::to_string(resultado.val) + ").\n" + detalle.str());
    }
    moveit_task_constructor_msgs::msg::Solution mensaje;
    tarea_->solutions().front()->toMsg(mensaje);
    auto programa = ensamblar(mensaje, recorrido, inicio);
    tarea_->introspection().publishSolution(*tarea_->solutions().front());
    precargar(programa);
    programa_ = std::move(programa);
    ejecutable_ = true;
    return "SOLO_PRIMERA_PILA_V5 validado y precargado. 3 cubos, una pila y HOME.";
  }

  void reproducir_programa()
  {
    if (!mover_->wait_for_action_server(3s))
      throw std::runtime_error("El driver no ofrece el ejecutor del ciclo lineal");
    EjecutarPrograma::Goal objetivo;
    objetivo.trajectory = programa_.trayectoria;
    auto progreso = std::make_shared<std::atomic<int64_t>>(0);
    rclcpp_action::Client<EjecutarPrograma>::SendGoalOptions opciones;
    opciones.feedback_callback = [progreso](auto, const EjecutarPrograma::Feedback::ConstSharedPtr& datos) {
      const auto instante = nanosegundos(datos->actual.time_from_start);
      progreso->store(std::max(progreso->load(), instante));
    };
    auto solicitud = mover_->async_send_goal(objetivo, opciones);
    if (solicitud.wait_for(5s) != std::future_status::ready || !solicitud.get())
      throw std::runtime_error("El controlador no aceptó el programa precargado");
    const auto orden = solicitud.get();
    auto resultado = mover_->async_get_result(orden);
    size_t proximo = 0;
    bool escena_ok = true;
    auto actualizar = [&](int64_t hasta) {
      while (proximo < programa_.cambios.size() && programa_.cambios[proximo].tiempo <= hasta)
      {
        auto cambio = std::make_shared<AplicarEscena::Request>();
        cambio->scene = programa_.cambios[proximo++].escena;
        auto respuesta = aplicar_->async_send_request(cambio);
        if (respuesta.wait_for(1s) != std::future_status::ready || !respuesta.get()->success)
        {
          escena_ok = false;
          RCLCPP_WARN(node_->get_logger(), "MoveIt no confirmó una actualización visual del ciclo");
        }
      }
    };
    while (rclcpp::ok() && resultado.wait_for(20ms) != std::future_status::ready)
      actualizar(progreso->load());
    if (!rclcpp::ok())
      throw std::runtime_error("ROS se cerró durante la ejecución");
    const auto fin = resultado.get();
    if (fin.code != rclcpp_action::ResultCode::SUCCEEDED || !fin.result ||
        fin.result->error_code != EjecutarPrograma::Result::SUCCESSFUL)
    {
      actualizar(progreso->load());
      throw std::runtime_error(fin.result ? fin.result->error_string : "El ciclo lineal se interrumpió");
    }
    actualizar(nanosegundos(programa_.trayectoria.points.back().time_from_start));
    if (!escena_ok)
      throw std::runtime_error("MoveIt perdió una actualización de la escena durante el ciclo");
  }

  std::string ejecutar()
  {
    if (!ejecutable_ || !tarea_)
      throw std::runtime_error("Planifica y precarga el ciclo completo");
    ejecutable_ = false;
    try
    {
      const auto ahora = leer_home();
      if (ahora.world != escena_planificada_.world ||
          ahora.allowed_collision_matrix != escena_planificada_.allowed_collision_matrix)
        throw std::runtime_error("La escena cambió después de precargar el ciclo");
      controlar_cola(true);
      reproducir_programa();
      if (controlar_cola(false) != "COLA_COMPLETA")
        throw std::runtime_error("El controlador no confirmó el ciclo completo");
    }
    catch (...)
    {
      try
      {
        controlar_cola(false);
      }
      catch (const std::exception& descarte)
      {
        RCLCPP_ERROR(node_->get_logger(), "Error al descartar la cola. %s", descarte.what());
      }
      throw;
    }
    return "Primera pila completada. El brazo regresó a HOME.";
  }

  rclcpp::Node::SharedPtr node_;
  rclcpp::CallbackGroup::SharedPtr servicios_;
  rclcpp::Client<LeerEscena>::SharedPtr leer_;
  rclcpp::Client<AplicarEscena>::SharedPtr aplicar_;
  rclcpp::Client<ControlCola>::SharedPtr cola_;
  rclcpp_action::Client<CargarCola>::SharedPtr cargar_cola_;
  rclcpp_action::Client<EjecutarPrograma>::SharedPtr mover_;
  rclcpp::Service<Trigger>::SharedPtr planificar_, ejecutar_;
  std::unique_ptr<mtc::Task> tarea_;
  Escena escena_planificada_;
  Programa programa_;
  bool ejecutable_ = false;
};
}  // namespace marc5_apilado

int main(int argc, char** argv)
{
  rclcpp::init(argc, argv);
  auto node = std::make_shared<rclcpp::Node>("marc5_apilado",
    rclcpp::NodeOptions().automatically_declare_parameters_from_overrides(true));
  marc5_apilado::Apilado apilado(node);
  rclcpp::executors::MultiThreadedExecutor executor(rclcpp::ExecutorOptions(), 4);
  executor.add_node(node);
  executor.spin();
  rclcpp::shutdown();
  return 0;
}
