import "server-only";
import { spawn } from "child_process";
import path from "path";

export type FlowCommand = "grade-submission" | "wizard-options" | "clarify" | "generate" | "regenerate" | "list" | "get" | "update" | "regenerate-rubric" | "delete" | "export-pdf" | "add-image" | "get-image" | "add-diagram" | "add-illustration" | "image-questions" | "reuse-options" | "reuse" | "import-activity" | "style-get" | "style-learn" | "style-save" | "style-delete" | "logo-list" | "logo-add" | "logo-select" | "logo-delete" | "logo-get";
export type FlowErrorCode = "validation" | "not_found" | "out_of_scope" | "agent_failed" | "internal";
export type FlowResult<T> = { ok: true; data: T } | { ok: false; code: FlowErrorCode; message: string };

const appRoot = process.cwd();
const scriptPath = path.join(appRoot, "agents", "activity_flow.py");
const timeouts: Partial<Record<FlowCommand, number>> = { "grade-submission": 160_000, generate: 240_000, reuse: 280_000, "import-activity": 280_000, "style-learn": 180_000, "logo-add": 60_000, "logo-get": 30_000, "logo-delete": 60_000, "regenerate-rubric": 150_000, "export-pdf": 90_000, "add-image": 60_000, "add-diagram": 170_000, "add-illustration": 170_000, "image-questions": 150_000, "get-image": 30_000, delete: 60_000, update: 60_000 };
const maxOutputBytes = 24_000_000;

// Solo estas variables llegan al proceso de agentes (nunca SESSION_SECRET ni otras credenciales).
const forwardedEnv = ["PATH", "Path", "SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "HOME", "USERPROFILE", "APPDATA",
  "LOCALAPPDATA", "OPENROUTER_API_KEY", "ACTIVITY_AGENT_MODEL", "RUBRIC_AGENT_MODEL", "FALLBACK_AGENT_MODEL", "AGENT_TIMEOUT_SECONDS",
  "ACTIVITY_REVIEW", "REVIEW_AGENT_MODEL", "GENDER_REVIEW", "GENDER_AGENT_MODEL",
  "GRADING_RISK_APPROVED", "GRADING_AGENT_MODEL", "GRADING_FALLBACK_MODEL", "AI_POLICY_APPROVED", "AI_POLICY_OWNER", "AI_POLICY_PURPOSE", "DATABASE_URL", "ACTIVITY_DAILY_LIMIT", "SUPABASE_URL", "SUPABASE_SECRET_KEY", "IMAGE_AGENT_MODEL", "IMAGE_FALLBACK_MODEL", "IMAGE_QUALITY",
  "IMAGE_DAILY_LIMIT", "IMAGE_TIMEOUT_SECONDS"];

function agentEnv() {
  const env: Record<string, string> = { PYTHONIOENCODING: "utf-8", PYTHONDONTWRITEBYTECODE: "1" };
  for (const key of forwardedEnv) {
    const value = process.env[key];
    if (value) env[key] = value;
  }
  return env as unknown as NodeJS.ProcessEnv;
}

const internalError: FlowResult<never> = { ok: false, code: "internal", message: "No se pudo procesar la solicitud en este momento." };

function parseFlowOutput<T>(output: Buffer, command: FlowCommand, code: number | null, signal: NodeJS.Signals | null): FlowResult<T> {
  const text = output.toString("utf8").replace(/^\uFEFF/, "").trim();
  if (!text) {
    console.error(`[activity-flow:${command}] el agente no devolvió una respuesta (código ${code ?? "desconocido"}, señal ${signal ?? "ninguna"})`);
    return internalError;
  }
  try {
    const result = JSON.parse(text) as FlowResult<T>;
    if (typeof result?.ok !== "boolean") throw new Error("Respuesta sin formato");
    return result;
  } catch {
    console.error(`[activity-flow:${command}] el agente devolvió JSON inválido (código ${code ?? "desconocido"})`);
    return internalError;
  }
}

/** Ejecuta el orquestador Python enviando el payload por stdin (sin shell ni argumentos con datos del usuario). */
export function runActivityFlow<T>(command: FlowCommand, owner: string, payload: Record<string, unknown> = {}): Promise<FlowResult<T>> {
  return new Promise((resolve) => {
    const child = spawn(process.env.PYTHON_BIN || "python", [scriptPath], {
      env: agentEnv(), windowsHide: true, timeout: timeouts[command] ?? 15_000,
    });
    const chunks: Buffer[] = [];
    let size = 0;
    let stderr = "";
    let settled = false;
    let outputExceeded = false;
    const finish = (result: FlowResult<T>) => {
      if (settled) return;
      settled = true;
      resolve(result);
    };
    child.stdout.on("data", (chunk: Buffer) => {
      size += chunk.length;
      if (size > maxOutputBytes) {
        outputExceeded = true;
        child.kill();
      }
      else chunks.push(chunk);
    });
    child.stderr.on("data", (chunk: Buffer) => { stderr = (stderr + chunk.toString("utf8")).slice(-8000); });
    child.on("error", (error) => {
      console.error(`[activity-flow:${command}] no se pudo ejecutar el agente: ${error.message}`);
      finish(internalError);
    });
    child.on("close", (code, signal) => {
      if (stderr.trim()) console.info(`[activity-flow:${command}]`, stderr.trim());
      if (outputExceeded) {
        console.error(`[activity-flow:${command}] salida del agente excedió el límite permitido`);
        finish(internalError);
        return;
      }
      finish(parseFlowOutput<T>(Buffer.concat(chunks), command, code, signal));
    });
    child.stdin.on("error", (error) => {
      console.error(`[activity-flow:${command}] no se pudo enviar la solicitud: ${error.message}`);
      finish(internalError);
    });
    child.stdin.end(JSON.stringify({ ...payload, command, owner }));
  });
}
