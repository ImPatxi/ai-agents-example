import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

function respuesta(cuerpo: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(cuerpo), { status, headers: { "content-type": "application/json" } }));
}

async function entrar() {
  const user = userEvent.setup();
  render(<App />);
  fetchMock.mockReturnValueOnce(respuesta({ staff_id: "ana" }));
  await user.type(screen.getByLabelText("Tu clave personal"), "secreta");
  await user.click(screen.getByRole("button", { name: "Entrar" }));
  expect(await screen.findByText("ana")).toBeInTheDocument();
  return user;
}

test("Acceso no usa localStorage", async () => {
  const setItem = vi.spyOn(Storage.prototype, "setItem");
  await entrar();
  expect(setItem).not.toHaveBeenCalled();
});

test("Chat envía cabeceras y pinta fuentes y herramientas", async () => {
  const user = await entrar();
  fetchMock.mockReturnValueOnce(
    respuesta({
      respuesta: "Hacen falta 4 [1].",
      categoria: "normativa",
      herramientas: ["buscar_jugador"],
      fuentes: ["normativa/robos.md#Mínimos de policía"],
      pendiente: null,
    }),
  );
  await user.type(screen.getByLabelText("Mensaje"), "¿Policías para la joyería?");
  await user.click(screen.getByRole("button", { name: "Enviar" }));

  expect(await screen.findByText("Hacen falta 4 [1].")).toBeInTheDocument();
  expect(screen.getByText("normativa/robos.md#Mínimos de policía")).toBeInTheDocument();
  expect(screen.getByText("buscar_jugador")).toBeInTheDocument();

  const [url, init] = fetchMock.mock.calls[1];
  expect(url).toBe("/chat");
  expect(init.headers["X-API-Key"]).toBe("secreta");
  expect(init.headers["X-Staff-Id"]).toBeUndefined(); // la identidad sale de la clave
});

test("Clave incorrecta muestra el error y no entra", async () => {
  fetchMock.mockReturnValueOnce(respuesta({ detail: "Clave no válida." }, 401));
  const user = userEvent.setup();
  render(<App />);
  await user.type(screen.getByLabelText("Tu clave personal"), "mala");
  await user.click(screen.getByRole("button", { name: "Entrar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Clave no válida.");
});

test("No ofrece aprobar las propuestas propias", async () => {
  const propia = {
    id: "p2", thread_id: "t2", tipo: "reembolso", citizenid: "ZZZZ0000", importe: 10,
    motivo: "m", solicitado_por: "ana", aprobaciones: [], estado: "pendiente",
  };
  const user = await entrar();
  fetchMock.mockReturnValueOnce(respuesta([propia]));
  await user.click(screen.getByRole("tab", { name: "Pendientes" }));
  expect(await screen.findByText(/ZZZZ0000/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Aprobar" })).toBeNull();
});

test("Pendientes muestra el 409 del mismo revisor", async () => {
  const propuesta = {
    id: "p1", thread_id: "t1", tipo: "reembolso", citizenid: "ABCD1234", importe: 5000,
    motivo: "caída del servidor", solicitado_por: "luis", aprobaciones: [], estado: "pendiente",
  };
  const user = await entrar();
  fetchMock
    .mockReturnValueOnce(respuesta([propuesta]))
    .mockReturnValueOnce(respuesta({ detail: "Ya has aprobado esta propuesta: hace falta otro miembro del staff." }, 409));
  await user.click(screen.getByRole("tab", { name: "Pendientes" }));
  expect(await screen.findByText(/ABCD1234/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Aprobar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("hace falta otro miembro del staff");
});
