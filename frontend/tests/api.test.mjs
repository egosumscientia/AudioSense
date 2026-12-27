import test from "node:test";
import assert from "node:assert/strict";
import {
  ApiError,
  deleteJson,
  errorKind,
  getJson,
  patchJson,
  postJson,
  postForm,
  setActiveProjectId,
  setSessionContext,
  setSessionExpiredHandler,
} from "../app/components/industrial/api.ts";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  };
}

test("401 en endpoint protegido expira la sesión y notifica una sola vez", async () => {
  let calls = 0;
  const previous = globalThis.fetch;
  globalThis.fetch = async () => jsonResponse(401, { detail: "No autenticado" });
  const remove = setSessionExpiredHandler(() => {
    calls += 1;
  });
  try {
    await assert.rejects(
      () => getJson("/v3/platform/health"),
      (error) => {
        assert.ok(error instanceof ApiError);
        assert.equal(error.kind, "expired");
        assert.equal(errorKind(error), "expired");
        return true;
      }
    );
    assert.equal(calls, 1);
  } finally {
    remove();
    globalThis.fetch = previous;
  }
});

test("401 en login/me se diferencia como no autenticado sin expirar la sesión", async () => {
  let expired = 0;
  const previous = globalThis.fetch;
  globalThis.fetch = async () => jsonResponse(401, { detail: "Credenciales invalidas" });
  const remove = setSessionExpiredHandler(() => {
    expired += 1;
  });
  try {
    await assert.rejects(
      () => postJson("/auth/login", { username: "u", password: "p" }),
      (error) => error instanceof ApiError && error.kind === "unauthenticated"
    );
    await assert.rejects(
      () => getJson("/auth/me"),
      (error) => error instanceof ApiError && error.kind === "unauthenticated"
    );
    assert.equal(expired, 0);
  } finally {
    remove();
    globalThis.fetch = previous;
  }
});

test("403 producido por el servidor se normaliza como forbidden", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () => jsonResponse(403, { detail: "No autorizado" });
  try {
    await assert.rejects(
      () => patchJson("/v3/f09x/devices/x", { state: "online" }),
      (error) =>
        error instanceof ApiError &&
        error.kind === "forbidden" &&
        error.status === 403 &&
        error.message === "No autorizado"
    );
  } finally {
    globalThis.fetch = previous;
  }
});

test("fallo de red y 5xx se normalizan como indisponibilidad", async () => {
  const previous = globalThis.fetch;
  try {
    globalThis.fetch = async () => {
      throw new TypeError("fetch failed");
    };
    await assert.rejects(
      () => getJson("/v3/platform/health"),
      (error) => error instanceof ApiError && error.kind === "unavailable"
    );
    globalThis.fetch = async () => jsonResponse(503, {});
    await assert.rejects(
      () => getJson("/v3/platform/health"),
      (error) => error instanceof ApiError && error.kind === "unavailable" && error.status === 503
    );
  } finally {
    globalThis.fetch = previous;
  }
});

test("timeout por aborto del controlador se normaliza como timeout", async () => {
  const previous = globalThis.fetch;
  const originalTimeout = globalThis.setTimeout;
  globalThis.setTimeout = (handler) => {
    handler();
    return 0;
  };
  globalThis.fetch = async (_url, init) => {
    await new Promise((resolve) => setTimeout(resolve, 0));
    if (init.signal.aborted) {
      const error = new Error("aborted");
      error.name = "AbortError";
      throw error;
    }
    return jsonResponse(200, {});
  };
  try {
    await assert.rejects(
      () => getJson("/v3/platform/health"),
      (error) => error instanceof ApiError && error.kind === "timeout"
    );
  } finally {
    globalThis.setTimeout = originalTimeout;
    globalThis.fetch = previous;
  }
});

test("detalle de error 422 en lista se presenta legible", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () =>
    jsonResponse(422, { detail: [{ msg: "campo invalido" }, { msg: "otro campo" }] });
  try {
    await assert.rejects(
      () => postJson("/v3/platform/reports", {}),
      (error) =>
        error instanceof ApiError &&
        error.kind === "http" &&
        error.status === 422 &&
        error.message === "campo invalido; otro campo"
    );
  } finally {
    globalThis.fetch = previous;
  }
});

test("GET concurrentes idénticos se deduplican y se liberan al terminar", async () => {
  const previous = globalThis.fetch;
  let calls = 0;
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  globalThis.fetch = async () => {
    calls += 1;
    await gate;
    return jsonResponse(200, { ok: true, call: calls });
  };
  try {
    const first = getJson("/v3/platform/dashboard", { a: 1 });
    const second = getJson("/v3/platform/dashboard", { a: 1 });
    const different = getJson("/v3/platform/dashboard", { a: 2 });
    assert.equal(calls, 2);
    release();
    const [r1, r2, r3] = await Promise.all([first, second, different]);
    assert.equal(r1.call, r2.call);
    assert.equal(r3.call, 2);
    globalThis.fetch = async () => jsonResponse(200, { fresh: true });
    const after = await getJson("/v3/platform/dashboard", { a: 1 });
    assert.equal(after.fresh, true);
  } finally {
    globalThis.fetch = previous;
  }
});

test("cliente conserva cookies y parámetros de la consulta", async () => {
  const previous = globalThis.fetch;
  let captured;
  globalThis.fetch = async (url, init) => {
    captured = { url, init };
    return jsonResponse(200, { ok: true });
  };
  try {
    await getJson("/v3/platform/history", { asset_id: "fan-01", from: undefined, page: 2 });
    assert.equal(captured.init.credentials, "include");
    assert.equal(captured.init.cache, "no-store");
    assert.match(captured.url, /asset_id=fan-01/);
    assert.match(captured.url, /page=2/);
    assert.doesNotMatch(captured.url, /from=/);
    assert.ok(captured.init.signal instanceof AbortSignal);

    await patchJson("/v3/platform/plan/assets/fan-01", { x: 10, y: 20 });
    assert.equal(captured.init.method, "PATCH");
    assert.equal(captured.init.credentials, "include");
    assert.equal(captured.init.headers["Content-Type"], "application/json");
    assert.equal(captured.init.body, JSON.stringify({ x: 10, y: 20 }));
  } finally {
    globalThis.fetch = previous;
  }
});


test("proyecto activo viaja en X-Project-Id y los formularios multiparte conservan cookies", async () => {
  const previous = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return jsonResponse(200, { ok: true });
  };
  try {
    setActiveProjectId("PRJ-TEST");
    await getJson("/v3/platform/plan");
    assert.equal(calls[0].init.headers["X-Project-Id"], "PRJ-TEST");
    const form = new FormData();
    form.append("file", new Blob(["abc"]), "x.aus");
    await postForm("/v3/projects/import", form);
    assert.equal(calls[1].init.credentials, "include");
    assert.equal(calls[1].init.headers["X-Project-Id"], "PRJ-TEST");
    assert.equal(calls[1].init.headers["Content-Type"], undefined);
    assert.ok(calls[1].init.body instanceof FormData);
    await deleteJson("/v3/projects/PRJ-TEST?confirm=true");
    assert.equal(calls[2].init.method, "DELETE");
    setActiveProjectId(null);
    await getJson("/v3/platform/plan");
    assert.equal(calls[3].init.headers["X-Project-Id"], undefined);
  } finally {
    setActiveProjectId(null);
    globalThis.fetch = previous;
  }
});


test("deduplicacion HTTP separa proyecto activo y contexto de sesion", async () => {
  const previous = globalThis.fetch;
  let calls = 0;
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  globalThis.fetch = async () => {
    const call = ++calls;
    await gate;
    return jsonResponse(200, { call });
  };
  try {
    setActiveProjectId("PRJ-A");
    setSessionContext("s1");
    const a1 = getJson("/v3/platform/plan");
    const a2 = getJson("/v3/platform/plan");
    assert.equal(calls, 1);
    setActiveProjectId("PRJ-B");
    const b = getJson("/v3/platform/plan");
    assert.equal(calls, 2);
    setSessionContext("s2");
    const c = getJson("/v3/platform/plan");
    assert.equal(calls, 3);
    release();
    const [ra1, ra2, rb, rc] = await Promise.all([a1, a2, b, c]);
    assert.equal(ra1.call, ra2.call);
    assert.equal(new Set([ra1.call, rb.call, rc.call]).size, 3);
  } finally {
    setActiveProjectId(null);
    setSessionContext(null);
    globalThis.fetch = previous;
  }
});
