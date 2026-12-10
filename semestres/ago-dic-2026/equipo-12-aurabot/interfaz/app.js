/*
============================================
Proyecto:  AuraBot — Asistente Interactivo de Escritorio
Archivo:   app.js
Objetivo:  Lectura en tiempo real desde Firebase Realtime Database para telemetría,
           presencia facial e historial de alertas
Equipo:    Sandoval Cuevas Pedro (23240325), Taboada Ramírez Salvador (23240999), Barroso Garcia Braulio Axel (23240327)
Materia:   Sistemas Programables — ISC TecNM León
Semestre:  ago-dic-2026
============================================
*/

import { initializeApp } from "https://www.gstatic.com/firebasejs/10.7.1/firebase-app.js";
import { getDatabase, ref, onValue, query, limitToLast } from "https://www.gstatic.com/firebasejs/10.7.1/firebase-database.js";

const firebaseConfig = {
    databaseURL: "https://aurabot-4ba95-default-rtdb.firebaseio.com/"
};

const app = initializeApp(firebaseConfig);
const db = getDatabase(app);

// 1. Monitoreo de sensores en tiempo real
const telemetriaRef = ref(db, "sensores/telemetria");
onValue(telemetriaRef, (snapshot) => {
    const data = snapshot.val();
    const badge = document.getElementById("status-badge");
    const estadoTexto = document.getElementById("estado");

    if (data) {
        document.getElementById("dist").innerText = (data.distancia_cm ?? "--") + " cm";
        document.getElementById("luz").innerText = (data.luz_porcentaje ?? "--") + " %";
        document.getElementById("pir").innerText = data.pir === 1 ? "ACTIVO" : "INACTIVO";

        estadoTexto.innerText = "Online";
        badge.classList.add("online");
    }
}, (error) => {
    console.error("Error de lectura en Firebase:", error.code, error.message);
});

// 2. Monitoreo de identidad detectada por visión artificial
const presenciaRef = ref(db, "presencia/actual");
onValue(presenciaRef, (snapshot) => {
    const data = snapshot.val();
    if (data && data.usuario) {
        document.getElementById("usuario").innerText = data.usuario;
    }
});

// 3. Historial dinámico de alertas (últimas 5)
const alertasRef = ref(db, "alertas");
const alertasQuery = query(alertasRef, limitToLast(5));

onValue(alertasQuery, (snapshot) => {
    const lista = document.getElementById("lista-alertas");
    lista.innerHTML = "";

    const alertas = [];
    snapshot.forEach((childSnapshot) => {
        alertas.push(childSnapshot.val());
    });

    if (alertas.length === 0) {
        lista.innerHTML = "<li>Sin alertas recientes</li>";
        return;
    }

    alertas.reverse().forEach((alerta) => {
        const li = document.createElement("li");

        if (typeof alerta === "object" && alerta !== null) {
            const rawFecha = alerta.fecha_hora ?? alerta.timestamp;
            const fecha = rawFecha ? String(rawFecha).substring(0, 19) : "Sin fecha";
            const texto = alerta.evento ?? alerta.mensaje ?? JSON.stringify(alerta);
            const usuario = alerta.usuario ? ` (${alerta.usuario})` : "";

            li.innerText = `[${fecha}] - ${texto}${usuario}`;
        } else {
            li.innerText = String(alerta);
        }

        lista.appendChild(li);
    });
});