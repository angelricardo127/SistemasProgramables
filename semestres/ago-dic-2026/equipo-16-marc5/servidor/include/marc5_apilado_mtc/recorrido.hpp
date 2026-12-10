/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   recorrido.hpp
 * Objetivo:  Definición de estructuras de puntos, parámetros geométricos y secuencias de apilado.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <functional>
#include <optional>
#include <stdexcept>
#include <string>
#include <variant>
#include <vector>

namespace marc5_apilado
{
constexpr double pi = 3.14159265358979323846;
constexpr double velocidad_max_pinza = .34;
using Juntas = std::array<double, 6>;
using Punto = std::array<double, 3>;

inline const std::array<std::string, 6> articulaciones = {
  "joint_0", "joint_1", "joint_2", "joint_3", "joint_4", "joint_pinza"
};
inline const std::array<std::string, 3> cubos = {"marc5_cubo_1", "marc5_cubo_2", "marc5_cubo_3"};
inline const std::vector<std::string> dedos = {"punta_azul_izq_link", "punta_azul_der_link"};
inline constexpr Juntas casa = {0., 0., 0., 0., pi / 2., 70. * pi / 180.};

struct Ajustes
{
  double plano = 0.;
  double lado = .030;
  double elevacion = .078;
  double cierre = .23090706003884984;
  double velocidad_pinza = velocidad_max_pinza;
  double descenso = .060;
  double ascenso = .100;
  double traslado = .145;
  std::array<std::array<double, 2>, 4> posiciones = {{
    {{.135, .235}}, {{.065, .235}}, {{-.005, .235}}, {{-.135, .235}}
  }};
};

struct Dimensiones
{
  Punto pivote_base;
  double hombro_z, brazo, antebrazo, desfase_x, hasta_punta;
};

class Geometria
{
public:
  Geometria(const Ajustes& a, const Dimensiones& d)
  : ajustes(a), dimensiones(d),
    sentido_flexion(a.posiciones.front()[1] > d.pivote_base[1] ? -1. : 1.),
    alcance_pinza(d.hasta_punta - a.lado / 4.)
  {
    if (!(d.brazo > 0. && d.antebrazo > 0. && alcance_pinza > 0.))
      throw std::runtime_error("Geometría de hombro, codo o punta inválida en el URDF");
  }

  const Ajustes ajustes;
  const Dimensiones dimensiones;
  const double sentido_flexion;
  const double alcance_pinza;

  Juntas resolver(const Punto& p, double pinza) const
  {
    const auto& d = dimensiones;
    const double x = p[0] - d.pivote_base[0];
    const double y = p[1] - d.pivote_base[1];
    const double radio2 = x * x + y * y - d.desfase_x * d.desfase_x;
    if (radio2 <= 0.)
      throw std::runtime_error("Punto demasiado próximo al eje de la base");
    const double y_local = -sentido_flexion * std::sqrt(radio2);
    const double q0 = std::remainder(std::atan2(y, x) - std::atan2(y_local, d.desfase_x), 2. * pi);
    // Centro del cubo a mitad de su altura, TCP una cuarta de lado más abajo.
    const double r = -y_local;
    const double z = p[2] - d.hombro_z + alcance_pinza;
    const double codo = (r * r + z * z - d.brazo * d.brazo - d.antebrazo * d.antebrazo) /
      (2. * d.brazo * d.antebrazo);
    if (!std::isfinite(codo) || codo < -.9999 || codo > .9999)
      throw std::runtime_error("Punto fuera del alcance de la rama de agarre");
    const double q2 = sentido_flexion * std::acos(codo);
    const double q1 = std::atan2(r, z) -
      std::atan2(d.antebrazo * std::sin(q2), d.brazo + d.antebrazo * std::cos(q2));
    return {q0, q1, q2, q1 + q2 - sentido_flexion * pi, casa[4], pinza};
  }

  double giro_cubo(const Punto& p) const
  {
    return resolver(p, casa[5])[0];
  }

  Punto puesto(size_t i, double nivel = 0.) const
  {
    return {ajustes.posiciones.at(i)[0], ajustes.posiciones.at(i)[1],
      ajustes.plano + ajustes.lado / 2. + nivel};
  }


};

inline Punto elevar(Punto centro, double altura)
{
  centro[2] += altura;
  return centro;
}

struct Muestra
{
  double tiempo;
  Juntas q, velocidad, aceleracion;
};

struct Movimiento
{
  std::string nombre, grupo;
  std::vector<Muestra> muestras;
  std::optional<std::array<Punto, 2>> linea{};
};

struct Contacto
{
  std::string objeto;
  std::vector<std::string> con;
  bool permitir;
};

struct Sujecion
{
  std::string objeto;
  bool unir;
};

using Etapa = std::variant<Movimiento, Contacto, Sujecion>;

inline double interpolar(double a, double b, double u)
{
  return a + (b - a) * u;
}

inline double rampa(double s)
{
  return s * s * s * (10. + s * (-15. + 6. * s));
}

inline Juntas a_contadores(Juntas q)
{
  constexpr double pulsos_rad = 80000. / (2. * pi);
  for (size_t i = 0; i < 4; ++i)
    q[i] = std::nearbyint(q[i] * pulsos_rad) / pulsos_rad;
  // El controlador de 150 RPM convierte la muñeca con q_servo = pi - q[4].
  q[4] = pi - (std::nearbyint(2500. - 2000. * q[4] / pi) - 500.) * pi / 2000.;
  constexpr double amplitud_us = 2000. / 3.;
  q[5] = std::clamp((std::nearbyint(1500. + amplitud_us * q[5] / casa[5]) - 1500.) *
    casa[5] / amplitud_us, 0., casa[5]);
  return q;
}

inline Movimiento temporizar(const std::string& nombre, const std::string& grupo,
  size_t intervalos, double tiempo_minimo, const std::function<Juntas(double)>& trayectoria)
{
  Movimiento movimiento{nombre, grupo, {}};
  double tiempo = std::max(tiempo_minimo, .5);
  constexpr double paso = 1.e-4;
  constexpr double vmax_pasos = (150. / 25.) * 2. * pi / 60.;
  constexpr Juntas vmax{vmax_pasos, vmax_pasos, vmax_pasos, vmax_pasos, .30, .30};
  constexpr Juntas amax{.16, .16, .16, .16, .20, .20};
  constexpr Juntas inferior{-pi, -2.*pi/3., -5.*pi/6., -pi/2., 0., 0.};
  constexpr Juntas superior{pi, 2.*pi/3., 5.*pi/6., pi/2., pi, casa[5]};
  for (size_t i = 0; i <= intervalos; ++i)
  {
    const double s = static_cast<double>(i) / intervalos;
    Muestra muestra{s, trayectoria(s), {}, {}};
    const bool interior = i > 0 && i < intervalos;
    const Juntas antes = interior ? trayectoria(s - paso) : muestra.q;
    const Juntas despues = interior ? trayectoria(s + paso) : muestra.q;
    for (size_t j = 0; j < muestra.q.size(); ++j)
    {
      if (!std::isfinite(muestra.q[j]) || muestra.q[j] < inferior[j] - 1.e-10 ||
          muestra.q[j] > superior[j] + 1.e-10)
        throw std::runtime_error(nombre + ": límite de " + articulaciones[j]);
      if (i && std::abs(muestra.q[j] - movimiento.muestras.back().q[j]) > .085)
        throw std::runtime_error(nombre + ": salto en " + articulaciones[j]);
      if (interior)
      {
        muestra.velocidad[j] = (despues[j] - antes[j]) / (2. * paso);
        muestra.aceleracion[j] = (despues[j] - 2. * muestra.q[j] + antes[j]) / (paso * paso);
        tiempo = std::max(tiempo, std::abs(muestra.velocidad[j]) / vmax[j]);
        tiempo = std::max(tiempo, std::sqrt(std::abs(muestra.aceleracion[j]) / amax[j]));
      }
    }
    movimiento.muestras.push_back(muestra);
  }
  tiempo *= 1.05;
  for (auto& m : movimiento.muestras)
  {
    m.tiempo *= tiempo;
    for (size_t j = 0; j < m.q.size(); ++j)
    {
      m.velocidad[j] /= tiempo;
      m.aceleracion[j] /= tiempo * tiempo;
    }
  }
  return movimiento;
}

inline Movimiento articular(const std::string& nombre, const std::string& grupo,
  const Juntas& inicio, const Juntas& fin)
{
  const Juntas a = a_contadores(inicio);
  const Juntas b = a_contadores(fin);
  double cambio = 0.;
  for (size_t j = 0; j < a.size(); ++j)
    cambio = std::max(cambio, std::abs(b[j] - a[j]));
  const auto n = static_cast<size_t>(std::max(12., std::ceil(1.875 * cambio / .02)));
  return temporizar(nombre, grupo, n, 0., [a, b](double s) {
    Juntas q{};
    for (size_t j = 0; j < q.size(); ++j)
      q[j] = interpolar(a[j], b[j], rampa(s));
    return q;
  });
}

inline Movimiento recta(const Geometria& g, const std::string& nombre,
  const Punto& a, const Punto& b, double pinza, double velocidad)
{
  const double longitud = std::hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
  const auto n = static_cast<size_t>(std::max(16., std::ceil(1.875 * longitud / .002)));
  const Juntas inicio = g.resolver(a, pinza);
  const Juntas fin = g.resolver(b, pinza);
  const Juntas inicio_contado = a_contadores(inicio);
  const Juntas fin_contado = a_contadores(fin);
  auto movimiento = temporizar(nombre, "brazo", n, 1.875 * longitud / velocidad, [&](double s) {
    const double u = rampa(s);
    Juntas q = g.resolver({interpolar(a[0], b[0], u), interpolar(a[1], b[1], u),
      interpolar(a[2], b[2], u)}, pinza);
    // El siguiente tramo empieza en el contador al que termina el anterior.
    for (size_t i = 0; i < q.size(); ++i)
      q[i] += interpolar(inicio_contado[i] - inicio[i], fin_contado[i] - fin[i], u);
    return q;
  });
  movimiento.linea = std::array<Punto, 2>{a, b};
  return movimiento;
}

inline Movimiento mover_pinza(const std::string& nombre, const Juntas& pose,
  double objetivo, double velocidad)
{
  const Juntas inicio = a_contadores(pose);
  Juntas fin = pose;
  fin[5] = objetivo;
  fin = a_contadores(fin);
  const double delta = fin[5] - inicio[5];
  if (delta == 0.)
    return articular(nombre, "pinza", inicio, fin);

  // Límites de joint_pinza en el driver: 0,35 rad/s, 0,25 rad/s² y 1 rad/s³.
  constexpr double aceleracion = .24;
  constexpr double jerk = .8;
  const double distancia = std::abs(delta);
  const double signo = std::copysign(1., delta);
  const double rampa_maxima = aceleracion / jerk;
  const double cambio_rampa = aceleracion * rampa_maxima;
  // Un recorrido corto puede terminar las rampas antes de alcanzar la velocidad pedida.
  const double pico_sin_crucero = distancia <= 2. * cambio_rampa * rampa_maxima ?
    jerk * std::pow(std::cbrt(distancia / (2. * jerk)), 2) :
    2. * aceleracion * distancia /
      (std::sqrt(cambio_rampa * cambio_rampa + 4. * aceleracion * distancia) + cambio_rampa);
  const double pico = std::min(velocidad, pico_sin_crucero);
  const double rampa_a = std::min(rampa_maxima, std::sqrt(pico / jerk));
  const double tramo_a = std::max(0., pico / (jerk * rampa_a) - rampa_a);
  const double crucero = std::max(0., distancia / pico - (2. * rampa_a + tramo_a));
  const std::array<std::array<double, 2>, 7> fases = {{
    {rampa_a, jerk}, {tramo_a, 0.}, {rampa_a, -jerk}, {crucero, 0.},
    {rampa_a, -jerk}, {tramo_a, 0.}, {rampa_a, jerk}
  }};
  Muestra estado{0., inicio, {}, {}};
  Movimiento movimiento{nombre, "pinza", {estado}};
  for (const auto& [duracion, jerk_fase] : fases)
  {
    if (duracion <= 0.)
      continue;
    const Muestra comienzo = estado;
    const double j = signo * jerk_fase;
    const auto n = static_cast<size_t>(std::ceil(duracion * pico / .02));
    for (size_t k = 1; k <= n; ++k)
    {
      const double t = duracion * (static_cast<double>(k) / n);
      estado.tiempo = comienzo.tiempo + t;
      estado.q[5] = comienzo.q[5] + t * (comienzo.velocidad[5] +
        t * (comienzo.aceleracion[5] / 2. + t * j / 6.));
      estado.velocidad[5] = comienzo.velocidad[5] + t * (comienzo.aceleracion[5] + t * j / 2.);
      estado.aceleracion[5] = comienzo.aceleracion[5] + t * j;
      // Evita nudos casi coincidentes cuando una fase tiene duración residual.
      if (estado.tiempo - movimiento.muestras.back().tiempo >= .0001)
        movimiento.muestras.push_back(estado);
    }
  }
  movimiento.muestras.back() = Muestra{estado.tiempo, fin, {}, {}};
  return movimiento;
}

inline std::vector<Etapa> construir_ciclo(const Geometria& g, const Juntas& inicio)
{
  const auto& a = g.ajustes;
  if (!std::isfinite(a.plano) || !(a.lado > .01 && a.lado < .06) ||
      !(a.elevacion >= 2. * a.lado + .015 && a.elevacion <= .18) ||
      !(a.cierre >= 0. && a.cierre < casa[5]) ||
      !(a.descenso > 0. && a.descenso <= .10) ||
      !(a.ascenso > 0. && a.ascenso <= .10) ||
      !(a.traslado > 0. && a.traslado <= .15))
    throw std::runtime_error("Medidas, elevación, cierre o velocidades fuera de rango");
  if (!(a.velocidad_pinza >= .02 && a.velocidad_pinza <= velocidad_max_pinza))
    throw std::runtime_error("pinza_vel_rad_s debe estar entre 0.02 y 0.34 rad/s");
  for (size_t i = 0; i < a.posiciones.size(); ++i)
  {
    for (double x : a.posiciones[i])
      if (!std::isfinite(x) || std::abs(x) > .75)
        throw std::runtime_error("Coordenada de la estación fuera de rango");
    for (size_t j = 0; j < i; ++j)
      if (std::hypot(a.posiciones[i][0] - a.posiciones[j][0],
                     a.posiciones[i][1] - a.posiciones[j][1]) < 2. * a.lado)
        throw std::runtime_error("Deja por lo menos dos lados entre centros de estaciones");
  }
  const double z_traslado = a.plano + a.lado / 2. + a.elevacion;
  auto arriba = [z_traslado](Punto centro) { centro[2] = z_traslado; return centro; };
  std::vector<Etapa> etapas;
  Punto actual = arriba(g.puesto(0));
  etapas.emplace_back(articular("Salida de HOME", "brazo", inicio, g.resolver(actual, casa[5])));

  std::string apoyo = "ground_plane";
  for (size_t i = 0; i < cubos.size(); ++i)
  {
    const auto& cubo = cubos[i];
    const auto origen = g.puesto(i);
    const auto destino = g.puesto(3, i * a.lado);
    const auto desde = arriba(origen);
    const auto hasta = arriba(destino);
    const auto nombre = "Cubo " + std::to_string(i + 1) + " a torre 1, nivel " + std::to_string(i + 1);

    if (actual != desde)
      etapas.emplace_back(recta(g, nombre + " · aproximación horizontal", actual, desde, casa[5], a.traslado));
    etapas.emplace_back(Contacto{cubo, dedos, true});
    etapas.emplace_back(recta(g, nombre + ": descenso de toma", desde, origen, casa[5], a.descenso));
    etapas.emplace_back(mover_pinza(nombre + ": cerrar pinza",
      g.resolver(origen, casa[5]), a.cierre, a.velocidad_pinza));
    etapas.emplace_back(Sujecion{cubo, true});
    etapas.emplace_back(recta(g, nombre + ": elevar", origen, desde, a.cierre, a.ascenso));
    etapas.emplace_back(Contacto{cubo, {"ground_plane"}, false});
    etapas.emplace_back(recta(g, nombre + ": trasladar en recta", desde, hasta, a.cierre, a.traslado));
    etapas.emplace_back(Contacto{cubo, {apoyo}, true});
    etapas.emplace_back(recta(g, nombre + ": descenso de colocación", hasta, destino, a.cierre, a.descenso));
    etapas.emplace_back(mover_pinza(nombre + ": abrir pinza",
      g.resolver(destino, a.cierre), casa[5], a.velocidad_pinza));
    etapas.emplace_back(Sujecion{cubo, false});
    etapas.emplace_back(recta(g, nombre + ": retirar", destino, hasta, casa[5], a.ascenso));
    etapas.emplace_back(Contacto{cubo, dedos, false});
    actual = hasta;
    apoyo = cubo;
  }
  etapas.emplace_back(articular("Regreso a HOME", "brazo", g.resolver(actual, casa[5]), casa));
  return etapas;
}
}  // namespace marc5_apilado

