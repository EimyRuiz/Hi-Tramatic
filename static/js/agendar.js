/* Citas: rellena las horas disponibles según la fecha (agendar, reprogramar y posponer en el panel).
   Si la página tiene [data-horas], las horas se muestran como botones; la lista desplegable
   sigue siendo la que se envía. Sin JavaScript, el formulario funciona con la lista. */
(function () {
  "use strict";

  var formulario = document.getElementById("form-cita");
  var fecha = document.getElementById("id_fecha");
  var hora = document.getElementById("id_hora");
  var aviso = document.getElementById("aviso-hora");
  if (!formulario || !fecha || !hora) { return; }

  var urlFranjas = formulario.getAttribute("data-franjas-url");
  var citaId = formulario.getAttribute("data-cita") || "";
  var seleccionada = formulario.getAttribute("data-hora") || "";
  var cajaHoras = formulario.querySelector("[data-horas]");
  var campoHora = hora.closest(".campo-hora");

  // Con botones, la lista desplegable se esconde (su error, si hay, pasa al aviso)
  if (cajaHoras && campoHora) {
    var error = campoHora.querySelector(".error");
    if (error && aviso) { aviso.textContent = error.textContent; aviso.classList.add("aviso-error"); }
    campoHora.hidden = true;
  }

  function pintarBotones(franjas, texto) {
    if (!cajaHoras) { return; }
    cajaHoras.innerHTML = "";
    cajaHoras.hidden = false;
    if (!franjas.length) {
      var vacio = document.createElement("p");
      vacio.className = "horas-vacio";
      vacio.textContent = texto;
      cajaHoras.appendChild(vacio);
      return;
    }
    franjas.forEach(function (f) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "hora-btn";
      b.textContent = f.texto;
      b.setAttribute("aria-pressed", f.valor === hora.value ? "true" : "false");
      b.addEventListener("click", function () {
        hora.value = f.valor;
        seleccionada = f.valor;
        cajaHoras.querySelectorAll(".hora-btn").forEach(function (o) { o.setAttribute("aria-pressed", o === b ? "true" : "false"); });
        if (aviso) { aviso.classList.remove("aviso-error"); }
        hora.dispatchEvent(new Event("change", { bubbles: true }));
      });
      cajaHoras.appendChild(b);
    });
  }

  function poner(franjas, textoInicial) {
    hora.innerHTML = "";
    var vacia = document.createElement("option");
    vacia.value = "";
    vacia.textContent = textoInicial;
    hora.appendChild(vacia);
    franjas.forEach(function (f) {
      var opcion = document.createElement("option");
      opcion.value = f.valor;
      opcion.textContent = f.texto;
      if (f.valor === seleccionada) { opcion.selected = true; }
      hora.appendChild(opcion);
    });
    pintarBotones(franjas, textoInicial);
    hora.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function cargar() {
    if (aviso && !aviso.classList.contains("aviso-error")) { aviso.textContent = ""; }
    if (!fecha.value) {
      poner([], "Elige primero la fecha");
      if (cajaHoras) { cajaHoras.hidden = true; }
      return;
    }

    var url = urlFranjas + "?fecha=" + encodeURIComponent(fecha.value);
    if (citaId) { url += "&cita=" + encodeURIComponent(citaId); }

    poner([], "Cargando horas…");
    fetch(url, { headers: { "Accept": "application/json" }, credentials: "same-origin" })
      .then(function (respuesta) { return respuesta.json(); })
      .then(function (datos) {
        poner(datos.franjas, datos.franjas.length ? "Elige una hora" : "No hay horas disponibles ese día. Prueba con otra fecha.");
        if (aviso) { aviso.textContent = datos.mensaje || aviso.textContent; }
      })
      .catch(function () {
        poner([], "No se pudieron cargar las horas");
        if (aviso) { aviso.textContent = "No pudimos cargar los horarios. Revisa tu conexión e inténtalo de nuevo."; }
      });
  }

  fecha.addEventListener("change", function () {
    seleccionada = "";
    if (aviso) { aviso.classList.remove("aviso-error"); }
    cargar();
  });
  if (fecha.value) { cargar(); }

  // Vehículos guardados: un clic llena marca, modelo y año
  formulario.querySelectorAll("[data-vehiculo]").forEach(function (b) {
    b.addEventListener("click", function () {
      [["id_marca", "data-marca"], ["id_modelo", "data-modelo"], ["id_anio", "data-anio"]].forEach(function (par) {
        var campo = document.getElementById(par[0]);
        if (campo) { campo.value = b.getAttribute(par[1]); campo.dispatchEvent(new Event("input", { bubbles: true })); }
      });
      formulario.querySelectorAll("[data-vehiculo]").forEach(function (o) { o.classList.toggle("activo", o === b); });
    });
  });

  // Resumen de la cita al lado del formulario
  var resumen = document.querySelector("[data-resumen-cita]");
  if (resumen) {
    var MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    var DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
    var poner_r = function (clave, texto) {
      var dd = resumen.querySelector('[data-r="' + clave + '"]');
      if (dd) { dd.textContent = texto || "—"; dd.classList.toggle("lleno", !!texto); }
    };
    var valor = function (id) { var c = document.getElementById(id); return c ? c.value.trim() : ""; };
    var actualizar = function () {
      var tipo = formulario.querySelector("input[name=tipo]:checked");
      poner_r("tipo", tipo ? tipo.closest("label").querySelector("strong").textContent : "");
      poner_r("vehiculo", [valor("id_marca"), valor("id_modelo"), valor("id_anio")].filter(Boolean).join(" "));
      var f = fecha.value ? new Date(fecha.value + "T12:00:00") : null;
      poner_r("fecha", f && !isNaN(f) ? DIAS[f.getDay()] + " " + f.getDate() + " " + MESES[f.getMonth()] : "");
      var opcion = hora.options[hora.selectedIndex];
      poner_r("hora", hora.value && opcion ? opcion.textContent : "");
    };
    formulario.addEventListener("input", actualizar);
    formulario.addEventListener("change", actualizar);
    actualizar();
  }
})();
