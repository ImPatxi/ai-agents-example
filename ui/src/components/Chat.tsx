import { useState, type FormEvent } from "react";
import { ErrorApi, type ChatOut, type Cliente } from "../api";

type Turno = { pregunta: string; salida?: ChatOut; error?: string };

export function Chat({ cliente, threadId, onNuevaConversacion, onVerPendientes }: {
  cliente: Cliente;
  threadId: string;
  onNuevaConversacion: () => void;
  onVerPendientes: () => void;
}) {
  const [turnos, setTurnos] = useState<Turno[]>([]);
  const [mensaje, setMensaje] = useState("");
  const [enviando, setEnviando] = useState(false);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    const pregunta = mensaje.trim();
    if (!pregunta || enviando) return;
    setMensaje("");
    setEnviando(true);
    const i = turnos.length;
    setTurnos((t) => [...t, { pregunta }]);
    try {
      const salida = await cliente.chat(pregunta, threadId);
      setTurnos((t) => t.map((x, j) => (j === i ? { ...x, salida } : x)));
    } catch (err) {
      const error = err instanceof ErrorApi ? err.message : "No se pudo contactar con el agente.";
      setTurnos((t) => t.map((x, j) => (j === i ? { ...x, error } : x)));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <section className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-2 text-xs text-zinc-500">
        <span>Conversación {threadId.slice(0, 8)}</span>
        <button onClick={() => { setTurnos([]); onNuevaConversacion(); }} className="hover:text-zinc-200">
          Nueva conversación
        </button>
      </div>
      <ol className="flex-1 space-y-6 overflow-y-auto p-4">
        {turnos.map((t, i) => (
          <li key={i} className="space-y-2">
            <p className="ml-auto max-w-[80%] rounded-lg bg-zinc-800 px-3 py-2 text-sm">{t.pregunta}</p>
            {t.error && <p role="alert" className="text-sm text-red-400">{t.error}</p>}
            {!t.salida && !t.error && <p className="text-sm text-zinc-500">Pensando…</p>}
            {t.salida && <Respuesta salida={t.salida} onVerPendientes={onVerPendientes} />}
          </li>
        ))}
      </ol>
      <form onSubmit={enviar} className="flex gap-2 border-t border-zinc-800 p-3">
        <label className="sr-only" htmlFor="mensaje">Mensaje</label>
        <input
          id="mensaje" value={mensaje} onChange={(e) => setMensaje(e.target.value)} maxLength={2000}
          placeholder="Pregunta por un jugador, la normativa o pide un reembolso…"
          className="flex-1 rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm outline-none focus:border-amber-500"
        />
        <button disabled={enviando} className="rounded-md bg-amber-500 px-4 text-sm font-medium text-zinc-950 disabled:opacity-50">
          Enviar
        </button>
      </form>
    </section>
  );
}

function Respuesta({ salida, onVerPendientes }: { salida: ChatOut; onVerPendientes: () => void }) {
  return (
    <div className="max-w-[80%] space-y-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm">
      <p className="whitespace-pre-wrap">{salida.respuesta}</p>
      <div className="flex flex-wrap gap-1 text-xs">
        <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-400">{salida.categoria}</span>
        {salida.herramientas.map((h, i) => (
          <span key={i} className="rounded bg-sky-950 px-1.5 py-0.5 text-sky-300">{h}</span>
        ))}
      </div>
      {salida.fuentes.length > 0 && (
        <ol className="list-decimal space-y-0.5 pl-5 text-xs text-zinc-400">
          {salida.fuentes.map((f) => <li key={f}>{f}</li>)}
        </ol>
      )}
      {salida.pendiente && (
        <div className="rounded-md border border-amber-700 bg-amber-950/40 p-2 text-xs">
          Reembolso de {salida.pendiente.importe.toLocaleString("es-ES")} $ a {salida.pendiente.citizenid} pendiente de aprobación.{" "}
          <button onClick={onVerPendientes} className="underline">Ver pendientes</button>
        </div>
      )}
    </div>
  );
}
