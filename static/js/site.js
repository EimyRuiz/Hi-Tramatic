/* HI-TRAMATIC · menú, tienda, modal y animaciones (GSAP). Todo funciona sin JavaScript. */
(function () {
  "use strict";

  var nav = document.getElementById("nav");
  var toggle = document.getElementById("nav-toggle");

  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var abierto = nav.classList.toggle("abierto");
      toggle.setAttribute("aria-expanded", abierto ? "true" : "false");
    });
  }
  if (nav) {
    window.addEventListener("scroll", function () {
      nav.classList.toggle("sombra", window.scrollY > 8);
    }, { passive: true });
  }

  // Buscador del menú: se abre con la lupa, se cierra con Esc o al hacer clic afuera
  var botonBuscar = document.querySelector("[data-buscar]");
  var formBuscar = document.getElementById("nav-buscar");
  if (botonBuscar && formBuscar) {
    var buscar = function (abrir) {
      formBuscar.hidden = !abrir;
      botonBuscar.setAttribute("aria-expanded", abrir ? "true" : "false");
      if (abrir) { formBuscar.querySelector("input").focus(); }
    };
    botonBuscar.addEventListener("click", function () { buscar(formBuscar.hidden); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !formBuscar.hidden) { buscar(false); botonBuscar.focus(); }
    });
    document.addEventListener("click", function (e) {
      if (!formBuscar.hidden && !e.target.closest(".nav-buscar-caja")) { buscar(false); }
    });
  }

  // Puntos laterales del inicio: marcan la sección que se está viendo
  var puntos = document.querySelectorAll("[data-punto]");
  if (puntos.length && "IntersectionObserver" in window) {
    var vigia = new IntersectionObserver(function (entradas) {
      entradas.forEach(function (en) {
        if (!en.isIntersecting) { return; }
        puntos.forEach(function (p) {
          var esta = p.getAttribute("href") === "#" + en.target.id;
          p.classList.toggle("activo", esta);
          if (esta) { p.setAttribute("aria-current", "true"); } else { p.removeAttribute("aria-current"); }
        });
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    puntos.forEach(function (p) {
      var seccion = document.querySelector(p.getAttribute("href"));
      if (seccion) { vigia.observe(seccion); }
    });
  }

  // Panel de gestión en celular: el menú lateral se abre como cajón
  var botonGestion = document.querySelector("[data-gestion-toggle]");
  if (botonGestion) {
    var menuGestion = document.getElementById("gestion-menu");
    var velo = document.querySelector(".gestion-velo");
    var abrirMenu = function (abrir) {
      document.body.classList.toggle("gestion-abierto", abrir);
      botonGestion.setAttribute("aria-expanded", abrir ? "true" : "false");
      velo.hidden = !abrir;
      if (abrir) { var primero = menuGestion.querySelector("a, button"); if (primero) { primero.focus(); } }
      else { botonGestion.focus(); }
    };
    botonGestion.addEventListener("click", function () { abrirMenu(true); });
    document.querySelectorAll("[data-gestion-cerrar]").forEach(function (el) {
      el.addEventListener("click", function () { abrirMenu(false); });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && document.body.classList.contains("gestion-abierto")) { abrirMenu(false); }
    });
    // Si se agranda la pantalla con el menú abierto, se cierra solo
    window.matchMedia("(min-width: 961px)").addEventListener("change", function (m) {
      if (m.matches) { document.body.classList.remove("gestion-abierto"); velo.hidden = true; botonGestion.setAttribute("aria-expanded", "false"); }
    });
  }

  // Modal de ingreso / registro. Sin JavaScript, los enlaces llevan a las páginas normales.
  // Después de ingresar o registrarse se vuelve a la misma página y al mismo punto de la página.
  var CLAVE_SCROLL = "hitramatic-scroll";
  var irDespuesDeIngresar = function (destino) {
    var url = new URL(destino, location.href);
    if (url.pathname + url.search === location.pathname + location.search) {
      try { sessionStorage.setItem(CLAVE_SCROLL, JSON.stringify({ url: url.pathname + url.search, y: window.scrollY })); } catch (e) {}
      location.reload();
      return;
    }
    location.href = url.href;
  };
  try {
    var guardado = JSON.parse(sessionStorage.getItem(CLAVE_SCROLL) || "null");
    sessionStorage.removeItem(CLAVE_SCROLL);
    if (guardado && guardado.url === location.pathname + location.search) {
      if ("scrollRestoration" in history) { history.scrollRestoration = "manual"; }
      var volver = function () { window.scrollTo(0, guardado.y); };
      volver();
      window.addEventListener("load", volver);
    }
  } catch (e) {}

  // Botón para mostrar u ocultar la contraseña en los campos de clave
  var OJO = '<svg class="ojo-abierto" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>' +
            '<svg class="ojo-cerrado" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7a9.6 9.6 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';
  var mejorarClaves = function (raiz) {
    raiz.querySelectorAll(".campo input[type=password]").forEach(function (campo) {
      if (campo.parentNode.classList.contains("clave-caja")) { return; }
      var caja = document.createElement("span");
      caja.className = "clave-caja";
      campo.parentNode.insertBefore(caja, campo);
      caja.appendChild(campo);
      var boton = document.createElement("button");
      boton.type = "button";
      boton.className = "clave-ver";
      boton.setAttribute("aria-label", "Mostrar contraseña");
      boton.setAttribute("aria-pressed", "false");
      boton.innerHTML = OJO;
      boton.addEventListener("click", function () {
        var ver = campo.type === "password";
        campo.type = ver ? "text" : "password";
        campo.classList.toggle("clave-visible", ver);
        boton.setAttribute("aria-pressed", ver ? "true" : "false");
        boton.setAttribute("aria-label", ver ? "Ocultar contraseña" : "Mostrar contraseña");
        campo.focus();
      });
      caja.appendChild(boton);
    });
  };
  mejorarClaves(document);

  var modal = document.getElementById("modal-cuentas");
  if (modal && typeof modal.showModal === "function") {
    var tabs = modal.querySelectorAll("[role=tab]");

    var mostrarTab = function (nombre) {
      tabs.forEach(function (t) {
        var activa = t.getAttribute("data-tab") === nombre;
        t.setAttribute("aria-selected", activa ? "true" : "false");
        t.tabIndex = activa ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !activa;
      });
      var primero = modal.querySelector("#panel-" + nombre + " input:not([type=hidden])");
      if (primero) { primero.focus(); }
    };

    var abrir = function (nombre) {
      if (nav) { nav.classList.remove("abierto"); }
      if (toggle) { toggle.setAttribute("aria-expanded", "false"); }
      if (!modal.open) { modal.showModal(); }
      document.body.classList.add("con-modal");
      mostrarTab(nombre || "login");
    };

    document.addEventListener("click", function (e) {
      var disparador = e.target.closest("[data-abrir-modal]");
      if (disparador) { e.preventDefault(); abrir(disparador.getAttribute("data-abrir-modal")); return; }
      var tab = e.target.closest("#modal-cuentas [data-tab]");
      if (tab) { mostrarTab(tab.getAttribute("data-tab")); return; }
      if (e.target.closest("[data-cerrar-modal]") || e.target === modal) { modal.close(); }
    });

    modal.addEventListener("close", function () { document.body.classList.remove("con-modal"); });

    // Flechas izquierda/derecha entre pestañas
    modal.querySelector(".modal-tabs").addEventListener("keydown", function (e) {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") { return; }
      var actual = modal.querySelector("[role=tab][aria-selected=true]").getAttribute("data-tab");
      var nuevo = actual === "login" ? "registro" : "login";
      mostrarTab(nuevo);
      modal.querySelector("[data-tab=" + nuevo + "][role=tab]").focus();
    });

    modal.querySelectorAll("form[data-form-modal]").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var boton = form.querySelector("button[type=submit]");
        var texto = boton.textContent;
        boton.disabled = true;
        boton.textContent = "Enviando…";
        fetch(form.action, {
          method: "POST",
          body: new FormData(form),
          headers: { "X-Requested-With": "fetch" },
          credentials: "same-origin"
        })
          .then(function (r) { return r.json(); })
          .then(function (datos) {
            if (datos.ok) { irDespuesDeIngresar(datos.redirect); return; }
            form.querySelector("[data-campos]").innerHTML = datos.html;
            mejorarClaves(form);
            var conError = form.querySelector(".campo-error input, .caja-error");
            var foco = form.querySelector(".campo-error input") || form.querySelector("input:not([type=hidden])");
            if (foco) { foco.focus(); }
            if (conError) { conError.scrollIntoView({ block: "nearest" }); }
            boton.disabled = false;
            boton.textContent = texto;
          })
          .catch(function () { form.submit(); }); // si algo falla, envío normal
      });
    });

    // Abre el modal desde enlaces como /?ingresar o /#registro
    if (location.hash === "#ingresar") { abrir("login"); }
    if (location.hash === "#registro") { abrir("registro"); }
  }

  // Tienda: agregar al carrito sin recargar, actualizar cantidades y mostrar campos de envío
  var aviso = document.getElementById("aviso-flotante");
  var temporizador;
  var avisar = function (texto, ok) {
    if (!aviso) { return; }
    aviso.innerHTML = "";
    var p = document.createElement("span");
    p.textContent = texto;
    aviso.appendChild(p);
    var enlaceCarrito = document.querySelector("[data-carrito]");
    if (ok && enlaceCarrito) {
      var a = document.createElement("a");
      a.href = enlaceCarrito.getAttribute("href");
      a.textContent = "Ver carrito";
      aviso.appendChild(a);
    }
    aviso.className = "aviso-flotante" + (ok ? "" : " aviso-alerta");
    aviso.hidden = false;
    clearTimeout(temporizador);
    temporizador = setTimeout(function () { aviso.hidden = true; }, 4000);
  };

  document.querySelectorAll("form[data-agregar]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var boton = form.querySelector("button[type=submit]");
      boton.disabled = true;
      fetch(form.action, {
        method: "POST", body: new FormData(form),
        headers: { "X-Requested-With": "fetch" }, credentials: "same-origin"
      })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          document.querySelectorAll("[data-carrito-n]").forEach(function (n) { n.textContent = d.unidades; n.hidden = !d.unidades; });
          document.querySelectorAll("[data-carrito]").forEach(function (enlace) {
            enlace.setAttribute("aria-label", "Carrito, " + d.unidades + " producto" + (d.unidades === 1 ? "" : "s"));
          });
          avisar(d.mensaje, d.ok);
          boton.disabled = false;
          var caja = form.querySelector("[data-cantidad]");
          if (d.ok && caja && caja.reiniciar) { caja.reiniciar(); }
        })
        .catch(function () { form.submit(); });
    });
  });

  // En el carrito, cambiar la cantidad guarda solo (el botón queda para quien no usa JS)
  // Selector de cantidad − 1 +: no deja pasar de 1 ni de las unidades disponibles
  document.querySelectorAll("[data-cantidad]").forEach(function (caja) {
    var campo = caja.querySelector("input");
    var menos = caja.querySelector("[data-cantidad-menos]");
    var mas = caja.querySelector("[data-cantidad-mas]");
    var tope = function () { return parseInt(campo.max, 10) || 999; };
    var poner = function (n, avisar) {
      n = Math.min(Math.max(1, isNaN(n) ? 1 : n), tope());
      var cambio = String(n) !== campo.value;
      campo.value = n;
      menos.disabled = n <= 1;
      mas.disabled = n >= tope();
      if (cambio && avisar) { campo.dispatchEvent(new Event("change", { bubbles: true })); }
    };
    menos.addEventListener("click", function () { poner(parseInt(campo.value, 10) - 1, true); });
    mas.addEventListener("click", function () { poner(parseInt(campo.value, 10) + 1, true); });
    campo.addEventListener("blur", function () { poner(parseInt(campo.value, 10), false); });
    caja.reiniciar = function () { poner(1, false); };
    poner(parseInt(campo.value, 10), false);
  });

  // Carrito: la cantidad se guarda sola (espera un momento por si se pulsan varias veces + o −)
  document.querySelectorAll("form[data-autoenvio]").forEach(function (form) {
    var boton = form.querySelector("button[type=submit]");
    if (boton) { boton.hidden = true; }
    var espera;
    form.querySelector("input[type=number]").addEventListener("change", function () {
      clearTimeout(espera);
      espera = setTimeout(function () { form.submit(); }, 600);
    });
  });

  // Hacer pedido: dirección y ciudad solo con envío a domicilio
  var pedido = document.querySelector("form[data-pedido]");
  if (pedido) {
    var envio = pedido.querySelector("[data-envio]");
    var revisar = function () {
      var elegido = pedido.querySelector("input[name=entrega]:checked");
      envio.hidden = !elegido || elegido.value !== "domicilio";
    };
    pedido.querySelectorAll("input[name=entrega]").forEach(function (r) { r.addEventListener("change", revisar); });
    revisar();
  }

  // Pantalla de pago: cuenta regresiva. Al llegar a cero recarga y el pedido aparece vencido.
  var plazo = document.querySelector("[data-plazo]");
  if (plazo) {
    var restante = parseInt(plazo.getAttribute("data-plazo"), 10) || 0;
    var texto = plazo.querySelector("[data-plazo-texto]");
    var anillo = plazo.querySelector(".avance");
    var total = (parseInt(plazo.getAttribute("data-plazo-total"), 10) || 20) * 60;
    var vuelta = anillo ? parseFloat(anillo.getAttribute("stroke-dasharray")) : 0;
    var pintar = function () {
      var m = Math.floor(restante / 60), s = restante % 60;
      texto.textContent = m + ":" + (s < 10 ? "0" : "") + s;
      plazo.classList.toggle("plazo-poco", restante <= 120);
      if (anillo) { anillo.setAttribute("stroke-dashoffset", (vuelta * (1 - Math.max(0, restante) / total)).toFixed(1)); }
    };
    pintar();
    var reloj = setInterval(function () {
      restante -= 1;
      if (restante <= 0) { clearInterval(reloj); window.location.reload(); return; }
      pintar();
    }, 1000);
  }

  // «Comprar por WhatsApp»: abre el chat al llegar (el botón queda por si el navegador lo bloquea)
  var abrirWa = document.querySelector("[data-abrir-whatsapp][data-auto]");
  if (abrirWa) {
    if (window.history.replaceState) { window.history.replaceState(null, "", window.location.pathname); }
    window.location.href = abrirWa.href;
  }

  // Formularios que piden confirmación (por ejemplo, borrar un vehículo)
  document.querySelectorAll("form[data-confirmar]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.confirm(form.getAttribute("data-confirmar"))) { e.preventDefault(); }
    });
  });

  // Panel, producto: muestra base + IVA mientras se escribe el precio con IVA (el servidor cuadra exacto al guardar)
  var precio = document.querySelector("[data-precio]");
  var ivaSel = document.querySelector("[data-iva]");
  var calculo = document.querySelector("[data-precio-calculo]");
  if (precio && ivaSel && calculo) {
    var formato = function (n) { return "$ " + String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "."); };
    var calcular = function () {
      var total = parseInt(precio.value.replace(/\D/g, ""), 10);
      var iva = parseInt(ivaSel.value, 10) || 0;
      if (!total) { calculo.textContent = "Sin precio: se mostrará «Precio a consultar»."; return; }
      var base = Math.round(total * 100 / (100 + iva));
      calculo.textContent = "Base " + formato(base) + " + IVA " + formato(total - base) + " = " + formato(total);
    };
    precio.addEventListener("input", calcular);
    ivaSel.addEventListener("change", calcular);
    calcular();
  }

  // Ficha del producto en la tienda: tocar una miniatura cambia la foto grande
  var grande = document.querySelector("[data-foto-grande]");
  if (grande) {
    document.querySelectorAll("[data-foto]").forEach(function (b) {
      b.addEventListener("click", function () {
        var img = grande.querySelector("img");
        if (!img) { img = document.createElement("img"); grande.innerHTML = ""; grande.appendChild(img); }
        img.src = b.getAttribute("data-foto");
        document.querySelectorAll("[data-foto]").forEach(function (o) { o.classList.toggle("activa", o === b); });
      });
    });
  }

  // Servicios: el índice de la izquierda marca el servicio que se está leyendo
  var enlacesIndice = document.querySelectorAll("[data-indice-enlace]");
  if (enlacesIndice.length && "IntersectionObserver" in window) {
    var marcar = function (id) {
      enlacesIndice.forEach(function (a) {
        var activo = a.getAttribute("data-indice-enlace") === id;
        a.classList.toggle("activo", activo);
        if (activo) { a.setAttribute("aria-current", "true"); } else { a.removeAttribute("aria-current"); }
      });
    };
    var vigia = new IntersectionObserver(function (entradas) {
      entradas.forEach(function (e) { if (e.isIntersecting) { marcar(e.target.id); } });
    }, { rootMargin: "-35% 0px -55% 0px" });
    enlacesIndice.forEach(function (a) {
      var bloque = document.getElementById(a.getAttribute("data-indice-enlace"));
      if (bloque) { vigia.observe(bloque); }
    });
    marcar(enlacesIndice[0].getAttribute("data-indice-enlace"));
  }

  var reducido = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reducido || !window.gsap) { return; }

  var hayScroll = !!window.ScrollTrigger;
  if (hayScroll) { gsap.registerPlugin(ScrollTrigger); }
  // Con esta clase el CSS esconde los detalles que luego se dibujan (sin JS se ven quietos).
  document.documentElement.classList.add("anim");
  var marcarVisto = function (el) { el.classList.add("visto"); };

  // Entrada de la portada
  if (document.querySelector(".hero")) {
    var tl = gsap.timeline({ defaults: { ease: "power3.out" } });
    tl.from(".hero .eyebrow", { y: 14, opacity: 0, duration: 0.6 })
      .from(".hero h1 .linea", { yPercent: 110, duration: 0.9, stagger: 0.12 }, "-=0.3")
      .from(".hero .lead", { y: 18, opacity: 0, duration: 0.7 }, "-=0.5")
      .from(".hero .acciones .btn", { y: 18, opacity: 0, duration: 0.6, stagger: 0.1 }, "-=0.45")
      .from(".hero-barra > *", { y: 16, opacity: 0, duration: 0.6, stagger: 0.08 }, "-=0.35")
      .from(".hero-foto > *", { scale: 1.06, opacity: 0, duration: 1.4, ease: "power2.out" }, 0.1);

    // El logo sigue un poco al mouse (solo con mouse, no en pantallas táctiles)
    var marca = document.querySelector("[data-parallax]");
    if (marca && window.matchMedia("(pointer: fine)").matches) {
      var irX = gsap.quickTo(marca, "x", { duration: 0.9, ease: "power3.out" });
      var irY = gsap.quickTo(marca, "y", { duration: 0.9, ease: "power3.out" });
      var hero = document.querySelector(".hero");
      hero.addEventListener("mousemove", function (e) {
        var r = hero.getBoundingClientRect();
        irX(((e.clientX - r.left) / r.width - 0.5) * 18);
        irY(((e.clientY - r.top) / r.height - 0.5) * 14);
      });
      hero.addEventListener("mouseleave", function () { irX(0); irY(0); });
    }
  }

  if (!hayScroll) {
    document.querySelectorAll("[data-reveal], [data-reveal-grupo]").forEach(marcarVisto);
    return;
  }

  // Aparición al hacer scroll
  gsap.utils.toArray("[data-reveal]").forEach(function (el) {
    gsap.from(el, {
      y: 28, opacity: 0, duration: 0.8, ease: "power2.out",
      scrollTrigger: { trigger: el, start: "top 90%", once: true, onEnter: function () { marcarVisto(el); } }
    });
  });

  // Grupos: los elementos aparecen uno detrás de otro
  gsap.utils.toArray("[data-reveal-grupo]").forEach(function (grupo) {
    gsap.from(grupo.children, {
      y: 22, opacity: 0, duration: 0.7, ease: "power2.out", stagger: 0.09,
      scrollTrigger: { trigger: grupo, start: "top 88%", once: true, onEnter: function () { marcarVisto(grupo); } }
    });
  });

  // Contadores
  gsap.utils.toArray("[data-count]").forEach(function (el) {
    var meta = parseFloat(el.getAttribute("data-count"));
    var decimales = parseInt(el.getAttribute("data-dec") || "0", 10);
    if (isNaN(meta)) { return; }
    var obj = { v: 0 };
    gsap.to(obj, {
      v: meta, duration: 1.6, ease: "power1.out",
      scrollTrigger: { trigger: el, start: "top 92%", once: true },
      onUpdate: function () { el.textContent = obj.v.toFixed(decimales); }
    });
  });

})();
