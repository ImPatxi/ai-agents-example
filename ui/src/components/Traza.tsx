import { useEffect, useState } from "react";
import { ErrorApi, type Cliente, type PasoTraza } from "../api";

const COLOR: Record<string, string> = {
  router: "bg-zinc-500", agente: "bg-sky-500", herramientas: "bg-violet-500", rag: "bg-teal-500",
  verificador: "bg-amber-500", proponer: "bg-rose-500", esperar_aprobacion: "bg-rose-400", cerrar_accion: "bg-rose-600",
};

export function Traza({ cliente, conversaciones }: { cliente: Cliente; conversaciones: string[] }) {
  const [threadId, setThreadId] = useState(conversaciones.at(-1) ?? "");
  const [pasos, setPasos] = useState<PasoTraza[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!threadId) return;
    setError(null);
    cliente.traza(threadId).then(setPasos).catch((e) => setError(e instanceof ErrorApi ? e.message : "No se pudo cargar la traza."));
  }, [cliente, threadId]);

  return (
    <section className="space-y-4 p-4">
      <label className="block text-sm">
        <span className="mb-1 block text-zinc-400">Conversación</span>
        <select
          value={threadId} onChange={(e) => setThreadId(e.target.value)}
          className="rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1"
        >
          {conversaciones.map((c) => <option key={c} value={c}>{c.slice(0, 8)}</option>)}
        </select>
      </label>
      {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
      <ol className="relative space-y-3 border-l border-zinc-800 pl-5">
        {pasos.map((p, i) => (
          <li key={i} className="text-sm">
            <span className={`absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full ${COLOR[p.nodo] ?? "bg-zinc-600"}`} />
            <span className="font-mono text-xs text-zinc-500">#{p.paso}</span>{" "}
            <span className="font-medium">{p.nodo}</span>{" "}
            <span className="text-zinc-400">— {p.resumen}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
