# ============================================
# Proyecto: SafeDrop IA
# Archivo: main.py
# Objetivo: Capturar imagenes QR e IA y servirlas mediante HTTP (V3.7).
# Equipo: 09 - Alan Medina Rivas (23240426); Victor Hugo Ojeda Cabrera (23240390)
# Materia: Sistemas Programables - ISC TecNM Leon
# Semestre: ago-dic-2026
# ============================================

# Proyecto: SafeDrop | Equipo 09
# Archivo: main.py (ESP32-S3 CAM)
# Objetivo: Capturas QR e IA independientes por MQTT/HTTP; vista previa para encuadre.
# Integrantes: Alan Medina Rivas - 23240426; Victor Hugo Ojeda Cabrera - 23240390
# Sistemas Programables - ISC TecNM Leon | ago-dic-2026

import network
import socket
import time
import struct
import gc
import os

from camera import Camera, PixelFormat, FrameSize
from umqtt.simple import MQTTClient

# ==========================================
# SAFEDROP - ESP32-S3 CAM
# OV3660 + MQTT + INTERFAZ WEB
# VERSION 3.7 - LIBERACION TEMPRANA DEL BUFFER Y BMP EN RAM
# ==========================================

# Red local: credenciales solo en config.py privado, ignorado por Git.
from config import WIFI_SSID as WIFI_NOMBRE
from config import WIFI_PASSWORD as WIFI_CLAVE
from config import BROKER_IP as MQTT_BROKER
from config import MQTT_USER, MQTT_PASS

MQTT_PUERTO = 1883

# TOPICOS MQTT
TOPICO_CMD = b"safedrop/camara/cmd"
TOPICO_ESTADO = b"safedrop/camara/estado"
TOPICO_FOTO = b"safedrop/camara/foto"
TOPICO_IA = b"safedrop/camara/ia"

# CAMARA OV3660
ANCHO = 320
ALTO = 240
ANCHO_VISTA = 96
ALTO_VISTA = 72

# Tablas de conversion exacta: evitan divisiones por cada pixel.
COLOR5 = bytes([i * 255 // 31 for i in range(32)])
COLOR6 = bytes([i * 255 // 63 for i in range(64)])
# Tablas por byte: misma conversion RGB565 -> BGR888, menos operaciones.
ROJO_ALTO = bytes([COLOR5[i >> 3] for i in range(256)])
AZUL_BAJO = bytes([COLOR5[i & 31] for i in range(256)])
VERDE_ALTO = bytes([(i & 7) << 3 for i in range(256)])
VERDE_BAJO = bytes([i >> 5 for i in range(256)])

ARCHIVO_FOTO = "ultima_foto.bmp"
ARCHIVO_IA = "ultima_ia.bmp"

# TIEMPOS MQTT EN MILISEGUNDOS
INTERVALO_RECONEXION = 5000
INTERVALO_PING = 20000
HTTP_ESPERA_SOLICITUD_S = 3
HTTP_ESPERA_ENVIO_S = 15
HTTP_BLOQUE = 2048
HTTP_MAX_CABECERA = 8192

# VARIABLES GLOBALES
foto_pendiente = False
ia_pendiente = None
numero_foto = 0


# ==========================================
# CONEXION WIFI
# ==========================================

def conectar_wifi():
    wifi = network.WLAN(network.STA_IF)
    wifi.active(True)
    wifi.config(pm=network.WLAN.PM_NONE)


    if not wifi.isconnected():
        print("Conectando a WiFi...")
        wifi.connect(WIFI_NOMBRE, WIFI_CLAVE)

        for i in range(20):
            if wifi.isconnected():
                break
            time.sleep(1)

    if not wifi.isconnected():
        raise RuntimeError("No se pudo conectar a WiFi")

    ip = wifi.ifconfig()[0]

    print("WiFi conectado:", ip)

    return wifi


# ==========================================
# RECEPCION DE COMANDOS MQTT
# ==========================================

def recibir_mensaje(topico, mensaje):
    global foto_pendiente, ia_pendiente

    print("MQTT recibido:", topico, mensaje)

    if topico == TOPICO_CMD:
        if mensaje.strip().upper() == b"FOTO":

            foto_pendiente = True

            print("Orden FOTO recibida")
        elif mensaje.startswith(b"IA:"):
            identificador = mensaje[3:]
            if len(identificador) == 12 and all(c in b"0123456789abcdef" for c in identificador):
                ia_pendiente = identificador
                print("Orden IA recibida:", identificador)


# ==========================================
# CREAR CONEXION MQTT
# ==========================================

def conectar_mqtt():
    print("Conectando a MQTT...")

    cliente = MQTTClient(
        b"safedrop_camara_s3",
        MQTT_BROKER,
        port=MQTT_PUERTO,
        user=MQTT_USER,
        password=MQTT_PASS,
        keepalive=60
    )

    cliente.set_callback(recibir_mensaje)

    # El broker notificara si la conexion
    # se pierde inesperadamente.
    cliente.set_last_will(
        TOPICO_ESTADO,
        b"DESCONECTADA",
        retain=True
    )

    cliente.connect()
    cliente.subscribe(TOPICO_CMD)

    cliente.publish(
        TOPICO_ESTADO,
        b"CONECTADA",
        retain=True
    )

    print("MQTT conectado")
    print("Suscrito a:", TOPICO_CMD)

    return cliente


# ==========================================
# CAPTURAR Y GUARDAR FOTOGRAFIA
# ==========================================

def crear_bmp_completo(raw):
    # raw es una copia independiente; el buffer DMA ya fue liberado.
    if len(raw) != ANCHO * ALTO * 2:
        raise ValueError("Fotograma incompleto")
    paso = (ANCHO * 3 + 3) & ~3
    tamano = paso * ALTO
    bmp = bytearray(54 + tamano)
    bmp[:14] = struct.pack("<2sIHHI", b"BM", len(bmp), 0, 0, 54)
    bmp[14:54] = struct.pack("<IiiHHIIiiII", 40, ANCHO, -ALTO, 1, 24,
                             0, tamano, 2835, 2835, 0, 0)
    rojo, azul = ROJO_ALTO, AZUL_BAJO
    verde_a, verde_b, verde = VERDE_ALTO, VERDE_BAJO, COLOR6
    # Conversión lineal, sin crear 240 objetos de fila ni escribir flash
    # mientras el fotograma esta en uso. Se conserva la orientacion.
    origen = 0
    for y in range(ALTO):
        k = 54 + y * paso
        for x in range(ANCHO):
            a = raw[origen]
            b = raw[origen + 1]
            bmp[k] = azul[b]
            bmp[k + 1] = verde[verde_a[a] | verde_b[b]]
            bmp[k + 2] = rojo[a]
            origen += 2
            k += 3
    return bmp


def guardar_fotografia(cam, ruta=ARCHIVO_FOTO):
    global numero_foto
    print("Capturando fotografia...", ruta)
    foto = None
    inicio = time.ticks_ms()
    try:
        foto = cam.capture()
        fin_captura = time.ticks_ms()
        if foto is None:
            raise ValueError("Camara sin fotograma")
        if len(foto) != ANCHO * ALTO * 2:
            raise ValueError("Tamano incorrecto: {} bytes".format(len(foto)))
        # bytearray crea una copia real incluso si capture devuelve memoryview.
        raw = bytearray(foto)
        fin_copia = time.ticks_ms()
    except Exception as error:
        print("Error de captura/copia:", repr(error))
        return False
    finally:
        if foto is not None:
            liberar_foto(cam)
            del foto
    fin_liberacion = time.ticks_ms()
    print("Foto ms: captura", time.ticks_diff(fin_captura, inicio),
          "copia", time.ticks_diff(fin_copia, fin_captura),
          "liberacion", time.ticks_diff(fin_liberacion, fin_copia))
    try:
        # ~384 KB para RGB565 + BMP completo (QVGA). La placa tiene PSRAM.
        gc.collect()
        inicio_conversion = time.ticks_ms()
        bmp = crear_bmp_completo(raw)
        del raw
        fin_conversion = time.ticks_ms()
        # Una escritura grande en vez de 240 escrituras por fila.
        with open(ruta, "wb") as archivo:
            escritos = archivo.write(bmp)
            if escritos != len(bmp):
                raise OSError("Escritura BMP incompleta")
        if os.stat(ruta)[6] != len(bmp):
            raise OSError("Tamano BMP guardado incorrecto")
        fin_guardado = time.ticks_ms()
        del bmp
        print("Foto ms: conversion", time.ticks_diff(fin_conversion, inicio_conversion),
              "guardado", time.ticks_diff(fin_guardado, fin_conversion),
              "total", time.ticks_diff(fin_guardado, inicio))
    except Exception as error:
        print("Error al convertir/guardar foto:", repr(error))
        return False
    finally:
        gc.collect()
    if ruta != ARCHIVO_IA:
        numero_foto += 1
    print("Fotografia guardada:", ruta)
    print("Numero de foto:", numero_foto)
    return True


# ==========================================
# PAGINA WEB SAFEDROP
# ==========================================

def liberar_foto(cam):
    try:
        cam.free_buffer()
    except Exception as error:
        print("Aviso al liberar buffer:", repr(error))


def crear_bmp_vista(foto):
    # Vista previa 96 x 72, BMP de 24 bits sin reducir la paleta RGB565.
    # Misma conversion y orientacion que la fotografia QR de 320 x 240.
    if len(foto) != ANCHO * ALTO * 2:
        raise ValueError("Fotograma incompleto")
    w, h = ANCHO_VISTA, ALTO_VISTA
    paso = (w * 3 + 3) & ~3
    offset = 54
    tamano = paso * h
    bmp = bytearray(offset + tamano)
    bmp[:14] = struct.pack("<2sIHHI", b"BM", len(bmp), 0, 0, offset)
    bmp[14:54] = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 24, 0,
                             tamano, 2835, 2835, 0, 0)
    for y in range(h):
        origen = (y * ALTO // h) * ANCHO * 2
        destino = offset + y * paso
        for x in range(w):
            p = origen + (x * ANCHO // w) * 2
            valor = ((foto[p] & 0xFF) << 8) | (foto[p + 1] & 0xFF)
            k = destino + x * 3
            bmp[k] = COLOR5[valor & 31]
            bmp[k + 1] = COLOR6[(valor >> 5) & 63]
            bmp[k + 2] = COLOR5[(valor >> 11) & 31]
    return bmp


def enviar_vista(cliente, cam):
    # La vista NO escribe ultima_foto.bmp, NO incrementa numero_foto
    # y NO publica safedrop/camara/foto. Solo sirve para encuadrar.
    foto = None
    inicio = time.ticks_ms()
    try:
        foto = cam.capture()
        if foto is None:
            raise ValueError("Camara sin fotograma")
        fin_captura = time.ticks_ms()
        bmp = crear_bmp_vista(foto)
        fin_conversion = time.ticks_ms()
    except Exception as error:
        print("Vista previa no disponible:", repr(error))
        enviar_error(cliente, "503 Service Unavailable")
        return
    finally:
        if foto is not None:
            liberar_foto(cam)
            del foto
    cabecera = ("HTTP/1.0 200 OK\r\nContent-Type: image/bmp\r\n"
                "Content-Length: {}\r\nCache-Control: no-store\r\n"
                "Connection: close\r\n\r\n").format(len(bmp))
    enviar_bytes(cliente, cabecera.encode())
    inicio_envio = time.ticks_ms()
    enviar_bytes(cliente, bmp)
    print("Vista ms: captura", time.ticks_diff(fin_captura, inicio),
          "conversion", time.ticks_diff(fin_conversion, fin_captura),
          "envio", time.ticks_diff(time.ticks_ms(), inicio_envio))


PAGINA_WEB = """<!DOCTYPE html>
<html lang="es"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SafeDrop - Camara en vivo</title><style>
*{box-sizing:border-box}body{background:#101827;color:#f8fafc;font-family:Arial,sans-serif;text-align:center;margin:0;padding:24px 12px}h1{color:#38bdf8;margin:8px}p{line-height:1.5}.panel{max-width:720px;margin:20px auto;padding:20px;background:#1e293b;border-radius:16px}.visor{position:relative;width:100%;max-width:640px;margin:auto;aspect-ratio:4/3;background:#000;border:2px solid #38bdf8;border-radius:10px;overflow:hidden}.visor img{width:100%;height:100%;object-fit:contain;image-rendering:auto}.guia{position:absolute;left:25%;right:25%;top:17%;bottom:17%;border:2px dashed #4ade80;pointer-events:none}.guia:before{content:'+';position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);color:#4ade80;font-size:26px}.estado{color:#4ade80;min-height:48px}button,a.boton{display:inline-block;border:0;border-radius:8px;padding:13px 18px;margin:5px;color:#101827;background:#38bdf8;font-weight:bold;font-size:16px;cursor:pointer;text-decoration:none}button.secundario,a.boton{background:#cbd5e1}button:disabled{opacity:.5;cursor:default}.nota{color:#cbd5e1;font-size:13px}
</style></head><body><h1>SafeDrop</h1><p>Camara - vista previa continua</p><div class="panel">
<p id="estado" class="estado" role="status">Iniciando vista previa...</p><div class="visor"><img id="foto" alt="Vista previa de la camara"><div class="guia"></div></div>
<p class="nota">Centra el QR completo dentro de la guia, sin reflejos y sin moverlo.</p>
<button id="capturar" disabled>Tomar fotografia QR</button><button id="alternar" class="secundario">Pausar vista previa</button><br>
<a id="ver" class="boton" href="/foto.bmp" target="_blank" rel="noopener" style="display:none">Ver ultima foto completa</a>
<p class="nota">Vista previa 96 x 72 | Captura QR 320 x 240 | MQTT</p><p class="nota">La vista previa no solicita autorizaciones. Al capturar, queda pausada para que Python descargue la foto.</p></div>
<script>
const img=document.getElementById('foto'), estado=document.getElementById('estado'), boton=document.getElementById('capturar'), alternar=document.getElementById('alternar'), ver=document.getElementById('ver');
let activo=true, capturando=false, pendiente=null, temporizador=null, objeto=null, fallos=0;
function mostrar(texto){estado.textContent=texto;}
function controles(){alternar.textContent=activo?'Pausar vista previa':'Reanudar vista previa'; alternar.disabled=capturando; boton.disabled=capturando; ver.style.display=activo||capturando?'none':'inline-block';}
async function descargar(ruta, limite, comoImagen){
  const control=new AbortController();
  const reloj=setTimeout(()=>control.abort(),limite);
  try{
    const r=await fetch(ruta,{cache:'no-store',signal:control.signal});
    if(!r.ok)throw Error('HTTP '+r.status);
    return comoImagen?await r.blob():await r.text();
  }finally{clearTimeout(reloj);}
}
function solicitar(){
  if(!activo||capturando||pendiente)return;
  if(document.hidden){temporizador=setTimeout(solicitar,1500);return;}
  pendiente=(async()=>{
    const inicio=Date.now();
    try{
      const b=await descargar('/vista.bmp?t='+Date.now(),25000,true);
      if(b.size!==20790)throw Error('Imagen incompleta');
      const u=URL.createObjectURL(b); img.src=u;
      if(objeto)URL.revokeObjectURL(objeto); objeto=u; fallos=0;
      if(activo)mostrar('Vista previa activa - imagen en '+((Date.now()-inicio)/1000).toFixed(1)+' s');
    }catch(e){
      fallos++;
      if(activo){
        if(fallos>=3){activo=false; mostrar('Vista previa pausada tras 3 fallos. Reanuda cuando quieras o toma una foto QR.');}
        else mostrar('Vista previa interrumpida; reintento '+fallos+'/3');
      }
    }finally{
      pendiente=null; controles();
      if(activo&&!capturando)temporizador=setTimeout(solicitar,fallos?5000:1000);
    }
  })();
}
function pausar(){activo=false; clearTimeout(temporizador); controles();}
alternar.onclick=async()=>{if(activo){pausar(); mostrar('Vista previa pausada');}else{activo=true; fallos=0; mostrar('Reanudando vista previa...'); controles(); solicitar();}};
boton.onclick=async()=>{
  if(capturando)return; capturando=true; pausar(); mostrar('Tomando fotografia... manten el QR quieto');
  try{if(pendiente)await pendiente; await descargar('/capturar?t='+Date.now(),60000,false); mostrar('Fotografia capturada. Espera el resultado de Python antes de reanudar la vista previa.');}
  catch(e){mostrar('No se pudo confirmar la captura. Revisa Thonny antes de repetir.');}
  finally{capturando=false; controles();}
};
controles(); solicitar();
</script></body></html>"""


# ==========================================
# RESPUESTAS HTTP
# ==========================================

def recibir_solicitud(cliente):
    # Los navegadores pueden abrir conexiones anticipadas sin enviar datos.
    # Limitar la espera de cabecera para no bloquear la vista ni MQTT.
    inicio = time.ticks_ms()
    datos = bytearray()
    cliente.settimeout(HTTP_ESPERA_SOLICITUD_S)
    while bytes(datos).find(b"\r\n\r\n") < 0:
        if time.ticks_diff(time.ticks_ms(), inicio) >= HTTP_ESPERA_SOLICITUD_S * 1000:
            raise OSError("Tiempo agotado leyendo cabecera")
        bloque = cliente.recv(1024)
        if not bloque:
            return None
        datos.extend(bloque)
        if len(datos) > HTTP_MAX_CABECERA:
            raise ValueError("Cabecera demasiado grande")
    return bytes(datos).split(b"\r\n", 1)[0]


def enviar_bytes(cliente, datos):
    # Enviar bloques pequenos y comprobar escrituras parciales.
    vista = memoryview(datos)
    total = 0
    try:
        while total < len(vista):
            enviados = cliente.send(vista[total:total + HTTP_BLOQUE])
            if not enviados:
                raise OSError("Socket cerrado durante envio")
            total += enviados
    except Exception as error:
        print("HTTP envio incompleto:", total, "de", len(vista), "bytes", repr(error))
        raise


def enviar_texto(cliente, contenido, tipo):
    datos = contenido.encode("utf-8")

    cabecera = (
        "HTTP/1.0 200 OK\r\n"
        "Content-Type: {}\r\n"
        "Content-Length: {}\r\n"
        "Cache-Control: no-store\r\n"
        "Connection: close\r\n\r\n"
    ).format(tipo, len(datos))

    enviar_bytes(cliente, cabecera.encode())
    enviar_bytes(cliente, datos)


def enviar_error(cliente, codigo):
    respuesta = (
        "HTTP/1.0 {}\r\n"
        "Content-Length: 0\r\n"
        "Connection: close\r\n\r\n"
    ).format(codigo)

    enviar_bytes(cliente, respuesta.encode())


def enviar_archivo(cliente, ruta=ARCHIVO_FOTO):
    try:
        archivo = open(ruta, "rb")

    except OSError:
        enviar_error(cliente, "404 Not Found")
        return

    inicio_envio = time.ticks_ms()
    try:
        tamano = os.stat(ruta)[6]

        cabecera = (
            "HTTP/1.0 200 OK\r\n"
            "Content-Type: image/bmp\r\n"
            "Content-Length: {}\r\n"
            "Cache-Control: no-store\r\n"
            "Connection: close\r\n\r\n"
        ).format(tamano)

        enviar_bytes(cliente, cabecera.encode())

        while True:
            bloque = archivo.read(2048)

            if not bloque:
                break

            enviar_bytes(cliente, bloque)

        print("Foto HTTP:", ruta, tamano, "bytes; envio",
              time.ticks_diff(time.ticks_ms(), inicio_envio), "ms")

    finally:
        archivo.close()


# ==========================================
# PROGRAMA PRINCIPAL
# ==========================================

def main():
    global foto_pendiente, ia_pendiente

    cam = None
    mqtt = None
    servidor = None

    aviso_pendiente = False
    ia_guardada = None
    aviso_ia = None

    ultimo_intento_mqtt = time.ticks_ms()
    ultimo_ping = time.ticks_ms()
    ultimo_intento_wifi = time.ticks_ms()

    print("==============================")
    print(" SAFEDROP CAMARA MQTT + WEB V3.7")
    print("==============================")

    try:

        # ----------------------------------
        # WIFI
        # ----------------------------------

        wifi = conectar_wifi()

        ip = wifi.ifconfig()[0]

        # ----------------------------------
        # CAMARA
        # ----------------------------------

        cam = Camera(
            pixel_format=PixelFormat.RGB565,
            frame_size=FrameSize.QVGA
        )

        cam.set_colorbar(0)

        gc.collect()
        print("RAM libre antes de iniciar MQTT:", gc.mem_free(), "bytes")
        print("Sensor:", cam.get_sensor_name())

        print(
            "Resolucion:",
            cam.get_pixel_width(),
            "x",
            cam.get_pixel_height()
        )

        # ----------------------------------
        # MQTT
        # ----------------------------------

        try:
            mqtt = conectar_mqtt()
        except Exception as e:
            print("MQTT inicial no disponible:", repr(e))
            mqtt = None

        ultimo_intento_mqtt = time.ticks_ms()
        ultimo_ping = time.ticks_ms()

        # ----------------------------------
        # SERVIDOR WEB
        # ----------------------------------

        servidor = socket.socket()

        servidor.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_REUSEADDR,
            1
        )

        servidor.bind(("0.0.0.0", 80))
        servidor.listen(2)
        servidor.settimeout(0.2)

        print("Servidor web listo")
        print("http://" + ip)

        print("Esperando ordenes FOTO / IA...")

        # ----------------------------------
        # BUCLE PRINCIPAL
        # ----------------------------------

        while True:

            ahora = time.ticks_ms()

            # Reconectar WiFi sin detener permanentemente el servidor.
            if not wifi.isconnected():
                if time.ticks_diff(ahora, ultimo_intento_wifi) >= INTERVALO_RECONEXION:
                    ultimo_intento_wifi = ahora
                    try:
                        wifi.connect(WIFI_NOMBRE, WIFI_CLAVE)
                    except Exception as e:
                        print("WiFi: reconexion pendiente", repr(e))
                if mqtt is not None:
                    try:
                        mqtt.disconnect()
                    except Exception:
                        pass
                    mqtt = None
                    ultimo_intento_mqtt = ahora
            elif ip != wifi.ifconfig()[0]:
                ip = wifi.ifconfig()[0]

            # =================================
            # REVISAR MQTT
            # =================================

            if mqtt is not None:

                try:
                    mqtt.check_msg()

                    # PING PERIODICO
                    if time.ticks_diff(
                        ahora, ultimo_ping
                    ) >= INTERVALO_PING:

                        mqtt.ping()
                        ultimo_ping = ahora

                except OSError as e:

                    print(
                        "Error de conexion MQTT:",
                        repr(e)
                    )

                    try:
                        mqtt.disconnect()
                    except Exception:
                        pass

                    mqtt = None
                    ultimo_intento_mqtt = ahora

            # =================================
            # RECONECTAR MQTT
            # =================================

            if mqtt is None:

                if time.ticks_diff(
                    ahora,
                    ultimo_intento_mqtt
                ) >= INTERVALO_RECONEXION:

                    ultimo_intento_mqtt = ahora

                    if wifi.isconnected():

                        try:
                            mqtt = conectar_mqtt()

                            ultimo_ping = (
                                time.ticks_ms()
                            )

                            print(
                                "MQTT recuperado correctamente"
                            )

                        except Exception as e:

                            print(
                                "Reconexion pendiente:",
                                repr(e)
                            )

                            mqtt = None

                    else:
                        print("WiFi desconectado")

            # =================================
            # FOTO SOLICITADA POR MQTT
            # =================================

            if foto_pendiente:

                foto_pendiente = False

                if guardar_fotografia(cam):
                    aviso_pendiente = True

            # =================================
            # PUBLICAR URL DE FOTO
            # =================================

            if aviso_pendiente and mqtt is not None:

                try:
                    url = (
                        "http://" + ip + "/foto.bmp"
                    )

                    mqtt.publish(
                        TOPICO_FOTO,
                        url.encode()
                    )

                    print("URL publicada:", url)

                    aviso_pendiente = False

                except OSError as e:

                    print(
                        "Error al publicar foto:",
                        repr(e)
                    )

                    try:
                        mqtt.disconnect()
                    except Exception:
                        pass

                    mqtt = None
                    ultimo_intento_mqtt = (
                        time.ticks_ms()
                    )

            # IA independiente: el QR conserva prioridad sobre la captura IA.
            if (ia_pendiente is not None and mqtt is not None
                    and not aviso_pendiente and not foto_pendiente):
                identificador = ia_pendiente
                ia_pendiente = None
                ia_guardada = None
                aviso_ia = None
                if guardar_fotografia(cam, ARCHIVO_IA):
                    ia_guardada = identificador
                    aviso_ia = identificador
            if aviso_ia is not None and mqtt is not None:
                try:
                    url = "http://" + ip + "/ia/" + aviso_ia.decode() + ".bmp"
                    mqtt.publish(TOPICO_IA, url.encode())
                    print("URL IA publicada:", url)
                    aviso_ia = None
                except OSError as e:
                    print("Error al publicar IA:", repr(e))
                    try:
                        mqtt.disconnect()
                    except Exception:
                        pass
                    mqtt = None
                    ultimo_intento_mqtt = time.ticks_ms()

            # =================================
            # ATENDER NAVEGADOR
            # =================================

            try:
                cliente, direccion = servidor.accept()

            except OSError:
                continue

            ruta = b"(sin ruta)"
            fase_http = "recibir solicitud"
            inicio_http = time.ticks_ms()
            try:
                solicitud = recibir_solicitud(cliente)

                if not solicitud:
                    continue

                partes = solicitud.split(b" ")

                if len(partes) < 2:
                    continue

                ruta = partes[1].split(b"?")[0]
                fase_http = "atender ruta"
                cliente.settimeout(HTTP_ESPERA_ENVIO_S)
                if partes[0] != b"GET":
                    enviar_error(cliente, "405 Method Not Allowed")
                    continue

                # PAGINA PRINCIPAL
                if ruta == b"/":

                    enviar_texto(
                        cliente,
                        PAGINA_WEB,
                        "text/html; charset=utf-8"
                    )

                # VISTA PREVIA LIGERA, SIN PUBLICACION MQTT
                elif ruta == b"/vista.bmp":
                    fase_http = "vista previa"
                    enviar_vista(cliente, cam)

                # MOSTRAR FOTO
                elif ruta == b"/foto.bmp":

                    fase_http = "envio foto QR"
                    enviar_archivo(cliente)

                elif ruta.startswith(b"/ia/"):
                    fase_http = "envio foto IA"
                    if ia_guardada is not None and ruta == b"/ia/" + ia_guardada + b".bmp":
                        enviar_archivo(cliente, ARCHIVO_IA)
                    else:
                        enviar_error(cliente, "404 Not Found")

                # CONSULTAR ESTADO
                elif ruta == b"/estado":

                    estado = (
                        '{"numero":%d}' % numero_foto
                    )

                    enviar_texto(
                        cliente,
                        estado,
                        "application/json"
                    )

                # CAPTURAR DESDE EL BOTON WEB
                elif ruta == b"/capturar":

                    fase_http = "captura QR"
                    if guardar_fotografia(cam):

                        aviso_pendiente = True

                        enviar_texto(
                            cliente,
                            "OK",
                            "text/plain"
                        )

                    else:

                        enviar_error(
                            cliente,
                            "503 Service Unavailable"
                        )

                else:

                    enviar_error(
                        cliente,
                        "404 Not Found"
                    )

            except Exception as e:

                print("Error HTTP:", fase_http, ruta,
                      time.ticks_diff(time.ticks_ms(), inicio_http), "ms", repr(e))

            finally:

                cliente.close()
                gc.collect()

    except KeyboardInterrupt:

        print("Programa detenido por usuario")

    except Exception as e:

        print("Error general:", repr(e))

    finally:

        if servidor is not None:
            servidor.close()

        if mqtt is not None:

            try:

                mqtt.publish(
                    TOPICO_ESTADO,
                    b"DESCONECTADA",
                    retain=True
                )

                mqtt.disconnect()

            except Exception:
                pass

        if cam is not None:
            cam.deinit()

        gc.collect()

        print("Recursos liberados")


# ==========================================
# INICIO DEL PROGRAMA
# ==========================================

main()
