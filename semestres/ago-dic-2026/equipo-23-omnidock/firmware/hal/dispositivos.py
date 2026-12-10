# ===========================================================================
# Proyecto: OmniDock - Alcancía Inteligente
# Archivo:  dispositivos.py
# Objetivo: Capa HAL orientada a objetos para sensores y actuadores.
# Equipo:   Israel Domínguez Zendejas (23240380),
#           Jesús Fernández Olmos (23240357),
#           Emilio Uriel Rocha Manzano (23240356)
# Materia:  Sistemas Programables - ISC TecNM León
# Semestre: ago-dic-2026
# ===========================================================================

from machine import Pin, PWM, UART, ADC
import time

class SensorDigital:
    """Entrada digital, o analógica con umbral (umbral_v) para la barrera de la ranura.

    En modo analógico mide el voltaje de reposo al arrancar y pone el umbral un margen
    arriba: margen = el mayor entre margen_min_v y 4 veces el ruido medido. Con la
    barrera de billetes (libre ~0.8 V, con billete ~2.6 V) un margen de 0.90 V deja
    fuera el ruido y los cambios de luz y sigue detectando cualquier billete.
    """
    def __init__(self, pin_num, pull_up=True, activo_bajo=True, debounce_ms=250, umbral_v=None, margen_min_v=0.30):
        modo_pull = Pin.PULL_UP if pull_up else None
        self.pin = Pin(pin_num, Pin.IN, modo_pull)
        self.activo_bajo = activo_bajo
        self.debounce_ms = debounce_ms
        self.umbral_v = umbral_v
        self.v_base = 0.0
        self.margen_v = margen_min_v
        self.margen_min_v = margen_min_v
        self._aciertos = 0
        self.adc = None
        if umbral_v is not None:
            try:
                self.adc = ADC(self.pin)
                self.adc.atten(ADC.ATTN_11DB)
                self.recalibrar()
            except Exception:
                self.adc = None
        self.ultimo_disparo = 0

    def recalibrar(self):
        if self.adc is None:
            return
        lecturas = []
        for _ in range(12):
            lecturas.append(self.voltaje())
            time.sleep_ms(15)
        self.v_base = sum(lecturas) / len(lecturas)
        ruido = max(lecturas) - min(lecturas)
        if self.v_base < 3.10:
            self.margen_v = max(self.margen_min_v, ruido * 4.0)
            self.umbral_v = min(3.22, round(self.v_base + self.margen_v, 4))
            print(f"[SENSOR] Reposo={self.v_base:.3f} V (ruido={ruido*1000:.1f} mV) -> Umbral={self.umbral_v:.3f} V (+{self.margen_v*1000:.1f} mV)")
        else:
            print(f"[SENSOR] OJO: mide {self.v_base:.3f} V (revisa que su LED IR apunte al receptor)")

    def voltaje(self):
        if self.adc is not None:
            suma = 0
            for _ in range(64):
                suma += self.adc.read()
            return (suma / 64.0) * 3.3 / 4095
        return 3.3 if self.pin.value() else 0.0

    def estado_crudo(self):
        if self.adc is not None and self.umbral_v is not None:
            if self.voltaje() >= self.umbral_v:
                self._aciertos = min(3, self._aciertos + 1)
            else:
                self._aciertos = 0
            return 1 if self._aciertos >= 2 else 0
        return self.pin.value()

    def detectando(self):
        lectura = self.estado_crudo()
        return (lectura == 0) if self.activo_bajo else (lectura == 1)

    def activo(self):
        if self.detectando():
            ahora = time.ticks_ms()
            if time.ticks_diff(ahora, self.ultimo_disparo) > self.debounce_ms:
                self.ultimo_disparo = ahora
                return True
        return False

class RampaBarreras:
    """Riel con 4 ventanas (una por moneda) y 4 barreras infrarrojas entre ellas.

    Las barreras están entre las ventanas, así que el valor se sabe por la última
    barrera que cortó la moneda antes de caer:
        solo la 0 -> $1 | hasta la 1 -> $2 | hasta la 2 -> $5 | hasta la 3 -> $10

    Cada moneda cruza barreras mientras rueda y se cuenta cuando ya NO llega a la
    siguiente: eso quiere decir que cayó por la ventana que sigue. Si varias monedas
    vienen seguidas, cada cruce se le da a la más adelantada que aún no pasaba por ahí.

    Circuito probado en hardware:
    - Emisor LED IR 5 mm (cápsula negra) con 100 ohm a 3.3 V y cátodo a GND (frente).
    - Receptor fototransistor 3 mm (cápsula transparente) con 100 kohm de 3.3 V al GPIO
      y emisor a GND (atrás), sin PULL_UP interno.
    Haz libre = 0 (~0.02 V), haz cortado = 1 (~2.81 V, cortado_en_alto=True).

    Los tiempos van en MICROsegundos: una moneda rodando tapa el haz solo 0.8-4 ms
    (medido en la alcancía), y con milisegundos esos pulsos se perdían.
    """
    VALORES = (1, 2, 5, 10)
    REBOTE_US = 40000              # un hueco más corto que esto es la misma moneda (rebote)
    MINIMO_US = 500                # un corte de menos de 0.5 ms es ruido eléctrico
    MAX_EVENTOS = 64
    ATORO_MS = 5000

    def __init__(self, pines, espera_ms=1200, cortado_en_alto=True):
        self.espera_ms = espera_ms
        self.eventos = []      # (barrera, cortado, tiempo), los llena la interrupción
        self.monedas = []      # [última barrera, tiempo], de la más vieja a la más nueva
        self.listas = []       # valores ya decididos
        self.cortado = [False] * 4
        self.t_libre = [None] * 4
        self.t_corte = [0] * 4
        self.avisado = [False] * 4
        self._nivel = 1 if cortado_en_alto else 0
        self._pines = []
        for i, num in enumerate(pines):
            pin = Pin(num, Pin.IN)  # pull-up externo de 100 kohm
            self._pines.append(pin)
            if self.leer(i):
                print("[MONEDAS] OJO: la barrera", i, "(GPIO", num, ") no ve su LED. Revisa LED, receptor y cables.")
            pin.irq(trigger=Pin.IRQ_FALLING | Pin.IRQ_RISING, handler=self._crear_handler(i))

    def leer(self, i):
        """True si el haz i está cortado en este momento."""
        return self._pines[i].value() == self._nivel

    def _crear_handler(self, i):
        def handler(pin):
            if len(self.eventos) < self.MAX_EVENTOS:
                self.eventos.append((i, pin.value() == self._nivel, time.ticks_us()))
        return handler

    def _cruce(self, i, t):
        if i == 0:
            self.monedas.append([0, t])
            return
        # la moneda más adelantada que todavía no llegaba a esta barrera
        candidata = None
        for m in self.monedas:
            if m[0] < i and (candidata is None or m[0] > candidata[0]):
                candidata = m
        if candidata is None:
            # la moneda pasó tan rápido por las primeras barreras que no se vio:
            # se cuenta desde aquí (lo importante es la ÚLTIMA barrera que cruza)
            candidata = [i, t]
            self.monedas.append(candidata)
        candidata[0] = i
        candidata[1] = t
        if i == 3:
            self._terminar(candidata)

    def _terminar(self, m):
        self.monedas.remove(m)
        self.listas.append(self.VALORES[m[0]])

    def _vencer(self, ahora):
        """Decide las monedas que ya no llegaron a la siguiente barrera: cayeron."""
        for m in list(self.monedas):
            if self.cortado[m[0]]:
                continue  # sigue tapando su barrera
            if any(self.cortado[j] for j in range(m[0] + 1, 4)):
                continue  # puede ser ella misma cruzando la siguiente, todavía sin salir
            if time.ticks_diff(ahora, m[1]) > self.espera_ms * 1000:
                self._terminar(m)

    def _evento(self, i, cortado, t):
        self._vencer(t)
        if cortado:
            if not self.cortado[i]:
                self.cortado[i] = True
                self.t_corte[i] = t
                self.avisado[i] = False
            return
        # el cruce se cuenta al SALIR del haz: así se filtran rebotes y ruido
        ini = self.t_corte[i] if self.cortado[i] else None  # None: solo se vio el final
        self.cortado[i] = False
        libre, self.t_libre[i] = self.t_libre[i], t
        corto = ini is not None and time.ticks_diff(t, ini) < self.MINIMO_US
        pegado = libre is not None and time.ticks_diff(t if ini is None else ini, libre) <= self.REBOTE_US
        if not corto and not pegado:
            self._cruce(i, t)
        for m in self.monedas:  # la espera cuenta desde que la moneda salió del haz
            if m[0] == i:
                m[1] = t

    def leer_moneda(self):
        """Devuelve el valor de la siguiente moneda ya clasificada, o None."""
        ahora = time.ticks_us()  # antes de vaciar la fila: lo que llegue después es más nuevo
        while self.eventos:
            self._evento(*self.eventos.pop(0))
        self._vencer(ahora)
        for i in range(4):
            if self.cortado[i] and not self.avisado[i] and time.ticks_diff(ahora, self.t_corte[i]) > self.ATORO_MS * 1000:
                self.avisado[i] = True
                print("[MONEDAS] Posible moneda atorada en la barrera", i)
        if self.listas:
            return self.listas.pop(0)
        return None

class ServoSeguro:
    def __init__(self, pin_num=2, duty_cerrado=77, duty_abierto=26):
        self.pwm = PWM(Pin(pin_num), freq=50)
        self.duty_cerrado = duty_cerrado
        self.duty_abierto = duty_abierto
        self.abierto = False
        self.cerrar()

    def abrir(self):
        self.pwm.duty(self.duty_abierto)  # ~0 grados (sentido invertido)
        time.sleep_ms(450)
        self.pwm.duty(0)                   # apaga corriente del motor tras girar (0 mA en reposo)
        self.abierto = True

    def cerrar(self):
        self.pwm.duty(self.duty_cerrado)  # ~90 grados (sentido invertido)
        time.sleep_ms(450)
        self.pwm.duty(0)                   # apaga corriente del motor tras girar (0 mA en reposo)
        self.abierto = False

class MotorTraccion:
    def __init__(self, pin_in1=18, pin_in2=19, pin_ena=21):
        self.in1 = Pin(pin_in1, Pin.OUT)
        self.in2 = Pin(pin_in2, Pin.OUT)
        try:
            PWM(Pin(pin_ena)).deinit()
        except Exception:
            pass
        self.ena = Pin(pin_ena, Pin.OUT)
        self.detener()

    def arrastrar_billete(self, velocidad=1023):
        self.in1.value(1)
        self.in2.value(0)
        self.ena.value(1 if velocidad > 0 else 0)

    def expulsar_billete(self, velocidad=1023):
        self.in1.value(0)
        self.in2.value(1)
        self.ena.value(1 if velocidad > 0 else 0)

    def detener(self):
        self.ena.value(0)
        self.in1.value(0)
        self.in2.value(0)

class ReproductorDFPlayer:
    DURACION_DEFAULT_MS = 1500  # para una pista de la que no se sabe cuánto dura

    def __init__(self, uart_id=1, tx_pin=27, rx_pin=25):
        self.uart = UART(uart_id, baudrate=9600, tx=tx_pin, rx=rx_pin)
        self._cola = []           # [(pista, ms)] que faltan por sonar
        self._siguiente_en = 0    # ticks_ms en que termina la pista que suena
        time.sleep(0.3)
        self.definir_volumen(26)

    def _enviar_trama(self, cmd, param1=0, param2=0):
        version = 0xFF
        longitud = 0x06
        feedback = 0x00
        checksum = -(version + longitud + cmd + feedback + param1 + param2) & 0xFFFF
        trama = bytearray([
            0x7E, version, longitud, cmd, feedback,
            param1, param2, (checksum >> 8) & 0xFF, checksum & 0xFF, 0xEF
        ])
        self.uart.write(trama)
        time.sleep_ms(12)

    def definir_volumen(self, nivel=25):
        nivel = max(0, min(30, nivel))
        self._enviar_trama(0x06, 0x00, nivel)

    def reproducir_pista(self, numero_pista):
        """Reproduce /mp3/000N.mp3 por su NOMBRE (comando 0x12).
        El comando 0x03 tocaba el N-ésimo archivo en el orden en que se copiaron
        a la microSD, así que un audio podía sonar en lugar de otro."""
        self._cola = []
        self._tocar(numero_pista)

    def _tocar(self, numero_pista):
        self._enviar_trama(0x12, (numero_pista >> 8) & 0xFF, numero_pista & 0xFF)

    def reproducir_secuencia(self, pistas, duraciones_ms=None):
        """Toca varias pistas seguidas (p. ej. "Retiraste" + "quinientos" + "treinta" + "pesos").
        Se avanza por tiempo: el DFPlayer de la alcancía no avisa por UART cuando termina.
        duraciones_ms las calcula el servidor midiendo cada MP3.
        Hay que llamar a atender() en cada vuelta del programa para que avance."""
        duraciones_ms = duraciones_ms or []
        self._cola = [(int(p), int(duraciones_ms[i]) if i < len(duraciones_ms) else self.DURACION_DEFAULT_MS)
                      for i, p in enumerate(pistas) if int(p) > 0]
        if self._cola:
            self._siguiente()

    def _siguiente(self):
        pista, ms = self._cola.pop(0)
        self._tocar(pista)
        self._siguiente_en = time.ticks_add(time.ticks_ms(), ms)

    def atender(self):
        if self._cola and time.ticks_diff(time.ticks_ms(), self._siguiente_en) >= 0:
            self._siguiente()

class LectorHuellaAS608:
    """Lector AS608. Cada respuesta se espera COMPLETA (encabezado + largo): con una
    espera fija llegaba tarde o cortada y parecía que nunca había dedo.

    Para que reconozca mejor:
      - Cada usuario (ID 1 a 99) se guarda con TOMAS plantillas del mismo dedo en
        distintas posiciones: ID, ID+100 e ID+200. Al buscar, cualquiera que coincida
        cuenta como ese usuario (se devuelve ID % 100).
      - Nivel de seguridad 2 de 5 (el de fábrica es 3): tolera dedos chuecos o secos.
      - Solo niega el acceso si 3 fotos bien tomadas seguidas no coinciden con nadie."""

    TOMAS = 3            # plantillas por usuario
    SALTO_ID = 100       # separación entre las plantillas del mismo usuario
    NIVEL_SEGURIDAD = 2  # 1 = más tolerante ... 5 = más estricto

    def __init__(self, uart_id=2, tx_pin=5, rx_pin=4):
        self.uart = UART(uart_id, baudrate=57600, tx=tx_pin, rx=rx_pin)
        self.fallos = 0
        self.t_reintento = 0
        self.esperar_retiro = False  # no repetir la respuesta mientras no quiten el dedo
        time.sleep(0.2)
        try:
            self._codigo([0x0E, 0x05, self.NIVEL_SEGURIDAD])  # SetSysPara: nivel de seguridad
        except Exception:
            pass

    def _leer(self, n, t0, limite_ms):
        datos = b""
        while len(datos) < n:
            if self.uart.any():
                datos += self.uart.read(n - len(datos)) or b""
            elif time.ticks_diff(time.ticks_ms(), t0) > limite_ms:
                return None
            else:
                time.sleep_ms(1)
        return datos

    def _cmd(self, payload, limite_ms=1000):
        """Manda una orden y devuelve la respuesta completa, o None si no llegó bien."""
        while self.uart.any():
            self.uart.read()
        longitud = len(payload) + 2
        cuerpo = bytearray([0x01, longitud >> 8, longitud & 0xFF]) + bytearray(payload)
        chk = sum(cuerpo) & 0xFFFF
        self.uart.write(bytearray([0xEF, 0x01, 0xFF, 0xFF, 0xFF, 0xFF]) + cuerpo + bytearray([chk >> 8, chk & 0xFF]))
        t0 = time.ticks_ms()
        cab = self._leer(9, t0, limite_ms)
        if not cab or cab[0] != 0xEF or cab[1] != 0x01:
            return None
        largo = (cab[7] << 8) | cab[8]
        if largo < 3 or largo > 64:
            return None
        resto = self._leer(largo, t0, limite_ms)
        if not resto:
            return None
        if (sum(cab[6:]) + sum(resto[:-2])) & 0xFFFF != (resto[-2] << 8) | resto[-1]:
            return None  # llegó con ruido
        return cab + resto

    def _codigo(self, payload, limite_ms=1000):
        """Código de confirmación: 0 = bien, 2 = no hay dedo, None = sin respuesta."""
        r = self._cmd(payload, limite_ms)
        return r[9] if r else None

    def conectado(self):
        return self._codigo([0x13, 0, 0, 0, 0]) == 0x00

    def _buscar(self):
        """Busca la huella del buffer 1: ID del usuario, -1 (no está) o None (error)."""
        tope = self.SALTO_ID * self.TOMAS
        r = self._cmd([0x04, 0x01, 0x00, 0x00, (tope >> 8) & 0xFF, tope & 0xFF])
        if r and r[9] == 0x00 and len(r) >= 14:
            return ((r[10] << 8) | r[11]) % self.SALTO_ID
        if r and r[9] == 0x09:
            return -1
        return None

    def verificar_dedo(self):
        """None = no hay dedo (o la foto salió mal: se reintenta solo);
        -1 = huella que no está registrada; otro número = ID reconocido.

        Solo responde una vez por dedo: hasta que lo quiten no vuelve a abrir ni a sonar."""
        if self.fallos >= 3 and time.ticks_diff(time.ticks_ms(), self.t_reintento) < 5000:
            return None  # desconectado: no frenar el resto del programa
        c = self._codigo([0x01])  # tomar foto del dedo
        if c is None:
            self.fallos += 1
            self.t_reintento = time.ticks_ms()
            if self.fallos == 3:
                print("[AS608] El lector no responde. Revisa V a 3.3 V, GND, TX->D4 y RX->D5.")
            return None
        if self.fallos >= 3:
            print("[AS608] El lector volvió a responder.")
        self.fallos = 0
        if c == 0x02:                     # no hay dedo: ya lo quitaron
            self.esperar_retiro = False
            return None
        if c != 0x00 or self.esperar_retiro:
            return None
        # Hasta 5 fotos; niega solo si 3 fotos bien tomadas no coinciden con nadie
        # (la primera suele salir con el dedo apenas apoyado o chueco).
        no_estan = 0
        for intento in range(5):
            if intento:
                time.sleep_ms(120)
                if self._codigo([0x01]) != 0x00:
                    return None           # quitaron el dedo antes de leerlo: no es rechazo
            if self._codigo([0x02, 0x01]) != 0x00:
                continue                  # foto borrosa o con poca huella: otra foto
            r = self._buscar()
            if r is not None and r >= 0:
                self.esperar_retiro = True
                return r
            if r == -1:
                no_estan += 1
                if no_estan >= 3:
                    self.esperar_retiro = True
                    return -1             # NO registrada
        return None                       # no se logró decidir: no cuenta como rechazo

    def _esperar(self, codigo, alimentar, segundos):
        t0 = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t0) < segundos * 1000:
            alimentar()
            if self._codigo([0x01]) == codigo:
                return True
            time.sleep_ms(100)
        return False

    def _leer_dedo(self, buffer, alimentar):
        """Espera el dedo y lo convierte en el buffer (1 o 2). Hasta 4 intentos."""
        for _ in range(4):
            if not self._esperar(0x00, alimentar, 20):
                print("[AS608] Tiempo agotado esperando el dedo.")
                return False
            if self._codigo([0x02, buffer]) == 0x00:
                return True
            print("[AS608] Lectura borrosa: apoya el dedo plano, sin moverlo...")
            time.sleep_ms(300)
        return False

    def _retirar(self, alimentar):
        if not self._esperar(0x02, alimentar, 20):
            print("[AS608] No se retiró el dedo.")
            return False
        time.sleep(0.4)
        return True

    def registrar_huella(self, id_pos=1, alimentar=None):
        """Guarda TOMAS plantillas del mismo dedo (ID, ID+100, ID+200), cada una con
        2 lecturas. Entre toma y toma se apoya el dedo un poco distinto (centro,
        punta, de lado) para que lo reconozca aunque no lo pongan igual.

        alimentar: función opcional que se llama mientras espera el dedo
        (para que el watchdog no reinicie el ESP32 durante el registro)."""
        alimentar = alimentar or (lambda: None)
        id_pos = int(id_pos) % self.SALTO_ID or 1
        if not self.conectado():
            print("[AS608] El lector no responde. Revisa V a 3.3 V, GND, TX->D4 y RX->D5.")
            return False
        posiciones = ("en el centro", "un poco más arriba (la punta)", "un poco de lado")
        guardadas = 0
        for t in range(self.TOMAS):
            destino = id_pos + t * self.SALTO_ID
            lista = False
            for _ in range(3):
                print("[AS608] Toma %d/%d: coloca el dedo %s..." % (t + 1, self.TOMAS, posiciones[t % 3]))
                if not self._leer_dedo(1, alimentar):
                    return guardadas > 0
                print("[AS608] Bien. Retira el dedo...")
                if not self._retirar(alimentar):
                    return guardadas > 0
                print("[AS608] Vuelve a colocar el MISMO dedo, en la misma posición...")
                if not self._leer_dedo(2, alimentar):
                    return guardadas > 0
                alimentar()
                if self._codigo([0x05]) == 0x00:
                    lista = True
                    break
                print("[AS608] No coincidieron las dos lecturas. Repitamos esta toma.")
                self._retirar(alimentar)
            if not lista:
                continue
            if self._codigo([0x06, 0x01, (destino >> 8) & 0xFF, destino & 0xFF]) != 0x00:
                print("[AS608] No se pudo guardar en la memoria del lector.")
                return guardadas > 0
            guardadas += 1
            print("[AS608] Toma %d guardada (posición #%d)." % (t + 1, destino))
            if t < self.TOMAS - 1:
                print("[AS608] Retira el dedo...")
                self._retirar(alimentar)
        self.esperar_retiro = True  # que el mismo dedo no abra la bóveda al terminar
        print("[AS608] ¡Huella del usuario #%d registrada con %d tomas!" % (id_pos, guardadas))
        return guardadas > 0

    def borrar_todas_huellas(self):
        return self._codigo([0x0D], 2000) == 0x00
