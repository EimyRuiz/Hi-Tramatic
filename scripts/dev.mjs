// `npm run dev` desde la raíz: arranca Django en http://127.0.0.1:8000/. Ctrl+C lo apaga.
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { createConnection } from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const raiz = join(dirname(fileURLToPath(import.meta.url)), "..");
const windows = process.platform === "win32";
const PUERTO = 8000;

// Python del entorno virtual (venv o .venv); si no hay, el del sistema.
const python =
  [join(raiz, "venv", "Scripts", "python.exe"), join(raiz, ".venv", "Scripts", "python.exe"),
   join(raiz, "venv", "bin", "python"), join(raiz, ".venv", "bin", "python")].find(existsSync) ??
  (windows ? "python" : "python3");

// Si el puerto ya está en uso (por ejemplo, otro «npm run dev» abierto), avisa en vez de fallar.
const ocupado = await new Promise((ok) => {
  const s = createConnection({ port: PUERTO, host: "127.0.0.1" });
  s.once("connect", () => { s.destroy(); ok(true); });
  s.once("error", () => ok(false));
});
if (ocupado) {
  console.error(`\n[dev] Ya hay algo usando el puerto ${PUERTO}. Seguramente es otro «npm run dev»: ciérralo con Ctrl+C.`);
  if (windows) {
    const r = spawnSync("netstat", ["-ano", "-p", "TCP"], { encoding: "utf8" });
    const fila = (r.stdout ?? "").split(/\r?\n/).find((l) => new RegExp(`:${PUERTO}\s.*LISTENING`).test(l));
    if (fila) console.error(`[dev] O deténlo con:  taskkill /PID ${fila.trim().split(/\s+/).pop()} /T /F`);
  }
  process.exit(1);
}

console.log(`[dev] Abre http://127.0.0.1:${PUERTO}/`);
const p = spawn(python, ["manage.py", "runserver", String(PUERTO)], { cwd: raiz, stdio: "inherit" });
p.on("exit", (codigo) => process.exit(codigo ?? 0));
for (const senal of ["SIGINT", "SIGTERM"]) process.on(senal, () => p.kill(senal));
