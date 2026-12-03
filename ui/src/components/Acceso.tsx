import { useState, type FormEvent } from "react";
import { crearCliente, ErrorApi, type Credenciales } from "../api";

export function Acceso({ onEntrar }: { onEntrar: (c: Credenciales) => void }) {
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [comprobando, setComprobando] = useState(false);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (!apiKey || comprobando) return;
    setComprobando(true);
    setError(null);
    try {
      const { staff_id } = await crearCliente(apiKey).yo();
      onEntrar({ apiKey, staffId: staff_id });
    } catch (err) {
      setError(err instanceof ErrorApi ? err.message : "No se pudo contactar con el servidor.");
    } finally {
      setComprobando(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center p-6">
      <form onSubmit={enviar} className="w-full max-w-sm space-y-4 rounded-xl border border-zinc-800 bg-zinc-900 p-6">
        <div>
          <h1 className="text-lg font-semibold">Asistente del staff</h1>
          <p className="text-sm text-zinc-400">Tu clave es personal: identifica quién aprueba cada propuesta. Solo se guarda en esta pestaña.</p>
        </div>
        <label className="block text-sm">
          <span className="mb-1 block text-zinc-300">Tu clave personal</span>
          <input
            type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} autoComplete="off"
            className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 outline-none focus:border-amber-500"
          />
        </label>
        {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
        <button disabled={comprobando} className="w-full rounded-md bg-amber-500 px-3 py-2 font-medium text-zinc-950 hover:bg-amber-400 disabled:opacity-50">
          Entrar
        </button>
      </form>
    </main>
  );
}
