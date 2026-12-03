import { useMemo, useState } from "react";
import { crearCliente, type Credenciales } from "./api";
import { Acceso } from "./components/Acceso";
import { Chat } from "./components/Chat";
import { Pendientes } from "./components/Pendientes";
import { Traza } from "./components/Traza";

type Pestana = "Chat" | "Pendientes" | "Traza";
const PESTANAS: Pestana[] = ["Chat", "Pendientes", "Traza"];

export function App() {
  const [credenciales, setCredenciales] = useState<Credenciales | null>(null);
  const [pestana, setPestana] = useState<Pestana>("Chat");
  const [conversaciones, setConversaciones] = useState<string[]>(() => [crypto.randomUUID()]);
  const cliente = useMemo(() => (credenciales ? crearCliente(credenciales.apiKey) : null), [credenciales]);

  if (!cliente || !credenciales) return <Acceso onEntrar={setCredenciales} />;
  const actual = conversaciones.at(-1)!;

  return (
    <div className="mx-auto flex h-screen max-w-4xl flex-col">
      <header className="flex items-center justify-between border-b border-zinc-800 px-4 py-3">
        <h1 className="font-semibold">Asistente del staff</h1>
        <nav role="tablist" className="flex gap-1 text-sm">
          {PESTANAS.map((p) => (
            <button
              key={p} role="tab" aria-selected={pestana === p} onClick={() => setPestana(p)}
              className={`rounded-md px-3 py-1 ${pestana === p ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"}`}
            >
              {p}
            </button>
          ))}
        </nav>
        <span className="text-xs text-zinc-500">{credenciales.staffId}</span>
      </header>
      <main className="min-h-0 flex-1">
        {pestana === "Chat" && (
          <Chat
            key={actual} cliente={cliente} threadId={actual}
            onNuevaConversacion={() => setConversaciones((c) => [...c, crypto.randomUUID()])}
            onVerPendientes={() => setPestana("Pendientes")}
          />
        )}
        {pestana === "Pendientes" && <Pendientes cliente={cliente} staffId={credenciales.staffId} />}
        {pestana === "Traza" && <Traza cliente={cliente} conversaciones={conversaciones} />}
      </main>
    </div>
  );
}
